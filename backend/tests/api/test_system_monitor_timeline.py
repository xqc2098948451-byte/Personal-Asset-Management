from datetime import datetime, timedelta, timezone

import pytest

from pam.api import monitor_timeline as timeline
from pam.authentication import managed_accounts as managed
from pam.jobs.models import JobAttempt, JobDefinition, JobRun, MaintenanceRecord
from pam.market.models import SourceRefreshAttempt, SourceRefreshPolicy

PATH = '/api/v1/system/monitor/timeline/'
END = datetime(2026, 10, 1, tzinfo=timezone.utc)
AT = END - timedelta(minutes=5)


@pytest.fixture
def admin(strategy_browser, monkeypatch):
    monkeypatch.setattr(managed, 'enabled', lambda: True)
    monkeypatch.setattr(managed, 'role_for', lambda user: managed.ACCOUNT_ADMIN)
    monkeypatch.setattr(timeline, 'now', lambda: END + timedelta(seconds=43))
    return strategy_browser


def test_buckets_and_privacy(admin, monkeypatch):
    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                       start_at=AT, interval_seconds=3600)
    for i in range(23):
        at = AT + timedelta(seconds=i)
        run = JobRun.objects.create(definition=job, scheduled_slot=at, config_version=1,
            status='FAILED' if i == 0 else 'SKIPPED' if i == 1 else 'SUCCEEDED',
            finished_at=END if i == 22 else at, coalesced_slots=2, result={'private-host': 1})
        JobAttempt.objects.create(run=run, number=2 if not i else 1, owner='private-host',
            fencing_generation=1, started_at=at-timedelta(seconds=i-1), finished_at=END if i == 22 else at)
    for event in (*timeline.EVENTS, 'RECOVERY', 'private-host'):
        MaintenanceRecord.objects.create(event=event, occurred_at=AT, release_ref='private-host')
    response = admin.get(PATH)
    assert response.status_code == 200
    assert 'Cookie' in response['Vary'] and response['Cache-Control'] == 'private, no-store'
    assert not any(key in response.content for key in (b'private-host', b'account_id', b'release_ref', b'owner'))
    data = response.json()['data']
    assert len(data['buckets']) == 288 and data['bucket_seconds'] == 300
    assert data['buckets'][-1] == dict(at=AT.isoformat(), succeeded=20, failed=1, skipped=1,
        coalesced_slots=44, retries=1, n=20, small_sample=False, p50_ms=10000, p95_ms=19000)
    assert data['segments'] == [dict(index=287, entity='job:calendar-refresh', status='FAILED')]
    assert len(data['annotations']) == 3 and not data['truncated']
    assert admin.get(PATH, HTTP_IF_NONE_MATCH=response['ETag']).status_code == 304
    monkeypatch.setattr(timeline, 'ROW_CAP', 2)
    limited = admin.get(PATH, HTTP_IF_NONE_MATCH=response['ETag']).json()['data']
    assert limited['truncated'] and limited['buckets'][-1]['small_sample']


def test_source_and_empty_history(admin):
    policy = SourceRefreshPolicy.objects.create(policy_id='private')
    for i, source in enumerate(('SOURCE05', 'private')):
        SourceRefreshAttempt.objects.create(policy=policy, policy_version=1, source_id=source,
            local_date=AT.date(), local_hour=i, reserved_at=AT, claimed_at=AT,
            completed_at=AT+timedelta(seconds=1), phase='COMPLETED', outcome='OK', host_id='private')
    data = admin.get(PATH, {'window': '7d', 'entity_type': 'source', 'end': END.isoformat()}).json()['data']
    assert len(data['buckets']) == 336 and data['bucket_seconds'] == 1800
    assert data['segments'] == [dict(index=335, entity='source:SOURCE05', status='SUCCEEDED')]
    assert data['buckets'][-1]['p95_ms'] == 1000 and data['buckets'][-1]['small_sample']
    for kind in ('runtime', 'backup', 'job'):
        empty = admin.get(PATH, {'entity_type': kind}).json()['data']
        assert not empty['segments'] and all(row['p50_ms'] is None for row in empty['buckets'])


def test_reject(admin, monkeypatch):
    for query in ('window=1h', 'window=24h&window=7d', 'entity_type=account', 'entity_id=foo',
                  'entity_type=job&entity_id=SOURCE05', 'entity_type=source&entity_id=private',
                  'end=2026-09-30T10:01:00Z', 'end=2026-09-30T10:00:00', 'end=2026-10-02T00:00:00Z',
                  'end=2026-09-30T10:00:00%2B08:00', 'account_id=1'):
        assert admin.get(PATH + '?' + query).status_code == 400
    monkeypatch.setattr(managed, 'role_for', lambda user: managed.INVESTOR)
    assert admin.get(PATH).status_code == 403


