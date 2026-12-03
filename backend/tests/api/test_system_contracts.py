"""WU027 uses synthetic persisted evidence, never live sources or maintenance jobs."""
from datetime import date, timedelta
from time import time
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, OperationalError
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from tests.history.helpers import market_template, env, confirmations, history_env, snapshot, cash, historical_run
from tests.collector.test_retention_foundation import add
from pam.jobs.models import (JobDefinition, JobRun, JobBatch, SchedulerLease,
    SchedulerHeartbeat, MaintenanceRecord, SystemSetting)

ROUTES = ('health', 'settings')


@pytest.fixture
def system_env(env, settings, monkeypatch):
    import socket
    def forbidden(*a, **k):
        pytest.fail('WU027 must not perform network IO')
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    settings.ALLOWED_HOSTS = ['testserver', 'localhost']
    owner = get_user_model().objects.create(username='owner')
    return dict(env, owner=owner)


@pytest.fixture
def system_browser(system_env):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(system_env['owner'])
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    browser.get('/auth/csrf/')
    return browser


def url(route):
    return '/api/v1/system/' + route + '/'


def data(browser, route='health'):
    response = browser.get(url(route))
    assert response.status_code == 200, response.content
    assert response['Cache-Control'] == 'no-store'
    body = response.json()
    assert body['schema_version'] == 'system-read-v1' and body['request_id']
    return body['data']


def job(key='fund-nav-refresh', **fields):
    return JobDefinition.objects.create(job_key=key, handler_key=key,
        start_at=timezone.now(), interval_seconds=3600, **fields)


def run(definition, **fields):
    return JobRun.objects.create(definition=definition, scheduled_slot=timezone.now(),
        config_version=definition.config_version, **fields)


def assert_error(response, status, code):
    assert response.status_code == status, response.content
    assert response['Cache-Control'] == 'no-store'
    if response.content:
        body = response.json()
        assert set(body) == {'code', 'message', 'field_errors', 'request_id'}
        assert body['code'] == code and body['request_id']


@pytest.mark.parametrize('route', ROUTES)
def test_anonymous_owner_and_expired_session(system_env, system_browser, route):
    assert_error(Client().get(url(route)), 403, 'AUTH_REQUIRED')
    session = system_browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time() - 999999
    session.save()
    assert_error(system_browser.get(url(route)), 403, 'SESSION_EXPIRED')
    other = get_user_model().objects.create(username='other')
    browser = Client()
    browser.force_login(other)
    assert_error(browser.get(url(route)), 403, 'OWNER_REQUIRED')


@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('method', ['post', 'put', 'patch', 'delete', 'head', 'options'])
def test_only_get(system_env, system_browser, route, method):
    response = getattr(system_browser, method)(url(route),
        HTTP_X_CSRFTOKEN=system_browser.cookies['csrftoken'].value)
    assert_error(response, 405, 'METHOD_NOT_ALLOWED')
    assert response['Allow'] == 'GET'


@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('query', ['x=1', 'x=1&x=2', 'url=https://example.invalid', 'limit=1'])
def test_no_selectors(system_env, system_browser, route, query):
    assert_error(system_browser.get(url(route) + '?' + query), 400, 'INVALID_REQUEST')


def test_missing_evidence_and_backup_provider(system_env, system_browser):
    body = data(system_browser)
    assert set(body) == {'runtime_observation', 'database', 'scheduler', 'collectors', 'market_refresh',
        'account_confirmations', 'snapshot', 'backup_restore', 'maintenance',
        'retention_maintenance', 'storage'}
    assert body['database']['status'] == 'HEALTHY'
    assert body['scheduler']['status'] == 'UNKNOWN'
    assert body['snapshot']['reason'] == 'NO_SNAPSHOT_RECORD'
    assert body['maintenance']['reason'] == 'NO_MAINTENANCE_RECORD'
    assert body['backup_restore'] == dict(provider_status='UNKNOWN',
        provider_reason='NO_BACKUP_RECORD', last_backup=None, restore_test=None)
    assert all(row['status'] == 'UNKNOWN' and row['confirmation_id'] is None
        for row in body['account_confirmations'].values())
    assert body['market_refresh']['last_success_data_date'] is None


