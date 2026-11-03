"""Cash balances and separately recorded monthly fixed expenses."""
from .common import asset_get
from .holdings import account_facts, dca_facts
from .metrics import metric
from pam.accounts.api import _body, endpoint
from pam.accounts.cashflow import record_cashflow
from django.http import JsonResponse


@asset_get()
def cash(ctx, query):
    rows = account_facts(ctx, 'cash')
    summary = ctx.assessment.get('cashflow', {})
    cashflow = dict(schema_version='cashflow-v1', state=summary.get('state', 'UNSET'),
        missing_reasons=summary.get('missing_reasons', ['CASH_BASELINE_UNSET']),
        balance=metric(ctx, 'cashflow.balance'), monthly_income=metric(ctx, 'cashflow.monthly_income'),
        monthly_expense=metric(ctx, 'cashflow.monthly_expense'), pending_investment=metric(ctx, 'cashflow.pending_investment'),
        last_check=summary.get('last_check'), simulation_plan=summary.get('simulation_plan'),
        simulation_plans=summary.get('simulation_plans', []),
        available_plans=[dict(plan, module=module) for module in ('equity', 'gold') for plan in dca_facts(ctx, module)],
        pending_simulation_ids=summary.get('pending_simulation_ids', []))
    return dict(total_cash=metric(ctx, 'allocation.cash_total'),
        emergency_cash=metric(ctx, 'allocation.emergency_cash'),
        investment_cash=metric(ctx, 'allocation.active_cash'),
        pending_allocation_cash=metric(ctx, 'allocation.pending_cash'), categories=rows,
        monthly_fixed_expense=metric(ctx, 'allocation.monthly_fixed_expense', 'CNY_PER_MONTH'),
        intended_asset=[dict(position_id=r['position_id'], intended_asset=r['intended_asset']) for r in rows],
        living_expense_coverage=metric(ctx, 'goal.cash_coverage_months', 'months'), cashflow=cashflow,
        confirmation_date=ctx.confirmation('cash'),
        data_status=ctx.assessment['data_evaluation']['data_status'],
        monthly_history=None, monthly_history_reason='HISTORY_RESOURCE_PENDING_WU026',
        emergency_in_strategic_denominator=ctx.manifest['strategy_configuration']['parameters'][
            'cash.emergency.include_in_strategic_denominator']['value']), None


@endpoint('POST')
def record_event(request):
    keys = {'kind', 'as_of_date', 'amount', 'label', 'simulation_id',
            'actual_revision_id', 'plan_id', 'base_generation', 'idempotency_key'}
    result = record_cashflow(owner=request.user, value=_body(request, keys))
    response = JsonResponse({'schema_version': 'cashflow-command-v1', 'data': result,
        'data_generation': result['generation'], 'request_id': request.request_id}, status=201)
    response['Cache-Control'] = 'no-store'
    return response
