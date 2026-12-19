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
