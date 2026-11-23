import pytest
from datetime import date


def revision(**changes):
    return dict(revision_id='r1',as_of_date='2026-10-30',effective_date='2026-10-30',
        active=True,amount_minor=10000,frequency_kind='DAILY',purchase_terms={'schema_version':1,'channel':'MANAGER_OWN_DIRECT','fee_amount':'0'}) | changes


def test_daily_closed_dates_accumulate_and_preserve_original_month_and_revision():
    from pam.accounts.dca_schedule import project_schedule
    result=project_schedule([revision()],date(2026,10,31),date(2026,11,2),
        lambda day:'OPEN' if day.day==2 else 'CLOSED')
    assert [(r['date'],r['amount_minor']) for r in result['applications']]==[('2026-11-02',30000)]
    assert [r['date'] for r in result['applications'][0]['origins']]==['2026-10-31','2026-11-01','2026-11-02']
    assert result['accrued_by_month']=={'2026-10':10000,'2026-11':20000}


def test_workday_unknown_remains_unresolved_and_does_not_claim_zero_budget():
    from pam.accounts.dca_schedule import project_schedule
    result=project_schedule([revision(frequency_kind='WORKDAY')],date(2026,11,1),date(2026,11,3),
        lambda day:'UNKNOWN' if day.day==1 else 'OPEN')
    assert result['state']=='UNKNOWN'
    assert result['reasons']==['DCA_CALENDAR_UNKNOWN']
    assert result['unresolved'][0]['date']=='2026-11-01'


def test_pause_keeps_old_accrual_without_adding_new_natural_dates():
    from pam.accounts.dca_schedule import project_schedule
    result=project_schedule([revision(),revision(revision_id='paused',as_of_date='2026-11-01',active=False)],
        date(2026,10,31),date(2026,11,2),lambda day:'OPEN' if day.day==2 else 'CLOSED')
    assert result['applications'][0]['amount_minor']==10000
    assert result['applications'][0]['origins'][0]['revision_id']=='r1'


@pytest.mark.parametrize('status', ['CLOSED', 'UNKNOWN'])
@pytest.mark.parametrize('recreate_day', [1, 3])
def test_removal_discards_unapplied_accrual_without_poisoning_new_plan(status, recreate_day):
    from pam.accounts.dca_schedule import project_schedule

    new_date = f'2026-11-0{recreate_day}'
    removed = revision(revision_id='removed', as_of_date='2026-11-01', active=False, removed=True)
    recreated = revision(revision_id='recreated', as_of_date=new_date, effective_date=new_date)
    result = project_schedule([revision(), removed, recreated], date(2026, 10, 31), date(2026, 11, recreate_day),
        lambda day: status if day.day == 31 else 'OPEN')
    assert result['state'] == 'READY'
    assert [(row['date'], row['amount_minor']) for row in result['applications']] == [(new_date, 10000)]
    assert result['unresolved'] == []


def test_removed_plan_does_not_reserve_unapplied_amount_in_current_or_future_budget():
    from pam.accounts.dca_schedule import project_budget

    removed = revision(revision_id='removed', as_of_date='2026-11-01', active=False, removed=True)
    plan = dict(plan_id='p', module='equity', code='x', bucket=None, revisions=[revision(), removed])
    budget = project_budget([plan], date(2026, 11, 1), date(2026, 12, 31), [],
        lambda plan, day: 'CLOSED' if day.month == 10 else 'OPEN')
    assert budget['unresolved'] == []
    assert [(row['remaining_minor'], row['reserve_minor']) for row in budget['months'].values()] == [(0, 0), (0, 0)]


def test_fee_tier_is_selected_after_combining_closed_natural_dates(monkeypatch):
    from pam.accounts.dca_schedule import project_schedule
    from pam.accounts import dca_purchase
    quoted=[]
    original=dca_purchase.purchase_quote
    def quote(amount,terms):
        quoted.append(amount)
        return original(amount,terms)
    monkeypatch.setattr(dca_purchase,'purchase_quote',quote)
    result=project_schedule([revision()],date(2026,11,1),date(2026,11,3),lambda day:'OPEN' if day.day==3 else 'CLOSED')
    assert quoted==['300']
    assert result['applications'][0]['quote']['net']=='300.00'

def test_missed_open_execution_is_retained_until_next_actual_application():
    from pam.accounts.dca_schedule import project_schedule
    result=project_schedule([revision()],date(2026,11,1),date(2026,11,3),lambda day:'OPEN',
        execute_on=lambda day:day.day==3)
    assert result['applications'][0]['amount_minor']==30000
    assert len(result['applications'][0]['origins'])==3

def test_budget_comes_from_actual_active_plans_and_retains_unknown_months():
    from pam.accounts.dca_schedule import project_budget
    plan=dict(plan_id='p',module='equity',code='x',bucket=None,revisions=[revision()])
    budget=project_budget([plan],date(2026,11,2),date(2026,11,30),[],lambda plan,day:'OPEN')
    assert budget['months']['2026-11']['accrued_minor']==300000
    assert budget['months']['2026-11']['remaining_minor']==290000
    assert budget['months']['2026-11']['application_minor']==300000
    plan['revisions']=[revision(frequency_kind='WORKDAY')]
    budget=project_budget([plan],date(2026,11,2),date(2026,11,30),[],lambda plan,day:'UNKNOWN')
    assert budget['months']['2026-11']['remaining_minor'] is None

