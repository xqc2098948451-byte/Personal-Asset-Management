from dataclasses import replace
from uuid import UUID
from datetime import date, datetime, timezone
import pytest

from .helpers import D, DAY, context, ref


def event(number, kind, minor, **extra):
    return dict(id=str(UUID(int=number)), kind=kind, amount_minor=minor, as_of_date=DAY.isoformat(),
        simulation_id=None, actual_revision_id=None, generation=number, label=None,
        plan_id=str(UUID(int=900)) if kind in ('SIMULATION_PLAN','SIMULATED_INVESTMENT','RECONCILE_INVESTMENT') else None,
        plan_revision_id=str(UUID(int=901)) if kind in ('SIMULATION_PLAN','SIMULATED_INVESTMENT','RECONCILE_INVESTMENT') else None, **extra)


def setup_context(events):
    return context(account_revision_refs=tuple(ref('cashflow_event_revision', int(UUID(r['id']))) for r in events))


def test_cashflow_metrics_remain_unset_without_baseline():
    from pam.calculation.closure_inputs import cashflow_inputs
    positions, summary, metrics = cashflow_inputs(context(), {'schema_version': 'cashflow-v1', 'events': []}, ())
    assert not positions
    assert summary['state'] == 'UNSET'
    assert metrics['cashflow.balance'].value is None
    assert metrics['cashflow.monthly_income'].value is None


def test_budget_uses_confirmed_month_and_each_paid_receipt_once():
    from pam.accounts.monthly_expenses import cash_budget
    month='2026-11'
    events=[dict(id=str(UUID(int=i)),kind=kind,amount_minor=amount,as_of_date=f'{month}-05',generation=i)
            for i,kind,amount in [(1,'EXPENSE',200),(2,'BALANCE_CHECK',1200),(3,'EXPENSE',50)]]
    budget=dict(month=month,items=[dict(id='rent',name='房租',amount_minor=1000,
        expense_event_ids=[events[0]['id'],events[2]['id']],calibration_event_id=events[1]['id'],calibrated_paid_minor=300)])
    result=cash_budget(budget,date(2026,11,9),[],events,500,700)
    assert [result[k] for k in ('total_minor','remaining_fixed_minor','available_minor')]==[1000,650,-850]
    assert cash_budget(budget,date(2026,12,1),[],events,500,700)['available_minor'] is None
    assert cash_budget(dict(month=month,items=[]),date(2026,11,8),[],[],100,0)['available_minor']==100
    from pam.accounts.monthly_expenses import wire_budget
    assert wire_budget({'available_minor':-(2**53+1)})=={'available_minor':'-9007199254740993'}


def test_cashflow_summary_keeps_pending_conservation_and_actual_event_date():
    from pam.calculation.closure_inputs import cashflow_inputs
    events = [event(600, 'BASELINE', 10000), event(601, 'SIMULATION_PLAN', 2000),
              event(602, 'SIMULATED_INVESTMENT', 2000)]
    ctx = setup_context(events)
    positions, summary, metrics = cashflow_inputs(ctx, {'schema_version': 'cashflow-v1', 'events': events}, ())
    assert [p.value for p in positions] == [D('80'), D('20')]
    assert metrics['cashflow.balance'].value == D('80')
    assert metrics['cashflow.pending_investment'].value == D('20')
    assert metrics['cashflow.balance'].as_of_date == DAY
    assert summary['pending_simulation_ids'] == [events[-1]['id']]
    from pam.calculation.allocation import AllocationInput, AllocationStrategy, calculate_allocation
    allocation = calculate_allocation(ctx, AllocationInput(
        AllocationStrategy(ctx.strategy_version_ref, True), positions, (), True,
        cash_configured=True, cashflow_semantics=True))
    assert allocation.personal_total.value == D('100')
    assert allocation.cash_total.value == D('80')
    assert allocation.pending_investment.value == D('20')


def test_unrepresented_reconciliation_does_not_silently_drop_investment():
    from pam.calculation.closure_inputs import cashflow_inputs
    events = [event(600, 'BASELINE', 10000), event(601, 'SIMULATION_PLAN', 2000),
              event(602, 'SIMULATED_INVESTMENT', 2000)]
    reconciliation = event(603, 'RECONCILE_INVESTMENT', 2000)
    reconciliation.update(simulation_id=events[-1]['id'], actual_revision_id=str(UUID(int=800)))
    events.append(reconciliation)
    _, summary, _ = cashflow_inputs(setup_context(events), {'schema_version':'cashflow-v1','events':events}, ())
    assert summary['state'] == 'UNAVAILABLE'
    assert 'CASH_RECONCILIATION_NOT_CAPTURED' in summary['missing_reasons']


def test_closing_reference_keeps_yesterday_until_official_close_then_becomes_stale():
    from pam.calculation.closure_inputs import closing_reference_current
    assert closing_reference_current(date(2026,11,2), datetime(2026,11,3,9,10,tzinfo=timezone.utc))
    assert not closing_reference_current(date(2026,11,2), datetime(2026,11,3,9,30,tzinfo=timezone.utc))
    assert not closing_reference_current(date(2026,12,31), datetime(2027,1,4,10,tzinfo=timezone.utc))


