"""Use the account ledger and normalization rules for captured facts."""
from pam.accounts.cashflow import project_cashflow
from pam.accounts.financial_state import normalize_financial_state


def expense_policies():
    from pam.accounts.monthly_expenses import POLICY, RECURRING_POLICY
    return POLICY, RECURRING_POLICY


def recurring_items(configured):
    from pam.accounts.monthly_expenses import recurring_budget
    return recurring_budget(configured)['items']