def test_backup_health_uses_real_owner_records_without_claiming_independent_copy(system_env, system_browser):
    from pam.backup.models import BackupRecord, RestoreTestRecord

    owner = system_env['owner']
    backup = BackupRecord.objects.create(owner=owner, status='READY', copy_scope='LOCAL_ONLY',
        package_name='not-exposed', manifest_sha256='a' * 64, finished_at=timezone.now())
    RestoreTestRecord.objects.create(backup=backup, owner=owner, status='PASS',
        finished_at=timezone.now())
    result = data(system_browser)['backup_restore']
    assert result['provider_status'] == 'PARTIAL'
    assert result['provider_reason'] == 'INDEPENDENT_COPY_NOT_DELIVERED'
    assert result['last_backup']['status'] == 'READY'
    assert result['restore_test']['status'] == 'PASS'
    assert result['last_backup']['copy_scope'] == 'LOCAL_ONLY'
    assert 'not-exposed' not in str(result)
    other = get_user_model().objects.create(username='other')
    BackupRecord.objects.create(owner=other, status='FAILED', error_category='PRIVATE_FAILURE')
    from pam.backup.health import backup_health
    result = backup_health(owner.pk)
    assert 'PRIVATE_FAILURE' not in str(result)


@pytest.mark.parametrize('kind,status,reason', [
    ('fresh', 'HEALTHY', None), ('stale', 'DEGRADED', 'HEARTBEAT_EXPIRED'),
    ('generation', 'DEGRADED', 'HEARTBEAT_MISMATCH'),
    ('owner', 'DEGRADED', 'HEARTBEAT_MISMATCH'),
    ('expired', 'DEGRADED', 'LEASE_EXPIRED'),
    ('missing', 'UNKNOWN', 'NO_HEARTBEAT')])
def test_scheduler_evidence(system_env, system_browser, kind, status, reason):
    now = timezone.now()
    lease = SchedulerLease.objects.create(owner='private-process-123', generation=2,
        expires_at=now + timedelta(seconds=-1 if kind == 'expired' else 60))
    if kind != 'missing':
        SchedulerHeartbeat.objects.create(lease=lease, owner='wrong' if kind == 'owner' else lease.owner,
            generation=1 if kind == 'generation' else 2,
            observed_at=now - timedelta(seconds=40 if kind == 'stale' else 0))
    assert Client().get('/alive/').json() == {'status': 'alive'}
    result = data(system_browser)['scheduler']
    assert (result['status'], result['reason']) == (status, reason)
    assert result['generation'] == 2 and result['heartbeat_deadline_seconds'] == 15
    assert 'private-process' not in str(result)


@pytest.mark.parametrize('route', ROUTES)
def test_safe_persistence_failure(system_env, system_browser, monkeypatch, route):
    def fail(*a, **k):
        raise OperationalError('password secret D:/private/body SELECT source')
    monkeypatch.setattr('pam.api.system.read_' + ('health' if route == 'health' else 'settings'), fail)
    assert_error(system_browser.get(url(route)), 503, 'SYSTEM_' + route.upper() + '_UNAVAILABLE')


@pytest.mark.parametrize('failure', ['SOURCE_PERMISSION', 'SOURCE_SCHEMA', 'SOURCE_CONFLICT',
    'SOURCE_TIMEOUT', 'SOURCE_HTTP', 'SOURCE_HTTP_429', 'SOURCE_ADAPTER_REJECTED', 'SOURCE_FAILED'])
def test_collector_job_preserves_category(system_env, system_browser, failure):
    definition = job()
    initial = data(system_browser)['collectors']['jobs'][0]
    assert initial['status'] == 'UNKNOWN' and initial['reason'] == 'NEVER_RUN'
    attempt = run(definition, status='FAILED', error_category=failure, started_at=timezone.now())
    result = data(system_browser)['collectors']['jobs'][0]
    assert result['status'] == 'FAILED' and result['error_category'] == failure
    assert result['last_attempt_at'] == attempt.started_at.isoformat()
    assert 'error_summary' not in result


@pytest.mark.parametrize('text, expected', [
    (r'''HTTP 502 reading "C:\Private Folder\cache.pdf" password="test only secret"''',
     'HTTP 502 reading [redacted] [redacted]'),
    ('HTTP 503 from https://user:secret@example.invalid/api?access_token=test-secret',
     'HTTP 503 from [redacted]'),
    ('Could not read /srv/private files/notice.pdf', 'Could not read [redacted]'),
    ('Could not read %2Fsrv%2Fprivate%20files%2Fnotice.pdf', 'Could not read [redacted]'),
    (r'Could not read \\server\private folder\notice.pdf', 'Could not read [redacted]'),
    ('Request timed out\nTraceback (most recent call last):\n  File "/srv/private.py", line 1',
     'Request timed out'),
    ('Traceback (most recent call last):\n  File "/srv/private.py", line 1\nValueError: secret', None),
    ('Authorization: Bearer test-secret', None),
    ('HTTP 429 --api-key test-secret', 'HTTP 429 [redacted]'),
    ('公告' * 100, '公告' * 80),
])
def test_sanitizes_troubleshooting_text(text, expected):
    from pam.jobs.error_summary import sanitize_error_summary

    assert sanitize_error_summary(text) == expected


