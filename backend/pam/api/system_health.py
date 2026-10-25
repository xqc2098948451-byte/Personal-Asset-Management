"""Safe evidence adapters; operational health never derives financial state."""
from datetime import datetime, timedelta
import re
from typing import TypedDict

from django.db.models import Max
from django.utils import timezone

from pam.accounts.models import AccountConfirmation
from pam.core.models import SystemState
from pam.history.models import MonthlySnapshot
from pam.jobs import health as job_health
from pam.jobs.models import JobDefinition, JobRun, MaintenanceRecord, SchedulerLease, SchedulerHeartbeat
from pam.market.models import (MarketSource, Observation, SourceRefreshAttempt, SourceRefreshState,
    BondQuoteRefreshState, BondQuoteSnapshot, MarketState, SourceValidationRecord)
from pam.market.observations import last_success_data_date as recorded_business_date
from .system_retention import retention_health, storage_health


class SystemHealthDTO(TypedDict):
    database: dict
    scheduler: dict
    collectors: dict
    market_refresh: dict
    account_confirmations: dict
    snapshot: dict
    backup_restore: dict
    maintenance: dict
    retention_maintenance: dict
    storage: dict


def identity(value, maximum=128):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,' + str(maximum - 1) + '}', value):
        raise ValueError('Invalid public operational identity.')
    return value


def category(value):
    if not value:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', value):
        raise ValueError('Invalid public operational category.')
    return value


def state(status='UNKNOWN', reason=None, **evidence):
    return dict(status=status, reason=reason, **evidence)


def _scheduler(summary):
    lease = SchedulerLease.objects.filter(pk=1).first()
    beat = SchedulerHeartbeat.objects.filter(lease_id=1).first()
    status, reason = 'UNKNOWN', 'NO_LEASE'
    if lease:
        now = timezone.now()
        if not beat:
            reason = 'NO_HEARTBEAT'
        elif lease.expires_at <= now:
            status, reason = 'DEGRADED', 'LEASE_EXPIRED'
        elif (beat.generation, beat.owner) != (lease.generation, lease.owner):
            status, reason = 'DEGRADED', 'HEARTBEAT_MISMATCH'
        elif beat.observed_at < now - timedelta(seconds=15):
            status, reason = 'DEGRADED', 'HEARTBEAT_EXPIRED'
        elif beat.observed_at > now:
            status, reason = 'DEGRADED', 'HEARTBEAT_IN_FUTURE'
        elif beat.status != 'HEALTHY' or summary.scheduler != 'HEALTHY':
            status, reason = 'DEGRADED', 'HEARTBEAT_UNHEALTHY'
        else:
            status, reason = 'HEALTHY', None
    return state(status, reason, generation=lease.generation if lease else None,
        lease_expires_at=lease.expires_at if lease else None, heartbeat_at=lease.heartbeat_at if lease else None,
        observed_at=beat.observed_at if beat else None, heartbeat_deadline_seconds=15)


def _jobs():
    result = []
    for definition in JobDefinition.objects.order_by('job_key'):
        # A newly queued logical slot is not a new execution attempt. Preserve
        # the latest actual start/outcome until that slot really starts.
        latest = JobRun.objects.filter(definition=definition).order_by('-started_at', '-scheduled_slot', '-id').first()
        accepted_date = JobRun.objects.filter(definition=definition, status='SUCCEEDED').aggregate(
            day=Max('last_success_data_date'))['day']
        accepted_date = max((d for d in (definition.last_success_data_date, accepted_date) if d), default=None)
        result.append(state(latest.status if latest else 'UNKNOWN', None if latest else 'NEVER_RUN',
            job_id=str(definition.pk), job_key=identity(definition.job_key), enabled=definition.enabled,
            last_attempt_at=(latest.started_at if latest else None),
            last_success_at=definition.last_success_at,
            scheduled_slot=latest.scheduled_slot if latest else None,
            last_outcome=latest.status if latest else None,
            error_category=category(latest.error_category) if latest else None,
            schema_validation_status='NOT_APPLICABLE',
            last_success_data_date=accepted_date))
    return result


