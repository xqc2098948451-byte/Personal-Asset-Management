"""Safe evidence adapters; operational health never derives financial state."""
from datetime import datetime, timedelta
import os
from pathlib import Path
from types import SimpleNamespace
import re
import sqlite3
from typing import NotRequired, TypedDict
from contextvars import ContextVar

from django.db.models import Count, F, Max, Min, Q, Window
from django.db.models.functions import RowNumber
from django.conf import settings
from django.db import DatabaseError, connection
from django.utils import timezone

from pam.accounts.models import AccountConfirmation
from pam.backup.health import backup_health
from pam.core.models import SystemState
from pam.history.models import MonthlySnapshot
from pam.jobs.collection_diagnostics import safe_job_summary
from pam.jobs.error_summary import ERROR_SUMMARY_KEY
from pam.jobs.market_retention import INCOMPLETE_PROTECTION_CATEGORY, INCOMPLETE_PROTECTION_REASON
from pam.jobs.models import JobDefinition, JobRun, MaintenanceRecord, SchedulerLease, SchedulerHeartbeat, STATUSES as JOB_STATUSES
from pam.market.models import (MarketSource, Observation, SourceRefreshAttempt, SourceRefreshPolicy, SourceRefreshState,
    BondQuoteRefreshState, BondQuoteSnapshot, MarketState, SourceValidationRecord)
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK, QUOTE_SOURCE_PROFILES
from .system_retention import retention_health, storage_health

_collection_evidence=ContextVar('system_collection_evidence',default=None)
_VERSION_FILE = Path(__file__).resolve().parents[3] / 'VERSION'
_DEFAULT_QUOTE_SOURCE = BANK_PROFILES[DEFAULT_BOND_BANK].source_id
_BOND_QUOTE_JOB = 'bond-quote-refresh'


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


def _database_size():
    # The private jobs health report also materializes the latest run's full
    # checkpoint and result. The public read needs only storage and heartbeat.
    with connection.cursor() as cursor:
        if connection.vendor == 'postgresql':
            cursor.execute('SELECT pg_database_size(current_database())')
            return cursor.fetchone()[0]
        cursor.execute('SELECT 1')
        if cursor.fetchone() != (1,):
            raise ValueError('Database evidence unavailable.')
    try:
        return Path(connection.settings_dict['NAME']).stat().st_size
    except OSError:
        return None


def _scheduler():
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
        elif beat.status != 'HEALTHY':
            status, reason = 'DEGRADED', 'HEARTBEAT_UNHEALTHY'
        else:
            status, reason = 'HEALTHY', None
    return state(status, reason, generation=lease.generation if lease else None,
        lease_expires_at=lease.expires_at if lease else None, heartbeat_at=lease.heartbeat_at if lease else None,
        observed_at=beat.observed_at if beat else None, heartbeat_deadline_seconds=15)


