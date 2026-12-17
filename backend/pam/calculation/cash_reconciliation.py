"""Read-only projections of one frozen cash ledger. No latest-account lookups."""
from pam.accounts import monthly_expenses
from .adapters.accounts import project_cashflow
from .closure_inputs import (CASH_BRIDGE_POLICY, POLICY, cash_bridge, cashflow_evidence,
                             salary_received_in_cash_book)

FILTERS = ('all', 'external', 'investment', 'debt', 'calibration', 'dca')
_CREDITS = ('INCOME', 'SALARY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION', 'CANCEL_SIMULATION')
_DEBITS = ('EXPENSE', 'INVESTMENT_BUY', 'SIMULATED_INVESTMENT')


def _category(event):
    kind = event['kind']
    if kind in ('BASELINE', 'BALANCE_CHECK'):
        return 'calibration'
    if kind in ('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION'):
        return 'investment'
    # The frozen event schema omits the settlement deduplication key.
    if kind == 'EXPENSE' and event['label'] == '负债还款':
        return 'debt'
    if kind in ('INCOME', 'SALARY', 'EXPENSE'):
        return 'external'
    return 'dca'


def _ledger(events, day):
    balance = None
    for event in events:
        if event['as_of_date'] > day.isoformat():
            continue
        before = balance
        kind, amount = event['kind'], event['amount_minor']
        if kind in ('BASELINE', 'BALANCE_CHECK'):
            balance = amount
        elif kind in _CREDITS:
            balance += amount
        elif kind in _DEBITS:
            balance -= amount
        category = _category(event)
        yield dict(event, category=category, classification_basis='LABEL' if category == 'debt' else 'KIND',
                   balance_before_minor=before, balance_after_minor=balance,
                   delta_minor=None if before is None else balance-before)


def _holding_inputs(accounts):
    for account in accounts:
        if account['reference']['entity_type'] != 'holding_revision':
            continue
        data = account['data']
        if data.get('pending_kind') in (None, 'NONE'):
            continue
        yield dict(holding_id=account['entity']['id'], revision_id=account['reference']['id'],
                   fund_code=account['entity'].get('fund_code'), units_scale=6,
                   **{k: data.get(k) for k in ('pending_kind', 'pending_amount_minor', 'pending_units_scaled',
                                               'attribution', 'included_in_cash', 'included_in_total_cost', 'as_of_date')})


def replay_budget(p, day, available):
    """Use the captured expense policy and receipts, including annual and FX rules."""
    month = day.isoformat()[:7]
    state = (p['financial_state'] or {}).get('payload', {})
    legacy = [dict(name=a['data'].get('storage_label') or a['data'].get('planned_use') or '固定生活支出',
                   amount_minor=a['data']['amount_minor']) for a in p['accounts']
              if a['reference']['entity_type'] == 'cash_position_revision'
              and a['data']['cash_kind'] == 'FIXED_EXPENSE' and a['data']['as_of_date'] <= day.isoformat()]
    dca = p['dca_budget']['months'].get(month, {})
    args = (state.get('expense_budget'), day, legacy, p['cashflow']['events'], available,
            p['cash_bridge']['future_reserve_minor'])
    if p['expense_budget_policy'] == monthly_expenses.RECURRING_POLICY:
        budget = monthly_expenses.cash_budget(*args, fx_rate=p['fx_rate'], carry_legacy=True)
    elif p['expense_budget_policy'] == monthly_expenses.POLICY:
        budget = monthly_expenses.legacy_cash_budget(*args)
    else:
        raise ValueError('EXPENSE_POLICY_UNSUPPORTED')
    arrived = salary_received_in_cash_book(p['cashflow'], day) or (
        state.get('salary_in_balance') if state.get('salary_balance_month') == month else None)
    budget.update(accrued_dca_minor=dca.get('accrued_minor'), application_dca_minor=dca.get('application_minor'),
                  salary_in_balance=arrived)
    return budget


def _check(ok, reason):
    if ok is None:
        return dict(status='UNKNOWN', reason=reason)
    return dict(status='PASS' if ok else 'FAIL', reason=None if ok else reason)


