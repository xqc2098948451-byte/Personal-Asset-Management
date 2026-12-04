"""Only investment gold funds captured by the current valuation run."""
from .common import asset_get
from .holdings import account_facts, dca_facts
from .metrics import metric


@asset_get(daily_scope='gold')
def gold(ctx, query):
    funds = account_facts(ctx, 'gold')
    return dict(funds=funds, units=metric(ctx, 'gold.units', 'fund_units'),
        total_cost=metric(ctx, 'gold.total_cost'), market_value=metric(ctx, 'allocation.gold'),
        unrealized_pl=metric(ctx, 'gold.unrealized_pl'),
        unrealized_return=metric(ctx, 'gold.unrealized_return', 'fraction'),
        current_weight=metric(ctx, 'weight.gold', 'fraction'), target_range=ctx.target('allocation.gold'),
        dca_plans=dca_facts(ctx, 'gold'), nav=[dict(holding_id=f['holding_id'], **f['nav']) for f in funds],
        nav_date=[f['nav']['as_of_date'] for f in funds],
        data_status=ctx.assessment['data_evaluation']['data_status'],
        last_confirmation=ctx.confirmation('gold'),
        pending_fields=[dict(holding_id=f['holding_id'], **f['pending_fields']) for f in funds]), None
