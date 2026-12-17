from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils.timezone import now

from pam.authentication import managed_accounts as managed
from pam.jobs import collection_diagnostics as diag
from pam.jobs.models import JobAttempt, JobBatch, JobDefinition, JobRun

PATH = '/api/v1/system/monitor/runs/'
QUERY = '?job_key=calendar-refresh'


@pytest.fixture
def monitor(strategy_browser, monkeypatch, tmp_path):
    monkeypatch.setattr(managed, 'enabled', lambda: True)
    monkeypatch.setattr(managed, 'role_for', lambda user: managed.ACCOUNT_ADMIN)
    monkeypatch.setenv('PAM_DATA_ROOT', str(tmp_path))
    slot = now() - timedelta(minutes=5)
    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                       start_at=slot, interval_seconds=3600)
    run = JobRun.objects.create(definition=job, scheduled_slot=slot, config_version=3, status='SUCCEEDED',
        attempt=2, started_at=slot + timedelta(seconds=15), finished_at=slot + timedelta(seconds=25),
        owner='private-host', version_bindings={'secret': 4}, result={'url': 'https://private-host'})
    for number, offset, status in ((1, 1, 'FAILED'), (2, 15, 'SUCCEEDED')):
        JobAttempt.objects.create(run=run, number=number, owner='private-host', fencing_generation=number,
            status=status, started_at=slot + timedelta(seconds=offset), finished_at=slot + timedelta(seconds=offset+10))
    return strategy_browser, run


def test_trace(monitor, tmp_path):
    from types import SimpleNamespace
    from django.test import RequestFactory
    from pam.api.system_monitor import run_detail
    client, run = monitor
    JobBatch.objects.create(run=run, batch_key='owner:private-host', checkpoint={'secret': 1},
                            result={'secret': 2}, committed_at=run.finished_at)
    JobRun.objects.create(definition=run.definition, scheduled_slot=run.scheduled_slot-timedelta(days=2),
                          config_version=1, status='SUCCEEDED')
    for attempt in (1, 2, 3):
        with diag.collection_trace(tmp_path, 'calendar', run.scheduled_slot, run.pk, attempt):
            diag.record('parse', 'START')
            diag.record('parse', 'OK')
    with diag.collection_trace(tmp_path, 'calendar', run.scheduled_slot, run.pk, 2):
        for state in ('START', 'START', 'FAILED'):
            diag.record('persist', state)
    path = PATH + str(run.pk) + '/'
    response = client.get(path)
    assert response.status_code == 200
    assert 'Cookie' in response['Vary'] and response['Cache-Control'] == 'private, no-store'
    for forbidden in (b'private-host', b'secret', b'batch_key', b'owner', b'account_id', b'https://', b'checkpoint'):
        assert forbidden not in response.content
    data = response.json()['data']
    assert data['diagnostic_status'] == 'OK'
    assert data['run']['duration_ms'] == 24000
    assert data['facets']['version'] == dict(config_version=3, previous_config_version=1, bindings_changed=True)
    assert len(data['attempts']) == 2 and len(data['spans']) == 5
    assert sum(s['duration_ms'] is not None for s in data['spans']) == 2
    assert all(s['finished_at'] is None for s in data['spans'] if s['state'] == 'START')
    assert not data['complete'] and not data['truncated']
    assert data['milestones'] == [{'committed_at': run.finished_at.isoformat()}]
    cached = client.get(path, HTTP_IF_NONE_MATCH=response['ETag'])
    assert cached.status_code == 304 and not cached.content and cached['ETag'] == response['ETag']
    request = RequestFactory().get(path, HTTP_IF_NONE_MATCH=response['ETag'])
    request.user = SimpleNamespace(pk=98765)
    request.request_id = 'test'
    other = run_detail(request, run.pk)
    assert other.status_code == 200 and other['ETag'] != response['ETag']
    active = JobRun.objects.create(definition=run.definition, scheduled_slot=run.scheduled_slot+timedelta(minutes=1),
                                   config_version=3, status='RUNNING')
    live = client.get(PATH + str(active.pk) + '/', HTTP_IF_NONE_MATCH=response['ETag'])
    assert live.status_code == 200 and 'ETag' not in live