def test_intraday_result_and_aligned_end(admin, monkeypatch):
    from uuid import uuid4
    from pam.market.intraday_reference_contracts import request_url, source_spec
    from pam.market.models import IntradayReferenceAttempt, IntradayReferenceResult

    at = datetime(2026, 11, 10, 15, tzinfo=timezone.utc)
    monkeypatch.setattr(timeline, 'now', lambda: at + timedelta(hours=1))
    attempt = IntradayReferenceAttempt.objects.create(feed_key='SP500', slot_at=at, claimed_at=at,
        token=uuid4(), host=source_spec('SP500').host, request_url=request_url('SP500'))
    IntradayReferenceResult.objects.create(attempt=attempt, status='FAILED', reason='INTRADAY_NETWORK_FAILED',
                                           completed_at=at + timedelta(seconds=1))
    query = dict(entity_type='source', entity_id='SP500', end=at.isoformat())
    assert not admin.get(PATH, query).json()['data']['segments']
    query['end'] = (at + timedelta(minutes=5)).isoformat()
    response = admin.get(PATH, query)
    assert b'https://' not in response.content and b'INTRADAY_NETWORK_FAILED' not in response.content
    data = response.json()['data']
    assert data['segments'] == [dict(index=287, entity='source:SP500', status='FAILED')]
    assert data['buckets'][-1]['p50_ms'] == 1000


def test_optional_history_never_backfilled(admin, settings, tmp_path):
    import json

    settings.ENVIRONMENT = 'formal'
    settings.PAM_FORMAL_OPERATIONS_ROOT = str(tmp_path)
    day = tmp_path / 'runtime-history' / AT.date().isoformat()
    day.mkdir(mode=0o700, parents=True)
    day.parent.chmod(0o700)
    path = day / '23.json'
    path.write_text(json.dumps([dict(sampled_at=AT.isoformat(), units={}, disk_free_bytes=1, disk_total_bytes=3,
                                    memory_available_bytes=True, memory_total_bytes=2, origin='private')]))
    path.chmod(0o600)
    event = dict(kind='daily', status='VERIFIED', scheduled_for=AT.isoformat(), started_at=AT.isoformat(),
                 finished_at=AT.isoformat())
    path = tmp_path / 'formal-backup-history.json'
    path.write_text(json.dumps([event, event]))
    path.chmod(0o600)
    response = admin.get(PATH, {'window': '7d'})
    assert response.status_code == 200 and b'private' not in response.content
    data = response.json()['data']
    assert data['backup_events'] == [event]
    point, = data['runtime']
    assert point['disk_usage_pct'] == '66.67' and point['memory_usage_pct'] is None
    assert not admin.get(PATH, {'entity_type': 'backup', 'entity_id': 'restore'}).json()['data']['backup_events']
    path.write_bytes(b'[')
    assert admin.get(PATH).json()['data']['backup_events'] == []


def test_split_metrics_recovery_and_services(admin, monkeypatch):
    from pam.market.models import SourceRefreshState

    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                       start_at=AT, interval_seconds=3600)
    for i, status in enumerate(('FAILED', 'SUCCEEDED')):
        at = AT + timedelta(seconds=i)
        run = JobRun.objects.create(definition=job, scheduled_slot=at, config_version=1, status=status, finished_at=at)
        JobAttempt.objects.create(run=run, number=1, owner='private', fencing_generation=1,
                                  started_at=at-timedelta(seconds=2), finished_at=at)
    policy = SourceRefreshPolicy.objects.create(policy_id='private')
    SourceRefreshAttempt.objects.create(policy=policy, policy_version=1, source_id='SOURCE06_REFERENCE_123456',
        local_date=AT.date(), local_hour=1, reserved_at=AT, claimed_at=AT,
        completed_at=AT+timedelta(seconds=1), phase='COMPLETED', outcome='OK', host_id='private')
    for key in ('fmsa_sync', 'email_alerts', *timeline.EXTRA):
        SourceRefreshState.objects.create(key='source:' + key, scope='source', identifier=key,
            payload=dict(last_attempt=AT.isoformat(), error='OK', host='private'))
    response = admin.get(PATH, {'v': '2'})
    assert response.json()['schema_version'] == 'system-monitor-v2' and b'private' not in response.content
    data = response.json()['data']
    assert data['job_buckets'][-1]['job_p95_ms'] == 2000
    assert data['source_buckets'][-1]['source_p50_ms'] == 1000
    assert data['source_buckets'][-1]['succeeded'] == data['job_buckets'][-1]['succeeded'] == 1
    rows = {r['entity']: r for r in data['segments']}
    assert rows['job:calendar-refresh'] == dict(index=287, entity='job:calendar-refresh', status='FAILED',
        had_failure=True, latest_status='SUCCEEDED', recovered_in_bucket=True, sample_run_id=str(run.pk))
    assert all('source:' + key in rows for key in (*timeline.EXTRA, 'SOURCE06'))
    assert all('service:' + key in rows for key in timeline.SERVICES)
    assert data['coverage_notes'] and data['unsupported_entities']
    assert 'job_buckets' not in admin.get(PATH).json()['data']
    monkeypatch.setattr(timeline, 'ROW_CAP', 1)
    assert 'JobRun' in admin.get(PATH, {'v': '2'}).json()['data']['truncation']['tables']


def test_same_instant_is_not_proof_of_recovery(admin):
    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                       start_at=AT, interval_seconds=3600)
    for i, status in enumerate(('FAILED', 'SUCCEEDED')):
        JobRun.objects.create(definition=job, scheduled_slot=AT-timedelta(seconds=i),
                              config_version=1, status=status, finished_at=AT)
    query = dict(v='2', entity_type='job', entity_id=job.job_key)
    segment, = admin.get(PATH, query).json()['data']['segments']
    assert segment['had_failure'] and segment['latest_status'] == 'FAILED'
    assert not segment['recovered_in_bucket']
