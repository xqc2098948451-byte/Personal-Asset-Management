"""Retention evidence is run-bound; storage is persisted metadata, without scans."""
from datetime import date, datetime
import re
from uuid import UUID

from django.db.models import Count, Min, Sum

from pam.jobs.models import JobDefinition, JobRun, JobBatch
from pam.market.models import (MarketState, Observation, RawBody, BondQuoteSnapshot, RetentionPin, PinRelease)
from pam.market.contracts import SemanticKey
from pam.market.retention import Policy

COUNTS = ('candidates', 'deleted_observations', 'pruned_bodies', 'pruned_bytes', 'protected', 'skipped')
KINDS = ('nav', 'fx', 'index', 'gold', 'quote', 'constraint', 'metadata_status')


def count(value):
    if value is not None and (type(value) is not int or not 0 <= value <= 2**63 - 1):
        raise ValueError('Invalid persisted count.')
    return value


def retention_policy():
    row = MarketState.objects.select_related('policy').filter(pk=1).first()
    if row is None or row.policy is None:
        return dict(status='UNKNOWN', reason='NO_RETENTION_POLICY', policy_id=None, config=None)
    policy = Policy(**row.policy.payload).validate()
    row.policy.clean()
    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}', policy.version) is None:
        raise ValueError('Invalid public retention version.')
    # A protected calculator window overrides TTL deletion. Surface a shorter
    # configured horizon as maintenance degradation; never change the pins,
    # calculator window, strategy, valuation or investment/data status here.
    windows = RetentionPin.objects.filter(pin_class='REQUIRED_HISTORY_WINDOW', target_kind='window').exclude(
        group__in=PinRelease.objects.values('group'))
    conflict = False
    for pin in windows:
        scope = pin.scope
        start, end = date.fromisoformat(scope['start']), date.fromisoformat(scope['end'])
        kind = SemanticKey.deserialize(scope['semantic_key']).kind
        if start > end or type(scope['required_complete']) is not bool:
            raise ValueError('Invalid protected history window.')
        days = (policy.observation_overrides or {}).get(kind, policy.observation_days)
        # Retention uses a strict-before cutoff: exactly end - days survives.
        conflict |= (end - start).days > days
    from dataclasses import asdict
    return dict(status='DEGRADED' if conflict else 'HEALTHY',
        reason='RETENTION_WINDOW_CONFLICT' if conflict else None, policy_id=str(row.policy_id), config=asdict(policy))


def _category(value):
    if value is None or value == '':
        return None
    if type(value) is not str or re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', value) is None:
        raise ValueError('Invalid persisted category.')
    return value


def _summary(checkpoint):
    if type(checkpoint) is not dict:
        raise ValueError('Invalid retention checkpoint.')
    output = {key: None for key in ('policy_id', 'policy_version', 'run_started_at', 'phase')}
    if checkpoint.get('policy_id') is not None:
        if type(checkpoint['policy_id']) is not str:
            raise ValueError('Invalid persisted retention policy identity.')
        output['policy_id'] = str(UUID(checkpoint['policy_id']))
    version = checkpoint.get('policy_version')
    if version is not None:
        if type(version) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}', version) is None:
            raise ValueError('Invalid retention version.')
        output['policy_version'] = version
    when = checkpoint.get('run_started_at')
    if when is not None:
        when = datetime.fromisoformat(when)
        if when.tzinfo is None:
            raise ValueError('Invalid retention time.')
        output['run_started_at'] = when.isoformat()
    phase = checkpoint.get('phase')
    if phase is not None and phase not in {'observation', 'body', 'complete'}:
        raise ValueError('Invalid retention phase.')
    output['phase'] = phase
    cutoffs = checkpoint.get('cutoffs')
    if cutoffs is not None:
        if type(cutoffs) is not dict or set(cutoffs) - set(KINDS + ('body',)):
            raise ValueError('Invalid retention cutoffs.')
        cutoffs = {key: date.fromisoformat(value).isoformat() for key, value in cutoffs.items()}
    output['cutoffs'] = cutoffs
    reasons = checkpoint.get('reasons')
    if reasons is not None:
        if type(reasons) is not dict or len(reasons) > 64:
            raise ValueError('Invalid retention reasons.')
        reasons = {_category(key): count(value) for key, value in reasons.items()}
        if None in reasons:
            raise ValueError('Invalid retention reason.')
    output['protected_skipped_reasons'] = reasons
    output['reason'] = _category(checkpoint.get('reason'))
    output['pending_body'] = checkpoint.get('pending_body') is not None
    return output