def test_pages_and_roles(monitor, monkeypatch):
    client, run = monitor
    earlier = JobRun.objects.create(definition=run.definition, scheduled_slot=run.scheduled_slot-timedelta(days=2),
                                    config_version=1, status='FAILED')
    assert len(client.get(PATH + QUERY).json()['data']['runs']) == 1
    page = PATH + QUERY + '&window=7d&limit=1'
    first = client.get(page).json()['data']
    second = client.get(
        PATH, {'job_key': 'calendar-refresh', 'window': '7d', 'cursor': first['next_cursor']})
    assert second.json()['data']['runs'][0]['run_id'] == str(earlier.pk)
    for suffix in ('', '?job_key=unknown', QUERY+'&window=2d', QUERY+'&limit=51', QUERY+'&limit=0',
                   QUERY+'&cursor=bad', QUERY+'&job_key=calendar-refresh', QUERY+'&owner=1'):
        assert client.get(PATH + suffix).status_code == 400
    assert client.get(PATH + str(uuid4()) + '/').status_code == 404
    monkeypatch.setattr(managed, 'role_for', lambda user: managed.INVESTOR)
    for path in (page, PATH + str(run.pk) + '/'):
        assert client.get(path).status_code == 403


def test_bound_and_missing(monitor, tmp_path):
    client, run = monitor
    path = PATH + str(run.pk) + '/'
    missing = client.get(path).json()['data']
    assert not missing['complete'] and missing['diagnostic_status'] == 'MISSING'
    for lane, key, slot in [('calendar', uuid4(), run.scheduled_slot), ('fund-nav', run.pk, run.scheduled_slot),
                            ('calendar', run.pk, run.scheduled_slot + timedelta(minutes=1))]:
        with diag.collection_trace(tmp_path, lane, slot, key, 1):
            diag.record('persist', 'FAILED')
    assert not client.get(path).json()['data']['spans']
    with diag.collection_trace(tmp_path, 'calendar', run.scheduled_slot, run.pk, 1):
        for _ in range(201):
            diag.record('validate', 'START')
    data = client.get(path).json()['data']
    assert data['diagnostic_status'] == 'TRUNCATED'
    assert data['truncated'] and len(data['spans']) == 200
    assert all(span['finished_at'] is None for span in data['spans'])


def test_diagnostic_fields_and_corrupt_evidence(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from pam.api.monitor_trace import project_events

    run = SimpleNamespace(pk=uuid4(), scheduled_slot=now(), definition=SimpleNamespace(job_key='calendar-refresh'))
    monkeypatch.delenv('PAM_DATA_ROOT', raising=False)
    assert project_events(run, {1})[-1] == 'DISABLED'
    monkeypatch.setenv('PAM_DATA_ROOT', str(tmp_path))
    with diag.collection_trace(tmp_path, 'calendar', run.scheduled_slot, run.pk, 1):
        with diag.request_item('sse'):
            diag.record('headers', 'START')
            diag.record('headers', 'FAILED', code='HTTP_LIMIT', http_status=429)
        diag.source_result('sse', 'validate', 'FAILED', 'CALENDAR_FORMAT_INVALID')
        diag.source_result('123456789', 'update', 'FAILED', 'https://private/path')
    rows, complete, truncated, status = project_events(run, {1})
    assert status == 'OK' and not complete and not truncated
    by_phase = {r['phase']: r for r in rows}
    assert by_phase['headers']['code'] == 'HTTP_LIMIT' and by_phase['headers']['http_status'] == 429
    assert by_phase['headers']['item'] == 'sse'
    assert by_phase['validate']['reason'] == 'CALENDAR_FORMAT_INVALID'
    assert 'private' not in str(rows) and '123456789' not in str(rows)
    file = next(tmp_path.rglob('*failures.jsonl'))
    with file.open('ab') as stream:
        stream.write(b'{invalid}\n')
    assert project_events(run, {1})[-1] == 'UNREADABLE'
    with file.open('ab') as stream:
        stream.write(b'partial')
    assert project_events(run, {1})[-1] == 'TRUNCATED'
    run.status, run.error_category = 'FAILED', 'WORKER_LAUNCH'
    run.checkpoint = {'last_error_summary': 'account 123456789 amount 456.78'}
    assert diag.safe_job_summary(run) == 'WORKER_LAUNCH'
    assert diag.safe_category('ACCOUNT_123456789') == 'UNCLASSIFIED'
    assert not diag.SOURCE_REASONS.fullmatch('CALENDAR_TOKEN_PRIVATE')
