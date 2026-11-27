from datetime import timedelta
from decimal import Decimal, localcontext

import pytest

from pam.calculation.bonds.budget import calculation_budget
from pam.calculation.bonds.market_metrics import ContractualBond, add_months, calculate_market_metrics
from pam.calculation.bonds.rollover_recommendations import rollover_recommendations
from tests.calculation.test_portfolio_trial import DAY


def bond(code, days, *, price='100', category='TREASURY', curve_id='CYCC000'):
    maturity = DAY + timedelta(days=days)
    schedule = tuple(add_months(maturity, -12 * i) for i in range(12, -1, -1))
    terms = ContractualBond(code, schedule[0], maturity, Decimal(0), 12, schedule, Decimal(100))
    return dict(code=code, name=code, category=category, terms=terms, buy=Decimal(price), curve_id=curve_id)


def inputs(*items, curves=None, holdings=()):
    return dict(as_of=DAY, curve_date=DAY, instruments={item['code']: item for item in items},
                holdings=holdings, curves=curves or {})


def points(*pairs):
    return [(Decimal(years), Decimal(rate)) for years, rate in pairs]


def test_rolling_uses_act365_limit_and_ranks_buy_yield_then_held_quarter_then_code():
    result = rollover_recommendations(inputs(
        bond('F', 547), bond('C', 547), bond('B', 547), bond('A', 547),
        bond('0', 365), bond('YIELD_FIRST', 365, price='99'), bond('TOO_LONG', 548),
        bond('MATURED', 0), bond('INVALID_PRICE', 300, price='0'),
        holdings=[
            dict(code='UNQUOTED', face=Decimal(100), maturity_date=DAY + timedelta(days=550)),
            dict(code='ZERO', face=Decimal(0), maturity_date=DAY + timedelta(days=366)),
        ],
    ))
    assert [row['code'] for row in result['rolling']] == ['YIELD_FIRST', '0', 'A', 'B', 'C']
    assert [row['same_quarter_overlap'] for row in result['rolling']] == [False, False, True, True, True]
    row = result['rolling'][0]
    terms = bond(row['code'], 365)['terms']
    metrics = calculate_market_metrics(terms, DAY, Decimal(99))
    assert row == dict(code='YIELD_FIRST', name='YIELD_FIRST', bond_type='TREASURY', buy_price=Decimal(99),
                       maturity_date=terms.maturity, remaining_years=Decimal(1), buy_ytm=metrics['ytm'],
                       modified_duration=metrics['modified_duration'], same_quarter_overlap=False)


def test_riding_scores_each_category_curve_and_recomputes_when_curve_shape_changes():
    curves = {
        'CYCC000': points(('.25', '.01'), ('1', '.01'), ('2', '.02'), ('4', '.019'), ('10', '.019')),
        'CYCC021': points(('.25', '.01'), ('1', '.01'), ('7', '.01'), ('8', '.015'), ('10', '.015')),
        'CYCC023': points(('.25', '.01'), ('.5', '.012'), ('10', '.012')),
    }
    sample = inputs(
        *(bond(code, 730) for code in ('T4', 'T3', 'T2', 'T1', 'T0')),
        bond('LONG', 8 * 365, category='CDB', curve_id='CYCC021'),
        bond('OUTSIDE', 366), bond('EXACTLY_ONE_YEAR', 365), bond('INVERTED', 3 * 365),
        bond('NONPOSITIVE_PRICE', 730, price='0'), bond('NO_CURVE', 730, curve_id='MISSING'),
        curves=curves, holdings=[dict(code='T0', face=Decimal(100))],
    )
    result = rollover_recommendations(sample)
    assert result['riding_status'] == 'READY' and result['riding_reason'] is None
    assert [row['code'] for row in result['riding']] == ['LONG', 'T0', 'T1', 'T2', 'T3']
    long = result['riding'][0]
    assert long['bond_type'] == 'CDB'
    assert long['curve_roll_yield'] == Decimal('.005')
    with localcontext() as ctx:
        ctx.prec = 50
        assert long['estimated_roll_return'] == long['modified_duration'] * long['curve_roll_yield']
        assert long['estimated_1y_total_return'] == long['buy_ytm'] + long['estimated_roll_return']
    assert result['steepest_segments'] == [
        dict(curve_id='CYCC000', from_years=Decimal(1), to_years=Decimal(2), annual_slope=Decimal('.01')),
        dict(curve_id='CYCC023', from_years=Decimal('.25'), to_years=Decimal('.5'), annual_slope=Decimal('.008')),
    ]
    sample['curves']['CYCC021'] = points(('.25', '.02'), ('10', '.02'))
    updated = rollover_recommendations(sample)
    assert [row['code'] for row in updated['riding']] == ['T0', 'T1', 'T2', 'T3', 'T4']


def test_short_bonds_can_qualify_for_both_lists_if_the_curve_covers_both_tenors():
    sample = inputs(bond('BOTH', 547), bond('RIDE_ONLY', 548), bond('ROLL_ONLY', 366),
                    curves={'CYCC000': points(('.25', '.01'), ('2', '.03'))})
    result = rollover_recommendations(sample)
    assert [row['code'] for row in result['rolling']] == ['BOTH', 'ROLL_ONLY']
    assert {row['code'] for row in result['riding']} == {'BOTH', 'RIDE_ONLY'}


def test_equal_riding_total_return_favors_larger_roll_return(monkeypatch):
    from pam.calculation.bonds import rollover_recommendations as module

    def market_metrics(terms, as_of, buy):
        ytm = Decimal('.04') if terms.code == 'A' else Decimal('.02')
        return dict(ytm=ytm, modified_duration=Decimal(2))

    monkeypatch.setattr(module, 'calculate_market_metrics', market_metrics)
    sample = inputs(bond('A', 730), bond('Z', 730, curve_id='CYCC021'), curves={
        'CYCC000': points(('1', '.01'), ('2', '.02')),
        'CYCC021': points(('1', '.01'), ('2', '.03')),
    })
    rows = rollover_recommendations(sample)['riding']
    assert [row['estimated_1y_total_return'] for row in rows] == [Decimal('.06')] * 2
    assert [row['code'] for row in rows] == ['Z', 'A']


@pytest.mark.parametrize('days, basis, status, reason', [
    (0, 'SAME_DAY_CLOSE', 'EMPTY', 'CURVE_FLAT_OR_INVERTED'),
    (1, 'PREVIOUS_CLOSE_SHAPE', 'EMPTY', 'CURVE_FLAT_OR_INVERTED'),
    (8, 'STALE', 'UNAVAILABLE', 'CURVE_STALE'),
    (None, 'UNAVAILABLE', 'UNAVAILABLE', 'CURVE_UNAVAILABLE'),
])
def test_riding_status_preserves_independent_rolling(days, basis, status, reason):
    sample = inputs(bond('SHORT', 500), curves={'CYCC000': points(('.25', '.02'), ('10', '.02'))})
    sample['curve_date'] = None if days is None else DAY - timedelta(days=days)
    result = rollover_recommendations(sample)
    assert result['curve_date'] == sample['curve_date']
    assert (result['curve_basis'], result['riding_status'], result['riding_reason']) == (basis, status, reason)
    assert result['riding'] == result['steepest_segments'] == []
    assert [row['code'] for row in result['rolling']] == ['SHORT']


def test_recommendation_budget_interrupts_work_inside_the_calculation():
    checks = iter([False, False, True])
    with calculation_budget(cancelled=lambda: next(checks)):
        with pytest.raises(ValueError, match='TRIAL_DEADLINE'):
            rollover_recommendations(inputs(bond('T', 365)))