def _jobs():
    from pam.jobs.collection_schedule import FX_JOB
    from .collection_lane_health import closed_fx_run

    result = []
    ranked = JobRun.objects.annotate(latest_rank=Window(
        RowNumber(), partition_by=F('definition_id'),
        order_by=[F('started_at').desc(nulls_last=True), F('scheduled_slot').desc(), F('id').desc()]
    ), summary_text=F('checkpoint__' + ERROR_SUMMARY_KEY)).filter(latest_rank=1).only(
        'definition_id', 'scheduled_slot', 'started_at', 'finished_at', 'status', 'attempt', 'config_version',
        'fencing_generation', 'coalesced_slots', 'error_category')
    latest_runs = {run.definition_id: run for run in ranked}
    successes = dict(JobRun.objects.filter(status='SUCCEEDED').values('definition_id')
        .annotate(day=Max('last_success_data_date')).values_list('definition_id', 'day'))
    for definition in JobDefinition.objects.order_by('job_key'):
        # Queued slots cannot displace an actual execution.
        latest = latest_runs.get(definition.pk)
        accepted_date = successes.get(definition.pk)
        accepted_date = max((d for d in (definition.last_success_data_date, accepted_date) if d), default=None)
        summary = safe_job_summary(SimpleNamespace(status=latest.status, error_category=latest.error_category,
            checkpoint={ERROR_SUMMARY_KEY: latest.summary_text})) if latest else None
        closed = latest and definition.job_key == FX_JOB and closed_fx_run(latest)
        outcome = 'SUCCEEDED' if closed else latest.status if latest else None
        result.append(state(outcome or 'UNKNOWN', None if latest else 'NEVER_RUN',
            job_id=str(definition.pk), job_key=identity(definition.job_key), enabled=definition.enabled,
            last_attempt_at=(latest.started_at if latest else None),
            **(dict(run_id=str(latest.pk), attempt=latest.attempt, finished_at=latest.finished_at,
                    config_version=latest.config_version, fencing_generation=latest.fencing_generation,
                    coalesced_slots=latest.coalesced_slots) if latest else {}),
            last_success_at=definition.last_success_at,
            scheduled_slot=latest.scheduled_slot if latest else None,
            last_outcome=outcome,
            error_category=category(latest.error_category) if latest and not closed else None,
            schema_validation_status='NOT_APPLICABLE',
            last_success_data_date=accepted_date,
            **({'error_summary': summary} if summary and not closed else {})))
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
    from pam.market.purchase_monitor_scope import universe
    try:
        parents = universe()
    except (OSError, ValueError, KeyError):
        parents = catalog()['parents']
    for parent in parents:
        for kind in ('catalog', 'document'):
            result[f'eid-purchase-monitor-{kind}-{parent}'] = 'SOURCE04'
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


def _capital_services():
    from pam.core.email_alerts import SERVICE_STAGES, enabled as email_enabled
    from pam.jobs.capital_services import fmsa_configured
    from pam.strategy.models import AlertDelivery

    expected = {'fmsa_sync': fmsa_configured(), 'email_alerts': email_enabled()}
    records = {row.identifier: row.payload for row in SourceRefreshState.objects.filter(
        scope='source', identifier__in=expected)}
    now = timezone.now()
    deliveries = AlertDelivery.objects.aggregate(
        pending=Count('pk', filter=Q(status__in=['PENDING', 'SENDING'])),
        failed=Count('pk', filter=Q(status='FAILED')),
        retry=Min('due_at', filter=Q(status='PENDING', error='SMTP_FAILURE')))
    for name, enabled in expected.items():
        payload = records.get(name, {})
        if not isinstance(payload, dict):
            payload = {'error': 'INVALID_HEARTBEAT'}
        outcome = payload.get('error')
        if outcome == '':
            outcome = None
        if outcome is not None and (not isinstance(outcome, str) or outcome not in SERVICE_STAGES | {'OK'}):
            outcome = 'INVALID_HEARTBEAT'
        try:
            success = datetime.fromisoformat(payload['last_success'])
            success = success.isoformat() if success.utcoffset() is not None else None
        except (KeyError, TypeError, ValueError, OverflowError):
            success = None
        try:
            attempted = datetime.fromisoformat(payload['last_attempt']) if payload.get('last_attempt') else None
            age = now - attempted if attempted else None
        except (ValueError, TypeError, OverflowError):
            attempted = age = None
            outcome = 'INVALID_HEARTBEAT'
        if not enabled:
            status = 'DISABLED'
        elif outcome == 'INVALID_HEARTBEAT':
            status = 'FAILED'
        elif attempted is None:
            status = 'NEVER_RUN'
        elif age > timedelta(minutes=45):
            status = 'STALE'
        elif outcome != 'OK' or age < timedelta(0):
            status = 'FAILED'
        else:
            status = 'HEALTHY'
        stage = retry_at = None
        invalid = age is None or age < timedelta(0) or outcome in (None, 'INVALID_HEARTBEAT')
        if status in ('STALE', 'NEVER_RUN') or (status == 'FAILED' and invalid):
            stage = 'HEARTBEAT'
        elif status == 'FAILED':
            stage = payload.get('failure_stage')
            if not isinstance(stage, str) or stage not in SERVICE_STAGES:
                stage = 'SMTP_FAILURE' if name == 'email_alerts' and outcome == 'NETWORK' else outcome
        if name == 'email_alerts' and enabled:
            retry_at = deliveries['retry']
        retryable = retry_at is not None or (name == 'fmsa_sync' and stage in {
            'NETWORK', 'CONNECT', 'TIMEOUT', 'NO_SNAPSHOT'})
        yield state(status, None if status == 'HEALTHY' else status, source_id=name, identifier=name,
            version='V1', collection_source_id=None, enabled=enabled, enabled_reason=None,
            evidence_kind='SourceRefreshState', evidence_scope='SOURCE_IDENTIFIER',
            last_attempt_at=attempted, last_outcome=outcome, last_success_at=success,
            failure_stage=stage, retryable=retryable, next_retry_at=retry_at,
            pending_count=deliveries['pending'] if name == 'email_alerts' else 0,
            terminal_failures=deliveries['failed'] if name == 'email_alerts' else 0,
            error_category=None if outcome == 'OK' else outcome, validation_record=None,
            schema_validation_status='UNKNOWN', last_success_data_date=None)


