from datetime import date

import pytest

from pam.accounts.financial_state import normalize_financial_state
from pam.calculation.liabilities import forecast_liabilities, net_asset_amount


def test_shanghai_business_date_rolls_at_1600_utc_and_rejects_naive_instants():
    from datetime import datetime, timezone
    from pam.core.clock import business_date

    assert business_date(datetime(2026, 11, 30, 15, 59, 59, tzinfo=timezone.utc)) == date(2026, 11, 30)
    assert business_date(datetime(2026, 11, 30, 16, tzinfo=timezone.utc)) == date(2026, 12, 1)
    with pytest.raises(ValueError):
        business_date(datetime(2026, 11, 30, 16))


def test_rebased_rate_schedule_keeps_paid_rows_and_assigns_residual_to_last_installment():
    from pam.accounts.installments import preview_schedule, rebase_schedule, verify_schedule

    schedule = preview_schedule('LEVEL_PRINCIPAL', 10000, '3.25', '2026-11-30', 4)
    revised = rebase_schedule(debt(principal_minor=4999, payment_minor=0, first_due='2026-11-30',
        count=4, paid_count=2, schedule=schedule))
    rows = revised['schedule']['rows']
    assert rows[:2] == schedule['rows'][:2]
    assert [row['principal_minor'] for row in rows[2:]] == [2500, 2499]
    assert verify_schedule(revised) == date(2027, 2, 28)

def state(**changes):
    value = dict(as_of='2026-11-08', liabilities_confirmed=True, liabilities=[],
        include_cash=True, include_bonds=True, salary_minor=100000, salary_day=15,
        salary_in_balance=False, monthly_dca_minor=20000, remaining_dca_minor=10000,
        remaining_dca_month='2026-11')
    value.update(changes)
    return normalize_financial_state(value)


def debt(**changes):
    value = dict(id='loan-1', name='合成贷款', principal_minor=120000,
        payment_minor=11000, first_due='2026-11-15', count=12, paid_count=0)
    value.update(changes)
    return value


def test_unset_liabilities_are_not_zero_and_net_assets_can_be_negative():
    assert net_asset_amount(10000, None) is None
    assert net_asset_amount(10000, state(liabilities=[debt()])) == -110000
    assert net_asset_amount(10000, state()) == 10000


@pytest.mark.parametrize(('rule','rate','principal','interest'), [
    ('LEVEL_PAYMENT','0',[3334,3334,3333],[0,0,0]),
    ('LEVEL_PAYMENT','12',[3301,3334,3366],[100,67,34]),
    ('LEVEL_PRINCIPAL','12',[3334,3334,3333],[100,67,33]),
    ('INTEREST_ONLY','12',[0,0,10001],[100,100,100]),
])
def test_contract_freezes_each_amount_and_clamps_from_original_month_end(rule,rate,principal,interest):
    from pam.accounts.installments import preview_schedule
    schedule=preview_schedule(rule,10001,rate,'2026-01-31',3)
    rows=schedule['rows']
    assert [r['date'] for r in rows]==['2026-01-31','2026-02-28','2026-03-31']
    assert [r['principal_minor'] for r in rows]==principal
    assert [r['interest_minor'] for r in rows]==interest
    value=debt(principal_minor=7000,first_due=rows[0]['date'],count=3,paid_count=1,payment_minor=0,schedule=schedule)
    s=state(liabilities=[value])
    result=forecast_liabilities(s,100000,0,[],date(2026,11,8))
    assert net_asset_amount(50000,s)==43000
    assert [r['amount_minor'] for r in result['payments']]==[p+i for p,i in zip(principal[1:],interest[1:])]
    assert all(r['overdue'] for r in result['payments'])


def test_irregular_contract_and_forged_calculated_rows():
    from pam.accounts.installments import preview_schedule
    rows=[dict(date='2026-11-12',principal_minor=1,interest_minor=12),
          dict(date='2027-04-05',principal_minor=9999,interest_minor=7)]
    schedule=preview_schedule('CONTRACT',10000,None,rows[0]['date'],2,rows)
    s=state(liabilities=[debt(first_due=rows[0]['date'],count=2,payment_minor=0,schedule=schedule)])
    assert [r['amount_minor'] for r in forecast_liabilities(s,100000,0,[],date(2026,11,8))['payments']]==[13,10006]
    schedule=preview_schedule('LEVEL_PRINCIPAL',10000,'12',rows[0]['date'],2)
    schedule['rows'][0]['interest_minor']+=1
    with pytest.raises(ValueError):
        state(liabilities=[debt(first_due=rows[0]['date'],count=2,payment_minor=0,schedule=schedule)])


