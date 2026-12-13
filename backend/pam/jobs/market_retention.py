"""Bounded retention handler; callers own admission and scheduling."""
from dataclasses import asdict
from datetime import date, datetime
import time
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db.models import DateField, F, Min, Q, Value
from django.db.models.functions import Coalesce, TruncDate

from pam.core.transactions import run_short_write
from pam.core.values import utc_now
from pam.market.models import MarketState, Observation, RawBody
from pam.market.retention import Candidate, Policy
from .models import JobBatch
from .health import JobFailure
from .scheduler import BatchResult, JobOutcome, VersionChanged, _check_context, commit_batch


KINDS = ('nav', 'fx', 'index', 'gold', 'quote', 'constraint', 'metadata_status')
JOB_KEY = 'market-data-retention'
INCOMPLETE_PROTECTION_REASON = 'INCOMPLETE_PROTECTION_OR_INTEGRITY'
INCOMPLETE_PROTECTION_CATEGORY = 'RETENTION_PROTECTION_INCOMPLETE'


class RetentionUnavailable(JobFailure):
    """Maintenance failure only; never an investment-risk or fact-status change."""
    def __init__(self, reason):
        self.reason = reason
        if reason == INCOMPLETE_PROTECTION_REASON:
            # JobRun and JobAttempt store categories in 32-character columns.
            super().__init__(INCOMPLETE_PROTECTION_CATEGORY)
            self.args = (reason,)
        else:
            super().__init__(reason if len(reason) <= 32 else 'RETENTION_PROTECTION')


def _checked(context):
    run = _check_context(context)
    if run.definition.config != context.config:
        raise VersionChanged('Job configuration changed without preserving its exact binding.')
    return run


def _serialize(decision):
    return asdict(decision) | {'policy_id': str(decision.policy_id),
        'run_started_at': decision.run_started_at.isoformat()}


def _deserialize(payload):
    return Candidate(**(payload | {'policy_id': UUID(payload['policy_id']),
        'run_started_at': datetime.fromisoformat(payload['run_started_at'])}))


