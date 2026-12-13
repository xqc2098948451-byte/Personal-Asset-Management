from datetime import date, timedelta
from decimal import Decimal as D
import pytest

from pam.calculation.bonds.market_metrics import ContractualBond
from pam.calculation.bonds.portfolio_trial import curve_freshness, portfolio_cost_return, trial_portfolio, interpolate_curve


DAY=date(2026,1,1)
def instrument(code='T',maturity=date(2028,1,1)):
    terms=ContractualBond(code,DAY,maturity,D('.02'),12,tuple(date(y,1,1) for y in range(2026,maturity.year+1)),D(100))
    return dict(code=code,name=code,category='TREASURY',terms=terms,buy=D('100.5'),sell=D('99.5'),date=DAY,curve_id='CYCC000')


def lot(face='100',cost='100.5',settlement='2026-01-01'):
    money=lambda v:dict(value=v,unit='CNY',scale=2)
    return dict(settlement_date=settlement,face_amount=money(face),total_cost=money(cost))


def data():
    return dict(as_of=DAY,instruments={'T':instrument()},holdings=[dict(code='T',face=D(100),lots=[lot()])],
        benchmark=D('.0218'),curve_date=DAY,curves={'CYCC000':[(D('.25'),D('.02')),(D(10),D('.02'))]})


def request(mode='ADD',**changes):
    return dict(mode=mode,buys=[dict(code='T',units='1',total='100.5')],sells=[],months=6,shift_bp='0',spread_multiplier='1',extra_cash='0')|changes


def test_combined_cost_xirr_matches_cashflows_not_average_yields():
    r=portfolio_cost_return([(instrument()['terms'],[lot()])],DAY)
    expected=((D('2')+D('102')/(1+r))/(1+r))
    assert abs(expected-D('100.5'))<D('0.000001')


def test_missing_purchase_date_never_becomes_today():
    with pytest.raises(ValueError,match='SETTLEMENT_DATE_MISSING'):
        portfolio_cost_return([(instrument()['terms'],[lot(settlement=None)])],DAY)


@pytest.mark.parametrize('mode', ['ADD','EMPTY'])
def test_reference_is_fixed_in_add_and_empty_and_quote_costs_are_not_added_twice(mode):
    result=trial_portfolio(data(),request(mode))
    assert result['benchmark']==D('.0218')
    assert result['after']['cost']==D('201') if mode=='ADD' else result['after']['cost']==D('100.5')
    assert result['purchase_total']==D('100.5')
    assert 'market_ytm' not in result['after']


def test_manual_purchase_total_is_authoritative():
    r=trial_portfolio(data(),request('EMPTY',buys=[dict(code='T',units='1',total='101')]))
    assert r['after']['cost']==D('101')


def test_riding_compares_same_capital_and_includes_bid_ask_drag_without_extra_fees():
    r=trial_portfolio(data(),request('RIDE',sells=[dict(code='T',units='1')],extra_cash='1'))
    assert r['cash_after']==0
    assert r['scenario']['hold_terminal']>r['scenario']['switched_terminal']
    assert 'market_ytm' in r['after']
    assert r['scenario']['curve_date']==DAY
    assert r['scenario']['curve_basis']=='SAME_DAY_CLOSE'


@pytest.mark.parametrize('days, state, basis, reason', [
    (1, 'READY', 'PREVIOUS_CLOSE_SHAPE', None),
    (7, 'READY', 'PREVIOUS_CLOSE_SHAPE', None),
    (10, 'UNKNOWN', 'STALE', 'CURVE_QUOTE_DATE_MISMATCH'),
    (-1, 'UNKNOWN', 'STALE', 'CURVE_QUOTE_DATE_MISMATCH'),
    (None, 'UNKNOWN', 'UNAVAILABLE', 'APPLICABLE_CURVE_MISSING'),
])
def test_riding_curve_date_bands(days, state, basis, reason):
    sample = data()
    if days is None:
        del sample['curve_date']
    else:
        sample['curve_date'] = DAY - timedelta(days=days)
    scenario = trial_portfolio(sample, request('RIDE', buys=[]))['scenario']
    assert (scenario['state'], scenario['curve_basis'], scenario['reason']) == (state, basis, reason)
    assert scenario['curve_date'] == sample.get('curve_date')


