from dataclasses import replace

from django.db import connection
from django.urls import resolve, reverse
from django.test.utils import CaptureQueriesContext

from pam.api.system_health import _jobs, compact_sources
from pam.authentication import managed_accounts as managed
from pam.authentication.middleware import MONITOR_PATHS
from pam.jobs.models import JobDefinition
from pam.market.models import MarketSource
from pam.market.fx_rates import SOURCE
from pam.market.registry import register_source, source05_raw_evidence_spec
from tests.api.test_system_monitor_timeline import admin, AT


PATH = '/api/v1/system/monitor/sources/'


def test_channel_groups():
    rows = [dict(identifier=f'item-{i}', source_id=str(i), status='UNKNOWN') for i in range(25)]
    rows += [dict(rows[0], status='HEALTHY', evidence_scope='MARKET_SOURCE_REVISION'),
             dict(rows[1], identifier='off', enabled=False),
             dict(rows[1], identifier='email_alerts', source_id='email_alerts')]
    collectors = dict(sources=rows)
    compact_sources(collectors, {})
    group = collectors['channel_groups']['unmapped']
    assert group['total'] == group['unmapped_count'] == 25
    assert group['unknown'] == 24
    assert len(group['unhealthy_samples']) == 6 and len(group['unmapped_samples']) == 20
    assert collectors['sources'] == [rows[-1]]


def test_sources_admin_paging(admin, monkeypatch):
    for name in ('SOURCE05', 'SOURCE05_ICBC'):
        spec = source05_raw_evidence_spec(source_id=name)
        MarketSource.objects.create(identifier=name, version=spec['version'], spec=spec)
    register_source(replace(SOURCE, identifier='unknown-source'))
    assert reverse('asset_read:system-monitor-sources') == PATH
    assert resolve(PATH).url_name == 'system-monitor-sources'
    assert 'system-monitor-sources' in MONITOR_PATHS
    assert reverse('asset_read:system-monitor-runs') == '/api/v1/system/monitor/runs/'
    for query in ({'filter': 'unmapped'}, {'channel': 'unmapped', 'filter': 'unhealthy'}):
        page = admin.get(PATH, query).json()['data']
        assert any(r['identifier'] == 'unknown-source' for r in page['sources'])
        assert all(r['identifier'] not in ('SOURCE05', 'SOURCE05_ICBC') for r in page['sources'])
    first = admin.get(PATH, {'limit': 1})
    assert first.status_code == 200 and first['Cache-Control'] == 'private, no-store'
    assert b'host' not in first.content and b'spec' not in first.content
    page = first.json()['data']
    assert len(page['sources']) == 1 and page['next_cursor']
    second = admin.get(PATH, {'cursor': page['next_cursor']}).json()['data']
    assert page['sources'][0] not in second['sources']
    assert admin.get(PATH, {'channel': 'SOURCE05'}).json()['data']['sources'][0]['identifier'] == 'SOURCE05'
    for query in ({'cursor': page['next_cursor'], 'channel': 'unmapped'}, {'cursor': 'x'}, {'limit': '101'},
                  {'filter': 'private'}, {'channel': 'invalid'}, {'account': '1'}):
        assert admin.get(PATH, query).status_code == 400
    monkeypatch.setattr(managed, 'role_for', lambda user: managed.INVESTOR)
    assert admin.get(PATH).status_code == 403


def test_bulk_jobs(admin):
    for i in range(8):
        JobDefinition.objects.create(job_key=f'test-{i}', handler_key='calendar-refresh', start_at=AT, interval_seconds=3600)
    with CaptureQueriesContext(connection) as queries:
        assert len(_jobs()) >= 8
    assert len(queries) == 3
