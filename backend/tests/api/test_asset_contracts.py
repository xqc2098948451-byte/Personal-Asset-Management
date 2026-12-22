"""Frozen FE asset fields and persisted business semantics."""
import json

import pytest
from django.urls import resolve, Resolver404
from django.db import connection
from django.test.utils import CaptureQueriesContext

ROUTES = ('overview', 'holdings', 'equity', 'equity/fund-pool', 'bonds', 'bonds/quotes',
          'bonds/cashflows', 'gold', 'cash')
FIELD_MATRIX = {
    'overview': ['personal_total', 'strategic_base', 'equity', 'bond', 'gold', 'cash_total',
        'emergency_cash', 'investment_cash', 'pending_allocation_cash', 'top_level_weights',
        'equity_bucket_weights', 'valuation_date_vector', 'investment_risk_status', 'data_status',
        'evaluation_coverage', 'unknown_rules', 'known_findings', 'rebalance_assessment',
        'goal_summary', 'goal_summary_reason', 'monthly_trend', 'monthly_trend_reason'],
    'equity': ['market_value', 'total_cost', 'unrealized_pl', 'unrealized_return', 'current_weight',
        'bucket_weights', 'target_ranges', 'deviations', 'holdings', 'dca_plans',
        'pending_allocation', 'execution_constraints', 'nav', 'data_status', 'index_data',
        'investment_risk_status', 'evaluation_coverage'],
    'bonds': ['holdings', 'face_amount', 'total_cost', 'market_value', 'portfolio_ytm',
        'modified_duration', 'dv01', 'maturity_structure', 'duration_contribution',
        'dv01_contribution', 'liquidity_status', 'data_date', 'coverage', 'rebalance_assessment',
        'target_parameters', 'cashflows'],
    'gold': ['funds', 'units', 'total_cost', 'market_value', 'unrealized_pl', 'unrealized_return',
        'current_weight', 'target_range', 'dca_plans', 'nav', 'nav_date', 'data_status',
        'last_confirmation', 'pending_fields'],
    'cash': ['total_cash', 'emergency_cash', 'investment_cash', 'pending_allocation_cash',
        'categories', 'intended_asset', 'living_expense_coverage', 'confirmation_date',
        'data_status', 'monthly_history', 'monthly_history_reason'],
}


def url(route):
    return '/api/v1/' + route + '/'


@pytest.mark.parametrize('route', ROUTES)
def test_nine_get_contracts_no_store_same_envelope(asset_publication, asset_browser, route):
    response = asset_browser.get(url(route))
    assert response.status_code == 200, response.content
    body = response.json()
    assert response['Cache-Control'] == 'no-store'
    assert {'data', 'request_id', 'schema_version', 'run_id', 'strategy_version_id',
        'data_generation', 'calculated_at', 'valuation_date', 'input_dates'} <= body.keys()
    assert body['schema_version'] == 'asset-read-v1'
    assert body['run_id'] == str(asset_publication['result'].run_id)
    assert body['strategy_version_id'] == str(asset_publication['strategy'].pk)
    assert set(FIELD_MATRIX.get(route, ())) <= body['data'].keys() if route in FIELD_MATRIX else True


def test_metric_null_decimal_dates_and_provenance(asset_publication, asset_browser):
    equity = asset_browser.get(url('equity')).json()['data']['holdings'][0]
    metric = equity['market_value']
    assert metric['value'] == '1000' and isinstance(metric['value'], str)
    assert metric['state'] == 'EVALUATED' and metric['unit'] == 'CNY'
    assert metric['data_status'] is None
    assert metric['data_status_reason'] == 'FIELD_LEVEL_STATUS_NOT_AVAILABLE'
    assert metric['input_dates'] and metric['provenance'] and metric['source_refs']
    missing = asset_browser.get(url('gold')).json()['data']['funds'][0]['market_value']
    assert missing['value'] is None and missing['state'] == 'NOT_EVALUATED'
    assert missing['not_evaluated_reason'] == 'NAV_MISSING'