@pytest.mark.parametrize('changes,want', [
    ({'uncertain_from':date(2026,11,3)},False),
    ({'coverage_periods':((date(2026,1,1),date(2026,11,2)),
        (date(2026,11,4),date(2026,12,31)))},False),
    ({'uncertain_from':date(2026,11,5)},True),
])
def test_closing_reference_rejects_unknown_dates_even_before_the_close_cutoff(monkeypatch,changes,want):
    from pam.calculation.closure_inputs import closing_reference_current
    from pam.market import trading_calendars
    calendar=replace(trading_calendars.get_calendar('cn_interbank_bond'),
        trading_dates=frozenset({date(2026,11,2),date(2026,11,4)}),**changes)
    monkeypatch.setattr(trading_calendars,'get_calendar',lambda *args,**kwargs:calendar)
    assert closing_reference_current(date(2026,11,2),datetime(2026,11,4,9,10,tzinfo=timezone.utc))is want


def test_cash_checkpoint_commits_prefix_values_and_keeps_old_pending_anchor():
    from pam.calculation.closure_inputs import cashflow_checkpoint, cashflow_evidence, cashflow_inputs
    from pam.accounts.cashflow import project_cashflow
    events = [event(600, 'BASELINE', 10000), event(601, 'SIMULATION_PLAN', 2000),
              event(602, 'SIMULATED_INVESTMENT', 2000)]
    events.extend(event(i, 'INCOME', 100) for i in range(603, 700))
    book = {'schema_version': 'cashflow-v1', 'events': events}
    projected = project_cashflow(book, DAY)
    marker = cashflow_checkpoint(book)
    assert marker['pending_minor'] == 2000
    assert marker['balance_minor'] == 8000 + 100 * (marker['prefix_count'] - 3)
    evidence, _ = cashflow_evidence(book, marker, projected)
    assert events[2]['id'] in {r['id'] for r in evidence}
    # Frozen v1 capture from before variable-size tails.
    _, _, metrics = cashflow_inputs(setup_context(evidence), book, (), checkpoint=marker)
    assert metrics['cashflow.balance'].input_hash == '64592401fdd03c534eedf5dc47328c1bb27fc8f77dcb1870462f6849350ebac4'
    assert metrics['cashflow.pending_investment'].input_hash == '2d794af12e26d2bc3178985a3d0ac9e301b6d5cd2814a7ca577668b57e145704'
    events[0]['amount_minor'] += 1
    with pytest.raises(ValueError, match='checkpoint differs'):
        cashflow_evidence(book, marker, projected)


@pytest.mark.parametrize('other_count,expected_tail', [(960, 64), (1018, 6), (1023, 1)])
def test_many_other_account_revisions_leave_only_the_available_tail(other_count, expected_tail):
    from pam.calculation.closure_inputs import capture_cashflow_evidence, cashflow_inputs
    events = [event(1, 'BASELINE', 100)] + [event(i, 'INCOME', 100) for i in range(2, 66)]
    book = {'schema_version': 'cashflow-v1', 'events': events}
    others = tuple(ref('holding_revision', i + 20000) for i in range(other_count))
    marker, evidence = capture_cashflow_evidence(book, DAY, 1024 - len(others))
    ctx = context(account_revision_refs=others + setup_context(evidence).account_revision_refs)
    assert marker['schema'] == 'cashflow-prefix-v2' and marker['tail_count'] == expected_tail
    assert len(ctx.account_revision_refs) == 1024
    _, _, metrics = cashflow_inputs(ctx, book, (), checkpoint=marker)
    assert metrics['cashflow.balance'].value == D('65')


def test_full_prefix_retains_distinct_cash_and_pending_anchors_and_refuses_insufficient_capacity():
    from pam.calculation.closure_inputs import capture_cashflow_evidence, cashflow_inputs, cashflow_evidence
    from pam.accounts.cashflow import project_cashflow
    events = [event(600, 'BASELINE', 10000), event(601, 'SIMULATION_PLAN', 2000),
              event(602, 'SIMULATED_INVESTMENT', 2000), event(603, 'SIMULATION_PLAN', 2100)]
    book = {'schema_version': 'cashflow-v1', 'events': events}
    marker, evidence = capture_cashflow_evidence(book, DAY, 2)
    assert marker['tail_count'] == 0 and marker['prefix_count'] == len(events)
    assert evidence == [events[0], events[2]]
    _, _, metrics = cashflow_inputs(setup_context(evidence), book, (), checkpoint=marker)
    assert metrics['cashflow.balance'].value == D('80')
    assert metrics['cashflow.pending_investment'].value == D('20')
    with pytest.raises(ValueError, match='checkpoint differs'):
        cashflow_evidence(book, {**marker, 'tail_count': 1}, project_cashflow(book, DAY))
    with pytest.raises(ValueError, match='ANCHORS_EXCEED_CAPACITY'):
        capture_cashflow_evidence(book, DAY, 1)


def test_plan_only_cash_history_can_be_frozen_without_a_position_anchor():
    from pam.calculation.closure_inputs import capture_cashflow_evidence, cashflow_inputs
    book = {'schema_version': 'cashflow-v1', 'events': [event(601, 'SIMULATION_PLAN', 2000)]}
    marker, evidence = capture_cashflow_evidence(book, DAY, 0)
    assert marker['prefix_count'] == 1 and marker['tail_count'] == 0 and evidence == []
    positions, _, metrics = cashflow_inputs(context(), book, (), checkpoint=marker)
    assert not positions and metrics['cashflow.balance'].value is None
