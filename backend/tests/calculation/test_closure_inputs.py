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
