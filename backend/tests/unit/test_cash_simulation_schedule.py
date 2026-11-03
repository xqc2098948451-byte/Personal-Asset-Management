from datetime import date

import pytest


@pytest.mark.parametrize('kind,start,day,expected', [
    ('DAILY', date(2026, 11, 3), date(2026, 11, 2), False),
    ('DAILY', date(2026, 11, 3), date(2026, 11, 4), True),
    ('WEEKLY', date(2026, 10, 30), date(2026, 11, 6), True),
    ('WEEKLY', date(2026, 10, 30), date(2026, 11, 5), False),
    ('MONTHLY', date(2026, 1, 31), date(2026, 2, 28), True),
    ('MONTHLY', date(2026, 1, 31), date(2026, 2, 27), False),
])
def test_due_date_uses_existing_plan_effective_date(kind, start, day, expected):
    from pam.jobs.cash_simulation import due_on
    assert due_on(kind, start, day) is expected


def test_unconfigured_cash_has_no_automatic_commands():
    from pam.jobs.cash_simulation import eligible_plans
    assert eligible_plans({'state': 'UNSET', 'simulation_plans': []}, [], date(2026,11,3)) == []


def test_changed_plan_revision_needs_explicit_reenable():
    from pam.jobs.cash_simulation import eligible_plans
    projected = {'state':'READY','simulation_plans':[{'plan_id':'p','plan_revision_id':'old','enabled':True,'as_of_date':'2026-11-01'}]}
    plans = [{'plan_id':'p','revision_id':'new','active':True,'frequency_kind':'DAILY','effective_date':'2026-11-01'}]
    assert eligible_plans(projected, plans, date(2026,11,3)) == []
