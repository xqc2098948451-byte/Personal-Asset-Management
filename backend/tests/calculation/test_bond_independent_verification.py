from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D, localcontext, ROUND_HALF_UP
from uuid import UUID

import pytest
from pam.accounts.investment_settlement import remaining_cost, resize_purchase_lots
from pam.calculation import bonds as b
from pam.calculation.bonds.cost_xirr import calculate_cost_xirr, purchase_cashflows
from pam.calculation.bonds.market_metrics import ContractualBond, calculate_market_metrics, price_at_yield
from pam.calculation.bonds.portfolio_trial import trial_portfolio
from pam.calculation.bonds.rollover_recommendations import rollover_recommendations
from pam.core.references import RevisionRef
from pam.market.adapters.chinabond_abc import _project_rows
from tests.collector.test_bond_quotes import candidate, normalize, DAY
from tests.calculation.bond_verification_vectors import (
    build_discrepancy_report, compare_metric, comparability, dcf, reference, schedule)


def single(dates, day, coupon, frequency, price, face):
    terms = b.BondTerms('CNY', dates[0], dates[0], dates[-1], b.CouponType.FIXED, coupon, dates)
    conventions = b.BondConventions(
        day_count=b.DayCountConvention.ACTUAL_365_FIXED, compounding=b.YieldCompounding.COMPOUNDED,
        frequency=b.YieldFrequency.ANNUAL if frequency == 1 else b.YieldFrequency.SEMIANNUAL,
        payment_calendar=b.PaymentCalendar.NULL, business_day_convention=b.BusinessDayConvention.UNADJUSTED,
        settlement_days=0, include_settlement_date_flows=False)
    quote = b.BondQuote(b.QuoteSide.CLIENT_SELL, b.PriceBasis.DIRTY, price, b.PRICE_UNIT_PER_100, None, day)
    calc = b.BondCalculationInput(face, terms, conventions, quote, day, day,
                                  RevisionRef('bond_instrument_revision', UUID(int=1), 1))
    return b.calculate_single_bond(calc)


@pytest.mark.parametrize('frequency', [1, 2])
@pytest.mark.parametrize('day,rate,coupon', [
    ('2024-01-01', '.06', '.04'), ('2024-01-01', '.04', '.04'), ('2024-01-01', '.02', '.04'),
    ('2024-02-29', '-.01', '.04'), ('2024-12-31', '.03', '.04'), ('2025-01-01', '.03', '.04'),
    ('2025-01-02', '.03', '.04'), ('2026-12-31', '.03', '.04'), ('2024-02-29', '.03', '0')])