def test_pending_and_emergency_just_use_persisted_metrics(asset_publication, asset_browser):
    data = asset_browser.get(url('overview')).json()['data']
    assert data['pending_allocation_cash']['value'] == '1000'
    assert data['emergency_cash']['value'] == '3000'
    assert data['goal_summary'] is None and data['goal_summary_reason'] == 'GOAL_RESOURCE_PENDING_WU025'
    assert data['monthly_trend'] is None and data['monthly_trend_reason'] == 'HISTORY_RESOURCE_PENDING_WU026'
    cash = asset_browser.get(url('cash')).json()['data']
    pending = next(c for c in cash['categories'] if c['classification'] == 'PENDING_ALLOCATION')
    assert pending['module'] == 'cash' and pending['intended_asset'] == 'bond'
    metrics = {k: v for k, v in asset_publication['calculated'].metrics}
    assert data['strategic_base']['value'] == (None if metrics['allocation.strategic_base'].value is None
        else str(metrics['allocation.strategic_base'].value))


def test_bond_conventions_cashflows_are_unavailable_without_replacement(asset_publication, asset_browser):
    data = asset_browser.get(url('bonds')).json()['data']
    assert data['liquidity_status'] == dict(value=None, state='NOT_EVALUATED',
        reason='LIQUIDITY_ASSESSMENT_NOT_PERSISTED_IN_RUN')
    for key in ('portfolio_ytm', 'modified_duration', 'dv01'):
        assert data[key]['value'] is None and data[key]['state'] == 'NOT_EVALUATED'
        assert data[key]['not_evaluated_reason']
    for query in ('', '?instrument_code=999000'):
        body = asset_browser.get(url('bonds/cashflows') + query).json()
        assert body['data']['coverage'] == 'NOT_EVALUATED'
        assert body['data']['reason'] == 'CASHFLOW_INPUT_UNAVAILABLE'
        assert body['data']['cashflows'] == []


def _publish_reference(env, code, maturity, stamp):
    from pam.core.transactions import run_short_write
    from pam.market.bond_reference import ReferenceStore, HOST, PATH
    from pam.market.http import PublicResponse
    from tests.market.test_bond_calculation_terms import body
    response = PublicResponse(body(bondCode=code, bondMaturityDate=maturity, periodValDate=[]),
        {'content-type': 'application/json'}, 'https://' + HOST + PATH, stamp)
    return ReferenceStore(env['store'], env['owners']).publish(code, response,
        commit=run_short_write, stage_guard=lambda: None)


def test_holding_date_without_quotes_or_schedule_uses_only_its_known_material(asset_env, asset_browser):
    from datetime import timedelta
    from tests.calculation.test_publication import NOW, calculate_publish
    initial = _publish_reference(asset_env, '999000', '2030-01-05', NOW)
    _publish_reference(asset_env, '999001', '2031-02-07', NOW)
    calculate_publish(asset_env)
    _publish_reference(asset_env, '999000', '2032-03-08', NOW + timedelta(hours=1))
    data = asset_browser.get(url('bonds')).json()['data']
    assert data['holdings'][0]['maturity_date'] == '2030-01-05'
    assert data['holdings'][0]['maturity_sources'] == [{'source': 'CHINABOND_REFERENCE', 'id': str(initial.pk)}]
    assert data['holdings'][0]['maturity_reason'] is None
    assert data['holdings'][0]['modified_duration']['value'] is None
    assert asset_browser.get(url('bonds/cashflows')).json()['data']['cashflows'] == []


def test_disclosed_maturity_without_quote_and_conflicting_material_stays_unknown(env):
    from pam.api.bond_maturities import holding_maturities
    from tests.collector.test_bond_contracts import NOW, publish
    _, revision = publish(env)
    def material():
        return holding_maturities({revision.code}, str(NOW.date()), NOW)[revision.code]
    assert material()['maturity_date'] == revision.payload['fields']['兑付日']['value']
    assert material()['maturity_sources'] == [{'source': 'CFETS_DISCLOSURE', 'id': str(revision.pk)}]
    _publish_reference(env, revision.code, '2032-09-01', NOW)
    assert material()['maturity_date'] is None
    assert material()['maturity_reason'] == 'MATURITY_SOURCE_CONFLICT'


