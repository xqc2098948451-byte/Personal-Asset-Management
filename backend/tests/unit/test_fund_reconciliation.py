from datetime import date
from decimal import Decimal

import pytest

from pam.accounts.fund_reconciliation import compare, forecast, reported_values
from pam.accounts.errors import ConfirmationError
from pam.accounts.funds import normalize_candidate
from tests.account_fixtures import candidate, money


@pytest.mark.parametrize("module", ["equity", "gold"])
@pytest.mark.parametrize(("market", "profit", "cost"), [
    ("0", "0", "0"), ("0.30", "+0.10", "0.2"), ("10.02", "-1.99", "12.01"),
    ("92233720368547758.06", "-0.01", "92233720368547758.07"),
])
def test_report_only_normalizes_to_same_signed_candidate(module, market, profit, cost):
    value = candidate(module, dca=False)
    change = value["changes"][0]
    del change["total_cost"]
    change["reported"] = dict(market_value=money(market), unrealized_pl=money(profit), nav_date=value["as_of"])
    normalized = normalize_candidate(value)
    assert normalized["changes"][0]["total_cost"] == money(cost)
    change["total_cost"] = money(cost)
    assert normalize_candidate(value) == normalized
    assert normalize_candidate(normalized) == normalized


@pytest.mark.parametrize(("market", "profit", "code"), [
    ("1", "1.01", "DERIVED_FUND_COST_OUT_OF_RANGE"),
    ("92233720368547758.07", "-0.01", "DERIVED_FUND_COST_OUT_OF_RANGE"),
    ("0.001", "0", "INVALID_EXACT_VALUE"),
    ("2", "-1.111", "INVALID_REPORTED_FUND_VALUE"),
])
def test_report_only_rejects_unrepresentable_fund_cost(market, profit, code):
    value = candidate(dca=False)
    change = value["changes"][0]
    del change["total_cost"]
    change["reported"] = dict(market_value=money(market), unrealized_pl=money(profit), nav_date=None)
    with pytest.raises(ConfirmationError, match=f"^{code}$"):
        normalize_candidate(value)


def test_legacy_cost_only_and_missing_financial_inputs():
    value = candidate(dca=False)
    assert normalize_candidate(value)["changes"][0]["total_cost"] == money()
    del value["changes"][0]["total_cost"]
    with pytest.raises(ConfirmationError):
        normalize_candidate(value)


def run(fee, end=date(2026, 11, 4)):
    return forecast(module='equity', code='017641', bucket='sp500', start=date(2026, 10, 30), end=end,
        units=Decimal('100'), cost=Decimal('150'), applications=[{'date': '2026-11-02', 'amount': '100'}],
        navs={'2026-11-02': {'value': '2', 'observation_id': 'application'},
              '2026-11-04': {'value': '2.1', 'observation_id': 'value'}}, fee=fee, valuation_date=end)


def test_confirmation_is_applied_only_at_the_expected_day():
    result = run({'kind': 'NONE'}, date(2026, 11, 3))
    assert result['expected']['units'] == '100'
    assert result['expected']['total_cost'] == '150.00'
    assert result['applications'][0]['confirmation']['expected_confirmation_date'] == '2026-11-04'


def test_prior_month_pending_application_is_not_lost_or_counted_twice():
    result = forecast(module='equity', code='017641', bucket='sp500', start=date(2026, 10, 30),
        end=date(2026, 11, 3), units=Decimal('100'), cost=Decimal('150'),
        applications=[{'date': '2026-10-28', 'amount': '100'}, {'date': '2026-10-30', 'amount': '100'}],
        navs={'2026-10-30': {'value': '2', 'observation_id': 'application'}},
        fee={'kind': 'NONE'}, valuation_date=None)
    assert result['expected']['units'] == '150.00'
    assert result['expected']['total_cost'] == '250.00'
    assert [row['date'] for row in result['applications']] == ['2026-10-30']


def test_confirmed_free_fee_uses_application_nav_not_confirmation_nav():
    result = run({'kind': 'NONE'})
    assert result['expected'] == dict(units='150.00', total_cost='250.00', market_value='315.00',
        unrealized_pl='65.00', unrealized_return='0.26000000')
    assert result['applications'][0]['nav']['observation_id'] == 'application'


def test_unknown_fee_is_never_assumed_free():
    result = run(None)
    assert result['expected']['units'] is None
    assert result['expected']['unrealized_pl'] is None
    assert result['expected']['total_cost'] == '250.00'
    assert result['reasons'] == ['FEE_UNCONFIRMED']


def test_channel_percentage_fee_is_applied_before_units_rounding():
    result = run({'kind': 'RATE', 'value': '0.01'})
    assert result['applications'][0]['predicted_units'] == '49.51'
    assert result['expected']['units'] == '149.51'


def test_each_application_uses_its_frozen_fee_not_the_current_plan_fee():
    result = forecast(module='equity',code='017641',bucket='sp500',start=date(2026,10,30),end=date(2026,11,5),
        units=Decimal('100'),cost=Decimal('150'),applications=[
            {'date':'2026-11-02','amount':'100','fee':{'kind':'FIXED','value':'1.00'}},
            {'date':'2026-11-03','amount':'100','fee':{'kind':'NONE'}}],
        navs={'2026-11-02':{'value':'2'},'2026-11-03':{'value':'2'}},fee=None,valuation_date=None)
    assert result['expected']['units']=='199.50'
    assert result['expected']['total_cost']=='350.00'
    assert result['applications'][0]['predicted_units']=='49.50'
    assert result['applications'][1]['predicted_units']=='50.00'


def test_signed_report_and_server_side_cost_check():
    money = lambda value: dict(value=value, unit='CNY', scale=2)
    report = dict(market_value=money('100'), unrealized_pl=money('-20'), nav_date='2026-11-04')
    assert reported_values(report, money('120')) == report
    with pytest.raises(ConfirmationError, match='REPORTED_FUND_COST_MISMATCH'):
        reported_values(report, money('100'))


def test_comparison_does_not_rebase_to_reported_values():
    prediction = run({'kind': 'NONE'})
    rows = compare(prediction, dict(units='151', total_cost='260', market_value='315', unrealized_pl='55', unrealized_return='0.21'))
    assert rows['units']['expected'] == '150.00'
    assert rows['units']['difference'] == '1.00'
    assert rows['units']['status'] == 'DIFFERENCE'
    assert prediction['expected']['units'] == '150.00'


def test_one_cent_or_one_hundredth_share_difference_is_not_hidden():
    rows = compare({'expected': {'units': '100', 'total_cost': '200'}}, {'units': '100.01', 'total_cost': '199.99'})
    assert rows['units']['status'] == 'DIFFERENCE'
    assert rows['total_cost']['status'] == 'DIFFERENCE'
