"""Reference-based contractual-date metrics; no live admission or source IO."""
from datetime import date
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP, localcontext
import pytest


def terms(*,coupon='0.04',months=6,start=date(2025,1,1),maturity=date(2027,1,1),redemption='100'):
    from pam.calculation.bonds.market_metrics import ContractualBond
    schedule=(start,date(2025,7,1),date(2026,1,1),date(2026,7,1),maturity)if months==6 else(start,date(2026,1,1),maturity)
    return ContractualBond('250003',start,maturity,D(coupon),months,schedule,D(redemption))


def test_par_coupon_price_yield_roundtrip_and_positive_risk():
    from pam.calculation.bonds.market_metrics import calculate_market_metrics,price_at_yield
    t=terms();day=t.start
    assert abs(price_at_yield(t,day,D('0.04'))-D(100))<D('1e-20')
    result=calculate_market_metrics(t,day,D(100))
    assert abs(result['ytm']-D('0.04'))<D('1e-18')
    assert result['modified_duration']>0 and result['dv01_per_100']>0
    y=result['ytm'];h=D('0.0001')
    assert abs(result['dv01_per_100']-(price_at_yield(t,day,y-h)-price_at_yield(t,day,y+h))/2)<D('1e-20')


def test_last_period_simple_yield_and_duration_have_closed_form():
    from pam.calculation.bonds.market_metrics import ContractualBond,calculate_market_metrics
    t=ContractualBond('250003',date(2026,1,1),date(2027,1,1),D('0.02'),12,(date(2026,1,1),date(2027,1,1)),D(100))
    result=calculate_market_metrics(t,t.start,D(100))
    assert abs(result['ytm']-D('0.02'))<D('1e-20')
    with localcontext()as c:
        c.prec=50
        assert abs(result['modified_duration']-D(1)/D('1.02'))<D('1e-20')


def test_discount_redemption_and_quote_direction_are_not_issue_price():
    from pam.calculation.bonds.market_metrics import ContractualBond,calculate_market_metrics
    t=ContractualBond('269968',date(2026,10,28),date(2027,4,28),D(0),0,(date(2026,10,28),date(2027,4,28)),D(100))
    buy=calculate_market_metrics(t,t.start,D('99.44'))
    sell=calculate_market_metrics(t,t.start,D('99.40'))
    assert buy['ytm']>0 and sell['ytm']>buy['ytm']
    assert abs(buy['ytm']-((D(100)/D('99.44')-1)*D(365)/D(182)))<D('1e-20')


def test_irregular_schedule_is_explicitly_rejected_and_due_flow_is_not_refunded():
    from pam.calculation.bonds.market_metrics import ContractualBond,calculate_market_metrics
    with pytest.raises(ValueError,match='SCHEDULE'):
        ContractualBond('250003',date(2025,1,1),date(2027,1,1),D('.04'),6,(date(2025,1,1),date(2027,1,1)),D(100))
    t=terms()
    with pytest.raises(ValueError,match='MATURED'):calculate_market_metrics(t,t.maturity,D(100))


def test_negative_yield_roundtrip_and_nonpositive_price_rejection():
    from pam.calculation.bonds.market_metrics import calculate_market_metrics,price_at_yield
    t=terms();day=date(2025,2,1);price=price_at_yield(t,day,D('-.01'))
    assert abs(calculate_market_metrics(t,day,price)['ytm']-D('-.01'))<D('1e-18')
    with pytest.raises(ValueError,match='PRICE'):calculate_market_metrics(t,day,D(0))


def test_semiannual_last_period_uses_periodic_compounding():
    from pam.calculation.bonds.market_metrics import calculate_market_metrics,price_at_yield
    t=terms();day=date(2026,10,1);y=D('.03')
    with localcontext()as c:
        c.prec=50
        fraction=D((t.maturity-day).days)/D((t.maturity-date(2026,7,1)).days)
        expected=D(102)/(1+y/2)**fraction
        assert abs(price_at_yield(t,day,y)-expected)<D('1e-30')
        assert abs(calculate_market_metrics(t,day,expected)['ytm']-y)<D('1e-20')


@pytest.mark.parametrize('nominal', [D('.04'), D('-.01')])
def test_effective_annual_yield_and_sensitivity_preserve_the_periodic_price(nominal):
    from pam.calculation.bonds.market_metrics import calculate_market_metrics, effective_annual_metrics, price_at_yield

    bond = terms()
    day = date(2025, 2, 1)
    with localcontext() as ctx:
        ctx.prec = 50
        price = price_at_yield(bond, day, nominal)
        periodic = calculate_market_metrics(bond, day, price)
        annual = effective_annual_metrics(bond, day, periodic)
        rate = (1 + nominal / 2) ** 2 - 1
        assert abs(annual['ytm'] - rate) < D('1e-23')
        assert abs(annual['modified_duration'] - periodic['modified_duration'] / (1 + nominal / 2)) < D('1e-23')
        down = 2 * ((1 + rate - D('.0001')).sqrt() - 1)
        up = 2 * ((1 + rate + D('.0001')).sqrt() - 1)
        assert abs(annual['dv01_per_100'] - (price_at_yield(bond, day, down) - price_at_yield(bond, day, up)) / 2) < D('1e-23')


def test_effective_annual_metrics_replay_under_different_ambient_rounding():
    from pam.calculation.bonds.market_metrics import calculate_market_metrics, effective_annual_metrics

    bond = terms(months=12)
    settlement = date(2026, 10, 28)
    original = calculate_market_metrics(bond, settlement, D('99.11'))
    with localcontext(rounding=ROUND_DOWN):
        first = effective_annual_metrics(bond, settlement, original)
    with localcontext(rounding=ROUND_UP):
        assert effective_annual_metrics(bond, settlement, original) == first


@pytest.mark.parametrize('price', [D('103'), D('50')])
def test_one_day_effective_rate_does_not_make_unsupported_metrics_fatal(price):
    from pam.calculation.bonds.market_metrics import ContractualBond, calculate_market_metrics, effective_annual_metrics

    bond = ContractualBond('269968', date(2026, 10, 28), date(2027, 4, 28), D(0), 0,
                           (date(2026, 10, 28), date(2027, 4, 28)), D(100))
    settlement = date(2027, 4, 27)
    original = calculate_market_metrics(bond, settlement, price)
    annual = effective_annual_metrics(bond, settlement, original)
    assert annual['dv01_per_100'] is None
    if price > 100:
        assert -1 < annual['ytm'] < D('-.9999')
        assert annual['modified_duration'] > 0
    else:
        assert annual['ytm'] is None