def _sources():
    result = []
    for source in MarketSource.objects.only('id', 'identifier', 'version', 'validation_status').order_by('identifier', 'version', 'id'):
        attempt = SourceRefreshAttempt.objects.filter(source_id=source.identifier).order_by('-reserved_at', '-opportunity_id').first()
        quote = BondQuoteRefreshState.objects.filter(source=source).first()
        refresh = SourceRefreshState.objects.filter(scope='source', identifier=source.identifier).first()
        validation = SourceValidationRecord.objects.filter(source=source).only('id', 'recorded_at',
            'access_success', 'parse_success', 'new_data_date', 'validation_status').order_by('-recorded_at', '-id').first()
        day = Observation.objects.filter(source=source).aggregate(day=Max('as_of_date'))['day']
        quote_day = BondQuoteSnapshot.objects.filter(source=source, bondquotepublication__isnull=False).aggregate(day=Max('quote_date'))['day']
        # Historical successful business-date evidence is independent of current
        # conflict/freshness and survives legal observation/body retention.
        day = max((d for d in (day, quote_day, recorded_business_date(source.pk)) if d is not None), default=None)
        # Each ledger has its own evidence. A new reservation supersedes an older
        # completed transport outcome; HTTP success does not imply a publication.
        events = []
        if attempt:
            events.append((attempt.claimed_at or attempt.reserved_at, attempt.outcome or attempt.phase,
                attempt.phase == 'COMPLETED' and attempt.outcome == 'OK', 'SourceRefreshAttempt'))
        if quote:
            events.append((quote.attempted_at, quote.outcome, quote.outcome == 'PUBLISHED', 'BondQuoteRefreshState'))
        if refresh:
            payload = refresh.payload
            if type(payload) is not dict:
                raise ValueError('Invalid refresh metadata.')
            when = payload.get('last_attempt')
            if when:
                when = datetime.fromisoformat(when)
                if timezone.is_naive(when):
                    raise ValueError('Invalid refresh timestamp.')
                outcome = payload.get('error') or refresh.status
                events.append((when, outcome, refresh.status == 'READY' and outcome == 'OK', 'SourceRefreshState'))
        if validation:
            outcome = ('ACCESS_FAILED' if not validation.access_success else
                'PARSE_FAILED' if not validation.parse_success else 'PARSED')
            events.append((validation.recorded_at, outcome,
                validation.access_success and validation.parse_success, 'SourceValidationRecord'))
        # At equal timestamps, parsing/publication evidence is more conclusive
        # than transport completion; HTTP OK cannot hide a parse failure.
        priority = {'SourceRefreshState': 0, 'SourceRefreshAttempt': 1,
            'BondQuoteRefreshState': 2, 'SourceValidationRecord': 3}
        when, outcome, ok, kind = max(events, key=lambda e: (e[0], priority[e[3]])) if events else (None, None, False, None)
        outcome = category(outcome)
        status = 'HEALTHY' if ok else ('UNKNOWN' if not events else
            'PARTIAL' if outcome in {'RESERVED', 'CLAIMED', 'PENDING'} else 'DEGRADED')
        reason = 'NEVER_RUN' if not events else None
        if kind == 'SourceValidationRecord':
            if not ok:
                reason = outcome
            elif validation.new_data_date is None:
                status, reason = 'PARTIAL', 'PARSED_NO_NEW_DATA_DATE'
        policies = list(SourceRefreshAttempt.objects.filter(source_id=source.identifier).values_list('policy_id', flat=True).distinct())
        from pam.market.official_profiles import registered_profile
        profile = registered_profile('CHINABOND_ABC_0002')
        if source.identifier == profile.source_id:
            policies.append(profile.policy_id)
        from pam.market.models import SourceRefreshPolicy
        enabled = (any(SourceRefreshPolicy.objects.filter(pk__in=policies).values_list('enabled', flat=True))
            if policies else None)
        result.append(state(status, reason,
            source_id=str(source.pk), identifier=identity(source.identifier), version=identity(source.version),
            enabled=enabled, enabled_reason=None if enabled is not None else 'NO_BOUND_POLICY',
            last_attempt_at=when, last_outcome=outcome,
            evidence_kind=kind, evidence_scope=(None if kind is None else 'SOURCE_IDENTIFIER'
                if kind in {'SourceRefreshAttempt', 'SourceRefreshState'} else 'MARKET_SOURCE_REVISION'),
            error_category=outcome if events and not ok and kind != 'SourceValidationRecord'
                and outcome not in {'RESERVED', 'CLAIMED', 'PENDING'} else None,
            validation_record=(dict(record_id=str(validation.pk), recorded_at=validation.recorded_at,
                access_success=validation.access_success, parse_success=validation.parse_success,
                validation_status=category(validation.validation_status), new_data_date=validation.new_data_date)
                if validation else None),
            schema_validation_status=category(source.validation_status), last_success_data_date=day))
    return result


