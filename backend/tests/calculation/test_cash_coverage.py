from dataclasses import replace

import pytest

from .helpers import D
from .test_allocation import vector


def test_udr015_coverage_uses_all_cash_and_cash_fixed_expenses_with_provenance():
    from pam.calculation.allocation import calculate_allocation
    from pam.calculation.goals import cash_living_expense_coverage
    ctx, inputs = vector()
    allocation = calculate_allocation(ctx, inputs)
    fixed = replace(allocation.cash_total, value=D('3'), unit='CNY_PER_MONTH')
    result = cash_living_expense_coverage(ctx, allocation.cash_total, fixed)
    assert result.value == D('5')
    assert result.unit == 'months'
    assert result.provenance == allocation.cash_total.provenance
    assert result.input_dates == allocation.cash_total.input_dates


@pytest.mark.parametrize('value,reason', [(None, 'EXPENSE_MISSING'), (D('0'), 'EXPENSE_NONPOSITIVE')])
def test_missing_or_zero_cash_fixed_expense_never_becomes_zero_coverage(value, reason):
    from pam.calculation.allocation import calculate_allocation
    from pam.calculation.goals import cash_living_expense_coverage
    ctx, inputs = vector()
    allocation = calculate_allocation(ctx, inputs)
    fixed = None if value is None else replace(allocation.cash_total, value=value, unit='CNY_PER_MONTH')
    result = cash_living_expense_coverage(ctx, allocation.cash_total, fixed)
    assert result.value is None and result.not_evaluated_reason == reason