def test_cross_month_budget_separates_source_month_and_application_and_subtracts_today_once():
    from pam.accounts.dca_schedule import project_budget
    plan=dict(plan_id='p',module='equity',code='x',bucket=None,revisions=[revision(as_of_date='2026-10-31',effective_date='2026-10-31')])
    calendar=lambda plan,day:'CLOSED' if day in (date(2026,10,31),date(2026,11,1)) else 'OPEN'
    budget=project_budget([plan],date(2026,11,2),date(2026,11,30),[],calendar)
    row=budget['months']['2026-11']
    assert row['accrued_minor']==300000
    assert row['application_minor']==310000
    assert row['remaining_minor']==310000
    events=[dict(kind='SIMULATED_INVESTMENT',plan_id='p',as_of_date='2026-11-02')]
    after=project_budget([plan],date(2026,11,2),date(2026,11,30),events,calendar)['months']['2026-11']
    assert after['remaining_minor']==280000
    assert after['accrued_minor']==300000 and after['application_minor']==310000

def test_remaining_budget_keeps_enabled_but_not_executed_open_dates():
    from pam.accounts.dca_schedule import project_budget
    plan=dict(plan_id='p',module='equity',code='x',bucket=None,revisions=[revision(as_of_date='2026-11-01',effective_date='2026-11-01')])
    events=[dict(kind='SIMULATION_PLAN',plan_id='p',plan_revision_id='r1',as_of_date='2026-11-01')]
    budget=project_budget([plan],date(2026,11,3),date(2026,11,30),events,lambda plan,day:'OPEN')
    assert budget['months']['2026-11']['remaining_minor']==300000



@pytest.mark.parametrize('enable_simulation',[False,True])
def test_closed_month_end_pending_budget_is_reserved_only_once_across_next_month(enable_simulation):
    from pam.accounts.dca_schedule import project_budget
    plan=dict(plan_id='p',module='equity',code='x',bucket=None,revisions=[revision(as_of_date='2026-11-30',effective_date='2026-11-30')])
    events=[dict(kind='SIMULATION_PLAN',plan_id='p',plan_revision_id='r1',as_of_date='2026-11-30')]
    if not enable_simulation:
        events=[]
    calendar=lambda plan,day:'CLOSED' if day==date(2026,11,30) else 'OPEN'
    short=project_budget([plan],date(2026,11,30),date(2026,11,30),events,calendar)
    assert short['months']['2026-11']['remaining_minor']==10000
    budget=project_budget([plan],date(2026,11,30),date(2026,12,31),events,calendar)
    assert budget['months']['2026-11']['remaining_minor']==10000
    assert budget['months']['2026-12']['application_minor']==320000
    assert budget['months']['2026-12']['reserve_minor']==310000


@pytest.mark.parametrize('reopen', [False, True])
def test_disabled_simulation_does_not_remove_real_month_end_accrual(reopen):
    from pam.accounts.dca_schedule import project_budget
    plan = dict(plan_id='p', revisions=[revision(as_of_date='2026-11-01', effective_date='2026-11-01')])
    events = [dict(kind=kind, as_of_date=day, plan_id='p', plan_revision_id='r1') for kind, day in (
        ('SIMULATION_PLAN', '2026-11-01'), ('SIMULATED_INVESTMENT', '2026-11-01'),
        ('DISABLE_SIMULATION_PLAN', '2026-11-02'))]
    if reopen:
        events.append(dict(kind='SIMULATION_PLAN', as_of_date='2026-11-30', plan_id='p', plan_revision_id='r1'))
    calendar = lambda plan, day: 'CLOSED' if day == date(2026, 11, 30) else 'OPEN'
    for end in (date(2026, 11, 30), date(2026, 12, 31)):
        months = project_budget([plan], date(2026, 11, 30), end, events, calendar)['months']
        assert months['2026-11']['remaining_minor'] == 10000
        if end.month == 12:
            assert months['2026-12']['application_minor'] == 320000
            assert months['2026-12']['reserve_minor'] == 310000


def test_reopened_simulation_debits_only_its_recorded_natural_dates():
    from pam.accounts.dca_schedule import project_budget, source_label
    revision_id = '00000000-0000-4000-8000-000000000001'
    plan = dict(plan_id='p', revisions=[revision(revision_id=revision_id, as_of_date='2026-11-01', effective_date='2026-11-01')])
    events = [dict(kind=kind, as_of_date=day, plan_id='p', plan_revision_id=revision_id) for kind, day in (
        ('SIMULATION_PLAN', '2026-11-01'), ('SIMULATED_INVESTMENT', '2026-11-01'),
        ('DISABLE_SIMULATION_PLAN', '2026-11-02'), ('SIMULATION_PLAN', '2026-12-01'))]
    # The December debit covers December 1. The November 30 holiday accrual was
    # formed while simulation was off and still needs cash on the same open day.
    label = source_label(dict(origins=[dict(revision_id=revision_id, date='2026-12-01', amount_minor=10000)]))
    events.append(dict(kind='SIMULATED_INVESTMENT', as_of_date='2026-12-01', plan_id='p',
                       plan_revision_id=revision_id, label=label, amount_minor=10000))
    months = project_budget([plan], date(2026, 12, 1), date(2026, 12, 31), events,
                            lambda plan, day: 'CLOSED' if day == date(2026, 11, 30) else 'OPEN')['months']
    assert months['2026-12']['application_minor'] == 320000
    assert months['2026-12']['remaining_minor'] == 310000


def test_combined_application_selects_official_fee_tier_from_gross_before_discount():
    from pam.accounts.dca_schedule import project_schedule
    from tests.unit.test_dca_purchase import terms
    plan=revision(amount_minor=20000000,purchase_terms=terms())
    result=project_schedule([plan],date(2026,11,1),date(2026,11,3),lambda day:'OPEN' if day.day==3 else 'CLOSED')
    app=result['applications'][0]
    assert app['amount_minor']==60000000
    assert app['quote']['value']=='0.0008'
    assert app['quote']['fee']=='479.62'
