"""Operational GETs do not reserve the writer or misclassify cursor audit rows."""
from contextlib import closing
from datetime import date, timedelta
import sqlite3
from uuid import UUID

import pytest
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from pam.api.system import system_get
from pam.jobs.models import MaintenanceRecord, SchedulerLease
from .test_system_contracts import system_env, system_browser, market_template, env, data


def request(owner):
    result = RequestFactory().get('/api/v1/system/health/')
    result.user = owner
    result.request_id = 'isolated-system-read'
    return result


def test_cursor_pause_audit_does_not_break_health(system_env, system_browser):
    row = MaintenanceRecord.objects.create(event='TRIAL_CURSOR_PAUSED',
        release_ref='WU042:private-audit-only', occurred_at=timezone.now())
    result = data(system_browser)
    assert result['maintenance']['reason'] == 'NO_MAINTENANCE_RECORD'
    assert 'private-audit-only' not in str(result)
    assert MaintenanceRecord.objects.filter(pk=row.pk).exists()
    assert data(system_browser, 'settings')['software_release']['reason'] == 'NO_RELEASE_RECORD'


def test_cursor_audit_does_not_hide_last_explicit_maintenance(system_env, system_browser):
    now = timezone.now()
    MaintenanceRecord.objects.create(event='RECOVERY', release_ref='real-recovery',
        occurred_at=now - timedelta(minutes=1))
    MaintenanceRecord.objects.create(event='TRIAL_CURSOR_PAUSED', release_ref='WU042:private-audit',
        occurred_at=now)
    result = data(system_browser)['maintenance']
    assert result['event'] == 'RECOVERY' and result['release_ref'] == 'real-recovery'


@pytest.mark.parametrize('component', ('HEALTH', 'SETTINGS'))
def test_operational_read_allows_independent_heartbeat_commit(system_env, component):
    now = timezone.now()
    SchedulerLease.objects.create(pk=1, owner='synthetic-scheduler', generation=7,
        heartbeat_at=now, expires_at=now + timedelta(seconds=30))

    def reader(owner_id):
        assert SchedulerLease.objects.get(pk=1).generation == 7
        # This connection stands in for the independent heartbeat writer while
        # the request is materializing/validating the rest of its metadata.
        with closing(sqlite3.connect(system_env['db'], timeout=0.05, isolation_level=None)) as writer:
            writer.execute('BEGIN IMMEDIATE')
            writer.execute('UPDATE jobs_schedulerlease SET generation=8 WHERE id=1')
            writer.execute('COMMIT')
        return dict(status='HEALTHY')

    response = system_get(reader, component)(request(system_env['owner']))
    assert response.status_code == 200, response.content
    assert SchedulerLease.objects.get(pk=1).generation == 8


@pytest.mark.parametrize('component', ('HEALTH', 'SETTINGS'))
def test_operational_reader_cannot_write_and_restores_connection(system_env, component):
    now = timezone.now()
    SchedulerLease.objects.create(pk=1, owner='synthetic-scheduler', generation=7,
        heartbeat_at=now, expires_at=now + timedelta(seconds=30))

    def reader(owner_id):
        with connection.cursor() as cursor:
            cursor.execute('UPDATE jobs_schedulerlease SET generation=8 WHERE id=1')
        return dict(status='HEALTHY')

    response = system_get(reader, component)(request(system_env['owner']))
    assert response.status_code == 503
    assert SchedulerLease.objects.get(pk=1).generation == 7
    with connection.cursor() as cursor:
        assert cursor.execute('PRAGMA query_only').fetchone() == (0,)
        cursor.execute('UPDATE jobs_schedulerlease SET generation=8 WHERE id=1')
    assert SchedulerLease.objects.get(pk=1).generation == 8


def test_reader_failure_restores_existing_query_only_mode(system_env):
    def reader(owner_id):
        raise ValueError('synthetic invalid evidence')

    with connection.cursor() as cursor:
        cursor.execute('PRAGMA query_only=ON')
    try:
        assert system_get(reader, 'HEALTH')(request(system_env['owner'])).status_code == 503
        with connection.cursor() as cursor:
            assert cursor.execute('PRAGMA query_only').fetchone() == (1,)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA query_only=OFF')


