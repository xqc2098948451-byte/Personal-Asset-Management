from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from pam.api import system_health
from pam.market.collection_reports import make_collection_report, write_collection_report
from pam.market.models import MarketSource, SourceRefreshPolicy
from pam.market.registry import source05_raw_evidence_spec
from tests.api.test_confirmed_source_health import confirmed_profile
from tests.api.test_system_contracts import data, job, run, system_browser, system_env
from tests.history.helpers import env, market_template


SCOPES = {
    'SOURCE05': 'ABC_0002_BOND_QUOTES',
    'SOURCE05_ICBC': 'ICBC_0001_BOND_QUOTES',
    'SOURCE05_BOC': 'BOC_0003_BOND_QUOTES',
    'SOURCE05_CCB': 'CCB_0004_BOND_QUOTES',
    'SOURCE05_BOCOM': 'BOCOM_0171_BOND_QUOTES',
    'SOURCE05_CMB': 'CMB_0172_BOND_QUOTES',
}
START = datetime(2026, 11, 3, 1, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize('enabled', [True, False])
def test_bond_bank_policy_visible_without_previous_attempt(system_browser, system_env, enabled):
    policy = SourceRefreshPolicy.objects.get(pk='bond_refresh')
    policy.enabled = enabled
    policy.version += 1
    policy.save(update_fields=['enabled', 'version'])
    for source in SCOPES:
        spec = source05_raw_evidence_spec(source_id=source)
        MarketSource.objects.create(identifier=source, version=spec['version'], spec=spec,
            validation_status='NOT_VALIDATED')
    sources = {row['identifier']: row for row in data(system_browser)['collectors']['sources']}
    for identifier in SCOPES:
        assert sources[identifier]['enabled'] is enabled
        assert sources[identifier]['enabled_reason'] is None
        assert sources[identifier]['collection_source_id'] == identifier


@pytest.mark.parametrize('receipted', [('SOURCE05',), tuple(SCOPES)])
def test_bond_health_reads_each_bank_receipt_without_copying_abc(confirmed_profile, system_browser, monkeypatch, receipted):
    monkeypatch.setattr('pam.jobs.collection_scope.enabled', lambda _: True)
    for key in ('fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh'):
        job(key, enabled=False)
    latest = run(job('bond-quote-refresh'), status='SUCCEEDED', started_at=START)
    context = SimpleNamespace(ref=SimpleNamespace(run_id=latest.pk, attempt=1))
    for source in receipted:
        report = make_collection_report(context, source, 'SKIPPED', attempted_at=START,
            reason=f'{source}_BUDGET_UNAVAILABLE')
        write_collection_report(confirmed_profile, context, report)
    write_collection_report(confirmed_profile, context, make_collection_report(
        context, 'SOURCE06', 'SKIPPED', attempted_at=START, reason='SOURCE06_REFERENCES_ALREADY_PRESENT'))
    summary = data(system_browser)['collectors']['confirmed_collection']
    assert summary['status'] == 'HEALTHY'
    banks = {row['source_id']: row for row in summary['sources'] if row['source_id'] in SCOPES}
    assert {source: row['scope'] for source, row in banks.items()} == SCOPES
    for source, row in banks.items():
        assert (row['active_start'], row['active_end'], row['max_opportunities_per_day']) == ('09:30:00', '17:30:00', 9)
        assert row['latest_job_status'] == 'SUCCEEDED'
        if source in receipted:
            assert (row['status'], row['last_outcome'], row['reason']) == ('SKIPPED', 'SKIPPED', f'{source}_BUDGET_UNAVAILABLE')
        else:
            assert (row['status'], row['reason'], row['last_outcome'], row['counts']) == ('UNKNOWN', 'NO_COLLECTION_REPORT', None, None)
        if source != 'SOURCE05':
            assert row['enabled_at'] is None


def test_formal_bond_summary_keeps_same_run_receipts_independent(system_env, tmp_path, settings, monkeypatch):
    profile = SimpleNamespace(data_root=tmp_path, active_from=START)
    settings.ENVIRONMENT = 'formal'
    monkeypatch.setattr('pam.jobs.formal_collection_scope.require_collection', lambda _: profile)
    latest = run(job('bond-quote-refresh'), status='FAILED', started_at=START, error_category='SOURCE_FAILED')
    context = SimpleNamespace(ref=SimpleNamespace(run_id=latest.pk, attempt=1))
    for source, outcome, reason in (
        ('SOURCE05_ICBC', 'FAILED', 'QUOTE_HTTP_STATUS'),
        ('SOURCE05_CMB', 'SKIPPED', 'SOURCE05_CMB_BUDGET_UNAVAILABLE'),
    ):
        write_collection_report(profile, context,
            make_collection_report(context, source, outcome, attempted_at=START, reason=reason))
    health = system_health.read_system_health(None, include_account=False, include_lanes=False)
    summary = health['collectors']['confirmed_collection']
    banks = {row['source_id']: row for row in summary['sources']}
    assert set(banks) == SCOPES.keys()
    assert {key for key, row in banks.items() if row['evidence_run_id'] == str(latest.pk)} == {
        'SOURCE05_ICBC', 'SOURCE05_CMB'}
    assert all(row['producer_job_key'] == 'bond-quote-refresh' for row in banks.values())
    assert summary['status'] == 'PARTIAL'
    assert banks['SOURCE05']['status'] == 'UNKNOWN'
    assert banks['SOURCE05']['observed_at'] is None
    assert banks['SOURCE05_ICBC']['reason'] == 'QUOTE_HTTP_STATUS'
    assert (banks['SOURCE05_CMB']['status'], banks['SOURCE05_CMB']['latest_job_status']) == ('SKIPPED', 'FAILED')