def _market_sources(rows=None):
    from .bonds import QUOTE_BANKS, bank_fields

    result = []
    collection_ids = _collection_source_ids()
    # Transport attempts belong to a source identifier shared by revisions.
    # Quote/validation evidence and accepted business dates belong to the exact revision.
    identifiers = MarketSource.objects.values('identifier') if rows is None else [r.identifier for r in rows]
    scope = {} if rows is None else {'source_id__in': [r.pk for r in rows]}
    attempts = SourceRefreshAttempt.objects.filter(source_id__in=identifiers)
    latest_attempts = _latest_by_source(attempts.only('source_id', 'reserved_at', 'claimed_at', 'phase', 'outcome'),
        'reserved_at')
    validation_records = SourceValidationRecord.objects.filter(**scope)
    latest_validations = _latest_by_source(validation_records.only('source_id', 'recorded_at', 'access_success',
        'parse_success', 'new_data_date', 'validation_status'), 'recorded_at')
    quotes = {r.source_id: r for r in BondQuoteRefreshState.objects.filter(**scope).only('source_id', 'attempted_at', 'outcome')}
    refreshes = {r.identifier: r for r in SourceRefreshState.objects.filter(scope='source', identifier__in=identifiers)
        .only('identifier', 'payload', 'status')}
    observation_days = _maximum_source_dates(Observation.objects.filter(**scope), 'as_of_date')
    published_quote_days = _maximum_source_dates(BondQuoteSnapshot.objects.filter(bondquotepublication__isnull=False, **scope),
        'quote_date')
    validation_days = _maximum_source_dates(validation_records.filter(new_data_date__isnull=False), 'new_data_date')
    policy_enabled = {}
    for identifier, enabled in attempts.values_list('source_id', 'policy__enabled').distinct():
        policy_enabled[identifier] = policy_enabled.get(identifier, False) or enabled
    quote_policies = {profile.policy_id for profile in QUOTE_SOURCE_PROFILES.values()}
    enabled_policies = set(SourceRefreshPolicy.objects.filter(pk__in=quote_policies, enabled=True)
        .values_list('pk', flat=True))
    for source_id, profile in QUOTE_SOURCE_PROFILES.items():
        policy_enabled[source_id] = policy_enabled.get(source_id, False) or profile.policy_id in enabled_policies

    if rows is None:
        rows = MarketSource.objects.only('id', 'identifier', 'version', 'validation_status').order_by('identifier', 'version', 'id')
    for source in rows:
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
    return result


SERVICES = frozenset({'fmsa_sync', 'email_alerts'})
CHANNELS = frozenset(QUOTE_SOURCE_PROFILES) | {
    'SOURCE01', 'SOURCE02', 'SOURCE03', 'SOURCE04', 'SOURCE06', 'EID_PRODUCT_SUMMARIES',
    'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD', 'UDR015_CLOSING_YIELD', 'calendar', 'fx-rate'}


def source_channel(row):
    for key in (row.get('collection_source_id'), row['identifier']):
        if key in CHANNELS:
            return key
    if row['identifier'].startswith('SOURCE06_REFERENCE_'):
        return 'SOURCE06'
    if row['identifier'] == 'cfets-usd-cny-midpoint':
        return 'fx-rate'
    return 'unmapped'


