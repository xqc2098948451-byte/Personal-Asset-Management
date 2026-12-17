from copy import deepcopy
from decimal import Decimal
from uuid import UUID

import pytest

from pam.accounts.monthly_expenses import wire_budget, RECURRING_POLICY
from pam.calculation.cash_reconciliation import cash_reconciliation
from pam.calculation.closure_inputs import POLICY, CASH_BRIDGE_POLICY, cash_bridge, cashflow_checkpoint
from pam.calculation.liabilities import coverage_timeline, forecast_liabilities, COVERAGE_POLICY, POLICY as FORECAST
from tests.unit.test_liabilities import state, debt
from .helpers import DAY
from .test_closure_inputs import event


def manifest(events, effects=None):
    month = DAY.isoformat()[:7]
    snapshot = dict(schema_version='cashflow-v1', events=events)
    budget = dict(months={month: dict(application_minor=100, remaining_minor=50)})
    return dict(cashflow=snapshot, calculation_closure_policy=POLICY,
                cash_bridge_policy=CASH_BRIDGE_POLICY, cash_bridge=cash_bridge(snapshot, DAY, effects or {}, budget),
                dca_budget=budget, cashflow_actual_revisions=[], cashflow_pending_actual_changes=[],
                accounts=[], confirmations=[], **(dict(dca_deduction_effects=effects) if effects else {}))


def test_separate_pending_buckets_and_exact_minor_wire():
    events = [event(1, 'BASELINE', 2**63-1), event(2, 'SIMULATION_PLAN', 500),
              event(3, 'SIMULATED_INVESTMENT', 500)]
    effects = dict(cash_book_net_minor=300, cash_book_absorbed_minor=100,
                   funds={'fund': dict(pending_minor=300, pending_ref=dict(id='deduction'))})
    p = manifest(events, effects)
    p['accounts'] = [dict(reference=dict(entity_type='holding_revision', id='rev'), entity=dict(id='holding'),
                          data=dict(pending_kind='UNITS', pending_units_scaled=8000000, included_in_cash=False))]
    original = deepcopy(p)
    result = wire_budget(cash_reconciliation(p, DAY))
    assert p == original
    assert result['cash_bridge']['available_minor'] == str(2**63-701)
    assert result['cash_bridge']['in_transit_minor'] == 800
    pending = result['in_transit']
    assert pending['simulated_investments'][0]['amount_minor'] == 500
    assert pending['bound_dca_deductions'][0]['pending_minor'] == 300
    assert pending['holding_pending_inputs'][0]['pending_units_scaled'] == 8000000
    assert pending['holding_pending_inputs'][0]['pending_amount_minor'] is None
    assert result['events'][1]['delta_minor'] == 0
    assert result['checks']['expense_budget']['status'] == 'UNKNOWN'


@pytest.mark.parametrize('kind,after', [('CANCEL_SIMULATION', 1000), ('RECONCILE_INVESTMENT', 800)])
def test_terminal_replay_actual_evidence_and_calibration(kind, after):
    events = [event(1, 'BASELINE', 1000), event(2, 'SIMULATION_PLAN', 200),
              event(3, 'SIMULATED_INVESTMENT', 200)]
    actual = str(UUID(int=9000)) if kind == 'RECONCILE_INVESTMENT' else None
    events.extend([dict(event(4, kind, 200), plan_id=events[2]['plan_id'], simulation_id=events[2]['id'],
                        actual_revision_id=actual), event(5, 'BALANCE_CHECK', 900),
                   dict(event(6, 'EXPENSE', 100), label='负债还款')])
    p = manifest(events)
    if actual:
        assert cash_reconciliation(p, DAY)['checks']['actual_revisions']['status'] == 'FAIL'
        p['cashflow_actual_revisions'] = [actual]
    result = cash_reconciliation(p, DAY)
    assert result['state'] == 'READY' and result['in_transit']['simulated_investments'] == []
    assert result['events'][3]['balance_after_minor'] == after
    assert result['events'][4]['delta_minor'] == 900-after
    assert result['events'][5]['category'] == 'debt'
    assert result['events'][5]['balance_after_minor'] == 800


