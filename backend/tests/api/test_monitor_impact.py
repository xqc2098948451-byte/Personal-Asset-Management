import csv
import io
import re
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse

from pam.api import monitor_lineage, system
from pam.authentication import managed_accounts
from pam.authentication.middleware import MONITOR_PATHS
from pam.jobs.formal_collection_scope import SUPPORTED_JOBS
from pam.jobs.models import JobDefinition, JobRun
from tests.api.test_lineage_contract_parity import capture, formal, managed, profile, strategy_disk, synthetic_auth_key
from tests.api.test_system_monitor_timeline import AT, END, admin

PATH = '/api/v1/system/monitor/lineage/'
ROOT = 'source:SOURCE06'
JOB = 'bond-quote-refresh'


def test_formal_query_budget(formal):
    for key in (JOB, 'fund-nav-refresh', 'market-data-retention'):
        job = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=AT, interval_seconds=60)
        JobRun.objects.create(definition=job, scheduled_slot=AT, config_version=1, status='FAILED',
                              started_at=AT, finished_at=END, checkpoint={'last_error_summary': 'TIMEOUT'})

    def read(*, cold=False, status=200, **params):
        with CaptureQueriesContext(connection) as queries:
            response = formal.get(PATH, {'root': ROOT, 'limit': 2, **params}, secure=True)
        sql = [q['sql'] for q in queries if 'jobs_jobrun' in q['sql'].lower()]
        assert response.status_code == status
        # Includes authentication middleware and read-only connection guards.
        assert len(queries) <= (55 if cold else 11 if status == 409 else 8)
        assert 1 <= len(sql) <= (7 if cold else 1)
        for statement in sql:
            # Scalar JSON key/type expressions are allowed. Check inner window SELECTs too.
            assert not re.search(r'(?:SELECT |,\s*)"jobs_jobrun"\."(?:checkpoint|result|version_bindings)"'
                                 r'(?= AS |,| FROM )', statement, re.I)
        if not cold:
            assert 'checkpoint' not in sql[0] and 'result' not in sql[0]
            assert 'started_at' in sql[0] and 'finished_at' in sql[0]
        return response

    first = read(cold=True).json()['data']
    assert read().json()['data'] == first
    page = read(snapshot=first['snapshot'], cursor=first['next_cursor']).json()['data']
    assert page['rows'] != first['rows']
    assert read(snapshot='0' * 64, status=409).json()['code'] == 'SNAPSHOT_EXPIRED'
    assert read().json()['data'] == first
    assert read(export='csv', snapshot=first['snapshot'])['Content-Type'].startswith('text/csv')


def test_formal_cached_projection(formal, monkeypatch):
    response = formal.get('/api/v1/system/health/?refresh=1', secure=True)
    assert response.status_code == 200
    monkeypatch.setattr(system, '_health', lambda *_: pytest.fail('unexpected second health read'))
    data = capture('formal-impact', formal.get(PATH, {'root': ROOT}, secure=True))['data']
    ids = {row['entity_id'] for row in data['rows']}
    assert {'dataset:bond-contract', 'derived:bond-metrics', 'consumer:history'} <= ids
    assert 'dataset:abc-bond' not in ids


