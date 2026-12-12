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
                         preserve_known_payments=False):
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
    balance-=(cash_budget['remaining_fixed_minor'] if cash_budget else fixed_expense)+state['remaining_dca_minor']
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
        if state['include_cash']:
            salary=add_months(date(month.year,month.month,1),0).replace(day=min(state['salary_day'],
                __import__('calendar').monthrange(month.year,month.month)[1]))
            # Only replay of a capture from before the policy used the valuation
            # date as a replacement payroll date after an unconfirmed payday.
            if policy is None and 'salary_balance_month' in state and month==as_of.replace(day=1) and not state['salary_in_balance']:
                salary=max(salary,as_of)
            if salary>=as_of and not (month==as_of.replace(day=1) and state['salary_in_balance']):
                events.append((salary,1,state['salary_minor'],None,None))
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
    results=[]
    batches = {}
    for event in events:
        batches.setdefault(event[:2], []).append(event)
    for (day, priority), batch in sorted(batches.items()):
        if first_unknown_month and day >= first_unknown_month:
            break
        if priority!=0:
            balance+=sum(item[2] for item in batch)
            continue
        total=sum(item[2] for item in batch)
        available=max(0,balance) if cash_budget else balance
        gap=max(0,total-available)
        for _,_,amount,debt,due in sorted(batch,key=lambda e:e[3]['id']):
            results.append(dict(id=debt['id'],name=debt['name'],date=due.isoformat(),overdue=due<as_of,
                amount_minor=amount,available_before_minor=available,shortfall_minor=gap,
                same_day_total_minor=total,same_day_count=len(batch)))
        balance-=total  # One shared funding check, no ID-based payment priority.
    return dict(state='UNKNOWN' if first_unknown_month else 'READY',
        reason='DCA_CALENDAR_BUDGET_UNKNOWN' if first_unknown_month else None,
        payments=results,outstanding_principal_minor=principal,
        basis='CONTRACTUAL_DATES_CONSERVATIVE_NO_REINVESTMENT')
