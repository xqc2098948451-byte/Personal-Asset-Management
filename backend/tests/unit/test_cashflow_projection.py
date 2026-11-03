"""Synthetic cash book vectors; no operator balances or implied configuration."""
from datetime import date
from decimal import Decimal
from uuid import uuid4
from decimal import localcontext

import pytest


DAY = date(2026, 11, 3)
PLAN = '00000000-0000-4000-8000-000000000101'
PLAN_REVISION = '00000000-0000-4000-8000-000000000102'
SIMULATION = '00000000-0000-4000-8000-000000000103'
ACTUAL = '00000000-0000-4000-8000-000000000104'


def event(kind, amount=None, **extra):
    return dict(id=str(extra.pop('id', uuid4())), kind=kind, as_of_date=DAY.isoformat(),
                amount_minor=amount, label=None, simulation_id=None, actual_revision_id=None,
                generation=extra.pop('generation', 1), plan_id=PLAN if 'SIMULATION' in kind or kind in ('SIMULATED_INVESTMENT', 'RECONCILE_INVESTMENT') else None,
                plan_revision_id=PLAN_REVISION if 'SIMULATION' in kind or kind in ('SIMULATED_INVESTMENT', 'RECONCILE_INVESTMENT') else None, **extra)


def project(events):
    from pam.accounts.cashflow import project_cashflow
    return project_cashflow({'schema_version': 'cashflow-v1', 'events': [dict(row, generation=i + 1) for i, row in enumerate(events)]}, DAY)


def test_absent_personal_cash_is_unset_and_never_zero_filled():
    result = project([])
    assert result['state'] == 'UNSET'
    assert all(result[key] is None for key in ('balance', 'monthly_income', 'monthly_expense', 'pending_investment'))
    assert result['missing_reasons'] == ['CASH_BASELINE_UNSET']


def test_expenses_are_recorded_once_and_fixed_expense_template_is_not_a_deduction():
    result = project([event('BASELINE', 100000), event('INCOME', 30000), event('EXPENSE', 12000)])
    assert result['balance'] == Decimal('1180')
    assert result['monthly_income'] == Decimal('300')
    assert result['monthly_expense'] == Decimal('120')
    assert project([event('BASELINE', 100000)])['monthly_income'] is None


def test_simulation_retains_matching_pending_value_until_actual_reconciliation():
    simulation = event('SIMULATED_INVESTMENT', 20000, id=SIMULATION)
    events = [event('BASELINE', 100000), event('SIMULATION_PLAN', 20000), simulation]
    result = project(events)
    assert result['balance'] + result['pending_investment'] == Decimal('1000')
    assert result['monthly_expense'] == Decimal('200')
    actual = event('RECONCILE_INVESTMENT', 20000)
    actual.update(simulation_id=SIMULATION, actual_revision_id=ACTUAL)
    reconciled = project([*events, actual])
    assert reconciled['balance'] == Decimal('800')
    assert reconciled['pending_investment'] == Decimal('0')
    assert reconciled['actual_revision_ids'] == [ACTUAL]
    with pytest.raises(ValueError, match='already reconciled'):
        project([*events, actual, actual])


def test_pre_salary_check_preserves_actual_simulation_and_difference_then_rebases():
    result = project([event('BASELINE', 100000), event('EXPENSE', 10000),
                      event('BALANCE_CHECK', 88000), event('SALARY', 30000)])
    assert result['last_check'] == {'as_of_date': DAY.isoformat(), 'actual': Decimal('880'),
                                    'simulated': Decimal('900'), 'difference': Decimal('-20')}
    assert result['balance'] == Decimal('1180')


def test_salary_requires_same_day_unused_pre_salary_check():
    with pytest.raises(ValueError, match='pre-salary'):
        project([event('BASELINE', 100000), event('SALARY', 30000)])
    with pytest.raises(ValueError, match='pre-salary'):
        project([event('BASELINE', 100000), event('BALANCE_CHECK', 100000),
                 event('SALARY', 30000), event('SALARY', 30000)])


def test_simulation_plan_does_not_infer_a_baseline_or_mutate_cash():
    result = project([event('SIMULATION_PLAN', 10000)])
    assert result['state'] == 'UNSET' and result['balance'] is None
    assert result['simulation_plans'] == [{'amount': Decimal('100'), 'as_of_date': DAY.isoformat(),
                                         'plan_id': PLAN, 'plan_revision_id': PLAN_REVISION, 'enabled': True}]