def test_principal_is_not_sum_of_interest_inclusive_payments():
    s = state(liabilities=[debt()])
    assert s['liabilities'][0]['principal_minor'] == 120000
    r = forecast_liabilities(s, 100000, 5000, [], date(2026, 11, 8))
    assert r['outstanding_principal_minor'] == 120000
    assert r['payments'][0]['amount_minor'] == 11000


def test_same_day_salary_follows_repayment_and_month_start_reserves():
    s = state(liabilities=[debt(count=1)])
    r = forecast_liabilities(s, 20000, 5000, [], date(2026, 11, 8))
    assert r['payments'][0]['available_before_minor'] == 5000
    assert r['payments'][0]['shortfall_minor'] == 6000


def test_overdue_never_disappears_and_matured_bond_not_counted_twice():
    s = state(liabilities=[debt(first_due='2026-10-01', count=2)])
    r = forecast_liabilities(s, 50000, 0, [{'date':'2026-11-01','amount_minor':10000}], date(2026, 11, 8))
    assert all(p['overdue'] for p in r['payments'])
    assert r['payments'][-1]['available_before_minor'] == 40000
    assert r['payments'][-1]['same_day_count']==2


def test_asset_switches_and_missing_budget_are_explicit():
    s = state(include_cash=False, liabilities=[debt(count=1)])
    r = forecast_liabilities(s, 900000, 0, [{'date':'2026-11-14','amount_minor':20000}], date(2026, 11, 8))
    assert r['payments'][0]['available_before_minor'] == 10000
    assert forecast_liabilities(state(remaining_dca_month='2026-10'), 10000, 0, [], date(2026,11,8))['state'] == 'UNKNOWN'
    assert forecast_liabilities(state(), None, 0, [], date(2026,11,8))['state'] == 'UNKNOWN'


def test_cross_month_reserves_salary_already_received_and_date_clamping():
    s = state(salary_in_balance=True, salary_day=31, liabilities=[debt(first_due='2026-12-01', count=1)])
    r = forecast_liabilities(s, 100000, 5000, [], date(2026,11,8))
    assert r['payments'][0]['available_before_minor'] == 60000


def test_same_day_debts_share_total_shortfall_without_id_priority():
    s=state(salary_minor=0,monthly_dca_minor=0,remaining_dca_minor=0,
        liabilities=[debt(id='a',count=1),debt(id='b',count=1)])
    r=forecast_liabilities(s,11000,0,[],date(2026,11,8))
    assert {p['shortfall_minor'] for p in r['payments']}=={11000}
    assert {p['available_before_minor'] for p in r['payments']}=={11000}
    assert {p['same_day_total_minor'] for p in r['payments']}=={22000}


def test_received_coupon_is_not_added_to_available_cash_again():
    s=state(salary_minor=0,monthly_dca_minor=0,remaining_dca_minor=0,
        liabilities=[debt(count=1,first_due='2026-11-09')])
    r=forecast_liabilities(s,10000,0,[dict(code='T',date='2026-11-08',amount_minor=10000)],date(2026,11,8),
        settled_coupons=[dict(code='T',date='2026-11-08',amount_minor=10000)])
    assert r['payments'][0]['available_before_minor']==10000


@pytest.mark.parametrize('changes', [dict(principal_minor=True),dict(count=2001),dict(paid_count=13),dict(payment_minor=-1)])
def test_reject_inexact_unbounded_or_invalid_schedule(changes):
    with pytest.raises(ValueError):
        state(liabilities=[debt(**changes)])

def test_payroll_arrival_requires_explicit_same_month_status_and_derived_budget_overrides_manual():
    s=state(salary_balance_month='2026-10',salary_in_balance=True,liabilities=[debt(count=1)])
    assert forecast_liabilities(s,100000,0,[],date(2026,11,8))['state']=='UNKNOWN'
    s=state(salary_balance_month='2026-11',salary_in_balance=False,liabilities=[debt(count=1)],monthly_dca_minor=999999,remaining_dca_minor=999999)
    budget=dict(months={'2026-11':dict(application_minor=1000,remaining_minor=500)})
    result=forecast_liabilities(s,100000,0,[],date(2026,11,8),dca_budget=budget)
    assert result['state']=='READY'
    assert result['payments'][0]['available_before_minor']==99500