def compact_sources(collectors, units):
    rows = collectors['sources']
    collectors['sources'] = [r for r in rows if r['source_id'] in SERVICES | {'EID_PRODUCT_SUMMARIES'}]
    receipts = {r['source_id']: r['status'] for r in
                (collectors.get('confirmed_collection') or {}).get('sources', [])}
    ranks = {'SOURCE_IDENTIFIER': 1, 'MARKET_SOURCE_REVISION': 2, 'EXACT_CNY_SHARE': 3}

    def priority(row):
        at = row.get('last_attempt_at')
        return (at is not None, at, ranks.get(row.get('evidence_scope'), 0))

    latest = {}
    for row in rows:
        key = row['identifier']
        if key in SERVICES or key in units:
            continue
        if key not in latest or priority(row) > priority(latest[key]):
            latest[key] = row

    groups = collectors['channel_groups'] = {}
    for row in latest.values():
        status = row['status']
        if row.get('enabled') is False or status == 'DISABLED':
            continue
        key = source_channel(row)
        group = groups.setdefault(key, dict(total=0, failed=0, degraded=0, partial=0, unknown=0,
            receipt_status=receipts.get(key), unhealthy_samples=[], unmapped_count=0, unmapped_samples=[]))
        group['total'] += 1
        sample = dict(identifier=row['identifier'], status=status)
        if key == 'unmapped':
            group['unmapped_count'] += 1
            if len(group['unmapped_samples']) < 20:
                group['unmapped_samples'].append(sample)
        if status not in ('HEALTHY', 'SUCCEEDED'):
            field = {'FAILED': 'failed', 'DEGRADED': 'degraded', 'STALE': 'degraded',
                     'PARTIAL': 'partial'}.get(status, 'unknown')
            group[field] += 1
            if len(group['unhealthy_samples']) < 6:
                group['unhealthy_samples'].append(sample)


def _sources():
    result = _market_sources()
    result.extend(_capital_services())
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