def test_cashflow_exact_minor_units_ignore_ambient_decimal_precision():
    with localcontext() as ctx:
        ctx.prec = 3
        result = project([event('BASELINE', 123456789)])
    assert result['balance'] == Decimal('1234567.89')


def test_same_date_different_confirmed_plans_are_separate_and_disabled_plan_cannot_deduct():
    second_plan = event('SIMULATION_PLAN', 10000)
    second_plan.update(plan_id=ACTUAL, plan_revision_id=SIMULATION)
    second_simulation = event('SIMULATED_INVESTMENT', 10000)
    second_simulation.update(plan_id=ACTUAL, plan_revision_id=SIMULATION)
    events = [event('BASELINE', 100000), event('SIMULATION_PLAN', 20000), second_plan,
              event('SIMULATED_INVESTMENT', 20000), second_simulation]
    assert project(events)['pending_investment'] == Decimal('300')
    with pytest.raises(ValueError, match='unset or disabled'):
        project([event('BASELINE', 100000), event('SIMULATION_PLAN', 20000),
                 event('DISABLE_SIMULATION_PLAN', 20000), event('SIMULATED_INVESTMENT', 20000)])


def test_changed_plan_revision_or_amount_requires_explicit_reenable():
    for changes in ({'plan_revision_id': ACTUAL}, {'amount_minor': 30000}):
        simulation = event('SIMULATED_INVESTMENT', 20000)
        simulation.update(changes)
        with pytest.raises(ValueError, match='revision or amount'):
            project([event('BASELINE', 100000), event('SIMULATION_PLAN', 20000), simulation])


def test_pending_actual_change_cannot_be_hidden_by_later_unchanged_confirmation():
    from pam.accounts.cashflow import pending_actual_changes
    events = [event('BASELINE', 100000), event('SIMULATION_PLAN', 20000),
              event('SIMULATED_INVESTMENT', 20000)]
    events = [dict(row, generation=n+1) for n,row in enumerate(events)]
    accounts = [{'reference': {'entity_type': 'holding_revision', 'id': 'current'},
                 'entity': {'fund_id': 'fund', 'module': 'equity'}}]
    plans = {PLAN: {'fund_id': 'fund', 'module': 'equity'}}
    revisions = {
        'current': dict(previous_revision_id='purchase', published_generation=5, units_scaled=120, total_cost_minor=120000),
        'purchase': dict(previous_revision_id='before', published_generation=4, units_scaled=120, total_cost_minor=120000),
        'before': dict(previous_revision_id=None, published_generation=1, units_scaled=100, total_cost_minor=100000),
    }
    snapshot = {'schema_version': 'cashflow-v1', 'events': events}
    assert pending_actual_changes(snapshot, plans, accounts, revisions.get) == [events[-1]['id']]
    revisions['purchase'].update(units_scaled=100, total_cost_minor=100000)
    revisions['current'].update(units_scaled=100, total_cost_minor=100000)
    assert pending_actual_changes(snapshot, plans, accounts, revisions.get) == []


def test_cashflow_rejects_mutated_identity_and_nonadvancing_generation():
    from pam.accounts.cashflow import project_cashflow
    baseline = event('BASELINE', 100000)
    malformed = dict(baseline, id='not-a-canonical-uuid')
    with pytest.raises(ValueError, match='identity'):
        project_cashflow({'schema_version': 'cashflow-v1', 'events': [malformed]}, DAY)
    with pytest.raises(ValueError, match='generation'):
        project_cashflow({'schema_version': 'cashflow-v1', 'events': [baseline, event('INCOME', 1)]}, DAY)


def test_pending_simulation_must_be_settled_or_cancelled_before_balance_check():
    events = [event('BASELINE', 100000), event('SIMULATION_PLAN', 10000),
              event('SIMULATED_INVESTMENT', 10000, id=SIMULATION)]
    with pytest.raises(ValueError, match='pending simulation'):
        project([*events, event('BALANCE_CHECK', 100000)])
    cancel = event('CANCEL_SIMULATION', 10000)
    cancel.update(simulation_id=SIMULATION)
    result = project([*events, cancel, event('BALANCE_CHECK', 100000)])
    assert result['balance'] == Decimal('1000') and result['pending_investment'] == Decimal('0')
    assert result['monthly_expense'] == Decimal('0')
    assert result['pending_simulation_ids'] == []
    with pytest.raises(ValueError, match='already recorded'):
        project([*events, cancel, event('SIMULATED_INVESTMENT', 10000)])
    with pytest.raises(ValueError, match='already reconciled'):
        project([*events, cancel, cancel])
