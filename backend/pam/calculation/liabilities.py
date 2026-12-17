"""Conservative dated repayment coverage, integer minor units, no writes."""
from datetime import date

from .adapters.accounts import normalize_financial_state
from .bonds.market_metrics import add_months

PREVIOUS_POLICY = 'LIABILITY_FORECAST_CONFIRMED_OVERDUE_SALARY_V1'
POLICY = 'LIABILITY_FORECAST_RECONCILED_CASH_V2'
PREVIOUS_COVERAGE_POLICY = 'CONFIRMED_BONDS_AND_KNOWN_MONTHS_V1'
COVERAGE_POLICY = 'DATED_BOND_CONFIRMATION_AND_KNOWN_MONTHS_V2'


def outstanding_principal(state):
    if state is None or not state['liabilities_confirmed']:
        return None
    values=[d['principal_minor'] for d in state['liabilities']]
    return None if any(v is None for v in values) else sum(values)


def net_asset_amount(gross_minor,state):
    principal=outstanding_principal(state)
    return None if gross_minor is None or principal is None else gross_minor-principal


def forecast_liabilities(state,cash_balance,fixed_expense,bond_cashflows,as_of,*,settled_coupons=(),dca_budget=None,
                         policy=POLICY, salary_in_cash_book=False, cash_unavailable_reason=None, cash_budget=None,
                         preserve_known_payments=False, trace=None):
    if policy not in (None, PREVIOUS_POLICY, POLICY):
        raise ValueError('LIABILITY_FORECAST_POLICY')
    if state is None:
        return dict(state='UNKNOWN',reason='FINANCIAL_STATE_UNSET',payments=[])
    state=normalize_financial_state(state)
    principal=outstanding_principal(state)
    if policy == POLICY and state['include_cash']:
        if cash_unavailable_reason:
            return dict(state='UNKNOWN', reason=cash_unavailable_reason, payments=[], outstanding_principal_minor=principal)
        if salary_in_cash_book:
            state.update(salary_in_balance=True, salary_balance_month=as_of.strftime('%Y-%m'))
    if ('salary_balance_month' in state or dca_budget is not None) and state['include_cash'] and state['salary_minor'] != 0 and (
            state.get('salary_balance_month') != as_of.strftime('%Y-%m') or state['salary_in_balance'] is None):
        return dict(state='UNKNOWN',reason='CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED',payments=[],outstanding_principal_minor=principal)
    # Old captures keep their original manual-budget meaning. New captures bind
    # an authoritative plan/calendar projection and never consult those fields.
    if dca_budget is not None:
        current=dca_budget['months'].get(as_of.strftime('%Y-%m'),{})
        state={**state,'monthly_dca_minor':current.get('application_minor'),
            'remaining_dca_minor':current.get('remaining_minor'),'remaining_dca_month':as_of.strftime('%Y-%m')}
    missing=(principal is None or fixed_expense is None or state['monthly_dca_minor'] is None
        or state['remaining_dca_minor'] is None or state['remaining_dca_month']!=as_of.strftime('%Y-%m')
        or (state['include_cash'] and (cash_balance is None or state['salary_minor'] is None or state['salary_day'] is None))
        or (state['include_bonds'] and bond_cashflows is None))
    if missing:
        return dict(state='UNKNOWN',reason='BUDGET_CASH_OR_BOND_INPUT_UNSET',payments=[],outstanding_principal_minor=principal)
    pending=[]
    for debt in state['liabilities']:
        for n in range(debt['paid_count'],debt['count']):
            row = debt['schedule']['rows'][n] if 'schedule' in debt else None
            due = date.fromisoformat(row['date']) if row else add_months(date.fromisoformat(debt['first_due']),n)
            amount = row['principal_minor'] + row['interest_minor'] if row else debt['payment_minor']
            pending.append((max(as_of,due),0,amount,debt,due))
    if not pending:
        return dict(state='READY',reason=None,payments=[],outstanding_principal_minor=principal,
            basis='CONTRACTUAL_DATES_CONSERVATIVE_NO_REINVESTMENT')
    end=max(item[0] for item in pending)
    balance=cash_balance if state['include_cash'] else 0
    # Current month is intentionally reserved in full; remaining DCA avoids double debit.
    initial_fixed = cash_budget['remaining_fixed_minor'] if cash_budget else fixed_expense
    if trace is not None:
        reserves = {as_of: (initial_fixed, state['remaining_dca_minor'])}
        salaries, bonds = {}, {}
    balance-=initial_fixed+state['remaining_dca_minor']
    events=list(pending)
    first_unknown_month = None
    month=as_of.replace(day=1)
    while month<=end:
        if month>as_of:
            budget=state['monthly_dca_minor'] if dca_budget is None else dca_budget['months'].get(month.strftime('%Y-%m'),{}).get('reserve_minor',dca_budget['months'].get(month.strftime('%Y-%m'),{}).get('application_minor'))
            if budget is None:
                if not preserve_known_payments:
                    return dict(state='UNKNOWN', reason='DCA_CALENDAR_BUDGET_UNKNOWN', payments=[], outstanding_principal_minor=principal)
                first_unknown_month = month
                break
            reserved_expense = fixed_expense
            if cash_budget and cash_budget.get('basis') == 'CONFIRMED' and 'monthly_total_minor' in cash_budget:
                reserved_expense = cash_budget['monthly_total_minor']
                for item in cash_budget['items']:
                    if item['cadence'] == 'ANNUAL' and item['due_month'] == month.month:
                        same_year = item['paid_period'] == month.isoformat()[:4]
                        if not (same_year and item['settled']):
                            reserved_expense += max(0, item['amount_minor'] - (item['paid_minor'] if same_year else 0))
            events.append((month,-1,-reserved_expense-budget,None,None))
            if trace is not None:
                reserves[month] = reserved_expense, budget
        if state['include_cash']:
            salary=add_months(date(month.year,month.month,1),0).replace(day=min(state['salary_day'],
                __import__('calendar').monthrange(month.year,month.month)[1]))
            # Only replay of a capture from before the policy used the valuation
            # date as a replacement payroll date after an unconfirmed payday.
            if policy is None and 'salary_balance_month' in state and month==as_of.replace(day=1) and not state['salary_in_balance']:
                salary=max(salary,as_of)
            if salary>=as_of and not (month==as_of.replace(day=1) and state['salary_in_balance']):
                events.append((salary,1,state['salary_minor'],None,None))
                if trace is not None:
                    salaries[salary] = state['salary_minor']
        month=add_months(month,1)
    if state['include_bonds']:
        received={}
        for receipt in settled_coupons:
            key=(receipt['code'],receipt['date'])
            received[key]=received.get(key,0)+receipt['amount_minor']
        for flow in bond_cashflows:
            day=date.fromisoformat(flow['date'])
            if as_of<=day<=end:
                key=(flow.get('code'),flow['date'])
                paid=min(flow['amount_minor'],received.get(key,0))
                received[key]=received.get(key,0)-paid
                events.append((day,1,flow['amount_minor']-paid,None,None))
                if trace is not None:
                    bonds.setdefault(day, []).append(dict(code=flow.get('code'),
                        gross_minor=flow['amount_minor'], settled_minor=paid, net_minor=flow['amount_minor']-paid))
    results=[]
    batches = {}
    if trace is not None:
        # The initial reservation has already been debited. Keep an opening step
        # even when the first contractual payment falls on a later day.
        batches[as_of, -1] = []
        step = None
    for event in events:
        batches.setdefault(event[:2], []).append(event)
    for (day, priority), batch in sorted(batches.items()):
        if first_unknown_month and day >= first_unknown_month:
            break
        if trace is not None and (step is None or step['date'] != day.isoformat()):
            # Ignore an empty payroll marker or payday past the last obligation.
            if day > end or (priority == 1 and not salaries.get(day) and day not in bonds):
                continue
            fixed, dca = reserves.get(day, (0, 0))
            flows = bonds.get(day, [])
            step = dict(date=day.isoformat(), opening_minor=balance + (fixed+dca if day == as_of else 0),
                fixed_reserve_minor=fixed, dca_reserve_minor=dca, payment_minor=0, payments=[],
                intraday_after_payment_minor=balance, shortfall_minor=0,
                salary_minor=salaries.get(day, 0), bonds=flows,
                net_bond_minor=sum(f['net_minor'] for f in flows), closing_minor=balance)
            trace.append(step)
        if priority!=0:
            balance+=sum(item[2] for item in batch)
            if trace is not None:
                if priority == -1:
                    step['intraday_after_payment_minor'] = balance
                step['closing_minor'] = balance
            continue
        total=sum(item[2] for item in batch)
        available=max(0,balance) if cash_budget else balance
        gap=max(0,total-available)
        for _,_,amount,debt,due in sorted(batch,key=lambda e:e[3]['id']):
            results.append(dict(id=debt['id'],name=debt['name'],date=due.isoformat(),overdue=due<as_of,
                amount_minor=amount,available_before_minor=available,shortfall_minor=gap,
                same_day_total_minor=total,same_day_count=len(batch)))
        balance-=total  # One shared funding check, no ID-based payment priority.
        if trace is not None:
            step.update(payment_minor=total, payments=[dict(row) for row in results[-len(batch):]], shortfall_minor=gap,
                        intraday_after_payment_minor=balance, closing_minor=balance)
    return dict(state='UNKNOWN' if first_unknown_month else 'READY',
        reason='DCA_CALENDAR_BUDGET_UNKNOWN' if first_unknown_month else None,
        payments=results,outstanding_principal_minor=principal,
        basis='CONTRACTUAL_DATES_CONSERVATIVE_NO_REINVESTMENT')


