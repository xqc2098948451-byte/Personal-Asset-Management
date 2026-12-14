from datetime import date
from decimal import Decimal as D

import pytest

from pam.calculation.portfolio_trial import NegativeBalance, simulate


def trial(**changes):
    amounts = dict(personal_total=D(200), strategic_base=D(140), cash_total=D(50), cash=D(50),
                   pending_investment=D(0), equity=D(100), sp500=D(50), nasdaq100=D(25),
                   china_low_vol_dividend=D(25), bond=D(40), gold=D(10))
    return simulate(amounts, {'equity': (D('.5'), D('.7'))}, {k: D(v) for k, v in changes.items()},
                    floor_inputs=dict(eligible=1000, requirements=dict(
                        fixed=1000, liabilities=[], day=date(2026, 1, 1))))


def test_cap_floor_and_gaps():
    data = trial(cash='-10.01', sp500='10.01')
    old, new = data['before'], data['after']
    assert old['over_cap'] is False and new['over_cap'] is True
    assert old['rows']['equity']['boundary_gap'] == -2
    assert old['rows']['equity']['midpoint_gap'] == -16
    assert data['floor_delta'] == D('10.01')
    assert new['personal_total'] == 200 and new['strategic_base'] == D('150.01')
    assert trial(bond='-10')['floor_delta'] == 10
    assert trial(nasdaq100='-25', sp500='-50', china_low_vol_dividend='-25')['after']['us_share'] is None


@pytest.mark.parametrize('key', ['cash', 'bond', 'gold', 'nasdaq100', 'sp500', 'china_low_vol_dividend'])
def test_negative(key):
    with pytest.raises(NegativeBalance):
        trial(**{key: '-51'})
