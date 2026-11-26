import io
import json
import logging
from uuid import uuid4

import pytest
from django.test import Client
from django.utils import timezone

from pam.core import request_logging
from pam.core.security_audit import audit_event
from tests.account_fixtures import commit_body, post, preview
from tests.api.history_helpers import env, history_api, history_browser, history_env, market_template
from tests.api.test_history_amendments import commit, correction_request, prepared, preview as history_preview
from tests.api.test_managed_accounts import ACCOUNTS, managed, post as managed_post, provision
from tests.cash_fixtures import candidate


@pytest.fixture
def logs():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    loggers = [logging.getLogger(name) for name in ('pam.http', 'pam.audit', 'django')]
    for logger in loggers:
        logger.addHandler(handler)
    try:
        yield stream
    finally:
        for logger in loggers:
            logger.removeHandler(handler)


def events(logs, name):
    return [row for row in map(json.loads, logs.getvalue().splitlines()) if row['event'] == name]


def test_http_error_and_slow_threshold_and_route_redaction(settings, monkeypatch, db, logs):
    assert settings.PAM_HTTP_SLOW_REQUEST_MS == 500
    settings.PAM_HTTP_SLOW_REQUEST_MS = 125
    ticks = iter((0, .124, 1, 1.125, 2, 2.0625, 3, 3.0625))
    monkeypatch.setattr(request_logging, 'monotonic', lambda: next(ticks))
    client = Client()
    assert client.get('/alive/').status_code == 200
    assert logs.getvalue() == ''
    assert client.get('/alive/?token=query-secret').status_code == 200

    identity = uuid4()
    response = client.post(f'/api/v1/history/snapshots/{identity}/?token=query-secret',
                           {'password': 'body-secret', 'amount': '92831.82'}, content_type='application/json',
                           HTTP_COOKIE='sessionid=cookie-secret', HTTP_X_REQUEST_ID='header-secret')
    assert response.status_code == 403
    assert client.get('/unmatched/path-secret/').status_code == 404
    slow, denied, unknown = events(logs, 'http_request')
    assert slow == dict(event='http_request', request_id=slow['request_id'], method='GET', path='/alive/',
                        status=200, elapsed_ms=125, user_role='ANONYMOUS')
    assert denied['request_id'] == response.json()['request_id']
    assert len(denied['request_id']) == 16
    assert denied['path'] == '/api/v1/history/snapshots/<uuid:id>/'
    assert unknown['path'] == '<unresolved>'
    assert not any(secret in logs.getvalue() for secret in ('secret', '92831.82', str(identity)))


def test_login_outcomes_and_logout(owner, browser, csrf, logs):
    credentials = dict(username='owner', password='login-failure-secret')
    assert browser.post('/auth/login/', credentials, content_type='application/json').status_code == 403
    assert browser.post('/auth/login/', credentials, content_type='application/json', HTTP_X_CSRFTOKEN=csrf).status_code == 403
    credentials['password'] = 'Test-only owner passphrase 920!'
    assert browser.post('/auth/login/', credentials, content_type='application/json', HTTP_X_CSRFTOKEN=csrf).status_code == 200
    csrf = browser.cookies['csrftoken'].value
    session = browser.cookies['sessionid'].value
    assert browser.post('/auth/logout/', HTTP_X_CSRFTOKEN=csrf).status_code == 200
    rows = [row for row in map(json.loads, logs.getvalue().splitlines()) if row['event'].startswith('auth_')]
    assert [(row['event'], row['actor_role'], row['outcome'], row['status']) for row in rows] == [
        ('auth_login_failed', 'ANONYMOUS', 'FAILED', 403), ('auth_login_failed', 'ANONYMOUS', 'FAILED', 403),
        ('auth_login_succeeded', 'OWNER', 'SUCCEEDED', 200), ('auth_logout', 'OWNER', 'SUCCEEDED', 200),
    ]
    assert rows[2]['subject_id'] == rows[3]['subject_id'] != str(owner.pk)
    assert not any(secret in logs.getvalue() for secret in ('login-failure-secret', credentials['password'], csrf, session))


def test_audit_schema_rejects_free_text(logs):
    with pytest.raises(TypeError):
        audit_event('auth_logout', actor_role='OWNER', status=200, token='audit-secret')
    with pytest.raises(ValueError, match='Unknown audit event'):
        audit_event('audit-secret', actor_role='OWNER', status=200)
    audit_event('auth_logout', actor_role='audit-secret', subject_id='audit-secret', status=200)
    row, = events(logs, 'auth_logout')
    assert set(row) == {'event', 'timestamp', 'actor_role', 'outcome', 'status'}
    assert row['actor_role'] == 'ANONYMOUS'
    assert 'audit-secret' not in logs.getvalue()