def test_failed_run_persists_and_exposes_only_safe_summary(system_env, system_browser):
    import httpx
    from pam.jobs.lease import acquire
    from pam.jobs.scheduler import BatchResult, begin_run, commit_batch, finish_run

    definition = job(max_attempts=2)
    slot = timezone.now()
    lease = acquire('test-scheduler', ttl_seconds=120)
    context = begin_run(definition.pk, slot, lease)
    commit_batch(context, 'test-checkpoint', {'cursor': 'part-1'}, BatchResult)
    request = httpx.Request('GET', 'https://user:secret@example.invalid/?token=test-secret')
    error = httpx.HTTPStatusError('HTTP 503 at /srv/private.pdf\npassword=test-secret', request=request,
                                  response=httpx.Response(503, request=request))
    finish_run(context, succeeded=False, error_category='SOURCE_HTTP', error=error)

    saved = JobRun.objects.get(pk=context.ref.run_id)
    assert saved.checkpoint == {'cursor': 'part-1', 'last_error_summary': 'HTTP 503'}
    assert data(system_browser)['collectors']['jobs'][0]['error_summary'] == 'HTTP 503'

    retry = begin_run(definition.pk, slot, lease)
    assert retry.checkpoint == {'cursor': 'part-1'}
    finish_run(retry, succeeded=True)
    assert 'error_summary' not in data(system_browser)['collectors']['jobs'][0]


def test_retention_protection_category_is_expanded_for_monitor(system_env, system_browser):
    from pam.jobs.market_retention import INCOMPLETE_PROTECTION_CATEGORY, INCOMPLETE_PROTECTION_REASON

    run(job('market-data-retention'), status='FAILED', error_category=INCOMPLETE_PROTECTION_CATEGORY,
        started_at=timezone.now())
    result = data(system_browser)
    assert result['collectors']['jobs'][0]['error_category'] == INCOMPLETE_PROTECTION_REASON
    maintenance = result['retention_maintenance']
    assert maintenance['reason'] == INCOMPLETE_PROTECTION_REASON
    assert maintenance['last_run']['error_category'] == maintenance['last_run']['failure_reason'] == INCOMPLETE_PROTECTION_REASON


def test_http_success_keeps_old_accepted_nav_date(system_env, system_browser):
    old = date(2026, 9, 30)
    add(system_env, old)
    definition = job(last_success_data_date=old)
    attempt = run(definition, status='SUCCEEDED', started_at=timezone.now(),
        finished_at=timezone.now(), last_success_data_date=old)
    result = data(system_browser)
    assert result['market_refresh']['last_success_data_date'] == old.isoformat()
    collector = result['collectors']['jobs'][0]
    assert collector['last_success_data_date'] == old.isoformat()
    assert collector['last_attempt_at'] == attempt.started_at.isoformat()
    source = result['collectors']['sources'][0]
    assert source['schema_validation_status'] == 'NOT_VALIDATED'
    assert source['last_success_data_date'] == old.isoformat()
    assert source['status'] == 'UNKNOWN'  # a retained observation is not an attempt


def test_module_confirmation_dates_are_independent(system_env, system_browser):
    first = confirmations(system_env, day=date(2026, 9, 30), when=timezone.now())
    before = data(system_browser)['account_confirmations']
    newer = confirmations(system_env, day=date(2026, 10, 31), when=timezone.now(), modules=('equity',))[0]
    after = data(system_browser)['account_confirmations']
    assert after['equity']['confirmation_id'] == str(newer.pk)
    for module in ('bond', 'gold', 'cash'):
        assert after[module] == before[module]
    assert len(first) == 4


@pytest.mark.parametrize('complete', [False, True])
def test_snapshot_coverage_and_exact_bindings(history_env, complete):
    from pam.api.system_health import read_system_health
    if complete:
        cash(history_env)
        historical_run(history_env)
    row = snapshot(history_env).snapshot
    result = read_system_health(history_env['owner'].pk)['snapshot']
    assert result['snapshot_id'] == str(row.pk)
    assert result['coverage_status'] == row.coverage_status
    assert result['status'] == ('HEALTHY' if row.coverage_status == 'COMPLETE' else 'PARTIAL')
    assert result['strategy_version_id'] == str(row.strategy_version_id)
    assert result['valuation_run_id'] == (str(row.valuation_run_id) if row.valuation_run_id else None)


def test_only_explicit_maintenance_and_release(system_env, system_browser):
    release = MaintenanceRecord.objects.create(event='RELEASE', release_ref='release-v1', occurred_at=timezone.now())
    latest = MaintenanceRecord.objects.create(event='MANUAL_MAINTENANCE', release_ref='maintenance-v2',
        occurred_at=timezone.now())
    assert data(system_browser)['maintenance']['occurred_at'] == latest.occurred_at.isoformat()
    assert data(system_browser, 'settings')['software_release']['release_ref'] == release.release_ref