def test_holding_maturity_excludes_unresolved_identity_conflict_at_exact_cutoff(env):
    from datetime import timedelta
    from pam.api.bond_maturities import holding_maturities
    from pam.market.models import BondCollectionFailure, SourceValidationRecord
    from tests.collector.test_bond_contracts import NOW, publish
    _, revision = publish(env)
    disclosed = revision.payload['fields']['兑付日']['value']
    reference = _publish_reference(env, revision.code, disclosed, NOW)
    failed = NOW + timedelta(hours=1)
    recovered = failed + timedelta(hours=1)
    BondCollectionFailure.objects.create(source=revision.source, code=revision.code,
        reason='SOURCE_IDENTITY_CONFLICT', recorded_at=failed)
    def material(cutoff):
        return holding_maturities({revision.code}, str(cutoff.date()), cutoff)[revision.code]
    assert material(NOW)['maturity_date'] == disclosed
    assert material(failed)['maturity_date'] is None
    # A same-time success or a different source cannot restore this CFETS identity.
    for source, evidence, stamp in ((revision.source, revision.evidence, failed),
            (reference.source, reference.evidence, failed + timedelta(minutes=10)),
            (revision.source, revision.evidence, recovered)):
        SourceValidationRecord.objects.create(source=source, evidence=evidence, access_success=True,
            parse_success=True, recorded_at=stamp)
    prior = material(recovered - timedelta(seconds=1))
    assert prior['maturity_date'] is None and prior['maturity_reason'] == 'MATURITY_SOURCE_CONFLICT'
    assert material(recovered)['maturity_date'] == disclosed


def test_holding_maturity_normalizes_equivalent_disclosed_date_formats(env):
    from pam.api.bond_maturities import holding_maturities
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.bond_conventions import DOCUMENTS
    from tests.collector.test_bond_contracts import NOW, body
    contract = next(iter(DOCUMENTS.values()))
    raw = body(contract).replace(b'2029-01-02', b'20290102')
    BondContractAdapter(env['store'], env['owners']).publish(contract, raw, fetched_at=NOW)
    _publish_reference(env, contract.code, '2029-01-02', NOW)
    row = holding_maturities({contract.code}, str(NOW.date()), NOW)[contract.code]
    assert row['maturity_date'] == '2029-01-02' and row['maturity_reason'] is None
    assert {r['source'] for r in row['maturity_sources']} == {'CFETS_DISCLOSURE', 'CHINABOND_REFERENCE'}


def test_gold_is_only_captured_investment_fund(asset_publication, asset_browser):
    from pam.accounts.models import FundInstrument
    FundInstrument.objects.create(fund_code='NOT-HELD')
    funds = asset_browser.get(url('gold')).json()['data']['funds']
    assert [f['asset_code'] for f in funds] == ['GOLD-HELD']


def test_missing_single_metric_and_entire_response_never_contain_floats(asset_publication, asset_browser, monkeypatch):
    from pam.calculation.publication import CurrentAssessmentView
    original = CurrentAssessmentView.get
    def missing(self):
        result = original(self)
        result['metrics'] = [m for m in result['metrics'] if m['metric_key'] != 'allocation.equity']
        return result
    monkeypatch.setattr(CurrentAssessmentView, 'get', missing)
    response = asset_browser.get(url('overview'))
    assert response.status_code == 200
    value = response.json()['data']['equity']
    assert value['value'] is None and value['state'] == 'NOT_EVALUATED'
    assert value['not_evaluated_reason'] == 'METRIC_NOT_PERSISTED_IN_RUN'
    def no_floats(value):
        assert not isinstance(value, float)
        if isinstance(value, dict):
            for child in value.values():
                no_floats(child)
        elif isinstance(value, list):
            for child in value:
                no_floats(child)
    for route in ROUTES:
        no_floats(asset_browser.get(url(route)).json())


def test_equity_pending_context_contains_only_pending_cash(asset_publication, asset_browser):
    rows = asset_browser.get(url('equity')).json()['data']['pending_allocation']
    assert rows and all(r['classification'] == 'PENDING_ALLOCATION' for r in rows)


def test_overview_exports_finding_summary_without_internal_manifests(asset_publication, asset_browser):
    data = asset_browser.get(url('overview')).json()['data']
    assert data['unknown_rules']
    for finding in data['unknown_rules'] + data['known_findings']:
        assert {'definition', 'status', 'current', 'target', 'reason', 'input_dates', 'provenance'} <= finding.keys()
        assert 'input_manifest' not in finding and 'canonical_manifest' not in finding


def test_stable_bounded_holdings_pages(asset_publication, asset_browser):
    first = asset_browser.get(url('holdings') + '?limit=2').json()
    second = asset_browser.get(url('holdings') + '?limit=2&offset=2').json()
    all_rows = asset_browser.get(url('holdings')).json()['data']
    assert first['pagination'] == {'limit': 2, 'offset': 0, 'count': 5}
    assert first['data'] + second['data'] == all_rows[:4]
    assert all_rows == sorted(all_rows, key=lambda h: (h['module'], h['holding_id']))
    assert asset_browser.get(url('holdings')).json()['data'] == all_rows
    assert asset_browser.get(url('holdings') + '?archived=true').json()['data'] == []


