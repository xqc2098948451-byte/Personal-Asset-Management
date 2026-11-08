"""Conservative dated repayment coverage, integer minor units, no writes."""
from datetime import date

from pam.accounts.financial_state import normalize_financial_state, add_months


def outstanding_principal(state):
    if state is None or not state['liabilities_confirmed']:
        return None
    values=[d['principal_minor'] for d in state['liabilities']]
    return None if any(v is None for v in values) else sum(values)


def net_asset_amount(gross_minor,state):
    principal=outstanding_principal(state)
    return None if gross_minor is None or principal is None else gross_minor-principal


def forecast_liabilities(state,cash_balance,fixed_expense,bond_cashflows,as_of):
    if state is None:
        return dict(state='UNKNOWN',reason='FINANCIAL_STATE_UNSET',payments=[])
    state=normalize_financial_state(state)
    principal=outstanding_principal(state)
    missing=(principal is None or fixed_expense is None or state['monthly_dca_minor'] is None
        or state['remaining_dca_minor'] is None or state['remaining_dca_month']!=as_of.strftime('%Y-%m')
        or (state['include_cash'] and (cash_balance is None or state['salary_minor'] is None or state['salary_day'] is None))
        or (state['include_bonds'] and bond_cashflows is None))
    if missing:
        return dict(state='UNKNOWN',reason='BUDGET_CASH_OR_BOND_INPUT_UNSET',payments=[],outstanding_principal_minor=principal)
    pending=[]
    for debt in state['liabilities']:
        for n in range(debt['paid_count'],debt['count']):
            due=add_months(date.fromisoformat(debt['first_due']),n)
            pending.append((max(as_of,due),0,debt['payment_minor'],debt,due))
    if not pending:
        return dict(state='READY',reason=None,payments=[],outstanding_principal_minor=principal,
            basis='CONTRACTUAL_DATES_CONSERVATIVE_NO_REINVESTMENT')
    end=max(item[0] for item in pending)
    balance=cash_balance if state['include_cash'] else 0
    # Current month is intentionally reserved in full; remaining DCA avoids double debit.
    balance-=fixed_expense+state['remaining_dca_minor']
    events=list(pending)
    month=as_of.replace(day=1)
    while month<=end:
        if month>as_of:
            events.append((month,-1,-fixed_expense-state['monthly_dca_minor'],None,None))
        if state['include_cash']:
            salary=add_months(date(month.year,month.month,1),0).replace(day=min(state['salary_day'],
                __import__('calendar').monthrange(month.year,month.month)[1]))
            if salary>=as_of and not (month==as_of.replace(day=1) and state['salary_in_balance']):
                events.append((salary,1,state['salary_minor'],None,None))
        month=add_months(month,1)
    if state['include_bonds']:
        for flow in bond_cashflows:
            day=date.fromisoformat(flow['date'])
            if as_of<=day<=end:
                events.append((day,1,flow['amount_minor'],None,None))
    results=[]
    for day,priority,amount,debt,due in sorted(events,key=lambda e:(e[0],e[1],e[3]['id'] if e[3] else '')):
        if debt is None:
            balance+=amount
        else:
            results.append(dict(id=debt['id'],name=debt['name'],date=due.isoformat(),overdue=due<as_of,
                amount_minor=amount,available_before_minor=balance,shortfall_minor=max(0,amount-balance)))
            balance-=amount  # unpaid deficit carries forward; no imaginary loan.
    return dict(state='READY',reason=None,payments=results,outstanding_principal_minor=principal,
        basis='CONTRACTUAL_DATES_CONSERVATIVE_NO_REINVESTMENT')
