"""Safe evidence adapters; operational health never derives financial state."""
from datetime import datetime, timedelta
import os
from pathlib import Path
import re
import sqlite3
from typing import NotRequired, TypedDict
from contextvars import ContextVar

from django.db.models import F, Max, Window
from django.db.models.functions import RowNumber
from django.conf import settings
from django.db import DatabaseError, connection
from django.utils import timezone

from pam.accounts.models import AccountConfirmation
from pam.backup.health import backup_health
from pam.core.models import SystemState
from pam.history.models import MonthlySnapshot
from pam.jobs import health as job_health
from pam.jobs.error_summary import job_error_summary
from pam.jobs.market_retention import INCOMPLETE_PROTECTION_CATEGORY, INCOMPLETE_PROTECTION_REASON
from pam.jobs.models import JobDefinition, JobRun, MaintenanceRecord, SchedulerLease, SchedulerHeartbeat, STATUSES as JOB_STATUSES
from pam.market.models import (MarketSource, Observation, SourceRefreshAttempt, SourceRefreshPolicy, SourceRefreshState,
    BondQuoteRefreshState, BondQuoteSnapshot, MarketState, SourceValidationRecord)
from .system_retention import retention_health, storage_health

_collection_evidence=ContextVar('system_collection_evidence',default=None)
_VERSION_FILE = Path(__file__).resolve().parents[3] / 'VERSION'


class SystemHealthDTO(TypedDict):
    runtime_observation: dict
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
    formal_runtime: NotRequired[dict]
    formal_backup: NotRequired[dict]
    formal_business: NotRequired[dict]
    security_audit: NotRequired[dict]