def test_asset_get_only_writes_session(asset_publication, asset_browser):
    from pam.history.models import DailyAssetSnapshot

    with CaptureQueriesContext(connection) as queries:
        for route in ROUTES:
            assert asset_browser.get(url(route)).status_code == 200
    writes = [q['sql'] for q in queries if q['sql'].lstrip().upper().startswith(('INSERT ', 'UPDATE ', 'DELETE ', 'REPLACE '))]
    assert all('django_session' in sql for sql in writes)
    assert DailyAssetSnapshot.objects.filter(owner=asset_publication['owner']).count() == 1


def test_daily_assets_use_latest_strictly_earlier_owner_snapshot(asset_publication, asset_browser):
    from datetime import timedelta
    from pam.history.models import DailyAssetSnapshot

    owner = asset_publication['owner']
    first = asset_browser.get(url('overview')).json()['data']
    assert first['previous_day_delta'] is None
    current = DailyAssetSnapshot.objects.get(owner=owner)
    prior = current.business_date - timedelta(days=3)
    DailyAssetSnapshot.objects.create(owner=owner, business_date=prior, equity=900)
    DailyAssetSnapshot.objects.create(owner=owner, business_date=current.business_date + timedelta(days=1), equity=999)
    overview = asset_browser.get(url('overview')).json()['data']
    assert overview['previous_day_delta']['business_date'] == prior.isoformat()
    assert overview['previous_day_delta']['equity'] == '100'
    assert [row['business_date'] for row in overview['daily_series']] == [prior.isoformat(), current.business_date.isoformat()]
    assert asset_browser.get(url('equity')).json()['data']['previous_day_delta']['equity'] == '100'
    for route, scope in [('bonds', 'bond'), ('gold', 'gold'), ('cash', 'cash')]:
        assert asset_browser.get(url(route)).json()['data']['previous_day_delta'] == {
            'business_date': prior.isoformat(), scope: None}


def test_overview_leaves_missing_daily_projection_unwritten(asset_publication, asset_browser, monkeypatch):
    from pam.history import daily_assets
    from pam.history.models import DailyAssetSnapshot

    DailyAssetSnapshot.objects.all().delete()

    def read_only(*args, **kwargs):
        pytest.fail('overview GET attempted to write the daily projection')

    monkeypatch.setattr(daily_assets, 'run_short_write', read_only)
    response = asset_browser.get(url('overview'))
    assert response.status_code == 200
    assert response.json()['data']['daily_series'] == []
    assert response.json()['data']['previous_day_delta'] is None


@pytest.mark.parametrize('resource', ['trade', 'orders', 'transactions', 'broker', 'bank-account',
    'import', 'tax', 'xirr', 'notifications', 'recommend-buy', 'recommend-sell',
    'system'])
def test_no_downstream_or_forbidden_resource(resource):
    with pytest.raises(Resolver404):
        resolve(url(resource))


def test_bootstrap_matches_same_run(asset_publication, asset_browser):
    from pam.api.display_snapshot_registry import get_spec
    assert get_spec(url('overview/bootstrap')).scope == 'ACCOUNT'
    body = asset_browser.get(url('overview/bootstrap')).json()
    data = body['data']
    returns = data.pop('asset_returns')
    flag = data.pop('emergency_in_strategic_denominator')
    assert data == asset_browser.get(url('overview')).json()['data']
    assert flag == asset_browser.get(url('cash')).json()['data']['emergency_in_strategic_denominator']
    for route in ('bonds', 'equity', 'gold'):
        original = asset_browser.get(url(route)).json()
        assert original['run_id'] == body['run_id']
        assert returns[route] == original['data']['cost_xirr' if route == 'bonds' else 'unrealized_return']


def test_cashflows_reuses_sorted_rows(asset_publication, asset_browser, monkeypatch):
    from pam.api import bonds
    path = url('bonds/cashflows')
    assert asset_browser.get(path + '?limit=1').status_code == 200
    monkeypatch.setattr(bonds, '_sorted_cashflows', lambda *_: pytest.fail('rebuilt on page change'))
    assert asset_browser.get(path + '?limit=1&offset=1').status_code == 200