def _captured_bond_flows(p):
    from decimal import Decimal, ROUND_HALF_UP
    from pam.market.bond_calculation_terms import from_payload
    from .bond_quote_inputs import captured_sell_quote

    leaves = p['market']
    flows = []
    for account in p['accounts']:
        if account['reference']['entity_type'] != 'bond_holding_revision':
            continue
        minor = account['data']['face_amount_minor']
        if minor == 0:
            continue
        quote = captured_sell_quote(account['entity'], leaves)
        matches = [leaf['data']['payload'] for leaf in leaves if quote and
                   leaf['model'] == 'bond_metric_snapshot' and leaf['data']['quote_id'] == quote['identity']]
        if len(matches) != 1 or matches[0]['status'] != 'READY':
            return None
        terms = from_payload(matches[0]['terms'])
        face = Decimal(minor) / 100
        for day, amount in terms.cashflows:
            flows.append(dict(code=terms.code, date=day.isoformat(),
                              amount_minor=int((amount*face).quantize(Decimal('1'), rounding=ROUND_HALF_UP))))
    return flows


def coverage_timeline(p, financial, as_of):
    """Publish steps only when the replay agrees with the complete frozen forecast."""
    from pam.accounts.financial_state import POLICY as FINANCE_POLICY
    from .cash_reconciliation import cash_reconciliation, replay_budget
    from .closure_inputs import salary_received_in_cash_book

    def unavailable(reason):
        return dict(state='UNAVAILABLE', reason=reason, steps=[])

    if not financial or not p.get('financial_state') or p.get('financial_state_policy') != FINANCE_POLICY:
        return unavailable('FINANCIAL_STATE_NOT_CAPTURED')
    if p.get('liability_forecast_policy') != POLICY or p.get('coverage_evidence_policy') not in (
            COVERAGE_POLICY, PREVIOUS_COVERAGE_POLICY):
        return unavailable('FORECAST_POLICY_UNSUPPORTED')
    if not p.get('dca_budget') or not financial.get('cash_budget') or not p.get('expense_budget_policy'):
        return unavailable('BUDGET_NOT_CAPTURED')
    if not all(isinstance(p.get(key), list) for key in ('accounts', 'confirmations', 'market', 'settled_bond_coupons')):
        return unavailable('BOND_INPUTS_NOT_CAPTURED')
    snapshot = p['financial_state']
    try:
        state = snapshot['payload']
        if state['include_bonds'] and not any(c['module'] == 'bond' for c in p['confirmations']):
            return unavailable('BOND_CONFIRMATION_MISSING')
        flows = _captured_bond_flows(p) if state['include_bonds'] else []
        if flows is None:
            return unavailable('BOND_TERMS_UNAVAILABLE')
        cash = cash_reconciliation(p, as_of)
        if cash['reason'] and (state['include_cash'] or cash['state'] != 'UNSET'):
            return unavailable(cash['reason'])
        for name in ('actual_revisions', 'cash_bridge', 'dca_budget'):
            check = cash['checks'][name]
            if check['status'] != 'PASS':
                return unavailable(check['reason'])
        budget = cash['cash_budget']
        if budget is None and not state['include_cash']:
            budget = replay_budget(p, as_of, None)
        if not budget or budget['remaining_fixed_minor'] is None:
            return unavailable('EXPENSE_BUDGET_UNAVAILABLE')
        steps = []
        replay = forecast_liabilities(state, p['cash_bridge']['available_minor'],
            budget.get('coverage_monthly_minor', budget['total_minor']), flows, as_of,
            settled_coupons=p['settled_bond_coupons'], dca_budget=p['dca_budget'],
            policy=p['liability_forecast_policy'], salary_in_cash_book=salary_received_in_cash_book(p['cashflow'], as_of),
            cash_budget=budget, preserve_known_payments=True, trace=steps)
        replay.update(cash_budget=budget, financial_state_id=snapshot['id'], valuation_date=as_of.isoformat(),
                      cashflow_date_basis='CONTRACTUAL_UNADJUSTED_ESTIMATE')
    except (KeyError, TypeError, ValueError, ArithmeticError, IndexError, AttributeError):
        return unavailable('FORECAST_INPUTS_INVALID')
    # V4 capital allocation is an independent report appended after forecasting.
    from json import dumps
    if dumps(replay, sort_keys=True) != dumps({k: v for k, v in financial.items() if k != 'capital'}, sort_keys=True):
        return unavailable('FORECAST_MISMATCH')
    if replay['state'] != 'READY' and not steps:
        return unavailable(replay['reason'])
    return dict(state='READY' if replay['state'] == 'READY' else 'PARTIAL', reason=replay['reason'],
                steps=steps, include_cash=state['include_cash'], include_bonds=state['include_bonds'],
                first_unknown_month=(add_months(date.fromisoformat(steps[-1]['date']).replace(day=1), 1).isoformat()[:7]
                                     if replay['state'] != 'READY' else None))