def _confirmations(owner_id):
    result = {}
    for module in ('equity', 'bond', 'gold', 'cash'):
        row = AccountConfirmation.objects.filter(owner_id=owner_id, module=module).order_by(
            '-confirmed_at', '-published_generation', '-id').first()
        result[module] = state('HEALTHY' if row else 'UNKNOWN', None if row else 'NO_CONFIRMATION_RECORD',
            confirmation_id=str(row.pk) if row else None, period=row.period if row else None,
            as_of_date=row.as_of_date if row else None, confirmed_at=row.confirmed_at if row else None,
            source_kind=category(row.source_kind) if row else None)
    return result


def _snapshot(owner_id):
    row = MonthlySnapshot.objects.filter(owner_id=owner_id).order_by('-period_end', '-captured_at', '-id').first()
    return state('UNKNOWN' if row is None else 'HEALTHY' if row.coverage_status == 'COMPLETE' else 'PARTIAL',
        'NO_SNAPSHOT_RECORD' if row is None else 'INCOMPLETE_COVERAGE' if row.coverage_status == 'INCOMPLETE' else None,
        snapshot_id=str(row.pk) if row else None, period=row.period if row else None,
        period_end=row.period_end if row else None, captured_at=row.captured_at if row else None,
        coverage_status=category(row.coverage_status) if row else None,
        strategy_version_id=str(row.strategy_version_id) if row and row.strategy_version_id else None,
        valuation_run_id=str(row.valuation_run_id) if row and row.valuation_run_id else None)


def maintenance(*, releases_only=False):
    rows = MaintenanceRecord.objects.all()
    if releases_only:
        rows = rows.filter(event='RELEASE')
    row = rows.order_by('-occurred_at', '-id').first()
    if row and row.event not in {'MANUAL_MAINTENANCE', 'RELEASE', 'RECOVERY'}:
        raise ValueError('Invalid explicit maintenance event.')
    return state('HEALTHY' if row else 'UNKNOWN', None if row else
        'NO_RELEASE_RECORD' if releases_only else 'NO_MAINTENANCE_RECORD',
        event=category(row.event) if row else None, release_ref=identity(row.release_ref, 80) if row else None,
        occurred_at=row.occurred_at if row else None)


def read_system_health(owner_id) -> SystemHealthDTO:
    summary = job_health.read_health()
    if summary.database not in {'HEALTHY'}:
        raise ValueError('Database evidence unavailable.')
    sources, jobs = _sources(), _jobs()
    # Last accepted date, never a timestamp from an HTTP request or the clock.
    market_jobs = {'market-reference-refresh', 'fund-nav-refresh', 'fund-universe-refresh',
        'purchase-constraint-refresh', 'bond-quote-refresh', 'bond-contract-refresh'}
    evidence = sources + [item for item in jobs if item['job_key'] in market_jobs]
    dates = [item['last_success_data_date'] for item in evidence if item['last_success_data_date']]
    day = max(dates, default=None)
    core = SystemState.objects.first()
    market = MarketState.objects.filter(pk=1).first()
    schema = state('UNKNOWN', 'NO_SCHEMA_EVIDENCE', application_schema_version=core.schema_version if core else None,
        market_migration_complete=market.migration_complete if market else None)
    if core and market:
        reason = 'MARKET_MIGRATION_INCOMPLETE' if not market.migration_complete else (
            'MARKET_INTEGRITY_UNHEALTHY' if not market.integrity_ok else None)
        schema.update(status='DEGRADED' if reason else 'HEALTHY', reason=reason)
    return SystemHealthDTO(database=state(summary.database, database_bytes=summary.database_bytes,
        write_elapsed_ms=summary.write_elapsed_ms, schema=schema), scheduler=_scheduler(summary),
        collectors=dict(jobs=jobs, sources=sources),
        market_refresh=state('HEALTHY' if day else 'UNKNOWN', None if day else 'NO_ACCEPTED_MARKET_DATA',
            last_success_data_date=day), account_confirmations=_confirmations(owner_id), snapshot=_snapshot(owner_id),
        backup_restore=dict(provider_status='UNKNOWN', provider_reason='BACKUP_PROVIDER_NOT_IMPLEMENTED_WU039',
            last_backup=None, restore_test=None), maintenance=maintenance(), retention_maintenance=retention_health(),
        storage=storage_health(summary.database_bytes))
