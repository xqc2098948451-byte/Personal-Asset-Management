"""Atomic offline constraint publication with explicit, durable evidence owners."""
from hashlib import sha256
from uuid import UUID, uuid4

from django.db import connection

from pam.core.transactions import read_generation, run_short_write
from pam.core.values import require_utc, utc_now
from .contracts import canonical
from .guards import _permit
from .models import (FundUniverseCurrent, MarketState, PinRelease, PurchaseConstraintArtifact,
    PurchaseConstraintObservation, PurchaseConstraintValidationClosure, PurchaseConstraintValidationWindow,
    RawBody, RetentionPin)
from .adapters.purchase_constraints import load_packaged, validate_candidate
from .universe_store import validate_persisted_snapshot


class PurchaseConstraintStore:
    OWNER = 'wu016-purchase-constraints'

    def __init__(self, body_store, owners):
        self.body_store, self.owners = body_store, owners
        owners.resolvers[self.OWNER] = self._resolve

    @staticmethod
    def _versions():
        return list(PurchaseConstraintObservation.objects.order_by('-created_at','snapshot_version')
                    .values_list('snapshot_version','created_at').distinct())

    def _resolve(self, reference):
        if reference == '__protection_scope__':
            return True
        try:
            kind, value = reference.split(':', 1)
            if kind == 'WU016_CURRENT':
                if not PurchaseConstraintObservation.objects.filter(snapshot_version=value).exists():
                    return None
                return value in {version for version, _ in self._versions()[:2]}
            if kind == 'WU016_VALIDATION':
                identity = UUID(value)
                if not PurchaseConstraintValidationWindow.objects.filter(pk=identity).exists():
                    return None
                return not PurchaseConstraintValidationClosure.objects.filter(window_id=identity).exists()
            if kind == 'WU016_REVISION':
                return True if PurchaseConstraintObservation.objects.filter(revision=value).exists() else None
        except (ValueError, TypeError):
            return None
        return None

    def _required_files(self):
        released = PinRelease.objects.values_list('group', flat=True)
        for identity in RetentionPin.objects.filter(owner_id=self.OWNER, target_kind='body').exclude(
                group__in=released).values_list('target_identity', flat=True).distinct():
            self.body_store.read(identity)

    @staticmethod
    def _upstream(candidate, upstream, *, validate_payloads=True):
        pointer = FundUniverseCurrent.objects.select_related('publication__snapshot').filter(pk=1).first()
        if (upstream is None or pointer is None or pointer.publication.snapshot_id != upstream.pk
                or pointer.publication.snapshot.manifest_hash != candidate.upstream_manifest_hash
                or pointer.publication.snapshot.snapshot_version != candidate.upstream_snapshot_version):
            raise ValueError('Current exact integrated WU014 upstream is required.')
        if validate_payloads:
            validate_persisted_snapshot(pointer.publication.snapshot, require_present=True)

    @staticmethod
    def _publication_fence():
        state = MarketState.objects.get(pk=1)
        if not state.policy_id or not state.integrity_ok or not state.migration_complete:
            raise ValueError('Invalid publication fence: policy, integrity and migration state are required.')
        return (state.data_generation, state.protection_generation, state.policy_id,
                state.integrity_ok, state.migration_complete, state.protection_complete, read_generation())

    def current(self):
        versions = self._versions()
        if not versions:
            return None
        version = versions[0][0]
        candidate = load_packaged(snapshot_version=version)
        rows = list(PurchaseConstraintObservation.objects.filter(snapshot_version=version).order_by('share_code'))
        if len(rows) != 79 or tuple(row.payload for row in rows) != tuple(f.payload() for f in candidate.facts):
            raise ValueError('Incomplete/changed persisted purchase constraint checkpoint.')
        for row in rows:
            row.clean()
        artifacts = list(PurchaseConstraintArtifact.objects.filter(snapshot_version=version))
        if {a.path for a in artifacts} != {a.path for a in candidate.artifacts} or len(artifacts) != len(candidate.artifacts):
            raise ValueError('Incomplete persisted SOURCE04 evidence coverage.')
        for artifact in artifacts:
            artifact.clean()
        window = PurchaseConstraintValidationWindow.objects.filter(snapshot_version=version).first()
        if window is None or window.manifest_hash != candidate.manifest_hash:
            raise ValueError('Missing/changed explicit SOURCE04 validation window.')
        self._required_files()
        return candidate

    def _stage(self, candidate, reader):
        staged = {}
        for binding in candidate.artifacts:
            body = reader(binding.path)
            if not isinstance(body, bytes) or len(body) != binding.size or sha256(body).hexdigest() != binding.content_hash:
                raise ValueError('SOURCE04 evidence body hash/size mismatch.')
            staged[binding.content_hash] = body
        for fact in candidate.facts:
            body = canonical(fact.payload()).encode()
            staged[sha256(body).hexdigest()] = body
        for identity, body in staged.items():
            existing = RawBody.objects.filter(pk=identity).first()
            if existing and existing.availability == 'PRUNING':
                raise ValueError('Pruning SOURCE04 evidence cannot be reused.')
            if existing and existing.availability == 'PRESENT':
                self.body_store.read(identity)
            self.body_store.write(body)
        return staged

    def _register_bodies(self, staged):
        for identity, body in staged.items():
            existing = RawBody.objects.filter(pk=identity).first()
            if existing and (existing.size != len(body) or existing.availability == 'PRUNING'):
                raise ValueError('SOURCE04 evidence body identity/pruning conflict.')
            if existing is None:
                RawBody.objects.create(content_hash=identity, size=len(body))
            elif existing.availability == 'PRUNED':
                with _permit(('body', identity)):
                    RawBody.objects.filter(pk=identity).update(availability='PRESENT', prune_intent=None,
                        intent_policy=None, intent_data_generation=None, intent_protection_generation=None,
                        intent_core_generation=None, intent_started_at=None)

    def _pin(self, identities, reference, pin_class, reason):
        state = MarketState.objects.select_related('policy').get(pk=1)
        if not state.policy_id:
            raise ValueError('Explicit versioned retention policy is required.')
        released = PinRelease.objects.values_list('group', flat=True)
        existing = set(RetentionPin.objects.filter(owner_id=self.OWNER, reference=reference, pin_class=pin_class)
                       .exclude(group__in=released).values_list('target_identity', flat=True))
        group = uuid4()
        for identity in sorted(set(identities) - existing):
            RetentionPin.objects.create(group=group, owner_id=self.OWNER, reference=reference,
                pin_class=pin_class, reason=reason, target_kind='body', target_identity=identity,
                durable=True, policy_version=state.policy.version, protection_version=state.protection_generation)

    def _retire(self):
        released = PinRelease.objects.values_list('group', flat=True)
        active = RetentionPin.objects.filter(owner_id=self.OWNER).exclude(group__in=released)
        for group, reference in active.values_list('group','reference').distinct():
            if self._resolve(reference) is False:
                with _permit(('release', group.hex)):
                    PinRelease.objects.create(group=group, owner_id=self.OWNER,
                        reason='Explicit window closure or no longer current/fallback; other owners still rechecked')

    def publish(self, candidate, *, upstream, reader, created_at=None, _commit=None):
        from .body_intents import storage_lock
        if connection.in_atomic_block:
            raise ValueError('Constraint staging requires execution outside a transaction.')
        with storage_lock():
            return self._publish_locked(candidate, upstream=upstream, reader=reader,
                created_at=created_at, _commit=_commit)

    def _publish_locked(self, candidate, *, upstream, reader, created_at=None, _commit=None):
        if connection.in_atomic_block:
            raise ValueError('Short write requires an outermost transaction boundary.')
        created_at = created_at or utc_now()
        require_utc(created_at)
        validate_candidate(candidate)
        # Capture before any physical verification/staging. Existing generation
        # triggers fence prune ABA, publications and protection changes together.
        fence = self._publication_fence()
        self._upstream(candidate, upstream)
        self._required_files()
        if PurchaseConstraintObservation.objects.filter(snapshot_version=candidate.snapshot_version).exists():
            existing = self.current()
            if existing and existing.manifest_hash == candidate.manifest_hash:
                return list(PurchaseConstraintObservation.objects.filter(snapshot_version=candidate.snapshot_version).order_by('share_code'))
            raise ValueError('A published SOURCE04 version cannot change or rewind current.')
        versions = self._versions()
        if versions and created_at <= versions[0][1]:
            raise ValueError('Publication ordering requires a strictly later explicit audit timestamp.')
        staged = self._stage(candidate, reader)

        def save():
            if not connection.in_atomic_block:
                raise ValueError('Constraint publication requires the publishing transaction.')
            # BEGIN IMMEDIATE serializes the DB-only metadata publication. All
            # bytes are already durable; changed state requires a new preflight.
            if self._publication_fence() != fence:
                raise ValueError('Concurrent state changed the SOURCE04 publication fence.')
            self._upstream(candidate, upstream, validate_payloads=False)
            if PurchaseConstraintObservation.objects.filter(snapshot_version=candidate.snapshot_version).exists():
                raise ValueError('Concurrent SOURCE04 publication requires a fresh read.')
            versions = self._versions()
            if versions and created_at <= versions[0][1]:
                raise ValueError('Concurrent publication changed ordering.')
            self.owners.register(self.OWNER, self._resolve)
            self._register_bodies(staged)
            rows = []
            with _permit(('purchase-stage', candidate.manifest_hash)):
                for fact in candidate.facts:
                    payload = fact.payload()
                    rows.append(PurchaseConstraintObservation.objects.create(upstream_snapshot=upstream,
                        snapshot_version=candidate.snapshot_version, manifest_hash=candidate.manifest_hash,
                        source_id=fact.source_id, semantic_key=fact.semantic_key().serialize(), share_code=fact.share_code,
                        share_class=fact.share_class, currency=fact.currency, channel=fact.channel, constraint_scope=fact.scope,
                        status=fact.status, limit_text=payload['limit'], limit_unit=fact.limit_unit,
                        effective_date=fact.effective_date, source_date=fact.source_date, source_url=fact.source_url,
                        fetched_at=fact.fetched_at, checked_at=fact.checked_at, evidence_hash=fact.evidence_hash,
                        parser_version=fact.parser_version, revision=fact.revision, payload=payload,
                        body_id=sha256(canonical(payload).encode()).hexdigest(), created_at=created_at))
                for a in candidate.artifacts:
                    PurchaseConstraintArtifact.objects.create(snapshot_version=candidate.snapshot_version,
                        manifest_hash=candidate.manifest_hash, body_id=a.content_hash, path=a.path,
                        provenance_kind=a.provenance_kind, retention_date=a.retention_date, provenance_json=a.provenance_json)
                window = PurchaseConstraintValidationWindow.objects.create(snapshot_version=candidate.snapshot_version,
                    manifest_hash=candidate.manifest_hash, opened_at=created_at)
            self._pin(staged, 'WU016_CURRENT:'+candidate.snapshot_version, 'LATEST_ACCEPTED_FALLBACK',
                      'Complete current/previous SOURCE04, raw/normalized facts and revision provenance')
            self._pin(staged, 'WU016_VALIDATION:'+str(window.pk), 'SOURCE_VALIDATION',
                      'Full explicit SOURCE04 validation window; expiry/TTL never releases evidence')
            self._retire()
            return rows
        return _commit(save) if _commit is not None else run_short_write(save)

    def validation_window(self):
        current = self.current()
        return PurchaseConstraintValidationWindow.objects.get(snapshot_version=current.snapshot_version) if current else None

    def close_validation(self, window, *, reason, authorization_reference):
        if not isinstance(reason, str) or not reason.strip() or not isinstance(authorization_reference, str) or not authorization_reference.strip():
            raise ValueError('Explicit Owner authorization/reference and reason are required.')
        def save():
            PurchaseConstraintValidationWindow.objects.get(pk=window.pk).clean()
            with _permit(('purchase-close', window.pk.hex)):
                closure = PurchaseConstraintValidationClosure.objects.create(window=window, reason=reason,
                    authorization_reference=authorization_reference)
            self._retire()
            return closure
        return run_short_write(save)

    def protect_revisions(self, rows, *, pin_class, reason):
        if pin_class not in {'UNRESOLVED_CONFLICT','EXPLICIT_HISTORICAL_EVIDENCE'} or not reason.strip():
            raise ValueError('Explicit conflict/revision protection required.')
        def save():
            for row in rows:
                row.clean()
                identities = {row.body_id} | set(PurchaseConstraintArtifact.objects.filter(
                    snapshot_version=row.snapshot_version).values_list('body_id', flat=True))
                self._pin(identities, 'WU016_REVISION:'+row.revision, pin_class, reason)
        return run_short_write(save)