def _confirmed_collection(*, formal_profile=None):
    # Additive for the explicit amendment only. Legacy V1/V2 response shape stays
    # unchanged, and a bad receipt cannot turn the whole health endpoint into 503.
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from django.db import DatabaseError
    from pam.config.trial_sources import validate_source_database
    from pam.market.collection_reports import read_collection_reports, STATUSES
    unavailable = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError,
        sqlite3.Error, DatabaseError, ObjectDoesNotExist, ValidationError)
    try:
        profile = formal_profile if formal_profile is not None else _collection_profile()
    except unavailable:
        return state('UNKNOWN', 'COLLECTION_PROFILE_UNVERIFIED', sources=[])
    if profile is None:
        return None
    sink=_collection_evidence.get()
    formal = formal_profile is not None
    if sink is not None and not formal:sink['profile']=profile
    enabled_at, activation_reason = {}, None
    if not formal:
        try:
            if connection.vendor == 'postgresql':
                # Reuse the read-only ORM connection for the activation query.
                with connection.cursor() as cursor:
                    activation = validate_source_database(profile, postgresql_cursor=cursor)
            else:
                activation = validate_source_database(profile)
            enabled_at = activation['sources_enabled_at']
        except unavailable:
            activation_reason = 'SOURCE_ACTIVATION_UNVERIFIED'
    try:
        directory = Path(profile.data_root) / 'source-collection'
        # The shared reader initializes its directory for collector use. A GET
        # with no receipts must remain read-only and preserve missing evidence.
        reports = {}
        if directory.exists() or directory.is_symlink():
            if formal:
                reports = {source: report for source, report in
                    read_collection_reports(profile, sources=QUOTE_SOURCE_PROFILES).items()
                    if datetime.fromisoformat(report['attempted_at']) >= profile.active_from}
            else:
                reports = read_collection_reports(profile)
        report_reason = None
    except unavailable:
        reports, report_reason = {}, 'COLLECTION_REPORTS_UNVERIFIED'
    if sink is not None:sink['reports']=reports
    from pam.market.fund_live_scope import enabled as fund_live_enabled
    live=not formal and fund_live_enabled(profile)
    from pam.jobs.collection_scope import enabled as independent_enabled
    independent = formal or independent_enabled(profile)
    quote_scopes = tuple((bank.source_id, f'{code}_{bank.trader_code}_BOND_QUOTES', None, _BOND_QUOTE_JOB)
        for code, bank in BANK_PROFILES.items())
    scopes = quote_scopes if formal else (
        ('SOURCE01', 'FUND_CNY_NAV', 58 if live else 26, 'fund-nav-refresh'),
        ('SOURCE02', 'FUND_METADATA', 55 if live else 79, 'fund-universe-refresh'),
        ('SOURCE03', 'NO_ADMITTED_LIVE_PRODUCER', None, None),
        ('SOURCE04', 'FUND_PURCHASE_CONSTRAINTS', 55 if live else 79, 'purchase-constraint-refresh'),
        *quote_scopes,
        ('SOURCE06', 'BOND_CONTRACTS', None if independent else 7, _BOND_QUOTE_JOB if independent else 'bond-contract-refresh'))
    definitions = {row.job_key: row for row in JobDefinition.objects.filter(job_key__in={s[3] for s in scopes if s[3]})}
    keys = {definition.pk: key for key, definition in definitions.items()}
    runs = JobRun.objects.filter(definition_id__in=keys).exclude(status='QUEUED')
    if formal:
        runs = runs.filter(scheduled_slot__gte=profile.active_from)
    ranked = runs.only('definition_id', 'status', 'error_category', 'started_at', 'finished_at').annotate(
        latest_rank=Window(RowNumber(), partition_by=F('definition_id'),
                           order_by=['-started_at', '-scheduled_slot', '-id'])).filter(latest_rank=1)
    latest_runs = {keys[run.definition_id]: run for run in ranked}
    # Legacy activation and the original producer cover ABC only. Additional
    # banks need their own activation or receipt before affecting coverage.
    tracked_quotes = {_DEFAULT_QUOTE_SOURCE} | (QUOTE_SOURCE_PROFILES.keys() & (enabled_at.keys() | reports.keys()))
    result = []
    for source, scope, expected, key in scopes:
        report, definition = reports.get(source), definitions.get(key)
        latest = latest_runs.get(key)
        quote_source = source in QUOTE_SOURCE_PROFILES
        tracked = not quote_source or source in tracked_quotes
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
        # A shared run may fail after a bank completes (for example during
        # enrichment). Its own receipt is more precise than the job outcome.
        if quote_source and tracked and newer_run and not same_run:
            # The shared job outcome is not a bank-specific observation.
            status, reason = 'UNKNOWN', 'LATEST_COLLECTION_REPORT_UNAVAILABLE'
        elif tracked and latest and (same_run or newer_run) and latest_status != 'SUCCEEDED' and not (quote_source and same_run):
            status = {'FAILED': 'DEGRADED', 'RUNNING': 'RUNNING', 'SKIPPED': 'SKIPPED'}.get(latest_status, 'UNKNOWN')
            reason = ('COLLECTION_RUNNING' if latest_status == 'RUNNING' else
                'COLLECTION_JOB_STATE_UNVERIFIED' if latest_status == 'UNKNOWN' else
                category(latest.error_category) or (report['reason'] if same_run and report else latest_status))
            attempted_at = latest_at
        elif tracked and latest and newer_run and not same_run:
            status, reason = 'UNKNOWN', 'LATEST_COLLECTION_REPORT_UNAVAILABLE'
            attempted_at = latest_at
        # Project only the removed check from an otherwise successful NAV
        # receipt. The raw receipt, dates, failures and newer job state survive.
        if source == 'SOURCE01' and status == 'HEALTHY' and reason == 'CALENDAR_UNKNOWN':
            from pam.market.nav_disclosure_policy import active, REASON
            if active():
                reason = REASON
        enabled = definition.enabled if definition else None
        if key is None:
            enabled = False
        elif not tracked and enabled:
            enabled = None
        if key is None:
            active_start = active_end = opportunities = None
        elif not independent:
            active_start, active_end, opportunities = '08:00:00', '19:00:00', 1 if source == 'SOURCE06' else 12
        elif quote_source or source == 'SOURCE06':
            active_start, active_end, opportunities = '09:30:00', '17:30:00', 9
        else:
            active_start, active_end, opportunities = '18:00:00', '22:00:00', 5
        result.append(state(status, reason, source_id=source, scope=scope, expected_count=expected,
            enabled=enabled, enabled_at=enabled_at.get(source), producer_job_key=key,
            evidence_run_id=str(latest.pk) if same_run else None,
            observed_at=(report['checked_at'] or report['attempted_at']) if report else None,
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
            timezone='Asia/Shanghai', active_start=active_start, active_end=active_end,
            min_interval_seconds=3600 if key else None, max_opportunities_per_day=opportunities))
    from pam.market import daily_reference_scope
    if not formal and daily_reference_scope.enabled(profile):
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
    live = [row for row in result if row['source_id'] != 'SOURCE03' and row['enabled'] is not False
        and (row['source_id'] not in QUOTE_SOURCE_PROFILES or row['source_id'] in tracked_quotes)]
    if not live:
        return state('SKIPPED', 'COLLECTION_DISABLED', sources=result)
    expected_skips = {f'{source}_BUDGET_UNAVAILABLE' for source in QUOTE_SOURCE_PROFILES} | {
        'SOURCE06_REFERENCES_ALREADY_PRESENT', 'NO_CURRENT_QUOTE_OR_PROTECTED_CODE', 'SKIPPED_CALENDAR',
        'NO_NEW_QUOTE_FOR_QUERY_CONTEXT'}
    complete = all(row['status'] in ('HEALTHY', 'RUNNING') or
        row['status'] == 'SKIPPED' and row['reason'] in expected_skips for row in live)
    if complete and any(row['status'] == 'RUNNING' for row in live):
        return state('RUNNING', 'COLLECTION_RUNNING', sources=result)
    return state('HEALTHY' if complete else 'PARTIAL',
        None if complete else 'COLLECTION_COVERAGE_INCOMPLETE', sources=result)


