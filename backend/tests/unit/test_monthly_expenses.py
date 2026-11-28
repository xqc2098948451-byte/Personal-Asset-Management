from datetime import date
from decimal import Decimal

import pytest

from pam.accounts.monthly_expenses import cash_budget, validate_budget


def item(name, amount, **fields):
    return dict(id=name, name=name, amount_minor=amount, expense_event_ids=[],
        calibration_event_id=None, calibrated_paid_minor=0, **fields)


def test_recurring_cash_reserve_and_coverage_are_distinct():
    budget = dict(month='2026-10', items=[
        item('monthly', 1000),
        item('due', 700, cadence='ANNUAL', due_month=11, currency='USD', original_amount_minor=100),
        item('old', 100, cadence='ANNUAL', due_month=10),
        item('later', 100, cadence='ANNUAL', due_month=12),
        item('paid', 100, cadence='ANNUAL', due_month=11, settled=True, paid_period='2026'),
    ])
    validate_budget(budget)
    projection = cash_budget(budget, date(2026, 11, 2), [], [], 5000, 200, fx_rate=Decimal('6.705'))
    assert [row['status'] for row in projection['items']] == ['UNPAID', 'DUE_THIS_MONTH', 'OVERDUE', 'UPCOMING', 'PAID']
    assert projection['monthly_total_minor'] == 1000
    assert projection['annual_due_total_minor'] == 771
    assert projection['annual_total_minor'] == 971
    assert projection['annual_monthly_equivalent_minor'] == 81
    assert projection['coverage_monthly_minor'] == 1081
    assert projection['remaining_annual_due_minor'] == 671
    assert projection['available_minor'] == 3129
    next_year = cash_budget(budget, date(2027, 1, 1), [], [], 5000, 200)
    assert not next_year['items'][-1]['settled']
    assert next_year['items'][-1]['status'] == 'UPCOMING'
    assert next_year['items'][1]['fx_missing']


@pytest.mark.parametrize('fields', [dict(cadence='ANNUAL'), dict(cadence='ANNUAL', due_month=True),
    dict(cadence='MONTHLY', due_month=1), dict(currency='EUR'),
    dict(original_amount_minor=2), dict(paid_period='2026-13'), dict(settled=1)])
def test_recurring_validation_is_strict(fields):
    with pytest.raises(ValueError):
        validate_budget(dict(month='2026-11', items=[item('invalid', 123, **fields)]))
