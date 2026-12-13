"""Fail-closed eligibility and the sole bounded market GC boundary.

These are primitives, not a scheduler/job. Future owners must register complete
protection in the same transaction as their business publication.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import Q

from pam.core.transactions import read_generation, run_short_write
from pam.core.values import require_utc

from .contracts import SemanticKey
from .guards import _permit
from .models import (ActiveScope, BodyReference, EvidenceParse, MarketSource, MarketState, Observation, PIN_CLASSES,
                     PinRelease, ProtectionOwner, RawBody, RawMarketEvidence, RetentionPin, RetentionPolicy)
from .observations import correction_predecessors, select_latest


@dataclass(frozen=True)
class Policy:
    version: str
    observation_days: int = 730
    raw_body_days: int = 180
    superseded_universe_days: int = 365
    timezone: str = "Asia/Shanghai"
    calendar: str = "GREGORIAN_CALENDAR_DAYS"
    date_basis: str = "as_of_date"
    cadence: str = "WEEKLY"
    batch_size: int | None = None
    runtime_budget_seconds: int | None = None
    maintenance_threshold_bytes: int | None = None
    observation_overrides: dict | None = None

    def validate(self):
        if not self.version or self.calendar != "GREGORIAN_CALENDAR_DAYS" or self.date_basis != "as_of_date" or self.cadence not in {"DAILY", "WEEKLY", "MONTHLY"}:
            raise ValueError("Unknown retention basis/calendar/cadence.")
        for value in (self.observation_days, self.raw_body_days, self.superseded_universe_days):
            if type(value) is not int or not 1 <= value <= 36500:
                raise ValueError("Retention days must be a positive bounded integer.")
        for value in (self.batch_size, self.runtime_budget_seconds, self.maintenance_threshold_bytes):
            if value is not None and (type(value) is not int or value <= 0):
                raise ValueError("Configured operational budgets must be positive integers.")
        if self.observation_overrides is not None:
            if not isinstance(self.observation_overrides, dict) or any(
                    kind not in {"nav", "fx", "index", "gold", "quote", "constraint", "metadata_status"}
                    or type(days) is not int or not 1 <= days <= 36500 for kind, days in self.observation_overrides.items()):
                raise ValueError("Unknown category or invalid category retention.")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("Unknown policy timezone.") from None
        return self

    def cutoff(self, now, category, kind=None):
        self.validate()
        require_utc(now)
        days = {"observation": self.observation_days, "body": self.raw_body_days,
                "universe": self.superseded_universe_days}[category]
        if category == "observation" and kind is not None:
            days = (self.observation_overrides or {}).get(kind, days)
        return now.astimezone(ZoneInfo(self.timezone)).date() - timedelta(days=days)


def configure_policy(policy):
    policy.validate()
    def save():
        row = RetentionPolicy.objects.filter(version=policy.version).first()
        if row and row.payload != asdict(policy):
            raise ValueError("Retention policy versions are immutable.")
        row = row or RetentionPolicy.objects.create(version=policy.version, payload=asdict(policy))
        MarketState.objects.filter(pk=1).update(policy=row)
        return row
    return run_short_write(save)


def universe_eligible(policy, now, *, superseded_at, current, referenced, pinned, known):
    """WU-014 supplies actual manifest/FK/generation checks; age alone never authorizes deletion."""
    policy.validate()
    if (any(type(flag) is not bool for flag in (current, referenced, pinned, known)) or not known
            or current or referenced or pinned or type(superseded_at) is not date):
        return False
    return superseded_at < policy.cutoff(now, "universe")


class OwnerRegistry:
    """Resolver returns True/False for active/retired, None for unknown. Expiry is not release."""
    def __init__(self):
        self.resolvers = {}

    def register(self, name, resolver):
        if not name or not callable(resolver):
            raise ValueError("A named protection resolver is required.")
        self.resolvers[name] = resolver
        existing = ProtectionOwner.objects.filter(pk=name).first()
        if existing is None:
            ProtectionOwner.objects.create(name=name, version="owner-protocol-v1")

    def resolve(self, name, reference):
        resolver = self.resolvers.get(name)
        if resolver is None:
            return None
        try:
            result = resolver(reference)
        except Exception:
            return None
        return result if type(result) is bool else None


def activate_scope(owner, source_id, semantic_key, reference):
    SemanticKey.deserialize(semantic_key)
    if not reference:
        raise ValueError("Active scope must name its holding/pool/display/calculation dependency.")
    return run_short_write(lambda: ActiveScope.objects.create(owner_id=owner, source_id=source_id,
                            semantic_key=semantic_key, reference=reference))


def _pin_rows(owner, reference, row_ids, pin_class, reason, durable, require_body, expires_at, group):
    if pin_class not in PIN_CLASSES or not reference or not reason or type(durable) is not bool:
        raise ValueError("Complete typed protection metadata is required.")
    if expires_at is not None:
        require_utc(expires_at)
    ProtectionOwner.objects.get(pk=owner)
    state = MarketState.objects.get(pk=1)
    if not state.policy_id:
        raise ValueError("Versioned policy is required before pins are registered.")
    rows = list(Observation.objects.filter(pk__in=row_ids))
    if not rows or len(rows) != len(set(row_ids)):
        raise ValueError("Pin dependencies must name all exact existing normalized records.")
    for row in rows:
        if require_body:
            row.evidence.body.refresh_from_db()
            if row.evidence.body.availability != "PRESENT":
                raise ValueError("A required body is not available.")
        kwargs = dict(group=group, owner_id=owner, reference=reference, pin_class=pin_class, reason=reason,
                      durable=durable, expires_at=expires_at, policy_version=state.policy.version,
                      protection_version=state.protection_generation)
        RetentionPin.objects.create(**kwargs, target_kind="observation", target_identity=str(row.pk))
        if require_body:
            RetentionPin.objects.create(**kwargs, target_kind="body", target_identity=row.evidence.body_id)
    return rows


def pin_inputs(owner, reference, row_ids, *, pin_class, reason, durable, require_body=False, expires_at=None):
    group = uuid4()
    def save():
        _pin_rows(owner, reference, row_ids, pin_class, reason, durable, require_body, expires_at, group)
        return group
    return save() if connection.in_atomic_block else run_short_write(save)


def _pin_body(owner, reference, identity, *, pin_class, reason, durable, group, scope=None):
    """Non-committing primitive for atomic raw-evidence publication."""
    if not connection.in_atomic_block:
        raise ValueError('Body protection requires the publication transaction.')
    if pin_class not in PIN_CLASSES or not reference or not reason or type(durable) is not bool:
        raise ValueError('Complete typed protection metadata is required.')
    ProtectionOwner.objects.get(pk=owner)
    state = MarketState.objects.get(pk=1)
    if not state.policy_id or not RawBody.objects.filter(pk=identity,availability='PRESENT').exists():
        raise ValueError('Versioned policy and a PRESENT body are required.')
    return RetentionPin.objects.create(group=group,owner_id=owner,reference=reference,pin_class=pin_class,
        reason=reason,target_kind='body',target_identity=identity,durable=durable,expires_at=None,
        policy_version=state.policy.version,protection_version=state.protection_generation,scope=scope or {})


def pin_body(owner, reference, identity, *, pin_class, reason, durable):
    from .body_intents import _durable_write
    group = uuid4()
    def save():
        _pin_body(owner,reference,identity,pin_class=pin_class,reason=reason,durable=durable,group=group)
        return group
    return _durable_write(save)


def release_pin_group(group, owner, reason, owners):
    if not reason:
        raise ValueError("Explicit audited release reason is required.")
    def save():
        pins = list(RetentionPin.objects.filter(group=group))
        if not pins or any(pin.owner_id != owner or owners.resolve(owner, pin.reference) is not False for pin in pins):
            raise ValueError("Unknown or active owner cannot release its protection.")
        existing = PinRelease.objects.filter(pk=group).first()
        if existing:
            return existing
        with _permit(("release", group.hex)):
            return PinRelease.objects.create(group=group, owner_id=owner, reason=reason)
    return run_short_write(save)


def declare_window(owner, reference, source_id, semantic_key, start, end, calendar_id, boundary_ids, *, required_complete):
    if type(start) is not date or type(end) is not date or start > end or not calendar_id or type(required_complete) is not bool:
        raise ValueError("A declared window/calendar/completeness boundary is required.")
    group = uuid4()
    def save():
        state = MarketState.objects.get(pk=1)
        RetentionPin.objects.create(group=group, owner_id=owner, reference=reference,
            pin_class="REQUIRED_HISTORY_WINDOW", reason="Declared calculator history window", target_kind="window",
            target_identity=str(source_id), scope=dict(semantic_key=semantic_key, start=start.isoformat(),
                end=end.isoformat(), calendar_id=calendar_id, required_complete=required_complete), durable=False,
            policy_version=state.policy.version, protection_version=state.protection_generation)
        _pin_rows(owner, reference, boundary_ids, "REQUIRED_HISTORY_WINDOW", "Explicit window boundary/predecessor",
                  False, False, None, group)
        return group
    return save() if connection.in_atomic_block else run_short_write(save)


@contextmanager
def read_lease(owner, reference, row_ids, owners, *, require_body=False):
    """Read and protect exact inputs atomically; future backup owner retains this through copying."""
    group = uuid4()
    def capture():
        return _pin_rows(owner, reference, row_ids, "CURRENT_CALCULATION", "Required read/backup lease",
                         False, require_body, None, group)
    rows = run_short_write(capture)
    try:
        yield tuple(rows)
    finally:
        release_pin_group(group, owner, "Read/backup completed", owners)


@dataclass(frozen=True)
class Candidate:
    identity: str
    category: str
    run_started_at: datetime
    eligible: bool
    reason: str
    policy_id: UUID | None
    data_generation: int
    protection_generation: int
    core_generation: int


@dataclass(frozen=True)
class PreparedBodyPrune:
    """Exact durable intent snapshot; only an active service stage grants authority."""
    body_hash: str
    prune_intent: UUID
    size: int
    policy_id: UUID
    data_generation: int
    protection_generation: int
    core_generation: int
    run_started_at: datetime


class RetentionService:
    def __init__(self, store, owners):
        self.store, self.owners = store, owners
        self._active_prunes = {}
        self._metadata = ContextVar('retention_metadata', default=None)

    @contextmanager
    def sweep(self):
        """Share validation only within a single invocation, including its rechecks."""
        token = self._metadata.set({})
        try:
            yield
        finally:
            self._metadata.reset(token)

    def _metadata_error(self, protection_generation, core_generation):
        # Both owner and scope inserts advance protection_generation. Never
        # cache pins, leases, candidate eligibility or destructive decisions.
        cache = self._metadata.get()
        key = (protection_generation, core_generation)
        if cache is not None and key in cache:
            return cache[key]
        reason = None
        for owner in ProtectionOwner.objects.all():
            if self.owners.resolve(owner.name, "__protection_scope__") is None:
                reason = "UNKNOWN_OWNER"
        for scope in ActiveScope.objects.all():
            try:
                SemanticKey.deserialize(scope.semantic_key)
                if not scope.reference or self.owners.resolve(scope.owner_id, scope.reference) is None:
                    raise ValueError()
            except ValueError:
                reason = "UNKNOWN_REFERENCE"
        if cache is not None:
            cache.clear()
            cache[key] = reason
        return reason

    def _base(self, identity, category, now):
        require_utc(now)
        from pam.backup.models import BackupLease

        if BackupLease.objects.filter(pk=1, active=True).exists():
            return Candidate(str(identity), category, now, False, "BACKUP_LEASE_ACTIVE",
                None, -1, -1, -1), None
        state = MarketState.objects.filter(pk=1).first()
        try:
            core_generation = read_generation()
        except Exception:
            core_generation = -1
        reason, policy = "ELIGIBLE", None
        if state is None or core_generation < 0:
            reason = "UNKNOWN_GENERATION"
        elif not (state.integrity_ok and state.migration_complete and state.protection_complete):
            reason = "INCOMPLETE_PROTECTION_OR_INTEGRITY"
        else:
            try:
                policy = Policy(**state.policy.payload).validate()
                if policy.version != state.policy.version:
                    raise ValueError("Policy version mismatch.")
            except (ValueError, TypeError, AttributeError):
                reason = "INVALID_POLICY"
            reason = self._metadata_error(state.protection_generation, core_generation) or reason
        return Candidate(str(identity), category, now, reason == "ELIGIBLE", reason,
            state.policy_id if state else None, state.data_generation if state else -1,
            state.protection_generation if state else -1, core_generation), policy

    @staticmethod
    def _deny(candidate, reason):
        return Candidate(**(asdict(candidate) | dict(eligible=False, reason=reason)))

    def _pins(self):
        released = PinRelease.objects.values_list("group", flat=True)
        pins = list(RetentionPin.objects.exclude(group__in=released))
        generation = MarketState.objects.get(pk=1).protection_generation
        if not pins:
            return pins

        policies = {
            policy.version: policy
            for policy in RetentionPolicy.objects.filter(version__in={pin.policy_version for pin in pins})
        }
        valid_policies = set()
        for version, policy in policies.items():
            try:
                policy.clean()
                valid_policies.add(version)
            except Exception:
                pass

        obs_ids, body_ids, source_ids = set(), set(), set()
        for pin in pins:
            if pin.target_kind == "observation":
                try:
                    obs_ids.add(UUID(pin.target_identity))
                except ValueError:
                    pass
            elif pin.target_kind == "body":
                body_ids.add(pin.target_identity)
            elif pin.target_kind == "window":
                try:
                    source_ids.add(UUID(pin.target_identity))
                except ValueError:
                    pass

        existing_obs = set(Observation.objects.filter(pk__in=obs_ids).values_list("pk", flat=True)) if obs_ids else set()
        existing_bodies = set(RawBody.objects.filter(pk__in=body_ids).values_list("pk", flat=True)) if body_ids else set()
        sources = {s.pk: s for s in MarketSource.objects.filter(pk__in=source_ids)} if source_ids else {}
        valid_sources = set()
        for source_pk, source in sources.items():
            try:
                source.clean()
                valid_sources.add(source_pk)
            except ValidationError:
                pass

        resolved_owners = {}
        for pin in pins:
            owner_key = (pin.owner_id, pin.reference)
            if owner_key not in resolved_owners:
                resolved_owners[owner_key] = self.owners.resolve(pin.owner_id, pin.reference)
            if resolved_owners[owner_key] is None:
                raise ValueError("UNKNOWN_OWNER")
            if not pin.reference or not pin.reason or pin.pin_class not in PIN_CLASSES:
                raise ValueError("UNKNOWN_REFERENCE")
            if (pin.policy_version not in valid_policies
                    or type(pin.protection_version) is not int
                    or not 0 <= pin.protection_version <= generation):
                raise ValueError("UNKNOWN_REFERENCE")
            if pin.target_kind == "observation":
                try:
                    identity = UUID(pin.target_identity)
                except ValueError:
                    raise ValueError("UNKNOWN_REFERENCE") from None
                if identity not in existing_obs:
                    raise ValueError("UNKNOWN_REFERENCE")
                # Match UUID identity, independent of its accepted serialized form.
                # Normalize this in-memory copy only; persisted audit stays immutable.
                pin.target_identity = str(identity)
            elif pin.target_kind == "body":
                if pin.target_identity not in existing_bodies:
                    raise ValueError("UNKNOWN_REFERENCE")
            elif pin.target_kind == "window":
                try:
                    start = date.fromisoformat(pin.scope["start"])
                    end = date.fromisoformat(pin.scope["end"])
                    SemanticKey.deserialize(pin.scope["semantic_key"])
                    identity = UUID(pin.target_identity)
                    source = sources.get(identity)
                    if (start > end or type(pin.scope["required_complete"]) is not bool
                            or source is None or identity not in valid_sources
                            or pin.scope["calendar_id"] != source.spec["calendar_id"]):
                        raise ValueError()
                    pin.target_identity = str(identity)
                except (ValueError, KeyError, TypeError, ValidationError):
                    raise ValueError("UNKNOWN_REFERENCE") from None
            else:
                raise ValueError("UNKNOWN_REFERENCE")
        return pins

    def candidate(self, identity, now):
        result, policy = self._base(identity, "observation", now)
        if not result.eligible:
            return result
        row = Observation.objects.filter(pk=identity).first()
        if not row or row.retention_class != "B":
            return self._deny(result, "NOT_MANAGED_B")
        try:
            # Raw SQL corruption/unknown schema is never interpreted as a deletable row.
            row.clean()
            pins = self._pins()
        except Exception as exc:
            return self._deny(result, str(exc) if str(exc) in {"UNKNOWN_OWNER", "UNKNOWN_REFERENCE"} else "INTEGRITY_UNKNOWN")
        if row.as_of_date is None or row.as_of_date >= policy.cutoff(now, "observation", row.kind):
            return self._deny(result, "CUTOFF_NOT_STRICTLY_EARLIER")
        for pin in pins:
            if pin.target_kind == "observation" and pin.target_identity == str(row.pk):
                return self._deny(result, pin.pin_class)
            if (pin.target_kind == "window" and pin.target_identity == str(row.source_id)
                    and pin.scope["semantic_key"] == row.semantic_key
                    and date.fromisoformat(pin.scope["start"]) <= row.as_of_date <= date.fromisoformat(pin.scope["end"])):
                return self._deny(result, "REQUIRED_HISTORY_WINDOW")
        siblings = list(Observation.objects.filter(source=row.source, semantic_key=row.semantic_key, as_of_date=row.as_of_date))
        superseded = correction_predecessors(siblings)
        current = [other for other in siblings if other.pk not in superseded]
        if len({other.payload_hash for other in current}) > 1:
            return self._deny(result, "UNRESOLVED_CONFLICT")
        if row.previous_identity in {other.pk for other in siblings} and row.pk in superseded:
            return self._deny(result, "REQUIRED_CORRECTION_LINEAGE")
        if ActiveScope.objects.filter(source=row.source, semantic_key=row.semantic_key).exists():
            selected = select_latest(row.source_id, row.semantic_key)
            if row.pk in {other.pk for other in selected.rows}:
                return self._deny(result, "LATEST_ACCEPTED_FALLBACK")
        return result

    def body_candidate(self, identity, now):
        return self._body_candidate(identity, now, availability="PRESENT")

    def _body_candidate(self, identity, now, *, availability):
        result, policy = self._base(identity, "body", now)
        if not result.eligible:
            return result
        body = RawBody.objects.filter(pk=identity).first()
        if body is None or body.availability != availability:
            return self._deny(result, "BODY_NOT_PRESENT")
        from .models import RawBodyWriteIntent
        if RawBodyWriteIntent.objects.filter(response_sha256=identity,state__in=('PREPARED','BLOCKED_INTEGRITY')).exists():
            return self._deny(result, 'WRITE_INTENT_PROTECTION')
        evidence = list(RawMarketEvidence.objects.filter(body=body))
        # Offline accepted artifacts have their own truthful provenance. They
        # are not HTTP responses and never require a fabricated MarketSource.
        from .models import FundUniverseArtifact, PurchaseConstraintArtifact, PurchaseConstraintObservation
        universe_artifacts = list(FundUniverseArtifact.objects.filter(body=body).select_related('snapshot', 'body'))
        purchase_artifacts = list(PurchaseConstraintArtifact.objects.filter(body=body).select_related('body'))
        purchase_facts = list(PurchaseConstraintObservation.objects.filter(body=body).select_related('body','upstream_snapshot'))
        if not evidence and not universe_artifacts and not purchase_artifacts and not purchase_facts:
            return self._deny(result, "UNKNOWN_BODY_PROVENANCE")
        try:
            pins = self._pins()
        except ValueError as exc:
            return self._deny(result, str(exc))
        if BodyReference.objects.filter(body=body).exists():
            return self._deny(result, "RETAINED_BODY_REFERENCE")
        for pin in pins:
            if pin.target_kind == "body" and pin.target_identity == identity:
                return self._deny(result, pin.pin_class)
        cutoff = policy.cutoff(now, "body")
        for artifact in (*universe_artifacts, *purchase_artifacts):
            try:
                artifact.clean()
            except Exception:
                return self._deny(result, 'INTEGRITY_UNKNOWN')
            if artifact.retention_date >= cutoff:
                return self._deny(result, 'BODY_CUTOFF_NOT_STRICTLY_EARLIER')
        for fact in purchase_facts:
            try:
                fact.clean()
            except Exception:
                return self._deny(result, 'INTEGRITY_UNKNOWN')
            if fact.created_at.astimezone(ZoneInfo(policy.timezone)).date() >= cutoff:
                return self._deny(result, 'BODY_CUTOFF_NOT_STRICTLY_EARLIER')
        for ev in evidence:
            try:
                ev.clean()
            except Exception:
                return self._deny(result, "INTEGRITY_UNKNOWN")
            if ev.fetched_at.astimezone(ZoneInfo(policy.timezone)).date() >= cutoff:
                return self._deny(result, "BODY_CUTOFF_NOT_STRICTLY_EARLIER")
            parsed = EvidenceParse.objects.filter(evidence=ev).first()
            if parsed is None:
                # C facts have their own exact parsed-revision link. Do not
                # invent a B observation or subject C metadata to quote TTL.
                from .models import BondRevisionEvidence
                bond_parse = BondRevisionEvidence.objects.filter(evidence=ev).first()
                if bond_parse is None:
                    return self._deny(result, "UNPARSED_EVIDENCE")
                try:
                    bond_parse.clean()
                except Exception:
                    return self._deny(result, "INTEGRITY_UNKNOWN")
                continue
            # Parsing may reuse a normalized identity from another same-date
            # evidence event. Include both provenance and persisted parse links.
            related = Observation.objects.filter(Q(evidence=ev) | Q(pk=parsed.observation_identity))
            for row in related:
                try:
                    row.clean()
                    if row.source_id != ev.source_id or row.as_of_date != ev.as_of_date:
                        raise ValueError("Unknown parse provenance.")
                    reason = self.candidate(row.pk, now).reason
                except Exception:
                    return self._deny(result, "INTEGRITY_UNKNOWN")
                # Age/current/normalized-only historical pins do not require raw
                # semantics; investigation or an unknown dependency always does.
                if reason in {"UNRESOLVED_CONFLICT", "INTEGRITY_UNKNOWN", "UNKNOWN_REFERENCE", "UNKNOWN_OWNER",
                              "UNKNOWN_GENERATION", "INVALID_POLICY", "INCOMPLETE_PROTECTION_OR_INTEGRITY"}:
                    return self._deny(result, reason)
        return result

    @staticmethod
    def _matches(old, new):
        return (old.eligible and new.eligible and old.policy_id == new.policy_id
                and old.data_generation == new.data_generation and old.protection_generation == new.protection_generation
                and old.core_generation == new.core_generation)

    def delete_observation(self, decision):
        return run_short_write(lambda: self._delete_observation_in_transaction(decision))

    def _delete_observation_in_transaction(self, decision):
        """DB-only deletion; the owner commits its actual result/checkpoint with it."""
        if not connection.in_atomic_block:
            raise ValueError("Observation deletion requires the publishing transaction.")
        if not isinstance(decision, Candidate) or decision.category != "observation":
            raise ValueError("Only a typed retention candidate may enter deletion.")
        fresh = self.candidate(decision.identity, decision.run_started_at)
        if not self._matches(decision, fresh):
            return False
        identity = UUID(decision.identity).hex
        sql_identity = UUID(decision.identity) if connection.vendor == 'postgresql' else identity
        references = list(BodyReference.objects.filter(observation_id=decision.identity).values_list("id", flat=True))
        with _permit(("observation", identity), *(("reference", ref.hex) for ref in references)):
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM market_bodyreference WHERE observation_id=%s", [sql_identity])
                cursor.execute("DELETE FROM market_observation WHERE id=%s", [sql_identity])
                deleted = cursor.rowcount == 1
                if connection.vendor == 'sqlite':
                    cursor.execute("PRAGMA foreign_key_check")
                    if cursor.fetchall():
                        raise ValueError("Retention produced a foreign-key integrity failure.")
        return deleted

    def prune_body(self, decision):
        from .body_intents import storage_lock
        with storage_lock():
            return self._prune_body_locked(decision)

    def _prune_body_locked(self, decision):
        with self._prepared_body_prune_locked(decision) as receipt:
            if receipt is None:
                return False
            run_short_write(lambda: self._finalize_body_prune_in_transaction(receipt))
            return True

    @contextmanager
    def _prepared_body_prune(self, decision, *, check_context=None):
        """Hold storage coordination through preparation, file removal and final commit."""
        from .body_intents import storage_lock
        if connection.in_atomic_block:
            raise ValueError("Body preparation requires execution outside a transaction.")
        with storage_lock():
            with self._prepared_body_prune_locked(decision, check_context=check_context) as receipt:
                yield receipt

    @staticmethod
    def _receipt(body):
        return PreparedBodyPrune(body.pk, body.prune_intent, body.size, body.intent_policy,
            body.intent_data_generation, body.intent_protection_generation,
            body.intent_core_generation, body.intent_started_at)

    def _check_prune_snapshot(self, body, decision):
        receipt = self._receipt(body)
        if (body.availability != "PRUNING" or receipt.prune_intent is None
                or (receipt.policy_id, receipt.data_generation, receipt.protection_generation,
                    receipt.core_generation, receipt.run_started_at) !=
                   (decision.policy_id, decision.data_generation, decision.protection_generation,
                    decision.core_generation, decision.run_started_at)):
            raise ValueError("Body intent snapshot mismatch.")
        fresh = self._body_candidate(body.pk, receipt.run_started_at, availability="PRUNING")
        # PRESENT -> PRUNING itself increments market data generation once.
        if (not fresh.eligible or fresh.policy_id != receipt.policy_id
                or fresh.data_generation != receipt.data_generation + 1
                or fresh.protection_generation != receipt.protection_generation
                or fresh.core_generation != receipt.core_generation):
            raise ValueError("Body intent generation/protection changed; retain for reconciliation.")
        return receipt

    @contextmanager
    def _prepared_body_prune_locked(self, decision, *, check_context=None):
        if not isinstance(decision, Candidate) or decision.category != "body":
            raise ValueError("Only a typed body retention candidate may enter pruning.")
        if connection.in_atomic_block:
            raise ValueError("Body preparation requires execution outside a transaction.")
        previous = RawBody.objects.get(pk=decision.identity)
        if previous.availability == "PRUNING":
            # Reconstruct authority only from a validated existing durable intent.
            # An absent file is expected only for this already prepared state.
            if self.store.path(decision.identity).exists():
                self.store._read_bytes(decision.identity)
        else:
            self.store.read(decision.identity)
        intent = uuid4()
        def begin():
            if check_context is not None:
                check_context()
            body = RawBody.objects.get(pk=decision.identity)
            if body.availability == "PRUNING":
                prepared = self._check_prune_snapshot(body, decision)
                if check_context is not None:
                    check_context()
                return prepared
            fresh = self.body_candidate(decision.identity, decision.run_started_at)
            if not self._matches(decision, fresh):
                return None
            with _permit(("body", decision.identity)):
                RawBody.objects.filter(pk=decision.identity).update(availability="PRUNING", prune_intent=intent,
                    intent_policy=decision.policy_id, intent_data_generation=decision.data_generation,
                    intent_protection_generation=decision.protection_generation, intent_core_generation=decision.core_generation,
                    intent_started_at=decision.run_started_at)
            body.refresh_from_db()
            prepared = self._receipt(body)
            if check_context is not None:
                check_context()
            return prepared
        from .body_intents import _durable_write
        receipt = _durable_write(begin)
        if receipt is None:
            yield None
            return
        # No filesystem IO occurs within a DB transaction. The storage lock is
        # retained until the caller's commit_batch finalization has returned.
        if self.store.path(receipt.body_hash).exists():
            with _permit(("file", receipt.body_hash)):
                self.store._remove(receipt.body_hash)
        if self.store.path(receipt.body_hash).exists():
            raise ValueError("Pruned file unexpectedly reappeared.")
        self._active_prunes[id(receipt)] = receipt
        try:
            yield receipt
        finally:
            self._active_prunes.pop(id(receipt), None)

    def _finalize_body_prune_in_transaction(self, receipt):
        """DB-only PRUNED transition and actual bytes; caller owns its checkpoint.

        Exact absence was verified immediately before issuing this active receipt,
        under the still-held storage lock. A constructed/copied/expired receipt
        cannot authorize this transition. No file access is repeated in the write.
        """
        if not connection.in_atomic_block:
            raise ValueError("Body finalization requires the publishing transaction.")
        if not isinstance(receipt, PreparedBodyPrune) or self._active_prunes.get(id(receipt)) is not receipt:
            raise ValueError("An active service-issued prune receipt is required.")
        if connection.vendor == 'postgresql':
            from .postgresql import validate_durable_connection
            validate_durable_connection(connection)
        else:
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA synchronous')
                if cursor.fetchone()[0] != 3:
                    raise ValueError('Durable body finalization requires synchronous EXTRA.')
        body = RawBody.objects.get(pk=receipt.body_hash)
        if self._receipt(body) != receipt or body.availability != "PRUNING":
            raise ValueError("Body intent fencing mismatch.")
        decision = Candidate(receipt.body_hash, "body", receipt.run_started_at, True, "ELIGIBLE",
            receipt.policy_id, receipt.data_generation, receipt.protection_generation, receipt.core_generation)
        self._check_prune_snapshot(body, decision)
        with _permit(("body", receipt.body_hash)):
            changed = RawBody.objects.filter(pk=receipt.body_hash, availability="PRUNING",
                prune_intent=receipt.prune_intent).update(availability="PRUNED")
        if changed != 1:
            raise ValueError("Body finalization lost its exact intent.")
        return body.size