def test_regular(day, rate, coupon, frequency):
    day, y, c, face = date.fromisoformat(day), D(rate), D(coupon), D('1234.56')
    dates = schedule(frequency)
    expected = dcf(dates, day, c, frequency, y, fixed=True)
    ql = reference(dates, day, c, frequency, y, fixed=True)
    price = expected['price'].quantize(D('1e-18'))
    actual = single(dates, day, c, frequency, price, face)
    config = dict(manifest=actual.input_manifest, yield_rate=rate, schedule=list(map(str, dates)))
    checks = [compare_metric('QL', key, expected[key], value, config) for key, value in ql.items()]
    for key, target, metric in [
            ('price', expected['price']-expected['accrued'], actual.clean_price_per_100),
            ('accrued', expected['accrued'], actual.accrued_per_100),
            ('market_value', price*face/100, actual.market_value), ('ytm', y, actual.calculated_ytm),
            ('duration', expected['duration'], actual.modified_duration),
            ('dv01', expected['dv01']*face/100, actual.dv01)]:
        checks.append(compare_metric('single', key, target, metric.value, config))
    terms = ContractualBond('X', dates[0], dates[-1], c, 12//frequency, dates, D(100))
    config = dict(config, contractual_day_count='ACT_ACT_BOND', period_months=terms.period_months)
    expected = dcf(dates, day, c, frequency, y)
    ql = reference(dates, day, c, frequency, y)
    checks.extend(compare_metric('QL_ACT_ACT', key, expected[key], value, config) for key, value in ql.items())
    price = expected['price']
    metrics = calculate_market_metrics(terms, day, price)
    flag = comparability(terms.period_months, sum(d > day for d in dates))
    if flag == 'COMPARABLE':
        assert metrics['compounding'] == 'COMPOUNDED'
        for field, target, value in [('price', ql['price'], price_at_yield(terms, day, y)),
                                     ('ytm', y, metrics['ytm']), ('duration', ql['duration'], metrics['modified_duration']),
                                     ('dv01', ql['dv01'], metrics['dv01_per_100'])]:
            checks.append(compare_metric('contract', field, target, value, config))
    else:
        assert flag == 'NON_COMPARABLE' and metrics['compounding'] == 'SIMPLE'
        assert abs(metrics['ytm'] - (D(104)/price-1)*365) < D('1e-23')
    failure = build_discrepancy_report(checks)
    assert failure is None, failure


def test_maturity_and_report():
    dates = schedule(1)
    result = single(dates, dates[-1], D('.04'), 1, D(100), D(200))
    assert result.calculated_ytm.value is None
    with pytest.raises(ValueError, match='MATURED'):
        calculate_market_metrics(ContractualBond('X', dates[0], dates[-1], D('.04'), 12, dates, D(100)),
                                 dates[-1], D(100))
    assert comparability(6, 2, 'ACT365') == 'NON_COMPARABLE'
    first = compare_metric('bad', 'price', D(1), D(2), {'basis': 'DIRTY'})
    assert build_discrepancy_report([None, first, {}])['abs_diff'] == '1'


def test_bank_direction_through_trial_and_rollover():
    rows = _project_rows(dict(cashBondList=[dict(bondCode='999999', bondNameAbbr='ABC', bondFeature='记账式国债',
        couponIntrstRate='0', remTerm='0.5', sellDirtyPrice='101.25', buyDirtyPrice='99.125',
        bondMaturityStr='1年', curTimeStr='15:04:05')]))
    sides = {s.side: D(s.price) for s in normalize(replace(candidate(), rows=rows)).sides}
    assert sides == {'CLIENT_BUY': D('101.25'), 'CLIENT_SELL': D('99.125')}
    end = DAY + timedelta(days=180)
    terms = ContractualBond('X', DAY, end, D(0), 0, (DAY, end), D(100))
    item = dict(date=DAY, terms=terms, buy=sides['CLIENT_BUY'], sell=sides['CLIENT_SELL'], name='X', category='TREASURY')
    data = dict(as_of=DAY, instruments={'X': item}, holdings=[], curves={}, benchmark=None)
    request = dict(mode='ADD', buys=[dict(code='X', units='2', total='')], sells=[], months=1,
                   shift_bp='0', spread_multiplier='1', extra_cash='0')
    result = trial_portfolio(data, request)
    assert result['purchase_total'] == D('202.50') and result['after']['market_value'] == D('198.25')
    data['holdings'] = [dict(code='X', face=D(200), lots=[lot(DAY, 20000, 20250)])]
    sale = trial_portfolio(data, dict(request, mode='RIDE', buys=[], sells=[dict(code='X', units='1')]))
    assert sale['sale_total'] == D('99.125')
    roll = rollover_recommendations(data)['rolling'][0]
    assert roll['buy_price'] == D('101.25')
    assert abs(roll['buy_ytm'] - (100/D('101.25')-1)*365/180) < D('1e-25')


def lot(day, face, cost):
    def money(value):
        return dict(value=format(D(value)/100, '.2f'), scale=2, unit='CNY')
    return dict(settlement_date=str(day), face_amount=money(face), total_cost=money(cost))


def test_small_lots_and_liquidation():
    dates = schedule(1)
    terms = ContractualBond('X', dates[0], dates[-1], D('.04'), 12, dates, D(100))
    lots = [lot(date(2024, 1, i), i*101, i*99) for i in range(1, 9)]
    face, cost = 3636, 3564
    realized = 0
    as_of = date(2024, 2, 29)
    for sale in (19, 713, 2903, 1):
        with localcontext() as ctx:
            ctx.prec = 50
            flows = [(date.fromisoformat(l['settlement_date']), -D(l['total_cost']['value']))
                     for l in lots if D(l['face_amount']['value'])]
            flows += [(d, D(face) * (104 if d == dates[-1] else 4)/10000) for d in dates[-3:]]
            assert purchase_cashflows(terms, lots, as_of, ignore_zero_lots=True) == tuple(flows)
            r = calculate_cost_xirr(terms, lots, as_of, ignore_zero_lots=True)
            residual = abs(sum(cf/(1+r)**(D((d-flows[0][0]).days)/365) for d, cf in flows))
            scaled = residual/sum(abs(v) for _, v in flows)
            report = build_discrepancy_report(compare_metric('XIRR', k, D(0), v,
                dict(day_count='ACT/365', flows=str(flows), rate=str(r))) for k, v in
                [('residual', residual), ('scaled', scaled)])
            assert report is None, report
        remaining = face-sale
        new_cost = remaining_cost(cost, face, remaining)
        assert new_cost == (D(cost)*remaining/face).quantize(D(1), rounding=ROUND_HALF_UP)
        lots = resize_purchase_lots(lots, face, remaining, new_cost)
        realized += cost-new_cost
        face, cost = remaining, new_cost
        for key, total in [('face_amount', face), ('total_cost', cost)]:
            assert sum(D(l[key]['value'])*100 for l in lots) == total
        assert cost+realized == 3564
    assert face == cost == 0 and realized == 3564
    with pytest.raises(ValueError, match='CASHFLOWS_INVALID'):
        calculate_cost_xirr(terms, lots, as_of, ignore_zero_lots=True)
