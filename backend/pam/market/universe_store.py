"""Offline universe publication, explicit protection lifecycle and last-valid reads."""
from dataclasses import dataclass
from hashlib import sha256
import json
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo
from django.db import connection

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from .guards import _permit
from .models import (FundUniverseArtifact, FundUniverseCurrent, FundUniverseMember, FundUniversePublication,
    FundUniverseSnapshot, FundUniverseValidationClosure, FundUniverseValidationWindow,
    MarketState, PinRelease, RawBody, RetentionPin)
from .universe import (ArtifactBinding, canonical, digest, manifest_payload, validate_candidate,
    validate_manifest, validate_member_payload)

OWNER = 'wu014-fund-universe'


def _protection_references(kind, identity, *, include_both=False):
    # Keep the compact reference for SQLite archive replay. PostgreSQL's
    # publication triggers also match the native hyphenated UUID spelling.
    compact = f'{kind}:{identity.hex}'
    if include_both or connection.vendor == 'postgresql':
        return compact, f'{kind}:{identity}'
    return (compact,)


def _official_dates(members):
    result = []
    for member in members:
        for field in member.fields:
            source = json.loads(field.source_metadata_json)
            result.append(dict(share_code=member.share_code, field_group=field.group,
                **{key: source[key] or None for key in ('document_date', 'effective_date', 'effective_version', 'retrieved_at')}))
    return result


def validate_persisted_snapshot(snapshot, *, require_present):
    """Before the guarded pointer changes, revalidate actual stored exact payloads."""
    try:
        snapshot.clean()
        validate_manifest(snapshot.manifest)
        if digest(snapshot.manifest) != snapshot.manifest_hash:
            raise ValueError('Persisted universe manifest hash mismatch.')
        rows = list(snapshot.members.order_by('share_code'))
        expected = snapshot.manifest['members']
        if len(rows) != len(expected):
            raise ValueError('Incomplete persisted universe members.')
        members = []
        for row, reference in zip(rows, expected, strict=True):
            member = validate_member_payload(row.payload)
            if row.share_code != reference['share_code'] or row.payload_hash != reference['payload_hash']:
                raise ValueError('Persisted member hash/identity mismatch.')
            row.clean()
            members.append(member)
        if snapshot.official_dates != _official_dates(members):
            raise ValueError('Official publication/retrieval dates changed.')
        artifacts = list(snapshot.artifacts.select_related('body'))
        expected_paths = {a['path'] for a in snapshot.manifest['artifacts']} | {'wu014:manifest:'+snapshot.manifest_hash}
        if {a.path for a in artifacts} != expected_paths or len(artifacts) != len(expected_paths):
            raise ValueError('Incomplete persisted artifact provenance.')
        for artifact in artifacts:
            artifact.snapshot = snapshot
            artifact.clean()
            if require_present and artifact.body.availability != 'PRESENT':
                raise ValueError('Required universe body is unavailable.')
        return snapshot
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Malformed persisted universe snapshot.') from exc


@dataclass(frozen=True)
class UniverseLoadResult:
    snapshot: FundUniverseSnapshot | None
    published: bool
    reason: str


