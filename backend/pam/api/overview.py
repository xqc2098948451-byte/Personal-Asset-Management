"""Persisted allocation and assessment summary, without goal/history resources."""
from .common import asset_get
from .metrics import compact_input_dates, metric

BUCKETS = ('sp500', 'nasdaq100', 'china_low_vol_dividend')


def assessment_summary(ctx):
    risk = ctx.assessment['risk_evaluation']
    def summaries(rows):
        fields = ('definition', 'strategy_version_ref', 'lifecycle', 'applicable', 'status', 'current',
            'target', 'reason', 'missing_dependency_ids', 'input_dates', 'provenance', 'input_hash')
        return [{key: compact_input_dates(row[key]) if key == 'input_dates' else row[key]
                 for key in fields if key in row} for row in rows]
    return dict(investment_risk_status=risk['investment_risk_status'],
        data_status=ctx.assessment['data_evaluation']['data_status'],
        evaluation_coverage=ctx.assessment['coverage'], unknown_rules=summaries(risk['unknown_rules']),
        known_findings=summaries(risk['known_findings']), worst_known_risk=risk['worst_known_risk'],
        rebalance_assessment=ctx.assessment['rebalance_assessment'])


def overview_data(ctx):
    data = {key: metric(ctx, 'allocation.' + name) for key, name in (
        ('personal_total', 'personal_total'), ('strategic_base', 'strategic_base'),
        ('equity', 'equity'), ('bond', 'bond'), ('gold', 'gold'),
        ('emergency_cash', 'emergency_cash'), ('investment_cash', 'active_cash'),
        ('pending_allocation_cash', 'pending_cash'))}
    data.update(nav_disclosure_policy=ctx.manifest.get('nav_disclosure_policy'),
        net_assets=metric(ctx, 'finance.net_assets'),
        target_ranges={k: ctx.target('allocation.' + ('investment_cash' if k == 'cash' else k)) for k in ('equity', 'bond', 'gold', 'cash')},
        cash_total=metric(ctx, 'allocation.cash_total'),
        cash_balance=metric(ctx, 'cashflow.balance'), pending_investment=metric(ctx, 'cashflow.pending_investment'),
        top_level_weights={k: metric(ctx, 'weight.' + k, 'fraction') for k in ('equity', 'bond', 'gold', 'cash')},
        equity_bucket_weights={k: metric(ctx, 'weight.' + k, 'fraction') for k in BUCKETS},
        valuation_date_vector=ctx.input_dates, **assessment_summary(ctx),
        goal_summary=None, goal_summary_reason='GOAL_RESOURCE_PENDING_WU025',
        monthly_trend=None, monthly_trend_reason='HISTORY_RESOURCE_PENDING_WU026')
    return data


@asset_get(daily_scope='overview')
def overview(ctx, query):
    return overview_data(ctx), None


@asset_get(daily_scope='overview')
def bootstrap(ctx, query):
    data = overview_data(ctx)
    data['emergency_in_strategic_denominator'] = ctx.manifest['strategy_configuration']['parameters'][
        'cash.emergency.include_in_strategic_denominator']['value']
    data['asset_returns'] = {
        'bonds': metric(ctx, 'bond_portfolio.cost_xirr', 'DECIMAL_RATE'),
        'equity': metric(ctx, 'equity.unrealized_return', 'fraction'),
        'gold': metric(ctx, 'gold.unrealized_return', 'fraction'),
    }
    return data, None