def test_checkpoint_prefix_and_fail_closed_checks():
    p = manifest([event(1, 'BASELINE', 1)] + [event(i, 'INCOME', 1) for i in range(2, 70)])
    p['cashflow_checkpoint'] = cashflow_checkpoint(p['cashflow'])
    result = cash_reconciliation(p, DAY)
    assert result['events'][-1]['balance_after_minor'] == 69
    assert result['checks']['checkpoint']['status'] == 'PASS'
    p['cashflow_checkpoint']['balance_minor'] += 1
    assert cash_reconciliation(p, DAY)['reason'] == 'CHECKPOINT_MISMATCH'
    p.pop('cashflow_checkpoint')
    p['cash_bridge']['available_minor'] += 1
    assert cash_reconciliation(p, DAY)['reason'] == 'CASH_BRIDGE_MISMATCH'
    p['cashflow']['events'].reverse()
    assert cash_reconciliation(p, DAY)['reason'] == 'CASHFLOW_INVALID'
    assert cash_reconciliation({}, DAY)['checks']['ledger']['status'] == 'UNKNOWN'
    assert cash_reconciliation(manifest([]), DAY)['checks']['ledger']['status'] == 'UNKNOWN'


def test_investment_fact_categories_pending_changes_and_missing_closure_slices():
    events = [event(1, 'BASELINE', 1000)]
    kinds = ('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION')
    events.extend(dict(event(i, kind, 20), actual_revision_id=str(UUID(int=100+i)))
                  for i, kind in enumerate(kinds, 2))
    p = manifest(events)
    p['cashflow_actual_revisions'] = [row['actual_revision_id'] for row in events[1:]]
    result = cash_reconciliation(p, DAY)
    assert [row['delta_minor'] for row in result['events'] if row['category'] == 'investment'] == [-20, 20, 20, 20]
    assert result['cash_bridge']['available_minor'] == 1040
    p['cashflow_pending_actual_changes'] = [events[1]['id']]
    assert cash_reconciliation(p, DAY)['reason'] == 'CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED'
    del p['cashflow_pending_actual_changes'], p['dca_budget']
    checks = cash_reconciliation(p, DAY)['checks']
    assert all(checks[k]['status'] == 'UNKNOWN' for k in ('actual_revisions', 'dca_budget', 'cash_bridge'))


def test_manifest_bond_replay_partial_and_missing_evidence():
    from pam.market.bond_calculation_terms import term_payload
    from pam.calculation.bonds.market_metrics import ContractualBond, add_months
    from pam.calculation.cash_reconciliation import replay_budget

    p = manifest([event(1, 'BASELINE', 1000)])
    today = DAY.isoformat()
    start = add_months(DAY, -12)
    terms = ContractualBond('T', start, DAY, Decimal('0.025'), 12, (start, DAY), Decimal(100))
    value = state(as_of=today, salary_minor=0, liabilities=[debt(first_due=today, count=2)],
                  expense_budget=dict(month=today[:7], items=[]))
    p.update(financial_state=dict(id='state', payload=value), financial_state_policy='PERSONAL_FINANCIAL_STATE_V1',
             expense_budget_policy=RECURRING_POLICY, fx_rate=None, liability_forecast_policy=FORECAST,
             coverage_evidence_policy=COVERAGE_POLICY, confirmations=[dict(module='bond')],
             settled_bond_coupons=[dict(code='T', date=today, amount_minor=200)],
             accounts=[dict(reference=dict(entity_type='bond_holding_revision'), entity=dict(bond_code='T'),
                            data=dict(face_amount_minor=10000))],
             market=[dict(model='bond_quote_side', identity='q', data=dict(instrument_code='T', side='CLIENT_SELL')),
                     dict(model='bond_metric_snapshot', data=dict(quote_id='q', payload=dict(
                         status='READY', terms=term_payload(terms))))])
    budget = replay_budget(p, DAY, 1000)
    financial = forecast_liabilities(value, 1000, 0, [dict(code='T', date=today, amount_minor=10250)], DAY,
        settled_coupons=p['settled_bond_coupons'], dca_budget=p['dca_budget'], cash_budget=budget,
        preserve_known_payments=True)
    financial.update(cash_budget=budget, valuation_date=today, financial_state_id='state',
                     cashflow_date_basis='CONTRACTUAL_UNADJUSTED_ESTIMATE')
    result = coverage_timeline(p, financial, DAY)
    assert result['state'] == 'PARTIAL', result
    assert result['first_unknown_month'] == add_months(DAY, 1).isoformat()[:7]
    assert result['steps'][0]['net_bond_minor'] == 10050
    for key in ('dca_budget', 'cashflow', 'market', 'settled_bond_coupons', 'cash_bridge', 'financial_state'):
        missing = {k: v for k, v in p.items() if k != key}
        unavailable = coverage_timeline(missing, financial, DAY)
        assert unavailable['state'] == 'UNAVAILABLE' and not unavailable['steps'] and unavailable['reason']
    p['market'].pop()
    assert coverage_timeline(p, financial, DAY)['reason'] == 'BOND_TERMS_UNAVAILABLE'