def test_riding_requires_applicable_points_and_freshness_requires_quote_date():
    sample = data()
    sample['curves'] = {}
    scenario = trial_portfolio(sample, request('RIDE', buys=[]))['scenario']
    assert scenario['reason'] == 'APPLICABLE_CURVE_MISSING'
    assert scenario['curve_basis'] == 'SAME_DAY_CLOSE'
    assert curve_freshness(DAY, None) == 'UNAVAILABLE'


def test_matured_principal_only_once_and_cash_does_not_compound():
    d=data();d['instruments']['T']=instrument(maturity=date(2027,1,1))
    r=trial_portfolio(d,request('RIDE',buys=[],sells=[],months=12,extra_cash='5'))
    assert r['scenario']['hold_terminal']==D('107')
    assert r['scenario']['switched_terminal']==D('107')


def test_curve_is_not_extrapolated_beyond_three_months_to_ten_years():
    with pytest.raises(ValueError,match='CURVE_TENOR_OUTSIDE'):
        interpolate_curve([(D('.25'),D('.02')),(D(10),D('.03'))],D('.1'))


def test_design_budget_rejects_aggregate_lots_before_solving():
    lots=[lot(face='1',cost='1')] * 128
    with pytest.raises(ValueError,match='AGGREGATE_LOT_BOUND'):
        portfolio_cost_return([(instrument()['terms'],lots)]*3,DAY)


def test_deadline_can_interrupt_the_solver():
    from pam.calculation.bonds.portfolio_trial import calculation_budget
    with pytest.raises(ValueError,match='TRIAL_DEADLINE'):
        with calculation_budget(seconds=0):portfolio_cost_return([(instrument()['terms'],[lot()])],DAY)


def test_zero_residual_lot_does_not_disable_remaining_cost_yield():
    r=portfolio_cost_return([(instrument()['terms'],[lot(face='0',cost='0'),lot()])],DAY)
    assert r>0


def test_zero_lot_fix_is_explicit_for_new_holding_policy_and_keeps_legacy_behavior():
    from pam.calculation.bonds.cost_xirr import calculate_cost_xirr
    positions=[lot(face='0',cost='0',settlement=None),lot()]
    with pytest.raises(ValueError):calculate_cost_xirr(instrument()['terms'],positions,DAY)
    assert calculate_cost_xirr(instrument()['terms'],positions,DAY,ignore_zero_lots=True)>0


@pytest.mark.parametrize('changes', [dict(buys=[dict(code='T',units='-1',total='1')]),dict(mode='LIVE'),
    dict(months=601),dict(sells=[dict(code='T',units='2')])])
def test_invalid_or_oversold_trials_are_rejected(changes):
    with pytest.raises(ValueError):trial_portfolio(data(),request(**(dict(mode='RIDE')|changes)))


@pytest.mark.parametrize('units', ['0.000001', '0.000099', '0.100001', '0.999999'])
def test_trades_require_exact_face_minor(units):
    with pytest.raises(ValueError, match='FACE_BELOW_MINOR_UNIT'):
        trial_portfolio(data(), request('ADD', buys=[dict(code='T', units=units, total='')]))
    with pytest.raises(ValueError, match='FACE_BELOW_MINOR_UNIT'):
        trial_portfolio(data(), request('RIDE', sells=[dict(code='T', units=units)], buys=[]))


@pytest.mark.parametrize('units,remaining,cost,buy', [
    ('0.000100', '99.99', '100.49', False),
    ('1', '0', '0', False),
    ('0.3333', '66.67', '67.00', True),
    ('1', '0', '0', True),
])
def test_sell_conserves_lots(monkeypatch, units, remaining, cost, buy):
    from pam.calculation.bonds import portfolio_trial as trial
    sample = data()
    sample['holdings'][0]['lots'] = [lot('40', '39.99'), lot('60', '60.51')]
    metrics = trial.portfolio_metrics
    def check(rows, *args):
        for row in rows:
            assert sum(D(item['face_amount']['value']) for item in row['lots']) == row['face']
            expected = D('100.5') if row['face'] == 100 else D(cost) + (10 if buy else 0)
            assert sum(D(item['total_cost']['value']) for item in row['lots']) == expected
        return metrics(rows, *args)
    monkeypatch.setattr(trial, 'portfolio_metrics', check)
    buys = [dict(code='T', units='0.1', total='10')] if buy else []
    result = trial_portfolio(sample, request('RIDE', sells=[dict(code='T', units=units)], buys=buys))
    assert result['after']['market_value'] == (D(remaining) + (10 if buy else 0)) * D('.995')
    assert result['after']['cost'] == D(cost) + (10 if buy else 0)
    assert sample['holdings'][0]['face'] == 100