def test_health_reads_ledger_heads_in_a_bounded_query_count(system_env):
    from pam.api.system_health import _sources
    from pam.market.models import MarketSource, SourceRefreshAttempt, SourceRefreshPolicy, SourceValidationRecord

    first = system_env['source']
    def source(identifier, version):
        spec = {**first.spec, 'identifier': identifier, 'version': version}
        return MarketSource.objects.create(identifier=identifier, version=version, spec=spec)

    now = timezone.now()
    second = source(first.identifier, 'v2')
    SourceValidationRecord.objects.create(source=first, recorded_at=now - timedelta(days=1),
        access_success=True, parse_success=True, new_data_date=date(2026, 9, 30))
    policy = SourceRefreshPolicy.objects.get(pk='fund_refresh')
    for number, outcome in ((1, 'NETWORK'), (2, 'OK')):
        SourceRefreshAttempt.objects.create(opportunity_id=UUID(int=number), policy=policy, policy_version=1,
            profile_id='synthetic-v1', profile_version='v1', source_id=first.identifier, host_id='fixture',
            local_date=now.date(), local_hour=number, reserved_at=now, claimed_at=now,
            phase='COMPLETED', outcome=outcome)
    for number, success in ((1, True), (2, False)):
        SourceValidationRecord.objects.create(id=UUID(int=number), source=second, recorded_at=now,
            access_success=True, parse_success=success)

    with CaptureQueriesContext(connection) as few:
        original = _sources()
    for i in range(8):
        source(f'fixture-{i}', 'v1')
    with CaptureQueriesContext(connection) as many:
        expanded = _sources()
    assert len(many) <= len(few) + 1
    assert len(many) <= 15
    matching = [r for r in expanded if r['identifier'] == first.identifier]
    assert matching == [r for r in original if r['identifier'] == first.identifier]
    assert [r['version'] for r in matching] == ['v1', 'v2']
    assert [(r['last_outcome'], r['evidence_scope'], r['last_success_data_date']) for r in matching] == [
        ('OK', 'SOURCE_IDENTIFIER', date(2026, 9, 30)), ('PARSE_FAILED', 'MARKET_SOURCE_REVISION', None)]
    assert matching[1]['validation_record']['record_id'] == str(UUID(int=2))
    assert all(r['enabled'] is False for r in matching)
    assert all(r['enabled'] is None for r in expanded if r['identifier'].startswith('fixture-'))

    other = SourceRefreshPolicy.objects.create(policy_id='fixture-enabled', enabled=True)
    SourceRefreshAttempt.objects.create(policy=other, policy_version=1, profile_id='synthetic-v1',
        profile_version='v1', source_id=first.identifier, host_id='fixture', local_date=now.date(),
        local_hour=1, reserved_at=now - timedelta(days=1))
    shared = [r for r in _sources() if r['identifier'] == first.identifier]
    assert all(r['enabled'] is True for r in shared)
    assert [r['last_outcome'] for r in shared] == ['OK', 'PARSE_FAILED']


def test_confirmation_heads_use_one_query(system_env):
    from pam.api.system_health import _confirmations

    with CaptureQueriesContext(connection) as queries:
        result = _confirmations(system_env['owner'].pk)
    assert len(queries) == 1
    assert list(result) == ['equity', 'bond', 'gold', 'cash']
    assert all(row['reason'] == 'NO_CONFIRMATION_RECORD' for row in result.values())


def test_collection_heads_batched_by_job(system_env, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from pam.api import system_health
    from pam.jobs.models import JobDefinition, JobRun

    now = timezone.now()
    monkeypatch.setattr(system_health, '_collection_profile', lambda: SimpleNamespace(data_root=tmp_path))
    monkeypatch.setattr('pam.config.trial_sources.validate_source_database', lambda profile: {'sources_enabled_at': {}})
    for key in ('fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh'):
        job = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=now, interval_seconds=60)
        JobRun.objects.create(definition=job, scheduled_slot=now, config_version=1, started_at=now,
                              status='FAILED', error_category='SOURCE_FAILED')
        JobRun.objects.create(definition=job, scheduled_slot=now + timedelta(hours=1), config_version=1)
    with CaptureQueriesContext(connection) as queries:
        sources = system_health._confirmed_collection()['sources']
    assert sum('FROM "jobs_jobrun"' in q['sql'] for q in queries) == 1
    assert sum(row['latest_job_status'] == 'FAILED' for row in sources) == 3


def test_product_summary_heads_skip_future_attempts(system_env, monkeypatch):
    from pam.api import fund_product_summary_health as summary

    monkeypatch.setattr(summary.scope, 'require_live_setting', lambda: None)
    at = timezone.now()
    code = next(iter(summary.fee_codes()))
    for day in (-1, 1):
        stamp = at + timedelta(days=day)
        summary.Attempt.objects.create(code=code, local_date=stamp.astimezone(summary.SHANGHAI).date(), claimed_at=stamp)
    with CaptureQueriesContext(connection) as queries:
        result = summary.product_summary_health(at=at, read_progress=False)
    assert result['last_attempt_at'] == at - timedelta(days=1)
    assert len(queries) <= 5
    times = [at + timedelta(days=n) for n in (2, 0, -2)]
    with CaptureQueriesContext(connection) as queries:
        heads = list(summary._summary_evidence(times))
    assert len(queries) == 2
    assert [head[1][code].claimed_at if code in head[1] else None for head in heads] == [
        at + timedelta(days=1), at - timedelta(days=1), None]


def test_lane_heads_and_unresolved_faults_are_batched(system_env, tmp_path):
    from types import SimpleNamespace
    from pam.api.collection_lane_health import read_lanes
    from pam.jobs.models import JobDefinition, JobRun

    at = timezone.now()
    slots = [at - timedelta(hours=n) for n in (3, 2, 1)]
    lanes = {'valuation': 'valuation', 'fund-portfolio': 'fund-portfolio'}
    for key in lanes:
        job = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=slots[0], interval_seconds=3600)
        for slot, status in zip(slots, ('FAILED', 'SUCCEEDED', 'FAILED'), strict=True):
            JobRun.objects.create(definition=job, scheduled_slot=slot, config_version=1, status=status,
                                  started_at=slot, finished_at=slot, error_category='NETWORK' if status == 'FAILED' else '')
    with CaptureQueriesContext(connection) as queries:
        rows = read_lanes(SimpleNamespace(data_root=tmp_path), reports={}, job_lanes=lanes, at=at)
    assert len(rows) == 2
    assert all(row['today']['unresolved']['scheduled_slot'] == slots[-1] for row in rows)
    assert sum('FROM "jobs_jobdefinition"' in q['sql'] for q in queries) == 1
    assert sum('FROM "jobs_jobrun"' in q['sql'] for q in queries) == 3