class MarketDataRetentionJob:
    """One handler invocation, bounded by policy/config; every mutation uses WU019.

    A selected body checkpoint records completed selection, with no predicted prune
    counts. Its exact candidate survives a crash before/after the durable PRUNING
    intent. Only this run may resume that selection; final actual bytes/state and
    the completion checkpoint commit together while storage coordination is held.
    """
    def __init__(self, service, *, clock=utc_now, monotonic=time.monotonic,
                 policy_version=None, progress_guard=None):
        self.service, self.clock, self.monotonic = service, clock, monotonic
        self.policy_version, self.progress_guard = policy_version, progress_guard

    def _policy(self):
        state = MarketState.objects.select_related('policy').get(pk=1)
        try:
            policy = Policy(**state.policy.payload).validate()
            if policy.version != state.policy.version:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise RetentionUnavailable('INVALID_RETENTION_POLICY') from None
        if self.policy_version is not None and policy.version != self.policy_version:
            raise RetentionUnavailable('RETENTION_POLICY_SCOPE')
        return state, policy

    def _protection(self, now, pending=None):
        decision, _ = self.service._base('', 'observation', now)
        if not decision.eligible:
            raise RetentionUnavailable(decision.reason)
        try:
            self.service._pins()
        except ValueError:
            raise RetentionUnavailable('UNKNOWN_RETENTION_PROTECTION') from None
        if Observation.objects.exclude(kind__in=KINDS).exists():
            raise RetentionUnavailable('UNKNOWN_RETENTION_CATEGORY')
        unfinished = RawBody.objects.filter(availability='PRUNING')
        if pending:
            unfinished = unfinished.exclude(pk=pending['identity'])
        if unfinished.exists():
            raise RetentionUnavailable('RETENTION_PENDING_PRUNE')

    def _fresh(self, decision):
        selector = self.service.candidate if decision.category == 'observation' else self.service.body_candidate
        if selector(decision.identity, decision.run_started_at) != decision:
            raise VersionChanged('Retention candidate generation/protection changed.')

    def _publish(self, context, key, checkpoint, mutation):
        def checked_mutation():
            _checked(context)
            state, _ = self._policy()
            if str(state.policy_id) != checkpoint['policy_id']:
                raise VersionChanged('Retention policy changed during the run.')
            return mutation()
        return commit_batch(context, key, checkpoint, checked_mutation)

    @staticmethod
    def _observation_after(cursor, policy, now):
        # Missing dates still reach candidate() for fail-closed integrity checks.
        expired = Q(as_of_date__isnull=True)
        for kind in KINDS:
            expired |= Q(kind=kind, as_of_date__lt=policy.cutoff(now, 'observation', kind))
        query = Observation.objects.filter(expired, retention_class='B')
        if cursor:
            kind, day, identity = cursor
            same_kind = Q(kind=kind)
            if day:
                business_day = date.fromisoformat(day)
                later = Q(as_of_date__gt=business_day) | Q(as_of_date=business_day, pk__gt=identity)
            else:
                later = Q(as_of_date__isnull=False) | Q(as_of_date__isnull=True, pk__gt=identity)
            query = query.filter(Q(kind__gt=kind) | (same_kind & later))
        return query.order_by('kind', F('as_of_date').asc(nulls_first=True), 'pk').first()

    @staticmethod
    def _body_after(cursor, policy, now):
        zone = ZoneInfo(policy.timezone)
        cutoff = policy.cutoff(now, 'body')
        query = RawBody.objects.filter(availability='PRESENT').annotate(effective_date=Coalesce(
            TruncDate(Min('rawmarketevidence__fetched_at'), tzinfo=zone),
            Min('funduniverseartifact__retention_date'), Min('purchaseconstraintartifact__retention_date'),
            TruncDate(Min('purchaseconstraintobservation__created_at'), tzinfo=zone),
            Value(date.max), output_field=DateField())).filter(effective_date__lt=cutoff)
        if cursor:
            day, identity = cursor
            query = query.filter(Q(effective_date__gt=day) | Q(effective_date=day, pk__gt=identity))
        return query.order_by('effective_date', 'pk').first()

    def __call__(self, context):
        with self.service.sweep():
            return self._run(context)

    def _run(self, context):
        if self.progress_guard is not None:
            self.progress_guard()
        active_run = run_short_write(lambda: _checked(context))
        enabled = context.config.get('cleanup_enabled', False)
        if type(enabled) is not bool:
            raise RetentionUnavailable('INVALID_CLEANUP_CONFIGURATION')
        if not enabled:
            commit_batch(context, 'cleanup-disabled', {'reason': 'CLEANUP_DISABLED'},
                lambda: BatchResult(skipped=1))
            return JobOutcome(True)
        state, policy = self._policy()
        batch_size = context.config.get('batch_size', policy.batch_size or 100)
        budget = context.config.get('runtime_budget_seconds', policy.runtime_budget_seconds or 30)
        if (type(batch_size) is not int or not 1 <= batch_size <= 1000
                or type(budget) is not int or not 1 <= budget <= 300
                or (policy.batch_size is not None and batch_size > policy.batch_size)
                or (policy.runtime_budget_seconds is not None and budget > policy.runtime_budget_seconds)):
            raise RetentionUnavailable('INVALID_RETENTION_BUDGET')
        started = self.monotonic()
        initial = JobBatch.objects.filter(run_id=context.ref.run_id, batch_key='retention-start').first()
        if initial:
            checkpoint = dict(active_run.checkpoint)
            fixed = initial.checkpoint
            if fixed['policy_id'] != str(state.policy_id):
                raise VersionChanged('Retention retry cannot change policy.')
            now = datetime.fromisoformat(fixed['run_started_at'])
        else:
            now = self.clock()
            checkpoint = dict(run_started_at=now.isoformat(), policy_id=str(state.policy_id),
                policy_version=policy.version, cutoffs={**{kind: policy.cutoff(now, 'observation', kind).isoformat()
                for kind in KINDS}, 'body': policy.cutoff(now, 'body').isoformat()},
                phase='observation', cursor=None, reasons={})
            self._protection(now)
            self._publish(context, 'retention-start', checkpoint, lambda: BatchResult())
        self._protection(now, checkpoint.get('pending_body'))
        # Each destructive transaction contains at most one candidate, bounded by
        # every valid batch-size budget, and releases the SQLite writer afterward.
        while self.monotonic() - started < budget:
            if self.progress_guard is not None:
                self.progress_guard()
            self._protection(now, checkpoint.get('pending_body'))
            if checkpoint['phase'] == 'complete':
                return JobOutcome(True)
            if checkpoint.get('pending_body'):
                decision = _deserialize(checkpoint['pending_body'])
                finished = dict(checkpoint)
                finished.pop('pending_body')
                with self.service._prepared_body_prune(decision,
                        check_context=lambda: _checked(context)) as receipt:
                    if receipt is None:
                        raise VersionChanged('Selected body no longer eligible.')
                    finished['last_prune_intent'] = str(receipt.prune_intent)
                    def finalize():
                        size = self.service._finalize_body_prune_in_transaction(receipt)
                        return BatchResult(accepted=1, pruned_bodies=1, pruned_bytes=size)
                    self._publish(context, 'prune:'+decision.identity, finished, finalize)
                checkpoint = finished
                continue
            if checkpoint['phase'] == 'observation':
                row = self._observation_after(checkpoint['cursor'], policy, now)
                if row is None:
                    checkpoint = dict(checkpoint, phase='body', cursor=None)
                    self._publish(context, 'observations-complete', checkpoint, lambda: BatchResult())
                    continue
                decision = self.service.candidate(row.pk, now)
                cursor = [row.kind, row.as_of_date.isoformat() if row.as_of_date else '', str(row.pk)]
            else:
                row = self._body_after(checkpoint['cursor'], policy, now)
                if row is None:
                    checkpoint = dict(checkpoint, phase='complete', cursor=None)
                    self._publish(context, 'retention-complete', checkpoint, lambda: BatchResult())
                    continue
                decision = self.service.body_candidate(row.pk, now)
                cursor = [row.effective_date.isoformat(), row.pk]
            next_checkpoint = dict(checkpoint, cursor=cursor)
            if not decision.eligible:
                if decision.reason in {'INTEGRITY_UNKNOWN', 'UNKNOWN_REFERENCE', 'UNKNOWN_OWNER',
                        'UNKNOWN_GENERATION', 'INVALID_POLICY', INCOMPLETE_PROTECTION_REASON}:
                    raise RetentionUnavailable(decision.reason)
                reasons = dict(checkpoint['reasons'])
                reasons[decision.reason] = reasons.get(decision.reason, 0) + 1
                next_checkpoint['reasons'] = reasons
                def protected():
                    self._fresh(decision)
                    return BatchResult(candidates=1, protected=1)
                self._publish(context, 'protect:'+decision.identity, next_checkpoint, protected)
            elif decision.category == 'observation':
                def delete():
                    self._fresh(decision)
                    if not self.service._delete_observation_in_transaction(decision):
                        raise VersionChanged('Retention generation changed before deletion.')
                    return BatchResult(candidates=1, accepted=1, deleted_observations=1)
                self._publish(context, 'delete:'+decision.identity, next_checkpoint, delete)
            else:
                next_checkpoint['pending_body'] = _serialize(decision)
                def selected():
                    self._fresh(decision)
                    return BatchResult(candidates=1)
                self._publish(context, 'select:'+decision.identity, next_checkpoint, selected)
            checkpoint = next_checkpoint
        return JobOutcome(False)