def test_new_budget_capture_does_not_reuse_legacy_undated_salary_arrival_flag():
    s=state(liabilities=[debt(count=1)])
    assert forecast_liabilities(s,100000,0,[],date(2026,11,8))['state']=='READY'
    budget=dict(months={'2026-11':dict(application_minor=0,remaining_minor=0)})
    assert forecast_liabilities(s,100000,0,[],date(2026,11,8),dca_budget=budget)['reason']=='CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED'


@pytest.mark.parametrize(('valuation_day', 'salary_in_balance', 'cash', 'shortfall'), [
    (14, False, 0, 0),
    (15, False, 0, 0),
    (19, False, 0, 50000),
    (19, True, 100000, 0),
])
def test_overdue_salary_requires_arrival_confirmation(valuation_day, salary_in_balance, cash, shortfall):
    as_of = date(2026, 11, valuation_day)
    s = state(as_of=as_of.isoformat(), salary_balance_month='2026-11', salary_in_balance=salary_in_balance,
        liabilities=[debt(first_due='2026-11-20', payment_minor=50000, count=1)])
    budget = dict(months={'2026-11': dict(application_minor=0, remaining_minor=0)})
    result = forecast_liabilities(s, cash, 0, [], as_of, dca_budget=budget)
    assert result['payments'][0]['shortfall_minor'] == shortfall
    if valuation_day == 19 and not salary_in_balance:
        previous = forecast_liabilities(s, cash, 0, [], as_of, dca_budget=budget, policy=None)
        assert previous['payments'][0]['shortfall_minor'] == 0


def test_future_unknown_budget_preserves_proven_earlier_payments():
    budget = {'months': {'2026-11': {'application_minor': 0, 'remaining_minor': 0}}}
    captured = state(salary_minor=0, liabilities=[debt(count=2)])
    result = forecast_liabilities(captured, 22000, 0, [], date(2026, 11, 8),
        dca_budget=budget, preserve_known_payments=True)
    assert result['state'] == 'UNKNOWN'
    assert result['reason'] == 'DCA_CALENDAR_BUDGET_UNKNOWN'
    assert [(p['date'], p['shortfall_minor']) for p in result['payments']] == [('2026-11-15', 0)]
    assert not forecast_liabilities(captured, 22000, 0, [], date(2026, 11, 8), dca_budget=budget)['payments']


def test_trace_conserves_same_day_reserve_group_payment_and_net_inflows():
    value = state(salary_day=1, salary_in_balance=True, liabilities=[
        debt(id='a', count=1, first_due='2026-12-01'), debt(id='b', count=1, first_due='2026-12-01')])
    flows = [dict(code='T', date='2026-12-01', amount_minor=5000)] * 2
    args = (value, 40000, 2000, flows, date(2026, 11, 8))
    receipts = [dict(code='T', date='2026-12-01', amount_minor=6000)]
    trace = []
    result = forecast_liabilities(*args, settled_coupons=receipts, trace=trace)
    assert result == forecast_liabilities(*args, settled_coupons=receipts, trace=None)
    opening, due = trace
    assert opening['closing_minor'] == due['opening_minor'] == 28000
    assert due['fixed_reserve_minor'] == 2000 and due['dca_reserve_minor'] == 20000
    assert due['payments'] == result['payments']
    assert due['payment_minor'] == 22000 and due['shortfall_minor'] == 16000
    assert due['intraday_after_payment_minor'] == -16000
    assert [f['net_minor'] for f in due['bonds']] == [0, 4000]
    assert due['net_bond_minor'] == 4000 and due['salary_minor'] == 100000
    assert due['closing_minor'] == 88000


def test_trace_stops_before_unknown_month_even_with_later_bond_flows():
    trace = []
    args = (state(salary_minor=0, liabilities=[debt(count=3)]), 0, 100,
            [dict(code='T', date='2026-12-01', amount_minor=500)], date(2026, 11, 8))
    budget = dict(months={'2026-11': dict(application_minor=100, remaining_minor=100)})
    options = dict(dca_budget=budget, cash_budget=dict(remaining_fixed_minor=50), preserve_known_payments=True)
    result = forecast_liabilities(*args, **options, trace=trace)
    assert result == forecast_liabilities(*args, **options)
    assert result['state'] == 'UNKNOWN'
    assert [r['date'] for r in trace] == ['2026-11-08', '2026-11-15']
    assert trace[-1]['shortfall_minor'] == 11000 and trace[-1]['closing_minor'] == -11150
    trace.clear()
    forecast_liabilities(*args, dca_budget=budget, trace=trace)
    assert trace == []
    forecast_liabilities(None, None, None, None, date(2026, 11, 8), trace=trace)
    assert trace == []