def cash_reconciliation(p, day):
    bridge = p.get('cash_bridge')
    state = (p.get('financial_state') or {}).get('payload')
    dca = (p.get('dca_budget') or {}).get('months', {}).get(day.isoformat()[:7])
    confirmations = {c['module'] for c in p.get('confirmations') or ()}
    checks = dict(
        financial_state=_check(True if state else None, 'FINANCIAL_STATE_UNSET'),
        cash_confirmation=_check(True if 'cash' in confirmations else None, 'CASH_CONFIRMATION_MISSING'),
        bond_confirmation=(_check(True if 'bond' in confirmations else None, 'BOND_CONFIRMATION_MISSING')
                           if not state or state.get('include_bonds') is not False else dict(status='NOT_APPLICABLE', reason=None)),
        liabilities=_check(True if state and state.get('liabilities_confirmed') and all(
            row.get('principal_minor') is not None for row in state['liabilities']) else None, 'LIABILITIES_UNCONFIRMED'),
        salary=_check(None, 'SALARY_INPUTS_UNSET'),
        dca_budget=_check(True if dca and dca.get('remaining_minor') is not None
                          and dca.get('application_minor') is not None else None, 'DCA_BUDGET_UNSET'),
        expense_budget=_check(None, 'EXPENSE_BUDGET_UNSET'),
        ledger=_check(None, 'CASHFLOW_NOT_CAPTURED'), checkpoint=_check(None, 'CASHFLOW_NOT_CAPTURED'),
        actual_revisions=_check(None, 'CLOSURE_EVIDENCE_MISSING'),
        cash_bridge=_check(None, 'BRIDGE_INPUTS_MISSING'))
    transit = dict(simulated_investments=None, bound_dca_deductions=None,
                   holding_pending_inputs=list(_holding_inputs(p['accounts'])) if isinstance(p.get('accounts'), list) else None)
    result = dict(state='UNAVAILABLE', reason='CLOSURE_NOT_CAPTURED', events=[], checks=checks,
                  cash_bridge=bridge, in_transit=transit, cash_budget=None, dca_budget=dca)
    if p.get('calculation_closure_policy') != POLICY or not p.get('cashflow'):
        return result
    snapshot = p['cashflow']
    try:
        projection = project_cashflow(snapshot, day)
    except (KeyError, TypeError, ValueError):
        checks['ledger'] = _check(False, 'CASHFLOW_INVALID')
        return dict(result, reason='CASHFLOW_INVALID')
    events = list(_ledger(snapshot['events'], day))
    if state:
        if state.get('include_cash') is False or state.get('salary_minor') == 0:
            checks['salary'] = dict(status='NOT_APPLICABLE', reason=None)
        elif state.get('salary_minor') is not None and state.get('salary_day') is not None and (
                salary_received_in_cash_book(snapshot, day) or
                (state.get('salary_balance_month') == day.isoformat()[:7] and state.get('salary_in_balance') is not None)):
            checks['salary'] = _check(True, None)
    result.update(events=events, state=projection['state'], reason=next(iter(projection['missing_reasons']), None))
    checks['ledger'] = _check(True if projection['state'] == 'READY' else None, 'CASH_BASELINE_UNSET')
    checkpoint = p.get('cashflow_checkpoint')
    if checkpoint is None:
        checks['checkpoint'] = dict(status='NOT_APPLICABLE', reason=None)
    else:
        try:
            cashflow_evidence(snapshot, checkpoint, projection)
            checks['checkpoint'] = _check(True, None)
        except (ValueError, KeyError, TypeError):
            checks['checkpoint'] = _check(False, 'CHECKPOINT_MISMATCH')
    if all(isinstance(p.get(k), list) for k in ('cashflow_actual_revisions', 'cashflow_pending_actual_changes')):
        missing = set(projection['actual_revision_ids']) - set(p['cashflow_actual_revisions'])
        checks['actual_revisions'] = _check(not missing and not p['cashflow_pending_actual_changes'],
            'CASH_RECONCILIATION_NOT_CAPTURED' if missing else 'CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED')
    pending = set(projection['pending_simulation_ids'])
    if projection['state'] == 'READY':
        transit['simulated_investments'] = [e for e in events if e['id'] in pending]
    effects = p.get('dca_deduction_effects')
    if effects is not None and 'funds' in effects:
        transit['bound_dca_deductions'] = [
            dict(identity=key, fund_code=fund.get('fund_code'), pending_minor=fund['pending_minor'],
                 pending_ref=fund.get('pending_ref')) for key, fund in effects['funds'].items() if fund['pending_minor']]
    complete_effects = effects is None or all(k in effects for k in (
        'cash_book_net_minor', 'cash_book_absorbed_minor', 'funds'))
    if bridge and p.get('cash_bridge_policy') == CASH_BRIDGE_POLICY and dca and complete_effects:
        expected = cash_bridge(snapshot, day, effects or {}, p['dca_budget'])
        checks['cash_bridge'] = _check(expected == bridge, 'CASH_BRIDGE_MISMATCH')
        # capture_effects omits the slice entirely when there are no records.
        if effects is None and expected == bridge:
            transit['bound_dca_deductions'] = []
    for key in ('checkpoint', 'actual_revisions', 'cash_bridge'):
        if checks[key]['status'] == 'FAIL':
            result.update(state='UNAVAILABLE', reason=checks[key]['reason'])
            break
    if (result['state'] == 'READY' and checks['cash_bridge']['status'] == 'PASS'
            and checks['actual_revisions']['status'] == 'PASS'):
        try:
            budget = replay_budget(p, day, bridge['available_minor'])
        except (KeyError, TypeError, ValueError):
            pass
        else:
            result['cash_budget'] = budget
            if budget['remaining_fixed_minor'] is not None and not budget.get('fx_missing'):
                checks['expense_budget'] = _check(True, None)
    return result
