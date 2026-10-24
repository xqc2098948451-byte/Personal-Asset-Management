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
    for key in ('portfolio_ytm', 'modified_duration', 'dv01'):
        assert data[key]['value'] is None and data[key]['state'] == 'NOT_EVALUATED'
        assert data[key]['not_evaluated_reason']
    for query in ('', '?instrument_code=999000'):
        body = asset_browser.get(url('bonds/cashflows') + query).json()
        assert body['data']['coverage'] == 'NOT_EVALUATED'
        assert body['data']['reason'] == 'CASHFLOW_INPUT_UNAVAILABLE'
        assert body['data']['cashflows'] == []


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


def test_get_does_not_issue_any_business_write(asset_publication, asset_browser):
    with CaptureQueriesContext(connection) as queries:
        for route in ROUTES:
            assert asset_browser.get(url(route)).status_code == 200
    writes = [q['sql'] for q in queries if q['sql'].lstrip().upper().startswith(('INSERT ', 'UPDATE ', 'DELETE ', 'REPLACE '))]
    # Existing server session last-seen refresh is the only permitted write.
    assert all('django_session' in sql for sql in writes)


@pytest.mark.parametrize('resource', ['trade', 'orders', 'transactions', 'broker', 'bank-account',
    'import', 'tax', 'xirr', 'notifications', 'recommend-buy', 'recommend-sell', 'risk', 'goals',
    'history', 'system'])
def test_no_downstream_or_forbidden_resource(resource):
    with pytest.raises(Resolver404):
        resolve(url(resource))