def retention_health():
    definition = JobDefinition.objects.filter(job_key='market-data-retention').first()
    run = JobRun.objects.filter(definition=definition).order_by('-scheduled_slot', '-id').first() if definition else None
    current = retention_policy()
    if run is None:
        return dict(status='UNKNOWN', reason='NEVER_RUN', last_run=None,
            counts=dict.fromkeys(COUNTS), current_policy=current)
    checkpoint = _summary(run.checkpoint)
    initial = JobBatch.objects.filter(run=run, batch_key='retention-start').first()
    if initial:
        fixed = _summary(initial.checkpoint)
        for key in ('policy_id', 'policy_version', 'run_started_at', 'cutoffs'):
            if checkpoint[key] is not None and checkpoint[key] != fixed[key]:
                raise ValueError('Retention run binding differs.')
            checkpoint[key] = fixed[key]
    if type(run.result) is not dict:
        raise ValueError('Invalid retention counts.')
    counts = {key: count(run.result.get(key)) for key in COUNTS}
    disabled = checkpoint['reason'] == 'CLEANUP_DISABLED'
    error = _category(run.error_category)
    last = dict(run_id=str(run.pk), status=run.status, scheduled_slot=run.scheduled_slot,
        started_at=run.started_at, finished_at=run.finished_at, error_category=error,
        **checkpoint, **counts, checkpoint_summary=checkpoint,
        failure_reason=(checkpoint['reason'] or error) if run.status == 'FAILED' else None,
        enabled=False if disabled else None)
    return dict(status='FAILED' if run.status == 'FAILED' else 'SKIPPED' if disabled else run.status,
        reason='CLEANUP_DISABLED' if disabled else error, last_run=last, counts=counts, current_policy=current)


def storage_health(database_bytes):
    groups = {row['availability']: dict(count=row['count'], recorded_bytes=row['bytes'])
        for row in RawBody.objects.values('availability').annotate(count=Count('pk'), bytes=Sum('size'))}
    managed_count = sum(groups.get(key, {}).get('count', 0) for key in ('PRESENT', 'PRUNING'))
    managed_bytes = sum(groups.get(key, {}).get('recorded_bytes', 0) for key in ('PRESENT', 'PRUNING'))
    minima = {row['kind']: row['oldest'] for row in Observation.objects.values('kind').annotate(oldest=Min('as_of_date'))}
    quote_date = BondQuoteSnapshot.objects.filter(bondquotepublication__isnull=False).aggregate(oldest=Min('quote_date'))['oldest']
    minima['quote'] = min((day for day in (minima.get('quote'), quote_date) if day is not None), default=None)
    oldest = {kind: dict(status='HEALTHY' if minima.get(kind) else 'UNKNOWN',
        reason=None if minima.get(kind) else 'CATEGORY_NOT_SUPPORTED' if kind == 'metadata_status' else 'NO_RETAINED_ROWS',
        oldest_retained_date=minima.get(kind)) for kind in KINDS}
    return dict(database_bytes=database_bytes, database_status='UNKNOWN' if database_bytes is None else 'HEALTHY',
        managed_body_count=managed_count, managed_body_bytes=managed_bytes,
        body_usage_basis='PERSISTED_PRESENT_AND_PRUNING_RECORDED_BYTES', body_states=groups,
        oldest_retained_dates=oldest)
