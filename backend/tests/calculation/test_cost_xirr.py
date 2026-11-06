from datetime import date
from decimal import Decimal as D, localcontext
import importlib
import pytest
from pam.calculation.bonds.market_metrics import ContractualBond
from tests.unit.test_bond_purchase_lots import lot


def engine():
    import pam.calculation.bonds as bonds
    assert importlib.util.find_spec(bonds.__name__ + '.cost_xirr') is not None, 'cost XIRR engine missing'
    return importlib.import_module(bonds.__name__ + '.cost_xirr')


def terms():
    return ContractualBond('SYNTH', date(2024, 1, 1), date(2027, 1, 1), D('.04'), 12,
        tuple(date(y, 1, 1) for y in range(2024, 2028)), D(100))


@pytest.mark.parametrize('cost,expected', [('100', '.04'), ('104', '0'), ('110', '-0.05454545454545454545454545455')])
def test_exact_one_year_positive_zero_negative(cost, expected):
    result = engine().calculate_cost_xirr(terms(), [lot('2026-01-01', '100', cost)], date(2026, 1, 1))
    assert abs(result - D(expected)) < D('1e-20')
    if expected == '0':
        assert result == 0  # Avoid a spurious tiny negative return for exact break-even.


def test_act365_leap_year_and_same_day_merge():
    e = engine()
    flows = [(date(2024, 1, 1), D(-100)), (date(2025, 1, 1), D(110))]
    with localcontext() as ctx:
        ctx.prec = 50
        expected = D('1.1') ** (D(365) / 366) - 1
    assert abs(e.xirr(flows) - expected) < D('1e-20')
    assert e.xirr([(flows[0][0], D(-40)), (flows[0][0], D(-60)), flows[1]]) == e.xirr(flows)


def test_multilot_interleaved_coupon_with_negative_prefix_is_solved():
    e = engine()
    lots = [lot('2024-01-01', '100', '100'), lot('2025-06-10', '200', '201')]
    flows = e.purchase_cashflows(terms(), lots, date(2025, 6, 10))
    assert flows == ((date(2024, 1, 1), D(-100)), (date(2025, 1, 1), D(4)),
        (date(2025, 6, 10), D(-201)), (date(2026, 1, 1), D(12)), (date(2027, 1, 1), D(312)))
    rate = e.calculate_cost_xirr(terms(), lots, date(2025, 6, 10))
    assert D('.03') < rate < D('.05')
    with localcontext() as ctx:
        ctx.prec = 50
        residual = sum(v / (1 + rate) ** (D((d - flows[0][0]).days) / 365) for d, v in flows)
    assert abs(residual) < D('1e-18')


@pytest.mark.parametrize('day,cost', [(None, '100'), ('2023-12-31', '100'), ('2027-01-01', '100'), ('2026-01-02', '100'), ('2026-01-01', '0')])
def test_missing_invalid_future_or_zero_cost_unknown(day, cost):
    with pytest.raises(ValueError):
        engine().calculate_cost_xirr(terms(), [lot(day, '100', cost)], date(2026, 1, 1))


def test_multiple_roots_and_no_root_are_not_arbitrarily_selected():
    e = engine()
    # -100 + 230/(1+r) -132/(1+r)^2 has roots 10% and 20%.
    with pytest.raises(ValueError, match='AMBIGUOUS_CASHFLOWS'):
        e.xirr([(date(2025, 1, 1), D(-100)), (date(2026, 1, 1), D(230)), (date(2027, 1, 1), D(-132))])
    for flows in ([(date(2025, 1, 1), D(100))], [(date(2025, 1, 1), D(-100)), (date(2025, 1, 1), D(100))]):
        with pytest.raises(ValueError):
            e.xirr(flows)


def test_bounded_solver_rejects_extreme_rate_and_nonconvergence(monkeypatch):
    e = engine()
    with pytest.raises(ValueError):
        e.xirr([(date(2025, 1, 1), D('-.01')), (date(2025, 1, 2), D('1e15'))])
    monkeypatch.setattr(e, 'MAX_ITERATIONS', 0)
    with pytest.raises(ValueError, match='SOLVE_FAILED'):
        e.xirr([(date(2025, 1, 1), D(-100)), (date(2026, 1, 1), D(104))])


def test_microsoft_documented_xirr_example():
    # Independent published vector: support.microsoft.com/en-us/excel/functions/xirr-function
    value = engine().xirr([(date(2008, 1, 1), D(-10000)), (date(2008, 3, 1), D(2750)),
        (date(2008, 10, 30), D(4250)), (date(2009, 2, 15), D(3250)), (date(2009, 4, 1), D(2750))])
    # Excel's published iterative result is approximate (about 1.5e-9 off the root).
    assert abs(value - D('.373362535')) < D('2e-9')