def _confirmations(owner_id):
    result = {}
    modules = ('equity', 'bond', 'gold', 'cash')
    rows = AccountConfirmation.objects.filter(owner_id=owner_id, module__in=modules).annotate(
        latest_rank=Window(RowNumber(), partition_by=F('module'),
                           order_by=['-confirmed_at', '-published_generation', '-id'])).filter(latest_rank=1)
    latest = {row.module: row for row in rows.only('module', 'period', 'as_of_date', 'confirmed_at', 'source_kind')}
    for module in modules:
        row = latest.get(module)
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
    database_bytes = _database_size()
    # The collection profile also loads independent source configuration.
    # Discover it before projecting sources, including on a fresh web process.
    formal_profile = None
    if not include_lanes and getattr(settings, 'ENVIRONMENT', None) == 'formal':
        from pam.jobs.formal_collection_scope import require_collection
        try:
            formal_profile = require_collection(timezone.now())
        except (ValueError, OSError, TypeError, KeyError, RecursionError):
            pass
    evidence={};capture=_collection_evidence.set(evidence)
    try:
        confirmed = _confirmed_collection(formal_profile=formal_profile) if formal_profile else _confirmed_collection()
    finally:_collection_evidence.reset(capture)
    sources, jobs = _sources(), _jobs()
    from .yield_health import read_yield_health
    collectors = dict(jobs=jobs, sources=sources, weighted_yield=read_yield_health())
    profile = evidence.get('profile')
    if formal_profile is not None or profile is not None:
        from .monitor_lineage import lineage
        collectors['lineage'] = lineage(formal_profile=formal_profile, profile=profile, jobs=jobs)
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
        database=state('HEALTHY', database_bytes=database_bytes,
        write_elapsed_ms=None, schema=schema), scheduler=_scheduler(),
        collectors=collectors,
        market_refresh=state('HEALTHY' if day else 'UNKNOWN', None if day else 'NO_ACCEPTED_MARKET_DATA',
            last_success_data_date=day), maintenance=maintenance(), retention_maintenance=_retention_maintenance(),
        storage=storage_health(database_bytes))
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
    return dict(scheduler=_scheduler(),
        runtime_observation=read_runtime_observation(runtime_profile(binding)))
