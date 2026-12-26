from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.utils.timezone import now

from pam.api.monitor_lineage import lineage
from pam.api.monitor_trace import project_events
from pam.jobs import collection_diagnostics
from pam.jobs.formal_collection_scope import JOBS, SUPPORTED_JOBS
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES


def test_shared_split_and_formal_bond_enrichment():
    shared = lineage(formal_profile=SimpleNamespace(job_keys=JOBS))
    split = lineage(formal_profile=SimpleNamespace(job_keys=SUPPORTED_JOBS))
    for manifest, expected in ((shared, 'purchase-constraint-refresh'), (split, 'purchase-constraint-sp500-refresh')):
        by_lane = {row['lane']: row for row in manifest['producers']}
        assert by_lane['fund-announcements-SP500']['job_key'] == expected
        assert by_lane['bond-contract']['job_key'] == 'bond-quote-refresh'
        assert set(by_lane['abc-bond']['sources']) == set(QUOTE_SOURCE_PROFILES)
        if manifest is shared:
            assert 'fund-portfolio' not in by_lane
        else:
            assert by_lane['fund-portfolio']['job_key'] == 'fund-portfolio-refresh'
        for lane in ('fund-returns', 'gold-nav', 'dividend-metadata'):
            assert by_lane[lane]['sources']
        assert sum(edge['target'] == 'consumer:valuation' for edge in manifest['links']) >= 3
        assert {'service:fmsa_sync', 'service:email_alerts', 'service:daily-snapshot', 'service:backup'} <= {
            endpoint for edge in manifest['links'] for endpoint in edge.values()}
    assert any('22:20' in p.get('label', '') for p in split['producers'])
    assert next(p for p in lineage()['producers'] if 'SOURCE06' in p['sources'])['job_key'] == 'bond-contract-refresh'


def test_scoped_catalog_keeps_components_and_service_direction():
    manifest = lineage(formal_profile=SimpleNamespace(job_keys=SUPPORTED_JOBS))
    producers = {p['lane']: p for p in manifest['producers']}
    assert producers['dividend-returns']['source_label'] == '证监会基金披露同表对比'
    assert {h['id'] for h in manifest['hosts']} == {'eid.csrc.gov.cn', 'www.chinamoney.com.cn'}
    scopes = {b['component']: b for b in manifest['binding_scopes']}
    for root in ('fund-nav', 'fund-fees', 'fund-metadata', 'fund-returns', 'fund-announcements'):
        groups = ['SP500', 'NASDAQ100']
        if root in ('fund-nav', 'fund-fees'):
            groups += ['DIVIDEND', 'GOLD']
        assert {scopes[f'{root}-{group}']['scope'] for group in groups} == {f'{root}-{group}' for group in groups}
    assert scopes['abc-bond']['scope'] == 'bond_quote'
    assert set(scopes['abc-bond']['sources']) == set(QUOTE_SOURCE_PROFILES)
    assert scopes['bond-contract']['scope'] == 'bond_contract'
    assert scopes['bond-contract']['sources'] == ['SOURCE06']
    links = {(e['source'], e['target']) for e in manifest['links']}
    assert ('consumer:valuation', 'service:fmsa_sync') not in links
    assert {('service:fmsa_sync', 'consumer:valuation'), ('service:fmsa_sync', 'service:email_alerts'),
            ('dataset:monthly-snapshot', 'consumer:history'), ('service:backup', 'consumer:recovery')} <= links
    edges = {(e['source'], e['target'], e['scope']) for e in manifest['extra_links']}
    assert len(edges) == len(manifest['extra_links'])
    for component, binding in scopes.items():
        job = 'job:' + binding['job_key']
        assert (job, 'dataset:' + component, binding['scope']) in edges
        for source in binding['sources']:
            assert ('source:' + source, job, binding['scope']) in edges
    for pool in ('dividend', 'gold'):
        for kind, key in (('nav', 'fund-nav-refresh'), ('fees', 'fund-product-summary-refresh')):
            lane = f'{pool}-{kind}'
            shared = scopes[f'fund-{kind}-{pool.upper()}']
            assert shared['lane'] == lane and shared['job_key'] == key
            assert scopes[lane]['job_key'] == producers[lane]['job_key'] != key
    assert {t for _, t, _ in edges if t.startswith('consumer:')} | {t for _, t in links if t.startswith('consumer:')} >= {
        'consumer:' + name for name in ('funds', 'bonds', 'purchase', 'fund-overlap', 'returns',
                                        'cash', 'valuation', 'history', 'recovery')}
    assert ('derived:bond-metrics', 'consumer:bonds', None) in edges
    assert ('dataset:fund-nav', 'job:formal-account-refresh', None) in edges
    for target in ('consumer:valuation', 'service:daily-snapshot', 'dataset:monthly-snapshot'):
        assert ('job:formal-account-refresh', target, None) in edges


@pytest.mark.parametrize('root', ['explicit', 'postgres', 'operations'])
def test_trace_root_precedence(root, settings, monkeypatch, tmp_path):
    monkeypatch.delenv('PAM_DATA_ROOT', raising=False)
    settings.PAM_FORMAL_OPERATIONS_ROOT = tmp_path
    settings.PAM_PG_COLLECTION_DATA_ROOT = None if root == 'operations' else str(tmp_path / 'pg')
    if root == 'explicit':
        monkeypatch.setenv('PAM_DATA_ROOT', str(tmp_path / 'direct'))
    expected = tmp_path / {'operations': 'collection-data', 'postgres': 'pg', 'explicit': 'direct'}[root]
    run = SimpleNamespace(pk=uuid4(), scheduled_slot=now(), definition=SimpleNamespace(job_key='calendar-refresh'))
    with collection_diagnostics.collection_trace(expected, 'calendar', run.scheduled_slot, run.pk, 1):
        collection_diagnostics.record('headers', 'FAILED', code='HTTP_LIMIT', http_status=429)
    assert project_events(run, {1})[-1] == 'OK'
