"""Cash balances and separately recorded monthly fixed expenses."""
from .common import asset_get, envelope_response, query_values
from .holdings import account_facts, dca_facts
from .metrics import metric
from pam.accounts.api import _body, endpoint
from pam.accounts.cashflow import record_cashflow
from pam.core.transactions import read_transaction


@asset_get(selectors=('filter',), paginated=True)
def reconciliation(ctx, query):
    from datetime import date
    from pam.accounts.monthly_expenses import wire_budget
    from pam.calculation.cash_reconciliation import FILTERS, cash_reconciliation
    from .common import AssetReadError, page

    category = query.get('filter', 'all')
    if category not in FILTERS:
        raise AssetReadError('INVALID_REQUEST')
    data = cash_reconciliation(ctx.manifest, date.fromisoformat(ctx.valuation_date))
    rows = data['events']
    if category != 'all':
        rows = [row for row in rows if row['category'] == category]
    data['events'], pagination = page(rows, query)
    return wire_budget(data), pagination


@asset_get(daily_scope='cash')
def cash(ctx, query):
    from pam.accounts.monthly_expenses import wire_budget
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
        cash_budget=wire_budget(ctx.assessment.get('financial',{}).get('cash_budget')),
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
    return envelope_response(request, result, 'cashflow-command-v1', data_generation=result['generation'], status=201)


@endpoint('POST')
def credit_salary(request):
    from pam.accounts.cashflow_settlement import record_payment
    from pam.accounts.monthly_expenses import wire_budget

    body = _body(request, {'as_of_date', 'amount', 'base_generation', 'base_revision', 'cash_revision_id'})
    result = record_payment(request.user, 'salary', body, request.headers.get('Idempotency-Key'))
    return envelope_response(request, wire_budget(result), 'cashflow-command-v1',
        data_generation=result['generation'], status=201)


@endpoint('GET')
def command_context(request):
    """Current command metadata, independent of the published valuation snapshot."""
    from pam.accounts.cashflow import MAX_EVENTS
    from pam.accounts.confirmation import current_revision
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import CashflowEvent, DCAPlan, DCAPlanRevision
    from pam.core.transactions import read_generation
    from .metrics import scaled_fact
    if query_values(request):
        raise ConfirmationError()
    with read_transaction():
        events = list(CashflowEvent.objects.filter(owner=request.user).order_by('published_generation')
            .values('id', 'kind', 'simulation_id', 'plan_id', 'plan_revision_id')[:MAX_EVENTS + 1])
        if len(events) > MAX_EVENTS:
            raise ConfirmationError('CASH_COMMAND_CONTEXT_UNAVAILABLE', 503)
        enabled, pending = {}, set()
        configured = False
        for row in events:
            if row['kind'] == 'BASELINE':
                configured = True
            elif row['kind'] in ('SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN'):
                enabled[row['plan_id']] = row['plan_revision_id'] if row['kind'] == 'SIMULATION_PLAN' else None
            elif row['kind'] == 'SIMULATED_INVESTMENT':
                pending.add(row['id'])
            elif row['kind'] in ('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION'):
                pending.discard(row['simulation_id'])
        plans, enabled_ids = [], []
        identities = list(DCAPlan.objects.filter(owner=request.user).select_related('fund', 'holding')
            .order_by('id')[:MAX_EVENTS + 1])
        if len(identities) > MAX_EVENTS:
            raise ConfirmationError('CASH_COMMAND_CONTEXT_UNAVAILABLE', 503)
        for plan in identities:
            if plan.holding_id and plan.holding.archived_at is not None:
                continue
            revision = current_revision(plan, DCAPlanRevision, 'plan')
            if revision is None or revision.removed:
                continue
            plans.append(dict(plan_id=str(plan.pk), revision_id=str(revision.pk), fund_code=plan.fund.fund_code,
                amount=scaled_fact(revision.amount_minor, 2), active=revision.active,
                frequency_kind=revision.frequency_kind, effective_date=revision.effective_date.isoformat()))
            if revision.active and enabled.get(plan.pk) == revision.pk:
                enabled_ids.append(str(plan.pk))
        generation = read_generation()
    data = dict(configured=configured, available_plans=plans, enabled_plan_ids=enabled_ids,
        pending_simulation_ids=sorted(map(str, pending)))
    return envelope_response(request, data, 'cashflow-command-context-v1', data_generation=generation)