def test_waitress_formatter_omits_message_arguments_and_exception_details():
    failure = ValueError('private exception')
    record = logging.LogRecord('waitress', logging.ERROR, '', 0, 'private path: %s', ('private argument',),
                               (type(failure), failure, None))
    assert json.loads(request_logging.WaitressLogFormatter().format(record)) == {
        'event': 'waitress_transport', 'level': logging.ERROR,
    }


def test_managed_lifecycle_logs_committed_changes_only(managed, logs):
    opened = provision(managed, 'private-audit-username')
    identity = opened['account']['id']
    route = f'{ACCOUNTS}{identity}/'
    reissued = managed_post(managed, route + 'reissue/', {})
    assert reissued.status_code == 200
    assert managed_post(managed, route + 'disable/', {}).status_code == 200
    assert managed_post(managed, route + 'disable/', {}).status_code == 200
    rows = [row for row in map(json.loads, logs.getvalue().splitlines()) if row['event'].startswith('account_')]
    assert [row['event'] for row in rows] == ['account_issued', 'account_reissued', 'account_disabled']
    assert {row['actor_role'] for row in rows} == {'ACCOUNT_ADMIN'}
    assert len({row['subject_id'] for row in rows}) == 1
    assert not any(value in logs.getvalue() for value in
                   ('private-audit-username', opened['token'], reissued.json()['token']))


def test_manual_confirmation_logs_only_first_commit(strategy_browser, logs):
    amount = '71352.90'
    binding = preview(strategy_browser, candidate(amount=amount)).json()['data']
    route = '/api/v1/manual-confirmations/commit/'
    body = commit_body(binding)
    assert post(strategy_browser, route, body, key='private-manual-key').status_code == 201
    assert post(strategy_browser, route, body, key='private-manual-key').status_code == 200
    row, = events(logs, 'manual_commit')
    assert row['status'] == 201 and row['actor_role'] == 'OWNER'
    assert amount not in logs.getvalue() and 'private-manual-key' not in logs.getvalue()


def test_history_correction_logs_only_first_snapshot_commit(history_api, history_browser, logs):
    snapshot = prepared(history_api)
    request = correction_request(history_api, snapshot) | {'reason': 'private-history-reason'}
    body = history_preview(history_browser, 'SNAPSHOT', snapshot.pk, request)
    assert commit(history_browser, 'SNAPSHOT', snapshot.pk, body).status_code == 201
    assert commit(history_browser, 'SNAPSHOT', snapshot.pk, body).status_code == 200
    row, = events(logs, 'history_correction_committed')
    assert row['status'] == 201 and row['actor_role'] == 'OWNER'
    assert 'private-history-reason' not in logs.getvalue()
    assert body['preview']['challenge'] not in logs.getvalue()


@pytest.mark.parametrize('failure', [None, 'handler', 'admission'])
def test_scheduler_terminal_events_include_elapsed_ms(strategy_disk, monkeypatch, failure):
    from pam.jobs import scheduler
    from pam.jobs.health import configure_logging
    from pam.jobs.lease import acquire, release
    from pam.jobs.models import JobDefinition, JobRun

    job = JobDefinition.objects.create(job_key='logging-fixture', handler_key='fixture',
                                       start_at=timezone.now(), interval_seconds=60)
    JobRun.objects.create(definition=job, scheduled_slot=job.start_at, config_version=job.config_version,
                          status='QUEUED')

    def handler(context):
        if failure == 'handler':
            raise OSError('private-job-error')
        return scheduler.JobOutcome(complete=True)

    if failure == 'admission':
        def reject(*args, **kwargs):
            raise scheduler.RunUnavailable('private-job-error')

        monkeypatch.setattr(scheduler, 'begin_run', reject)
    ticks = iter((0, .25))
    monkeypatch.setattr(scheduler, 'monotonic', lambda: next(ticks))
    runtime = scheduler.SchedulerRuntime(handlers={'fixture': handler})
    stream = io.StringIO()
    runtime.logger = configure_logging(stream=stream)
    runtime.token = acquire('logging-fixture')
    try:
        runtime._execute_pending(job.pk)
    finally:
        release(runtime.token)
    row = json.loads(stream.getvalue().splitlines()[-1])
    assert row['event'] == ('job_failed' if failure else 'job_finished')
    assert type(row['elapsed_ms']) is int and row['elapsed_ms'] == 250
    assert 'private-job-error' not in stream.getvalue()
