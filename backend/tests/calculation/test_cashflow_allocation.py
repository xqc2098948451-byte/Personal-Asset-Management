from dataclasses import replace

from .helpers import D, DAY, context, ref
from .test_allocation import vector


def test_unset_cash_does_not_make_a_known_equity_category_unknown():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    result = calculate_allocation(ctx, replace(inputs, cash_configured=False))
    assert result.equity.value == D('60')
    assert result.cash_total.value is None
    assert result.personal_total.value is None


def test_simulated_investment_conserves_assets_without_becoming_available_cash():
    from pam.calculation.allocation import ValuedPosition, calculate_allocation
    from pam.calculation.context import InputDate
    ctx, inputs = vector(values=('60', '20', '10', '0', '0', '0'))
    balance_ref, transit_ref = ref('cashflow_event_revision', 510), ref('cashflow_event_revision', 511)
    ctx = replace(ctx, account_revision_refs=(*ctx.account_revision_refs, balance_ref, transit_ref))
    positions = tuple(p for p in inputs.positions if p.asset_class != 'cash')
    for identity, kind, amount in ((balance_ref, 'EMERGENCY', '80'), (transit_ref, 'PENDING_INVESTMENT', '20')):
        positions += (ValuedPosition(identity, 'cash', D(amount), 'CNY',
            (InputDate('account', identity, DAY),), (identity,), True, None, kind, None),)
    result = calculate_allocation(ctx, replace(inputs, positions=positions))
    assert result.cash_total.value == D('80')
    assert result.pending_investment.value == D('20')
    assert result.personal_total.value == D('190')
    assert result.strategic_base.value == D('110')
    included = calculate_allocation(ctx, replace(inputs, positions=positions,
        strategy=replace(inputs.strategy, include_emergency_in_strategic_denominator=True)))
    assert included.strategic_base.value == included.personal_total.value


def test_unrecorded_fixed_expense_is_missing_in_closure_mode():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    result = calculate_allocation(ctx, replace(inputs, cashflow_semantics=True))
    assert result.monthly_fixed_expense.value is None
    assert result.personal_total.value is not None