@endpoint('POST')
def calibrate(request):
    from pam.core.clock import business_date
    from pam.accounts.cash_calibration import calibrate as save_calibration
    keys={'as_of_date','salary_in_balance','accounts','base_generation','idempotency_key'}
    result=save_calibration(request.user,_body(request,keys,optional={'fixed_expense_paid'}),today=business_date())
    return envelope_response(request, result, 'cash-calibration-v1', data_generation=result['generation'], status=201)


@endpoint('GET')
def calibration_context(request):
    from pam.core.clock import business_date
    from pam.accounts.cash import context
    from pam.accounts.cashflow import serialize_event
    from pam.accounts.models import FinancialStateRevision,CashflowEvent,AccountConfirmation,DCADeductionRecord
    from pam.accounts.monthly_expenses import cash_budget, payment_evidence_ids, recurring_budget, wire_budget
    from pam.accounts.cash_calibration import account_differences
    from pam.accounts.errors import ConfirmationError
    from pam.market.fx_rates import latest_fx_rate
    if query_values(request):raise ConfirmationError()
    today=business_date()
    with read_transaction():
        data=context(period=today.strftime('%Y-%m'),actor=request.user)
        financial=FinancialStateRevision.objects.filter(owner=request.user).order_by('-published_generation').first()
        payload=financial.payload if financial else {}
        budget = payload.get('expense_budget')
        fx_rate = latest_fx_rate(as_of=today)
        items = recurring_budget(budget)['items'] if budget is not None else []
        expenses, calibrations = payment_evidence_ids(items)
        events = [serialize_event(row) for row in CashflowEvent.objects.filter(owner=request.user,
            pk__in=expenses | calibrations, as_of_date__lte=today)]
        projected = cash_budget(budget, today, [], events, None, None, fx_rate=fx_rate, carry_legacy=True)
        data['fixed_expense_items'] = [wire_budget(dict(item, amount_minor=str(item['amount_minor'])))
            for item in projected['items']]
        data['fx_rate'] = fx_rate
        deductions = DCADeductionRecord.objects.filter(plan__owner=request.user, cash_position__owner=request.user,
            deduction_date=today, status__in=(DCADeductionRecord.Status.PENDING_NAV, DCADeductionRecord.Status.CONFIRMED)
            ).values_list('amount_minor', flat=True)
        amounts = list(deductions)
        data['today_dca_deductions'] = wire_budget(dict(count=len(amounts), total_minor=sum(amounts)))
        receipt=AccountConfirmation.objects.filter(owner=request.user,module='cash',idempotency_key__startswith='cal:').order_by('-published_generation').first()
        data['last_account_check']=dict(date=receipt.as_of_date.isoformat(),rows=account_differences(receipt)) if receipt else None
        latest=CashflowEvent.objects.filter(owner=request.user).order_by('-published_generation').first()
        last=max([p['as_of_date'] for p in data['cash_positions'] if p['cash_kind']!='FIXED_EXPENSE']+[latest.as_of_date.isoformat() if latest else '0001-01-01'])
        data.update(today=today.isoformat(),last_calibration_date=last if last!='0001-01-01' else None,salary_day=payload.get('salary_day'),
            salary_in_balance=payload.get('salary_in_balance') if payload.get('salary_balance_month')==today.strftime('%Y-%m') else None,
            salary_balance_month=payload.get('salary_balance_month'))
    return envelope_response(request, data, 'cash-calibration-context-v1', data_generation=data['data_generation'])