class UniverseStore:
    def __init__(self, body_store, owners):
        self.body_store, self.owners = body_store, owners
        # Register the resolver in memory here; create its durable owner only in
        # the same root transaction as a successful publication.
        owners.resolvers[OWNER] = self._resolve

    def _resolve(self, reference):
        if reference == '__protection_scope__':
            return True
        try:
            kind, identity = reference.split(':', 1)
            identity = UUID(identity)
            if kind == 'WU014_CURRENT':
                pointer = FundUniverseCurrent.objects.select_related('publication').filter(pk=1).first()
                if not FundUniverseSnapshot.objects.filter(pk=identity).exists():
                    return None
                return bool(pointer and identity in {pointer.publication.snapshot_id, pointer.previous_snapshot_id})
            if kind == 'WU014_VALIDATION':
                if not FundUniverseValidationWindow.objects.filter(pk=identity).exists():
                    return None
                return not FundUniverseValidationClosure.objects.filter(window_id=identity).exists()
        except (ValueError, TypeError):
            return None
        return None

    def current(self):
        pointer = FundUniverseCurrent.objects.select_related('publication__snapshot').filter(pk=1).first()
        if pointer is None:
            return None
        return validate_persisted_snapshot(pointer.publication.snapshot, require_present=True)

    def _required_files(self):
        released = PinRelease.objects.values_list('group', flat=True)
        for identity in RetentionPin.objects.filter(owner_id=OWNER, target_kind='body').exclude(
                group__in=released).values_list('target_identity', flat=True).distinct():
            self.body_store.read(identity)

    def _stage_bodies(self, candidate, reader, created_at):
        manifest_body = canonical(manifest_payload(candidate)).encode()
        local = ArtifactBinding('wu014:manifest:'+candidate.manifest_hash, candidate.manifest_hash, len(manifest_body),
            'NORMALIZED_LOCAL_MANIFEST', created_at.astimezone(ZoneInfo('Asia/Shanghai')).date(),
            canonical(dict(official_source_claim=False, snapshot_version=candidate.snapshot_version,
                manifest_hash=candidate.manifest_hash)))
        staged = []
        for binding in (*candidate.artifacts, local):
            body = manifest_body if binding is local else reader(binding.path)
            if not isinstance(body, bytes) or len(body) != binding.size or sha256(body).hexdigest() != binding.content_hash:
                raise ValueError('Artifact body hash/size mismatch.')
            current = RawBody.objects.filter(pk=binding.content_hash).first()
            if current and current.availability == 'PRUNING':
                raise ValueError('Pruning body cannot be republished.')
            if current and current.availability == 'PRESENT':
                self.body_store.read(binding.content_hash)
            self.body_store.write(body)
            staged.append(binding)
        return tuple(staged)

    def _register_bodies(self, staged, *, files_verified=False):
        for binding in staged:
            current = RawBody.objects.filter(pk=binding.content_hash).first()
            if current and (current.size != binding.size or current.availability == 'PRUNING'):
                raise ValueError('Body provenance/pruning conflict.')
            if not files_verified:
                self.body_store._read_bytes(binding.content_hash)
            if current is None:
                RawBody.objects.create(content_hash=binding.content_hash, size=binding.size)
            elif current.availability == 'PRUNED':
                with _permit(('body', binding.content_hash)):
                    RawBody.objects.filter(pk=binding.content_hash).update(availability='PRESENT', prune_intent=None,
                        intent_policy=None, intent_data_generation=None, intent_protection_generation=None,
                        intent_core_generation=None, intent_started_at=None)

    @staticmethod
    def _pin(snapshot, reference, pin_class):
        released = PinRelease.objects.values_list('group', flat=True)
        active = RetentionPin.objects.filter(owner_id=OWNER, reference=reference, pin_class=pin_class).exclude(group__in=released)
        protected = set(active.values_list('target_identity', flat=True))
        state = MarketState.objects.select_related('policy').get(pk=1)
        if not state.policy_id:
            raise ValueError('Versioned retention policy is required for universe protection.')
        group = uuid4()
        for identity in sorted(set(snapshot.artifacts.values_list('body_id', flat=True)) - protected):
            RetentionPin.objects.create(group=group, owner_id=OWNER, reference=reference, pin_class=pin_class,
                reason='WU014 exact complete universe dependency' if pin_class != 'SOURCE_VALIDATION'
                       else 'Full explicit SOURCE02/WU014 validation window; no TTL release',
                target_kind='body', target_identity=identity, durable=True,
                policy_version=state.policy.version, protection_version=state.protection_generation)

    def _retire_previous_groups(self):
        released = PinRelease.objects.values_list('group', flat=True)
        groups = RetentionPin.objects.filter(owner_id=OWNER, reference__startswith='WU014_CURRENT:').exclude(
            group__in=released).values_list('group', 'reference').distinct()
        for group, reference in groups:
            if self._resolve(reference) is False:
                with _permit(('release', group.hex)):
                    PinRelease.objects.create(group=group, owner_id=OWNER,
                        reason='No longer current or previous; all other owner/validation dependencies remain checked')

    def publish(self, candidate, *, reader, created_at=None, _commit=None):
        from .body_intents import storage_lock
        if connection.in_atomic_block:
            raise ValueError('Universe staging requires execution outside a transaction.')
        with storage_lock():
            return self._publish_locked(candidate, reader=reader, created_at=created_at, _commit=_commit)

    def _publish_locked(self, candidate, *, reader, created_at=None, _commit=None):
        created_at = created_at or utc_now()
        require_utc(created_at)
        validate_candidate(candidate)
        # This also detects a missing PRESENT protected body, never repairing it
        # using a subsequent read and never dropping the old protection group.
        self._required_files()
        staged = self._stage_bodies(candidate, reader, created_at)
        def save():
            if not connection.in_atomic_block:
                raise ValueError('Universe publication requires the publishing transaction.')
            validate_candidate(candidate)  # Caller may not swap nested content after adapter validation.
            if _commit is None:
                self._required_files()
            self.owners.register(OWNER, self._resolve)
            self._register_bodies(staged, files_verified=_commit is not None)
            pointer = FundUniverseCurrent.objects.select_related('publication').filter(pk=1).first()
            existing = FundUniverseSnapshot.objects.filter(snapshot_version=candidate.snapshot_version).first()
            if existing:
                if existing.manifest_hash != candidate.manifest_hash or not pointer or pointer.publication.snapshot_id != existing.pk:
                    raise ValueError('A snapshot version is immutable and cannot rewind current.')
                return validate_persisted_snapshot(existing, require_present=True)
            manifest = manifest_payload(candidate)
            with _permit(('universe-stage', candidate.manifest_hash)):
                snapshot = FundUniverseSnapshot.objects.create(snapshot_version=candidate.snapshot_version,
                    manifest_hash=candidate.manifest_hash, manifest=manifest, assessment_cutoff=candidate.assessment_cutoff,
                    publication_version_date=candidate.publication_version_date, source_version=candidate.source_version,
                    publication_version_date_semantics=candidate.publication_version_date_semantics,
                    acceptance=json.loads(candidate.acceptance_json), coverage=json.loads(candidate.coverage_json),
                    official_dates=_official_dates(candidate.members), created_at=created_at)
            with _permit(('universe-members', snapshot.pk.hex)):
                for member in candidate.members:
                    direct = member.field('DIRECT_SALES_ELIGIBILITY')
                    FundUniverseMember.objects.create(snapshot=snapshot, share_code=member.share_code,
                        parent_code=member.parent_code, share_class=member.share_class, currency=member.currency,
                        target_index=member.target_index, business_state=member.business_state,
                        availability_evidence_basis=member.availability_evidence_basis,
                        direct_sales_evidence_basis=member.direct_sales_evidence_basis, policy_id=direct.policy_id,
                        policy_version=direct.policy_version, policy_effective_date=direct.policy_effective_date,
                        payload=member.payload(), payload_hash=digest(member.payload()))
                for binding in staged:
                    FundUniverseArtifact.objects.create(snapshot=snapshot, body_id=binding.content_hash,
                        path=binding.path, provenance_kind=binding.provenance_kind,
                        retention_date=binding.retention_date, provenance_json=binding.provenance_json)
            window, _ = FundUniverseValidationWindow.objects.get_or_create(
                review_sha256=snapshot.acceptance['review_sha256'], defaults={'opened_at': created_at})
            if not FundUniverseValidationClosure.objects.filter(window=window).exists():
                for reference in _protection_references('WU014_VALIDATION', window.pk):
                    self._pin(snapshot, reference, 'SOURCE_VALIDATION')
            for reference in _protection_references('WU014_CURRENT', snapshot.pk):
                self._pin(snapshot, reference, 'LATEST_ACCEPTED_FALLBACK')
            validate_persisted_snapshot(snapshot, require_present=True)
            previous_id = pointer.publication.snapshot_id if pointer else None
            with _permit(('universe-publish', snapshot.pk.hex)):
                publication = FundUniversePublication.objects.create(snapshot=snapshot,
                    previous_snapshot_id=previous_id, created_at=created_at)
                FundUniverseCurrent.objects.update_or_create(pk=1, defaults=dict(publication=publication, previous_snapshot_id=previous_id))
            self._retire_previous_groups()
            return snapshot
        return _commit(save) if _commit is not None else run_short_write(save)

    def load_and_publish(self, loader, *, reader, created_at=None):
        try:
            candidate = loader()
            snapshot = self.publish(candidate, reader=reader, created_at=created_at)
            return UniverseLoadResult(snapshot, True, 'PUBLISHED')
        except (OSError, ValueError):
            return UniverseLoadResult(self.current(), False, 'SOURCE_LOAD_FAILED')

    def close_validation_window(self, identity, *, reason, authorization_reference, closed_at=None):
        """Explicit Owner-directed lifecycle action; never called by publish/TTL/exit."""
        if not isinstance(reason, str) or not reason.strip() or not isinstance(authorization_reference, str) or not authorization_reference.strip():
            raise ValueError('Explicit Owner closure reason and authorization reference are required.')
        closed_at = closed_at or utc_now()
        require_utc(closed_at)
        def close():
            window = FundUniverseValidationWindow.objects.get(pk=identity)
            with _permit(('universe-validation-close', window.pk.hex)):
                closure, _ = FundUniverseValidationClosure.objects.get_or_create(window=window,
                    defaults=dict(reason=reason, authorization_reference=authorization_reference, closed_at=closed_at))
            references = _protection_references('WU014_VALIDATION', window.pk, include_both=True)
            released = PinRelease.objects.values_list('group', flat=True)
            if self._resolve(references[0]) is not False:
                raise ValueError('Active or unknown validation window cannot release evidence.')
            for group in RetentionPin.objects.filter(owner_id=OWNER, reference__in=references).exclude(group__in=released).values_list('group', flat=True).distinct():
                with _permit(('release', group.hex)):
                    PinRelease.objects.create(group=group, owner_id=OWNER, reason=reason)
            return closure
        return run_short_write(close)