def test_formal_failures_survive_projection_and_csv(admin, sample):
    health, _ = system._read_cached_formal_health(refresh=False)
    health.update(formal_backup={'daily': {'status': 'FAILED'}, 'restore': {'status': 'OVERDUE'}},
                  formal_business=dict(daily_snapshot=dict(reason='SNAPSHOT_SYNC_FAILED', status='UNKNOWN'),
                                       snapshot_missing=1, bond_ytm=1, bond_duration=0, purchase_execution=1))
    for root, status in [('service:backup', 'FAILED'), ('service:daily-snapshot', 'FAILED'),
                         ('dataset:monthly-snapshot', 'PARTIAL'), ('derived:bond-metrics', 'PARTIAL'),
                         ('consumer:purchase', 'PARTIAL')]:
        data = admin.get(PATH, {'root': root}).json()['data']
        row = data['rows'][0]
        assert (row['raw_status'], row['impact_level']) == (status, 'DIRECT_FAILURE')
        response = admin.get(PATH, {'root': root, 'export': 'csv', 'snapshot': data['snapshot']})
        exported = next(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
        assert (exported['raw_status'], exported['impact_level']) == (status, '直接故障')
    health['formal_backup']['daily']['status'] = 'VERIFIED'
    assert admin.get(PATH, {'root': 'service:backup'}).json()['data']['rows'][0]['raw_status'] == 'OVERDUE'
    health['formal_business'].update(bond_ytm=0, bond_duration=1)
    assert admin.get(PATH, {'root': 'derived:bond-metrics'}).json()['data']['rows'][0]['impact_level'] == 'DIRECT_FAILURE'
    health['formal_business'].update(bond_duration=None, bond_ytm=None)
    assert admin.get(PATH, {'root': 'derived:bond-metrics'}).json()['data']['rows'][0]['impact_level'] != 'DIRECT_FAILURE'


def test_each_fund_scope_has_independent_receipts_in_both_directions(admin, sample):
    key = 'fund-nav-refresh'
    job = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=AT, interval_seconds=60)
    run = JobRun.objects.create(definition=job, scheduled_slot=AT, config_version=1, started_at=AT, finished_at=END)
    sample['jobs'] = [dict(job_key=key, run_id=str(run.pk), status='SUCCEEDED')]
    sample['confirmed_collection']['sources'] = [dict(source_id='SOURCE01', producer_job_key=key,
        evidence_run_id=str(run.pk), status='HEALTHY')]
    branches = ['fund-nav-' + group for group in ('SP500', 'NASDAQ100', 'DIVIDEND', 'GOLD')]
    for witnessed in branches:
        sample['lanes'] = [dict(lane=lane, producer_job_key=key, status='PENDING',
                                evidence_run_id=str(run.pk) if lane == witnessed else None) for lane in branches]
        forward = admin.get(PATH, {'root': 'source:SOURCE01', 'direction': 'downstream', 'observed': '1'})
        assert [row['entity_id'] for row in forward.json()['data']['rows']] == [
            'source:SOURCE01', 'job:' + key, 'dataset:' + witnessed]
        for lane in branches:
            reverse_page = admin.get(PATH, {'root': 'dataset:' + lane, 'direction': 'upstream'})
            inputs = {r['entity_id']: r for r in reverse_page.json()['data']['rows']}
            expected = ['RUN_RECEIPT'] if lane == witnessed else ['DECLARED']
            assert inputs['job:' + key]['evidence_grade'] == inputs['source:SOURCE01']['evidence_grade'] == expected
            assert not any('dataset:' + sibling in inputs for sibling in branches if sibling != lane)


@pytest.fixture
def sample(settings, monkeypatch):
    settings.ENVIRONMENT = 'formal'
    manifest = monitor_lineage.lineage(formal_profile=SimpleNamespace(job_keys=SUPPORTED_JOBS))
    collectors = dict(jobs=[], lineage=manifest, lanes=[], confirmed_collection=dict(sources=[
        dict(source_id='SOURCE06', producer_job_key=JOB, status='FAILED', error_summary='private-value')]))
    health = dict(collectors=collectors, private='private-value')
    monkeypatch.setattr(system, '_read_cached_formal_health', lambda *, refresh: (health, True))
    return collectors


def test_scopes_snapshot_and_etag(admin, sample):
    first = admin.get(PATH, {'root': ROOT, 'limit': 2})
    assert first['Cache-Control'] == 'private, no-store' and 'Cookie' in first['Vary']
    assert first.json()['schema_version'] == 'system-lineage-v1'
    assert admin.get(PATH, {'root': ROOT, 'limit': 2}, HTTP_IF_NONE_MATCH=first['ETag']).status_code == 304
    data = first.json()['data']
    assert len(data['rows']) == 2 and data['next_cursor']
    second = admin.get(PATH, {'root': ROOT, 'snapshot': data['snapshot'], 'cursor': data['next_cursor']})
    assert second.status_code == 200
    rows = data['rows'] + second.json()['data']['rows']
    by_id = {r['entity_id']: r for r in rows}
    assert len(by_id) == data['total'] == len(rows)
    assert 'dataset:abc-bond' not in by_id and 'dataset:bond-contract' in by_id
    assert by_id['derived:bond-metrics']['hop_distance'] == 3
    assert by_id[ROOT]['impact_level'] == 'DIRECT_FAILURE'
    assert by_id['consumer:history']['impact_level'] == 'POTENTIAL_IMPACT'
    assert b'private-value' not in first.content + second.content
    assert admin.get(PATH, {'root': ROOT, 'cursor': data['next_cursor'], 'hops': 1}).status_code == 400
    sample['confirmed_collection']['sources'][0]['status'] = 'HEALTHY'
    for params in ({'snapshot': data['snapshot']}, {'snapshot': data['snapshot'], 'export': 'csv'},
                   {'cursor': data['next_cursor']}):
        stale = admin.get(PATH, {'root': ROOT, **params}, HTTP_IF_NONE_MATCH=first['ETag'])
        assert stale.status_code == 409 and stale.json()['code'] == 'SNAPSHOT_EXPIRED'