@pytest.mark.parametrize(('contents', 'expected'), [
    (b'v1.0.0\n', 'v1.0.0'),
    (b'v12.3.45', 'v12.3.45'),
    (None, None),
    (b'v1.0.0-beta\n', None),
    (b'v1.0.0\nv2.0.0\n', None),
    (b'\xff', None),
])
def test_read_app_version(tmp_path, monkeypatch, contents, expected):
    from pam.api import system_health

    version_file = tmp_path / 'VERSION'
    monkeypatch.setattr(system_health, '_VERSION_FILE', version_file)
    if contents is not None:
        version_file.write_bytes(contents)
    assert system_health._read_app_version() == expected


def test_software_release_version_is_independent_of_release_record(system_env, system_browser, tmp_path, monkeypatch):
    from pam.api import system_health

    version_file = tmp_path / 'VERSION'
    monkeypatch.setattr(system_health, '_VERSION_FILE', version_file)
    assert data(system_browser, 'settings')['software_release']['app_version'] is None
    version_file.write_text('v2.3.4\n', encoding='utf-8')
    assert data(system_browser, 'settings')['software_release'] == {
        'status': 'UNKNOWN', 'reason': 'NO_RELEASE_RECORD', 'event': None, 'release_ref': None,
        'occurred_at': None, 'app_version': 'v2.3.4',
    }
    release = MaintenanceRecord.objects.create(event='RELEASE', release_ref='be23a921', occurred_at=timezone.now())
    assert data(system_browser, 'settings')['software_release'] == {
        'status': 'HEALTHY', 'reason': None, 'event': 'RELEASE', 'release_ref': release.release_ref,
        'occurred_at': release.occurred_at.isoformat(), 'app_version': 'v2.3.4',
    }
    assert 'app_version' not in data(system_browser)['maintenance']


@pytest.mark.parametrize('route', ROUTES)
def test_reads_have_no_business_writes(system_env, system_browser, route):
    with CaptureQueriesContext(connection) as queries:
        data(system_browser, route)
    mutations = [q['sql'] for q in queries if q['sql'].lstrip().upper().startswith(('INSERT ', 'UPDATE ', 'DELETE '))
        and 'django_session' not in q['sql']]
    assert mutations == []


def test_system_state_never_changes_financial_publication(asset_publication, asset_browser):
    from pam.calculation.models import ValuationRun, RiskAssessment
    before = list(ValuationRun.objects.values()), list(RiskAssessment.objects.values())
    definition = job('market-data-retention')
    run(definition, status='FAILED', error_category='RETENTION_PENDING_PRUNE')
    MaintenanceRecord.objects.create(event='MANUAL_MAINTENANCE', release_ref='failed-maintenance',
        occurred_at=timezone.now())
    data(asset_browser)
    assert (list(ValuationRun.objects.values()), list(RiskAssessment.objects.values())) == before


def test_database_schema_migration_summary_is_safe(system_env, system_browser):
    from pam.market.models import MarketState
    result = data(system_browser)['database']
    assert result['schema']['status'] == 'HEALTHY'
    assert result['schema']['application_schema_version'] == 1
    MarketState.objects.filter(pk=1).update(migration_complete=False)
    result = data(system_browser)['database']
    assert result['schema']['status'] == 'DEGRADED'
    assert result['schema']['reason'] == 'MARKET_MIGRATION_INCOMPLETE'


@pytest.mark.parametrize('route', ROUTES)
def test_view_owner_database_failure_is_sanitized(system_env, system_browser, monkeypatch, route):
    def fail(*a, **k):
        raise OperationalError('SENSITIVE_DATABASE_DIAGNOSTICS')
    monkeypatch.setattr('pam.api.system.is_owner', fail)
    response = system_browser.get(url(route))
    assert_error(response, 503, 'SYSTEM_' + route.upper() + '_UNAVAILABLE')
    assert b'SENSITIVE' not in response.content


def test_invalid_maintenance_event_is_not_claimed_healthy(system_env, system_browser):
    MaintenanceRecord.objects.create(event='FAILED', release_ref='synthetic-failure', occurred_at=timezone.now())
    assert_error(system_browser.get(url('health')), 503, 'SYSTEM_HEALTH_UNAVAILABLE')


def test_queued_slot_does_not_hide_latest_actual_collector_attempt(system_env, system_browser):
    definition = job()
    attempted = timezone.now() - timedelta(days=1)
    run(definition, status='FAILED', started_at=attempted, error_category='SOURCE_TIMEOUT',
        checkpoint={'last_error_summary': 'Request timed out'})
    run(definition, status='QUEUED')
    result = data(system_browser)['collectors']['jobs'][0]
    assert result['last_attempt_at'] == attempted.isoformat()
    assert result['last_outcome'] == 'FAILED' and result['error_category'] == 'SOURCE_TIMEOUT'
    assert result['error_summary'] == 'Request timed out'
