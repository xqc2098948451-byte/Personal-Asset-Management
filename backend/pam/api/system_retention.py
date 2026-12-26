"""Retention evidence is run-bound; storage is persisted metadata, without scans."""
from datetime import date, datetime, timedelta
import re
from uuid import UUID

from django.conf import settings
from django.db import connection
from django.db.models import BooleanField, Case, CharField, Count, F, Func, JSONField, Min, Q, Sum, Value, When
from django.utils import timezone

from pam.calculation.models import CalculatedMetric, InputCapture, ValuationRun
from pam.history.models import HistoricalReport, MonthlySnapshot

from pam.jobs.models import JobRun, JobBatch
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


def _json_member(column, key):
    # SQLite JSON_EXTRACT unquotes strings before Django decodes them. Keep
    # the JSON type so a corrupt string count such as "10" still fails validation.
    if connection.vendor == 'sqlite':
        return Func(column, Value(key), template='(%(expressions)s)', arg_joiner=' -> ', output_field=JSONField())
    return F(f'{column}__{key}')


def retention_health():
    fields = ('policy_id', 'policy_version', 'run_started_at', 'phase', 'cutoffs', 'reasons', 'reason')
    json_type = 'jsonb_typeof' if connection.vendor == 'postgresql' else 'json_type'
    run = JobRun.objects.filter(definition__job_key='market-data-retention').only(
        'status', 'scheduled_slot', 'started_at', 'finished_at', 'error_category').annotate(
        checkpoint_type=Func('checkpoint', function=json_type, output_field=CharField()),
        result_type=Func('result', function=json_type, output_field=CharField()),
        has_pending=Case(When(checkpoint__pending_body__isnull=True, then=False),
                         When(checkpoint__pending_body=None, then=False), default=True, output_field=BooleanField()),
        **{'fixed_' + key: _json_member('checkpoint', key) for key in fields},
        **{'count_' + key: _json_member('result', key) for key in COUNTS},
    ).order_by('-scheduled_slot', '-id').first()
    current = retention_policy()
    if run is None:
        return dict(status='UNKNOWN', reason='NEVER_RUN', last_run=None,
            counts=dict.fromkeys(COUNTS), current_policy=current)
    if run.checkpoint_type != 'object' or run.result_type != 'object':
        raise ValueError('Invalid retention evidence.')
    checkpoint = _summary({key: getattr(run, 'fixed_' + key) for key in fields})
    checkpoint['pending_body'] = run.has_pending
    initial = JobBatch.objects.filter(run=run, batch_key='retention-start').first()
    if initial:
        fixed = _summary(initial.checkpoint)
        for key in ('policy_id', 'policy_version', 'run_started_at', 'cutoffs'):
            if checkpoint[key] is not None and checkpoint[key] != fixed[key]:
                raise ValueError('Retention run binding differs.')
            checkpoint[key] = fixed[key]
    counts = {key: count(getattr(run, 'count_' + key)) for key in COUNTS}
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


# Only the offline inspection command may run these full-table aggregates.
_HISTORY_CLOCKS = (
    (InputCapture, 'created_at'),
    (ValuationRun, 'created_at'),
    (CalculatedMetric, 'run__created_at'),
    (MonthlySnapshot, 'captured_at'),
    (HistoricalReport, 'created_at'),
)


def _relation_bytes(db, table):
    if db.vendor != 'postgresql':
        return None
    with db.cursor() as cursor:
        cursor.execute('SELECT pg_total_relation_size(to_regclass(%s))', [table])
        return count(cursor.fetchone()[0])


def _backup_ages(now):
    from .formal_backup_health import read_formal_backup

    root = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None) if getattr(settings, 'ENVIRONMENT', None) == 'formal' else None
    proof = read_formal_backup(root, origin=getattr(settings, 'ORIGIN', None),
                               database=connection.settings_dict['NAME'], now=now)
    ages = {}
    for lane, successes in (('daily', ('VERIFIED', 'OVERDUE')),
                            ('restore', ('VERIFIED', 'PREVIOUS_VERIFIED')),
                            ('independent', ('VERIFIED', 'PREVIOUS_VERIFIED'))):
        item = proof[lane]
        age = None
        if item['status'] in successes:
            age = int((now - datetime.fromisoformat(item['checked_at'])).total_seconds())
        ages[lane] = dict(status=item['status'], verified_age_seconds=age)
    return ages


def historical_inventory(*, days=365):
    """Measure age and recent additions only. Age never confers deletion eligibility."""
    if type(days) is not int or not 1 <= days <= 36500:
        raise ValueError('Expected 1 to 36500 days.')
    if connection.vendor not in ('postgresql', 'sqlite'):
        raise ValueError('Unsupported inventory database.')
    now = timezone.now()
    cutoff = now - timedelta(days=days)
    recent = now - timedelta(days=30)
    tables = {}
    for model, clock in _HISTORY_CLOCKS:
        table = model._meta.db_table
        totals = model.objects.using(connection.alias).aggregate(
            rows=Count('*'),
            older_rows=Count('pk', filter=Q(**{clock + '__lt': cutoff})),
            added_30d=Count('pk', filter=Q(**{clock + '__range': (recent, now)})),
        )
        tables[table] = dict(**totals, age_field=clock, total_bytes=_relation_bytes(connection, table))
    return dict(dry_run=True, sampled_at=now.isoformat(), cutoff=cutoff.isoformat(), days=days,
                vendor=connection.vendor, tables=tables, backup=_backup_ages(now))