def database_connections():
    if connection.vendor != 'postgresql':
        return None
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT count(*), count(*) FILTER (WHERE state = 'active'),
                       count(*) FILTER (WHERE state = 'active' AND wait_event IS NOT NULL)
                FROM pg_catalog.pg_stat_activity
                WHERE datname = current_database() AND backend_type = 'client backend'
                  AND pid <> pg_backend_pid()
            """)
            total, active, waiting = cursor.fetchone()
    except DatabaseError:
        return None
    return dict(total=total, active=active, waiting=waiting)


def identity(value, maximum=128):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,' + str(maximum - 1) + '}', value):
        raise ValueError('Invalid public operational identity.')
    return value


def category(value):
    if not value:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', value):
        raise ValueError('Invalid public operational category.')
    return INCOMPLETE_PROTECTION_REASON if value == INCOMPLETE_PROTECTION_CATEGORY else value


def _retention_maintenance():
    result = retention_health()
    if result.get('reason') == INCOMPLETE_PROTECTION_CATEGORY:
        result['reason'] = INCOMPLETE_PROTECTION_REASON
    if result.get('last_run') is not None:
        for key in ('error_category', 'failure_reason'):
            if result['last_run'].get(key) == INCOMPLETE_PROTECTION_CATEGORY:
                result['last_run'][key] = INCOMPLETE_PROTECTION_REASON
    return result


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
        latest = JobRun.objects.filter(definition=definition).order_by(
            F('started_at').desc(nulls_last=True), '-scheduled_slot', '-id').first()
        accepted_date = JobRun.objects.filter(definition=definition, status='SUCCEEDED').aggregate(
            day=Max('last_success_data_date'))['day']
        accepted_date = max((d for d in (definition.last_success_data_date, accepted_date) if d), default=None)
        summary = job_error_summary(latest)
        result.append(state(latest.status if latest else 'UNKNOWN', None if latest else 'NEVER_RUN',
            job_id=str(definition.pk), job_key=identity(definition.job_key), enabled=definition.enabled,
            last_attempt_at=(latest.started_at if latest else None),
            last_success_at=definition.last_success_at,
            scheduled_slot=latest.scheduled_slot if latest else None,
            last_outcome=latest.status if latest else None,
            error_category=category(latest.error_category) if latest else None,
            schema_validation_status='NOT_APPLICABLE',
            last_success_data_date=accepted_date,
            **({'error_summary': summary} if summary else {})))
    return result


def _collection_source_ids():
    """Business grouping only; this never grants admission or enables a policy."""
    from pam.market.confirmed_funds import catalog
    from pam.market.fund_live_nav import nav_targets
    from pam.market.bond_conventions import DOCUMENTS
    result = {contract.spec.identifier: 'SOURCE01' for contract in nav_targets()}
    for parent in catalog()['parents']:
        for prefix, source in (('eid-detail-', 'SOURCE02'), ('eid-fc-', 'SOURCE04'),
                ('eid-live-metadata-', 'SOURCE02'), ('eid-live-catalog-', 'SOURCE04'),
                ('eid-live-announcement-', 'SOURCE04')):
            result[prefix + parent] = source
    result.update(dict.fromkeys(DOCUMENTS, 'SOURCE06'))
    from .bonds import QUOTE_BANKS
    result.update({source: source for source in QUOTE_BANKS})
    return result


def _latest_by_source(records, time_field):
    ranked = records.annotate(ledger_rank=Window(expression=RowNumber(), partition_by=F('source_id'),
        order_by=[F(time_field).desc(), F('pk').desc()])).filter(ledger_rank=1)
    return {record.source_id: record for record in ranked}


def _maximum_source_dates(records, field):
    return dict(records.values('source_id').annotate(latest_date=Max(field)).values_list('source_id', 'latest_date'))


def _sources():
    from pam.market.official_profiles import registered_profile
    from .bonds import QUOTE_BANKS, bank_fields

    result = []
    collection_ids = _collection_source_ids()
    # Transport attempts belong to a source identifier shared by revisions.
    # Quote/validation evidence and accepted business dates belong to the exact revision.
    identifiers = MarketSource.objects.values('identifier')
    attempts = SourceRefreshAttempt.objects.filter(source_id__in=identifiers)
    latest_attempts = _latest_by_source(attempts.only('source_id', 'reserved_at', 'claimed_at', 'phase', 'outcome'),
        'reserved_at')
    validation_records = SourceValidationRecord.objects.all()
    latest_validations = _latest_by_source(validation_records.only('source_id', 'recorded_at', 'access_success',
        'parse_success', 'new_data_date', 'validation_status'), 'recorded_at')
    quotes = {r.source_id: r for r in BondQuoteRefreshState.objects.only('source_id', 'attempted_at', 'outcome')}
    refreshes = {r.identifier: r for r in SourceRefreshState.objects.filter(scope='source', identifier__in=identifiers)
        .only('identifier', 'payload', 'status')}
    observation_days = _maximum_source_dates(Observation.objects.all(), 'as_of_date')
    published_quote_days = _maximum_source_dates(BondQuoteSnapshot.objects.filter(bondquotepublication__isnull=False),
        'quote_date')
    validation_days = _maximum_source_dates(validation_records.filter(new_data_date__isnull=False), 'new_data_date')
    policy_enabled = {}
    for identifier, enabled in attempts.values_list('source_id', 'policy__enabled').distinct():
        policy_enabled[identifier] = policy_enabled.get(identifier, False) or enabled
    profile = registered_profile('CHINABOND_ABC_0002')
    profile_enabled = SourceRefreshPolicy.objects.filter(pk=profile.policy_id, enabled=True).exists()
    policy_enabled[profile.source_id] = policy_enabled.get(profile.source_id, False) or profile_enabled

    for source in MarketSource.objects.only('id', 'identifier', 'version', 'validation_status').order_by('identifier', 'version', 'id'):
        attempt = latest_attempts.get(source.identifier)
        quote = quotes.get(source.pk)
        refresh = refreshes.get(source.identifier)
        validation = latest_validations.get(source.pk)
        # Historical successful business-date evidence is independent of current
        # conflict/freshness and survives legal observation/body retention.
        days = (observation_days.get(source.pk), published_quote_days.get(source.pk), validation_days.get(source.pk))
        day = max((d for d in days if d is not None), default=None)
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
                reason = 'PARSED_NO_NEW_DATA_DATE'
        enabled = policy_enabled.get(source.identifier)
        result.append(state(status, reason,
            source_id=str(source.pk), identifier=identity(source.identifier), version=identity(source.version),
            **(bank_fields(source.identifier) if source.identifier in QUOTE_BANKS else {}),
            collection_source_id=collection_ids.get(source.identifier) or ('SOURCE06'
                if re.fullmatch(r'chinabond-reference-[0-9]{6,9}', source.identifier) else None),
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
    from pam.market import fund_product_summary_scope
    if fund_product_summary_scope.enabled():
        from .fund_product_summary_health import product_summary_health
        from django.db import DatabaseError
        try:result.append(product_summary_health(at=timezone.now()))
        except (ValueError,KeyError,TypeError,DatabaseError):
            result.append(state('UNKNOWN','EID_PRODUCT_SUMMARY_HEALTH_UNAVAILABLE',
                source_id='EID_PRODUCT_SUMMARIES',identifier='EID_PRODUCT_SUMMARIES',
                version='EID_PRODUCT_SUMMARY_V1',collection_source_id='EID_PRODUCT_SUMMARIES',enabled=True,
                enabled_reason='HEALTH_UNAVAILABLE',evidence_kind=None,evidence_scope=None,validation_record=None,
                last_attempt_at=None,last_outcome=None,error_category='EID_PRODUCT_SUMMARY_HEALTH_UNAVAILABLE',
                schema_validation_status='UNKNOWN',last_success_data_date=None))
    return result


def _collection_profile():
    """Use the pinned runtime profile; no request selector can choose a directory."""
    config = os.environ.get('PAM_CONFIG_ROOT')
    if not config:
        return None
    root = Path(config)
    path = root / 'trial-profile.json'
    if not path.exists() and not path.is_symlink():
        return None
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_sources import is_all_confirmed
    profile = load_trial_profile(root, root.parent, allow_expired=True)
    if not is_all_confirmed(profile):
        return None
    if (profile.data_root.resolve() != Path(os.environ.get('PAM_DATA_ROOT', '')).resolve()):
        raise ValueError('Collection runtime binding unavailable.')
    _observation_database_binding(root, profile.db_path, profile.profile_sha256)
    return profile


def _confirmed_collection():
    # Additive for the explicit amendment only. Legacy V1/V2 response shape stays
    # unchanged, and a bad receipt cannot turn the whole health endpoint into 503.
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from django.db import DatabaseError
    from pam.config.trial_sources import validate_source_database
    from pam.market.collection_reports import read_collection_reports, STATUSES
    unavailable = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError,
        sqlite3.Error, DatabaseError, ObjectDoesNotExist, ValidationError)
    try:
        profile = _collection_profile()
    except unavailable:
        return state('UNKNOWN', 'COLLECTION_PROFILE_UNVERIFIED', sources=[])
    if profile is None:
        return None
    sink=_collection_evidence.get()
    if sink is not None:sink['profile']=profile
    activation, activation_reason = None, None
    try:
        from django.db import connection
        if connection.vendor == 'postgresql':
            # Operational reads already own a read-only ORM connection.
            # Use it for the activation query rather than opening a second slot.
            with connection.cursor() as cursor:
                activation = validate_source_database(profile, postgresql_cursor=cursor)
        else:
            activation = validate_source_database(profile)
    except unavailable:
        activation_reason = 'SOURCE_ACTIVATION_UNVERIFIED'
    try:
        directory = Path(profile.data_root) / 'source-collection'
        # The shared reader initializes its directory for collector use. A GET
        # with no receipts must remain read-only and preserve missing evidence.
        reports = read_collection_reports(profile) if directory.exists() or directory.is_symlink() else {}
        report_reason = None
    except unavailable:
        reports, report_reason = {}, 'COLLECTION_REPORTS_UNVERIFIED'
    if sink is not None:sink['reports']=reports
    from pam.market.fund_live_scope import enabled as fund_live_enabled
    live=fund_live_enabled(profile)
    from pam.jobs.collection_scope import enabled as independent_enabled
    independent=independent_enabled(profile)
    scopes = (
        ('SOURCE01', 'FUND_CNY_NAV', 58 if live else 26, 'fund-nav-refresh'),
        ('SOURCE02', 'FUND_METADATA', 55 if live else 79, 'fund-universe-refresh'),
        ('SOURCE03', 'NO_ADMITTED_LIVE_PRODUCER', None, None),
        ('SOURCE04', 'FUND_PURCHASE_CONSTRAINTS', 55 if live else 79, 'purchase-constraint-refresh'),
        ('SOURCE05', 'ABC_0002_BOND_QUOTES', None, 'bond-quote-refresh'),
        ('SOURCE06', 'BOND_CONTRACTS', None if independent else 7, 'bond-quote-refresh'if independent else'bond-contract-refresh'))
    definitions = {row.job_key: row for row in JobDefinition.objects.filter(job_key__in=[s[3] for s in scopes if s[3]])}
    result = []
    for source, scope, expected, key in scopes:
        report, definition = reports.get(source), definitions.get(key)
        latest = (JobRun.objects.filter(definition=definition).exclude(status='QUEUED')
            .order_by('-started_at', '-scheduled_slot', '-id').first()) if definition else None
        latest_status = (latest.status if latest.status in dict(JOB_STATUSES) else 'UNKNOWN') if latest else None
        status, reason = ('NOT_AVAILABLE', 'CLOSED_AS_ALLOWED') if key is None else ('UNKNOWN', report_reason or 'NO_COLLECTION_REPORT')
        attempted_at, last_outcome = (report['attempted_at'], report['status']) if report else (None, None)
        if report:
            outcome = report['status']
            status = {'PUBLISHED': 'HEALTHY', 'UNCHANGED_RECONFIRMED': 'HEALTHY', 'ARCHIVED_ACCEPTED': 'PARTIAL',
                'PARTIAL': 'PARTIAL', 'FAILED': 'DEGRADED', 'SKIPPED': 'SKIPPED'}[outcome]
            reason = ('ARCHIVED_FACTS_ONLY' if outcome == 'ARCHIVED_ACCEPTED' else
                report['reason'] if re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', report['reason']) else None)
        # Receipts describe accepted facts, while a newer execution can already
        # have failed before writing a replacement receipt. Keep both truths.
        latest_at = (latest.started_at or latest.finished_at) if latest else None
        report_at = datetime.fromisoformat(report['attempted_at']) if report else None
        same_run = bool(latest and report and str(latest.pk) == report.get('run_id'))
        newer_run = bool(latest_at and (report_at is None or latest_at >= report_at))
        if latest and (same_run or newer_run) and latest_status != 'SUCCEEDED':
            status = {'FAILED': 'DEGRADED', 'RUNNING': 'RUNNING', 'SKIPPED': 'SKIPPED'}.get(latest_status, 'UNKNOWN')
            reason = ('COLLECTION_RUNNING' if latest_status == 'RUNNING' else
                'COLLECTION_JOB_STATE_UNVERIFIED' if latest_status == 'UNKNOWN' else
                category(latest.error_category) or (report['reason'] if same_run and report else latest_status))
            attempted_at = latest_at
        elif latest and newer_run and not same_run:
            status, reason = 'UNKNOWN', 'LATEST_COLLECTION_REPORT_UNAVAILABLE'
            attempted_at = latest_at
        # Project only the removed check from an otherwise successful NAV
        # receipt. The raw receipt, dates, failures and newer job state survive.
        if source == 'SOURCE01' and status == 'HEALTHY' and reason == 'CALENDAR_UNKNOWN':
            from pam.market.nav_disclosure_policy import active, REASON
            if active():
                reason = REASON
        result.append(state(status, reason, source_id=source, scope=scope, expected_count=expected,
            enabled=False if key is None else definition.enabled if definition else None,
            enabled_at=activation['sources_enabled_at'][source] if activation and key else None,
            last_attempt_at=attempted_at,
            latest_job_status=latest_status,
            latest_job_error_category=category(latest.error_category) if latest else None,
            latest_job_started_at=latest.started_at if latest else None,
            latest_job_finished_at=latest.finished_at if latest else None,
            checked_at=report['checked_at'] if report else None, captured_at=report['captured_at'] if report else None,
            last_outcome=last_outcome, business_dates=report['business_dates'] if report else [],
            counts={field: report['counts'][field] for field in ('requested', 'received', 'published', 'failed')} if report else None,
            item_count=len(report['items']) if report else None,
            item_status_counts={status: sum(item['status'] == status for item in report['items'])
                for status in sorted(STATUSES) if any(item['status'] == status for item in report['items'])} if report else None,
            publication_count=len(report['publication_refs']) if report else None,
            timezone='Asia/Shanghai', active_start=('09:30:00'if source in ('SOURCE05','SOURCE06')else'18:00:00')if independent and key else'08:00:00'if key else None,
            active_end=('17:30:00'if source in ('SOURCE05','SOURCE06')else'22:00:00')if independent and key else'19:00:00'if key else None,
            min_interval_seconds=3600 if key else None, max_opportunities_per_day=(9 if source in ('SOURCE05','SOURCE06')else 5)if independent and key else(1 if source == 'SOURCE06' else 12) if key else None))
    from pam.market import daily_reference_scope
    if daily_reference_scope.enabled(profile):
        row = next(item for item in result if item['source_id'] == 'SOURCE03')
        try:
            daily_reference_scope.require_live_setting()
            from .daily_reference_health import reference_health
            row.update(reference_health(at=timezone.now()))
        except unavailable:
            row.update(status='UNKNOWN', reason='REFERENCE_DISPLAY_HEALTH_UNAVAILABLE',
                       scope='DAILY_CLOSE_DISPLAY_ONLY', expected_count=3, enabled=True)
    reason = report_reason or activation_reason
    if reason:
        return state('UNKNOWN', reason, sources=result)
    live = [row for row in result if row['source_id'] != 'SOURCE03' and row['enabled'] is not False]
    if not live:
        return state('SKIPPED', 'COLLECTION_DISABLED', sources=result)
    expected_skips = {'SOURCE05_BUDGET_UNAVAILABLE', 'SOURCE06_REFERENCES_ALREADY_PRESENT',
        'NO_CURRENT_QUOTE_OR_PROTECTED_CODE', 'SKIPPED_CALENDAR'}
    complete = all(row['status'] in ('HEALTHY', 'RUNNING') or
        row['status'] == 'SKIPPED' and row['reason'] in expected_skips for row in live)
    if complete and any(row['status'] == 'RUNNING' for row in live):
        return state('RUNNING', 'COLLECTION_RUNNING', sources=result)
    return state('HEALTHY' if complete else 'PARTIAL',
        None if complete else 'COLLECTION_COVERAGE_INCOMPLETE', sources=result)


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


def _read_app_version() -> str | None:
    try:
        version = _VERSION_FILE.read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        return None
    return version if re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', version) else None


def maintenance(*, releases_only=False):
    rows = MaintenanceRecord.objects.all()
    if releases_only:
        rows = rows.filter(event='RELEASE')
    else:
        # This immutable WU042 audit is retained in the same historical table,
        # but is not an explicit maintenance/release/recovery observation.
        rows = rows.exclude(event='TRIAL_CURSOR_PAUSED')
    row = rows.order_by('-occurred_at', '-id').first()
    if row and row.event not in {'MANUAL_MAINTENANCE', 'RELEASE', 'RECOVERY'}:
        raise ValueError('Invalid explicit maintenance event.')
    result = state('HEALTHY' if row else 'UNKNOWN', None if row else
        'NO_RELEASE_RECORD' if releases_only else 'NO_MAINTENANCE_RECORD',
        event=category(row.event) if row else None, release_ref=identity(row.release_ref, 80) if row else None,
        occurred_at=row.occurred_at if row else None)
    if releases_only:
        result['app_version'] = _read_app_version()
    return result


def read_system_health(owner_id, *, include_account=True, include_lanes: bool = True) -> SystemHealthDTO:
    summary = job_health.read_health()
    if summary.database not in {'HEALTHY'}:
        raise ValueError('Database evidence unavailable.')
    # The collection profile also loads independent source configuration.
    # Discover it before projecting sources, including on a fresh web process.
    evidence={};capture=_collection_evidence.set(evidence)
    try:confirmed=_confirmed_collection()
    finally:_collection_evidence.reset(capture)
    sources, jobs = _sources(), _jobs()
    from .yield_health import read_yield_health
    collectors = dict(jobs=jobs, sources=sources, weighted_yield=read_yield_health())
    profile = evidence.get('profile')
    if include_lanes and profile:
        from pam.jobs import collection_scope
        from .collection_lane_health import read_lanes
        from .formal_collection_health import add_lane_error_summaries
        fee_items = next((row.get('items', ()) for row in sources if row.get('source_id') == 'EID_PRODUCT_SUMMARIES'), ())
        at = timezone.now()
        lanes = read_lanes(profile, reports=evidence.get('reports', {}), fee_items=fee_items, at=at)
        if lanes is not None:
            add_lane_error_summaries(lanes, job_lanes=collection_scope.active_lanes(), at=at)
            collectors['lanes'] = lanes
    if confirmed is not None:
        collectors['confirmed_collection'] = confirmed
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
    from .runtime_observation import read_runtime_observation
    result = SystemHealthDTO(runtime_observation=read_runtime_observation(profile),
        database=state(summary.database, database_bytes=summary.database_bytes,
        write_elapsed_ms=summary.write_elapsed_ms, schema=schema), scheduler=_scheduler(summary),
        collectors=collectors,
        market_refresh=state('HEALTHY' if day else 'UNKNOWN', None if day else 'NO_ACCEPTED_MARKET_DATA',
            last_success_data_date=day), maintenance=maintenance(), retention_maintenance=_retention_maintenance(),
        storage=storage_health(summary.database_bytes))
    if include_account:
        result.update(account_health(owner_id))
    else:
        result['_display_runtime_binding'] = runtime_binding(profile)
    return result


def account_health(owner_id):
    return dict(account_confirmations=_confirmations(owner_id), snapshot=_snapshot(owner_id),
        backup_restore=backup_health(owner_id))


def runtime_binding(profile):
    """Private cache metadata, never an API field or a replacement admission."""
    if profile is None:
        return None
    binding = dict(config_root=str(profile.config_root), data_root=str(profile.data_root),
        db_path=str(profile.db_path), report_root=str(profile.monitor['report_root']),
        scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        profile_sha256=profile.profile_sha256)
    backend = _observation_database_binding(profile.config_root, profile.db_path, profile.profile_sha256)
    if backend == 'postgresql':
        binding['database_backend'] = backend
    return binding


def _observation_database_binding(config_root, sqlite_path, profile_sha256):
    from pam.config import postgresql_production as production

    actual = settings.DATABASES['default']
    if production.production_postgresql_selected(config_root):
        binding = production.load_production_postgresql(config_root)
        expected = binding.database_settings()
        if (binding.profile_sha256 != profile_sha256
                or actual.get('HOST') not in (production.DATABASE_HOST, production.LOCAL_SOCKET)
                or any(str(actual.get(key)) != str(expected[key]) for key in ('ENGINE', 'NAME', 'USER', 'PORT'))):
            raise ValueError('PostgreSQL observation database binding differs.')
        return 'postgresql'
    if actual.get('ENGINE') != 'django.db.backends.sqlite3' or Path(actual['NAME']).resolve() != Path(sqlite_path).resolve():
        raise ValueError('SQLite observation database binding differs.')
    return None


def runtime_profile(binding):
    """Check fixed paths/profile identity; full code seals run in the worker.

    A missing/changed binding produces UNKNOWN. A page read never walks or
    hashes the release tree, invokes the observer, or samples service controls.
    """
    if not isinstance(binding, dict):
        return None
    from hashlib import sha256
    from types import SimpleNamespace
    from pam.config.trial_profile import private_bytes
    try:
        root = Path(os.environ.get('PAM_CONFIG_ROOT', ''))
        if (root.resolve() != Path(binding['config_root']).resolve()
                or Path(os.environ.get('PAM_DATA_ROOT', '')).resolve() != Path(binding['data_root']).resolve()
                or sha256(private_bytes(root / 'trial-profile.json', max_bytes=65536)).hexdigest() != binding['profile_sha256']):
            return None
        if _observation_database_binding(root, binding['db_path'], binding['profile_sha256']) != binding.get('database_backend'):
            return None
        return SimpleNamespace(config_root=root, monitor={'report_root': binding['report_root']},
            scope_sha256=binding['scope_sha256'], rc_manifest_sha256=binding['rc_manifest_sha256'])
    except (OSError, KeyError, TypeError, ValueError):
        return None


def live_health_overlay(binding=None):
    """Cheap safety observations are never frozen into a healthy cache hit."""
    from .runtime_observation import read_runtime_observation
    summary = job_health.read_health()
    return dict(scheduler=_scheduler(summary),
        runtime_observation=read_runtime_observation(runtime_profile(binding)))
