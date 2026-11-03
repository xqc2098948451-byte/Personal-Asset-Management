"""Cash balances and separately recorded monthly fixed expenses."""
from .common import asset_get
from .holdings import account_facts
from .metrics import metric


@asset_get()
def cash(ctx, query):
    rows = account_facts(ctx, 'cash')
    return dict(total_cash=metric(ctx, 'allocation.cash_total'),
        emergency_cash=metric(ctx, 'allocation.emergency_cash'),
        investment_cash=metric(ctx, 'allocation.active_cash'),
        pending_allocation_cash=metric(ctx, 'allocation.pending_cash'), categories=rows,
        monthly_fixed_expense=metric(ctx, 'allocation.monthly_fixed_expense', 'CNY_PER_MONTH'),
        intended_asset=[dict(position_id=r['position_id'], intended_asset=r['intended_asset']) for r in rows],
        living_expense_coverage=metric(ctx, 'goal.emergency_coverage_months', 'months'),
        confirmation_date=ctx.confirmation('cash'),
        data_status=ctx.assessment['data_evaluation']['data_status'],
        monthly_history=None, monthly_history_reason='HISTORY_RESOURCE_PENDING_WU026',
        emergency_in_strategic_denominator=ctx.manifest['strategy_configuration']['parameters'][
            'cash.emergency.include_in_strategic_denominator']['value']), None