def test_shared_fund_scope_and_impact_barriers(admin, sample):
    sample['lanes'] = [dict(lane='dividend-nav', status='FAILED', source_checks=[
        dict(lane='dividend-nav', status='FAILED'), dict(lane='fund-nav-DIVIDEND', status='UNCHANGED')])]
    data = admin.get(PATH, {'root': 'dataset:fund-nav-DIVIDEND', 'direction': 'upstream'}).json()['data']
    rows = {row['entity_id']: row for row in data['rows']}
    assert 'source:SOURCE01' in rows and 'source:dividend-nav' not in rows
    assert rows[data['root']]['impact_level'] == 'UNAFFECTED'
    assert rows['job:fund-nav-refresh']['evidence_grade'] == ['DECLARED']
    assert 'dataset:fund-nav-GOLD' not in rows
    sample['jobs'].append(dict(job_key='market-data-retention', status='FAILED'))
    rows = admin.get(PATH, {'root': 'job:market-data-retention', 'hops': 1}).json()['data']['rows']
    assert next(r for r in rows if r['entity_id'] == 'dataset:abc-bond')['impact_level'] == 'UNKNOWN'


def test_receipts_window_confirmation_and_budget(admin, sample):
    for key in (JOB, 'fund-nav-refresh', 'calendar-refresh'):
        definition = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=AT, interval_seconds=60)
        run = JobRun.objects.create(definition=definition, scheduled_slot=AT, config_version=1,
                                    started_at=AT, finished_at=END, result={'private-value': True})
        sample['jobs'].append(dict(job_key=key, run_id=str(run.pk), status='SUCCEEDED'))
    sample['confirmed_collection']['sources'][0]['evidence_run_id'] = sample['jobs'][0]['run_id']
    sample['lanes'].append(dict(lane='bond-contract', producer_job_key=JOB, observed_at=AT.isoformat(),
                                name='债券合约资料', status='PENDING'))
    sample['lineage']['extra_links'].append(dict(source=ROOT, target='consumer:cash',
                                                  relation='CONSUMES', evidence='CONSUMPTION_CONFIRMED'))
    with CaptureQueriesContext(connection) as queries:
        response = admin.get(PATH, {'root': ROOT, 'direction': 'downstream'})
    runs = [q['sql'] for q in queries if 'jobs_jobrun' in q['sql'].lower()]
    assert len(runs) == 1 and 'result' not in runs[0] and 'checkpoint' not in runs[0]
    data = capture('impact', response)['data']
    rows = {r['entity_id']: r for r in data['rows']}
    assert rows['job:' + JOB]['evidence_grade'] == ['RUN_RECEIPT']
    assert rows['dataset:bond-contract']['evidence_grade'] == ['WINDOW_MATCH']
    assert rows['dataset:bond-contract']['impact_level'] == 'POTENTIAL_IMPACT'
    assert rows['consumer:cash']['impact_level'] == 'CONFIRMED_IMPACT'
    assert rows['consumer:cash']['evidence_grade'] == ['CONSUMPTION_CONFIRMED']
    assert rows['consumer:history']['evidence_grade'] == ['DECLARED']
    sample['confirmed_collection']['sources'][0]['evidence_run_id'] = sample['jobs'][1]['run_id']
    observed = admin.get(PATH, {'root': ROOT, 'observed': '1'}).json()['data']
    assert {r['entity_id'] for r in observed['rows']} == {ROOT, 'consumer:cash'}


def test_safe_csv(admin, sample):
    for prefix in ('=', '+', '-', '@', '\t', '\r', '\n', '  ='):
        sample['lanes'] = [dict(lane='bond-contract', name=prefix + 'x,"y"')]
        query = dict(root=ROOT, export='csv', ids='dataset:bond-contract,' + ROOT)
        response = admin.get(PATH, query)
        assert response['Content-Type'].startswith('text/csv') and b'private-value' not in response.content
        assert response.content.startswith(b'\xef\xbb\xbf')
        header, first, last = csv.reader(io.StringIO(response.content.decode('utf-8-sig'), newline=''))
        assert first[header.index('label')] == "'" + prefix + 'x,"y"' and last[3] == ROOT
    assert admin.get(PATH, query, HTTP_IF_NONE_MATCH=response['ETag']).status_code == 304


def test_admin_only_and_validation(admin, sample, monkeypatch):
    assert resolve(PATH).url_name == 'system-monitor-lineage' in MONITOR_PATHS
    assert reverse('asset_read:system-monitor-lineage') == PATH
    for query in ('?root=missing', '?limit=101', '?cursor=bad', '?hops=4', '?direction=x', '?limit=2&limit=3',
                  '?observed=yes', '?export=json', '?ids=x', '?account=1', '?export=csv&ids=unknown'):
        assert admin.get(PATH + query).status_code == 400
    assert admin.head(PATH).status_code == 405
    monkeypatch.setattr(managed_accounts, 'role_for', lambda user: managed_accounts.INVESTOR)
    for query in ('', '?export=csv'):
        assert admin.get(PATH + query).status_code == 403
