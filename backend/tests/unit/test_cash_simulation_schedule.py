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


@pytest.mark.parametrize('module,code,bucket,day,expected', [
    ('equity', '017641', None, date(2026, 11, 3), True),
    ('equity', '017641', None, date(2026, 11, 26), False),
    ('equity', '017641', None, date(2027, 1, 4), False),
    ('equity', '021707', 'china_low_vol_dividend', date(2026, 11, 3), True),
    ('gold', '000307', None, date(2026, 11, 3), True),
    ('gold', '000307', None, date(2026, 11, 7), False),
    ('equity', '999999', None, date(2026, 11, 3), False),
])
def test_workday_plan_uses_its_fund_subscription_calendar(module, code, bucket, day, expected):
    from pam.jobs.cash_simulation import eligible_plans

    projected = {'state': 'READY', 'simulation_plans': [
        {'plan_id': 'p', 'plan_revision_id': 'r', 'enabled': True, 'as_of_date': '2026-01-01'}]}
    plans = [{'plan_id': 'p', 'revision_id': 'r', 'active': True,
        'frequency_kind': 'WORKDAY', 'effective_date': '2026-01-01',
        'module': module, 'code': code, 'bucket': bucket}]
    assert bool(eligible_plans(projected, plans, day)) is expected

def test_simulation_permission_must_match_purchase_channel_and_never_clip_limits():
    from pam.jobs.cash_simulation import permission_reason
    direct=dict(purchase_terms={'channel':'MANAGER_OWN_DIRECT'})
    other=dict(purchase_terms={'channel':'OTHER'})
    assert permission_reason(direct,dict(state='NORMAL',channel='ALL_CHANNELS')) is None
    assert permission_reason(other,dict(state='NORMAL',channel='ALL_CHANNELS')) is None
    assert permission_reason(other,dict(state='NORMAL',channel='OTHER'))=='DCA_PURCHASE_CHANNEL_REQUIRES_REVIEW'
    assert permission_reason(other,dict(state='NORMAL',channel='MANAGER_OWN_DIRECT'))=='DCA_PURCHASE_CHANNEL_REQUIRES_REVIEW'
    assert permission_reason(direct,dict(state='CONSTRAINED',channel='ALL_CHANNELS',limit_text='100'))=='DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
