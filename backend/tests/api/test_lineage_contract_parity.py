import json
import os
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from pam.jobs import formal_collection_scope
from pam.jobs.models import JobDefinition, JobRun
from pam.market.bond_reference import reference_spec
from pam.market.models import MarketSource
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES
from tests.api.test_formal_collection_health import ACTIVE, profile
from tests.api.test_managed_accounts import managed
from tests.api.test_system_monitor_timeline import AT, admin
from tests.conftest import synthetic_auth_key
from tests.strategy_conftest import strategy_disk


def capture(name, response):
    assert response.status_code == 200
    payload = response.json()
    # Optional bridge to the Vitest decoders, using synthetic test database responses only.
    if directory := os.getenv('PAM_LINEAGE_TEST_DIR'):
        (Path(directory) / f'{name}.json').write_text(json.dumps(payload), encoding='utf-8')
    return payload


@pytest.fixture
def formal(managed, settings, monkeypatch, profile):
    settings.ENVIRONMENT = 'formal'
    settings.ORIGIN = 'https://testserver'
    settings.PAM_FORMAL_OPERATIONS_ROOT = None
    monkeypatch.setattr(formal_collection_scope, 'require_collection', lambda _: profile)
    return managed


@pytest.mark.parametrize('split', [False, True])
def test_health_lineage_without_receipts(formal, monkeypatch, profile, split):
    admitted = replace(profile, announcement_split_from=ACTIVE if split else None, portfolio_binding='synthetic')
    monkeypatch.setattr(formal_collection_scope, 'require_collection', lambda _: admitted)
    monkeypatch.setattr(type(profile), 'owner_ids', lambda self: ())
    latest = SimpleNamespace(report_end_date=date(2026, 9, 30))
    monkeypatch.setattr('pam.market.fund_portfolio_collection.coverage',
                        lambda *_: (['a', 'b', 'c'], {'a': latest}, {}, {'b', 'c'}, {}))
    payload = capture('split' if split else 'shared', formal.get('/api/v1/system/health/?refresh=1', secure=True))
    assert payload['schema_version'] == 'system-read-v1'
    collectors = payload['data']['collectors']
    banks = collectors['confirmed_collection']['sources']
    assert len(banks) == 6 and {b['source_id'] for b in banks} == set(QUOTE_SOURCE_PROFILES)
    for bank in banks:
        assert (bank['status'], bank['reason']) == ('UNKNOWN', 'NO_COLLECTION_REPORT')
        assert bank['evidence_run_id'] is bank['last_outcome'] is bank['counts'] is None
    manifest = collectors['lineage']
    assert all(set(e) == {'source', 'target'} for e in manifest['links'])
    assert all(e['evidence'] == 'DECLARED' and 'scope' in e for e in manifest['extra_links'])
    assert any(e['source'] == 'job:market-data-retention' and e['relation'] == 'MONITORS'
               for e in manifest['extra_links'])
    assert {c['id'] for c in manifest['clusters']} == {'dividend-nav', 'dividend-fees', 'gold-nav', 'gold-fees'}
    assert [d['id'] for d in manifest['derived']] == ['bond-metrics']
    producers = {p['lane']: p for p in manifest['producers']}
    assert set(producers['abc-bond']['sources']) == set(QUOTE_SOURCE_PROFILES)
    for group in ('SP500', 'NASDAQ100'):
        binding = producers[f'fund-announcements-{group}']
        assert binding['sources'] == ['SOURCE04']
        assert binding['job_key'] == (f'purchase-constraint-{group.lower()}-refresh' if split else 'purchase-constraint-refresh')
    lane = next(row for row in collectors['lanes'] if row['lane'] == 'fund-portfolio')
    assert (lane['held_equity_count'], lane['covered_count'], lane['pending_count']) == (3, 1, 2)
    assert lane['latest_report_end_date'] == '2026-09-30'


def test_compacted_catalog_and_all_cursor_pages(formal):
    expected = set()
    for i in range(1007):
        spec = reference_spec(str(100000 + i))
        MarketSource.objects.create(identifier=spec['identifier'], version=spec['version'], spec=spec)
        expected.add(spec['identifier'])
    collectors = capture('large', formal.get('/api/v1/system/health/?refresh=1', secure=True))['data']['collectors']
    channel = collectors['channel_groups']['SOURCE06']
    assert channel['total'] == channel['unknown'] == len(expected)
    assert len(channel['unhealthy_samples']) == 6
    assert not expected.intersection(row['identifier'] for row in collectors['sources'])
    query = {'channel': 'SOURCE06', 'limit': '100'}
    seen = []
    for i in range(11):
        page = capture(f'page-{i}', formal.get('/api/v1/system/monitor/sources/', query, secure=True))
        assert page['schema_version'] == 'system-monitor-v1'
        rows = page['data']['sources']
        assert len(rows) == (100 if i < 10 else 7)
        seen.extend(row['identifier'] for row in rows)
        query['cursor'] = page['data']['next_cursor']
        assert bool(query['cursor']) == (i < 10)
    assert len(seen) == len(expected) and set(seen) == expected


def test_timeline_versions(admin):
    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                       start_at=AT, interval_seconds=3600)
    JobRun.objects.create(definition=job, scheduled_slot=AT, config_version=1, status='FAILED', finished_at=AT)
    path = '/api/v1/system/monitor/timeline/'
    old = capture('timeline1', admin.get(path, {'entity_type': 'job'}))
    new = capture('timeline2', admin.get(path, {'entity_type': 'job', 'v': '2'}))
    assert (old['schema_version'], new['schema_version']) == ('system-monitor-v1', 'system-monitor-v2')
    v1, v2 = old['data'], new['data']
    assert 'buckets' not in v2 and 'source_buckets' not in v1
    assert len(v1['buckets']) == len(v2['job_buckets']) == len(v2['source_buckets']) == 288
    for a, b, c in zip(v1['buckets'], v2['job_buckets'], v2['source_buckets']):
        assert a['at'] == b['at'] == c['at']
        assert a['failed'] == b['failed'] and c['failed'] == 0
        assert a['p95_ms'] == b['job_p95_ms'] and 'source_p95_ms' in c
    assert v1['segments'] == [dict(index=287, entity='job:calendar-refresh', status='FAILED')]
    assert v1['segments'][0].items() <= v2['segments'][0].items()
    assert v2['segments'][0]['had_failure'] is True
