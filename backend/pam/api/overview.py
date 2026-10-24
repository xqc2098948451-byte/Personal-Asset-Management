"""Persisted allocation and assessment summary, without goal/history resources."""
from .common import asset_get
from .metrics import metric

BUCKETS = ('sp500', 'nasdaq100', 'china_low_vol_dividend')


def assessment_summary(ctx):
    risk = ctx.assessment['risk_evaluation']
    return dict(investment_risk_status=risk['investment_risk_status'],
        data_status=ctx.assessment['data_evaluation']['data_status'],
        evaluation_coverage=ctx.assessment['coverage'], unknown_rules=risk['unknown_rules'],
        known_findings=risk['known_findings'], worst_known_risk=risk['worst_known_risk'],
        rebalance_assessment=ctx.assessment['rebalance_assessment'])


@asset_get()
def overview(ctx, query):
    data = {key: metric(ctx, 'allocation.' + name) for key, name in (
        ('personal_total', 'personal_total'), ('strategic_base', 'strategic_base'),
        ('equity', 'equity'), ('bond', 'bond'), ('gold', 'gold'),
        ('emergency_cash', 'emergency_cash'), ('investment_cash', 'active_cash'),
        ('pending_allocation_cash', 'pending_cash'))}
    data.update(cash_total=metric(ctx, 'allocation.cash_total'),
        top_level_weights={k: metric(ctx, 'weight.' + k, 'fraction') for k in ('equity', 'bond', 'gold', 'cash')},
        equity_bucket_weights={k: metric(ctx, 'weight.' + k, 'fraction') for k in BUCKETS},
        valuation_date_vector=ctx.input_dates, **assessment_summary(ctx),
        goal_summary=None, goal_summary_reason='GOAL_RESOURCE_PENDING_WU025',
        monthly_trend=None, monthly_trend_reason='HISTORY_RESOURCE_PENDING_WU026')
    return data, None
