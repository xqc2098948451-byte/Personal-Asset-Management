"""Assemble existing pure calculators/rules from one immutable captured manifest."""
from contextlib import nullcontext
from dataclasses import dataclass, fields, replace
from datetime import date
from decimal import Decimal, DecimalException
import json
from uuid import UUID

from django.db import connection

from pam.core.references import EntityRef, RevisionRef, SourceRef
from pam.market.bond_conventions import calculation_readiness
from pam.risk.aggregate import RiskEvaluation, aggregate_risk
from pam.risk.rules import (Applicability, DataEvaluation, DataStatus, DependencyInput, ExecutionInput,
    ExecutionPolicy, ExecutionRule, ExecutionState, FindingLifecycle, IntervalRule, IntervalTarget,
    RiskDomain, RiskLevel, RuleDefinition, RuleEvaluation, YTMMode, evaluate_interval, evaluate_execution, aggregate_data_status)
from .allocation import AllocationInput, AllocationStrategy, ValuedPosition, calculate_allocation, distance_to_interval
from .bond_quote_inputs import captured_sell_quote
from .bonds.price import dirty_market_value
from .context import (CalculationContext, CalculatedMetric, InputDate, Reason, arithmetic,
    canonical_json, digest, evaluate_decimal, make_metric)
from .drawdown import DrawdownSeries, SeriesPoint, maximum_drawdown
from .fund_summary import POLICY as FUND_SUMMARY_POLICY, summarize_funds
from .goals import GoalDefinition, assess_goal
from .inputs import context_from
from .models import InputCapture, json_text
from .valuation import FundValuationInput, FXReference, InTransitInput, value_fund


def packed(value):
    if isinstance(value, (tuple, list)):
        return [packed(v) for v in value]
    if isinstance(value, RuleEvaluation):
        return {name: packed(getattr(value, name)) for name in ('definition', 'strategy_version_ref',
            'lifecycle', 'applicable', 'status', 'current', 'target', 'reason', 'missing_dependency_ids',
            'input_dates', 'provenance')} | {'input_hash': value.input_hash,
                'input_manifest': json.loads(value.rule_input_manifest),
                'context_hashes': sorted({d.metric.context.input_hash for d in value.dependencies
                    if isinstance(d, DependencyInput) and d.metric is not None})}
    return json.loads(canonical_json(value))


def ref(value):
    return RevisionRef.from_dict(value)


def decimal_scaled(value, scale):
    with arithmetic():
        return Decimal(value) / (Decimal(10) ** scale)


def _execution_accounts(accounts, notices):
    # purchase_accounts deliberately deduplicates plan-only funds. A single
    # valuation input can nevertheless represent two active purchase channels.
    from pam.market.purchase_rules import purchase_channel
    for kind, account in accounts:
        code = account['entity']['fund_code']
        channels = notices.get(code) or {purchase_channel(account['data'].get('purchase_terms')): []}
        for channel in sorted(channels):
            yield kind, account, channel, channels[channel], len(channels) > 1


def _deduction_account(fund, identity):
    return {'reference': RevisionRef('dca_deduction_revision', UUID(fund['confirmed_ref']['id']), 1).to_dict(),
        'data': dict(as_of_date=fund['confirmed_ref']['date'], units_scaled=0, total_cost_minor=0,
                     pending_kind='NONE'),
        'entity': dict(id=identity, fund_id=fund['fund_id'], fund_code=fund['fund_code'],
                       module=fund['module'], bucket=fund['bucket'])}


@dataclass(frozen=True)
class AssessmentCalculation:
    capture_id: UUID
    context: CalculationContext
    input_hash: str
    metrics: tuple[tuple[str, CalculatedMetric], ...]
    rules: tuple[RuleEvaluation, ...]
    risk: RiskEvaluation
    rebalance_manifest: str
    cashflow_manifest: str = '{}'
    financial_manifest: str = '{}'


def calculate(capture):
    if connection.in_atomic_block:
        raise ValueError('Calculation must run outside a database transaction.')
    capture = InputCapture.objects.get(pk=capture.pk)
    return calculate_manifest(capture, json.loads(capture.manifest))


def calculate_manifest(capture, p, *, frozen_benchmark_freshness=None):
    """Evaluate normalized captured facts without making a publication."""
    ctx = context_from(capture)
    metrics, positions, transit = {}, [], []
    fund_results = {'equity': [], 'gold': []}
    bond_results=[]
    leaves = p['market']
    deductions = p.get('dca_deduction_effects', {})
    cash_deltas, dca_funds = deductions.get('cash', {}), deductions.get('funds', {})
    status = DataStatus(p['data_status'])
    status_reason = p.get('data_status_reason')
    complete = {'equity', 'gold', 'bond', 'cash'} <= {c['module'] for c in p['confirmations']}
    parameters = p['strategy_configuration']['parameters']
    v4 = p['strategy_configuration']['schema_version'] == 4
    eligible_bonds = 0
    def group_enabled(group):
        if v4 and group == 'rebalance':
            return False
        entry = parameters.get('settings.' + group + '.enabled')
        return True if entry is None else entry['value']
    def parameter(key):
        item = parameters.get(key)
        if item is None or item['value'] is None:
            return None
        return Decimal(item['value']) if item['type'] == 'decimal' else item['value']
    def observation_ref(leaf):
        return EntityRef(leaf['data']['kind'] + '_observation', UUID(leaf['identity']), leaf['data']['schema_version'])
    def source_ref(leaf):
        return SourceRef('market_source', UUID(leaf['data']['source_id']), 1)
    def unknown(key, unit, reason=Reason.INPUT_MISSING, refs=(), dates=(), details=None):
        metric = make_metric(ctx, None, unit, dates, refs, inputs={'metric': key, 'details': details}, reason=reason)
        metrics[key] = metric
        return metric
    standalone = [_deduction_account(fund, identity) for identity, fund in dca_funds.items()
                  if not fund['manual_holding'] and fund['confirmed_ref'] and
                  (fund['module'] == 'gold' or fund['bucket'] is not None)]
    for item in [*p['accounts'], *standalone]:
        revision, data, entity = ref(item['reference']), item['data'], item['entity']
        day = date.fromisoformat(data['as_of_date'])
        dates = (InputDate('account', revision, day),)
        if revision.entity_type == 'cash_position_revision':
            amount = data['amount_minor'] + cash_deltas.get(entity['id'], 0)
            positions.append(ValuedPosition(revision, 'cash', decimal_scaled(amount, 2), 'CNY', dates,
                (revision,), True, None, data.get('cash_kind', entity['cash_kind']), data['intended_equity_bucket'] or data['intended_asset_class'],
                calculation_context_hash=ctx.input_hash))
        elif revision.entity_type in ('holding_revision', 'dca_deduction_revision'):
            fund = dca_funds.get(entity['id'], {})
            matching = [l for l in leaves if l['model'] == 'observation' and l['data']['kind'] == 'nav'
                and l['identity'] in p['selected_observation_ids']
                and l['data']['payload']['instrument'] == entity['fund_code']]
            # Explicit selection may name one NAV per actual holding, never a
            # silently chosen current row or an ambiguous currency/share/date.
            nav = matching[0] if len(matching) == 1 else None
            payload = nav['data']['payload'] if nav else {}
            fx = None
            if payload.get('currency', 'CNY') != 'CNY':
                matches = [l for l in leaves if l['model'] == 'observation' and l['data']['kind'] == 'fx'
                    and l['identity'] in p['selected_observation_ids']
                    and (l['data']['payload']['base'], l['data']['payload']['counter']) == (payload['currency'], 'CNY')]
                if len(matches) == 1:
                    f = matches[0]; v = f['data']['payload']
                    fx = FXReference(v['base'], v['counter'], Decimal(v['rate']), Decimal(v['quoted_unit']),
                        'COUNTER_PER_BASE_UNITS', date.fromisoformat(f['data']['as_of_date']), observation_ref(f), source_ref(f),
                        not f['conflicted'])
            pending = None
            if data['pending_kind'] != 'NONE':
                pending = InTransitInput(revision, day, data['pending_kind'],
                    decimal_scaled(data['pending_amount_minor'] if data['pending_kind'] == 'AMOUNT' else data['pending_units_scaled'],
                        2 if data['pending_kind'] == 'AMOUNT' else 6), data['attribution'], data['included_in_cash'],
                    data['included_in_total_cost'], None)
                transit.append(pending)
            units = data['units_scaled'] + fund.get('units_micro', 0)
            cost = data['total_cost_minor'] + fund.get('cost_minor', 0)
            inputs = FundValuationInput(revision, day, decimal_scaled(units, 6),
                decimal_scaled(cost, 2), 'CNY', entity['module'], entity['bucket'],
                Decimal(payload['unit_nav']) if nav else None, payload.get('currency', 'CNY'),
                date.fromisoformat(nav['data']['as_of_date']) if nav else None,
                observation_ref(nav) if nav else None, source_ref(nav) if nav else None,
                nav is not None and not nav['conflicted'], fx, pending)
            valued = None
            try:
                valued = value_fund(ctx, inputs,
                    active_nav_only=p.get('active_nav_only') is True or bool(fund.get('pending_minor')))
                for f in fields(valued):
                    value = getattr(valued, f.name)
                    if isinstance(value, CalculatedMetric):
                        metrics['fund.' + str(revision.id) + '.' + f.name] = value
                positions.append(ValuedPosition.from_fund(valued))
            except ArithmeticError:
                key = 'fund.' + str(revision.id) + '.market_value'
                unknown(key, 'CNY', Reason.NUMERIC_RANGE, (revision,), dates)
                positions.append(ValuedPosition(revision, entity['module'], None, 'CNY', dates, (revision,),
                    False, entity['bucket'], None, None, Reason.NUMERIC_RANGE))
            fund_results[entity['module']].append((inputs, valued))
        elif revision.entity_type == 'bond_holding_revision':
            quote = captured_sell_quote(entity, leaves)
            qref = EntityRef('bond_quote_observation', UUID(quote['identity']), 1) if quote else None
            sources = (SourceRef('market_source', UUID(quote['source_id']), 1),) if quote else ()
            refs = (revision, qref, *sources) if quote else (revision,)
            qdates = (*dates, InputDate('quote', qref, date.fromisoformat(quote['business_date']))) if quote else dates
            key = 'bond.' + str(revision.id)
            value, reason = None, Reason.INPUT_MISSING
            if quote and quote['data']['price_basis'] == 'DIRTY':
                try:
                    value = dirty_market_value(decimal_scaled(data['face_amount_minor'], 2), Decimal(quote['data']['price']))
                    reason = None
                except (DecimalException, ValueError):
                    reason = Reason.NUMERIC_RANGE
            metrics[key + '.price'] = make_metric(ctx, Decimal(quote['data']['price']) if quote else None,
                'CNY_PER_100_FACE', (qdates[-1],) if quote else (), (qref, *sources) if quote else (),
                inputs={'quote': quote['identity'] if quote else None},
                reason=None if quote else Reason.INPUT_MISSING)
            metrics[key + '.market_value'] = make_metric(ctx, value, 'CNY', qdates, refs,
                inputs={'quote': quote['identity'] if quote else None, 'face_amount_minor': data['face_amount_minor']}, reason=reason)
            derived=[l for l in leaves if l['model']=='bond_metric_snapshot'and quote
                and l['data']['quote_id']==quote['identity']]
            derived=derived[0]if len(derived)==1 else None
            payload=derived['data']['payload']if derived else None
            ready=payload is not None and payload['status']=='READY'
            # Presence opt-in preserves the original metric set and hashes of
            # captures made before real purchase settlements were recorded.
            if data.get('purchase_lots') is not None:
                from .bonds.cost_xirr import calculate_cost_xirr, METHOD
                from pam.market.bond_calculation_terms import from_payload
                cost_value, cost_reason, detail = None, Reason.COST_BASIS_UNRESOLVED, 'VERIFIED_CONTRACT_MISSING'
                cost_refs = (revision,)
                if ready:
                    cost_refs = (revision, EntityRef('bond_metric_observation', UUID(derived['identity']), 1))
                    try:
                        cost_value = calculate_cost_xirr(from_payload(payload['terms']), data['purchase_lots'], ctx.valuation_date,ignore_zero_lots=p.get('financial_state_policy')=='PERSONAL_FINANCIAL_STATE_V1')
                        cost_reason, detail = None, None
                    except (ValueError, DecimalException) as exc:
                        detail = str(exc)
                        if detail == 'AMBIGUOUS_CASHFLOWS':
                            cost_reason = Reason.AMBIGUOUS_CASHFLOWS
                metrics[key + '.cost_xirr'] = make_metric(ctx, cost_value, 'DECIMAL_RATE', dates, cost_refs,
                    inputs={'method': METHOD, 'initial_guess': '0.1', 'day_count': 'ACT/365',
                        'purchase_lots': data['purchase_lots'], 'contract_snapshot': derived['identity'] if ready else None,
                        'contract_terms': payload['terms'] if ready else None, 'reason': detail}, reason=cost_reason)
            if derived:
                mref=EntityRef('bond_metric_observation',UUID(derived['identity']),1);refs=(*refs,mref)
                with arithmetic():
                    cost=decimal_scaled(data['total_cost_minor'],2)
                    profit=value-cost if value is not None else None
                    returns=profit/cost if profit is not None and cost>0 else None
                for suffix,v,unit in (('unrealized_pl',profit,'CNY'),('unrealized_return',returns,'fraction')):
                    metrics[key+'.'+suffix]=make_metric(ctx,v,unit,qdates,refs,
                        inputs={'quote':quote['identity'],'total_cost_minor':data['total_cost_minor']},
                        reason=Reason.INPUT_MISSING if v is None else None)
            face=decimal_scaled(data['face_amount_minor'],2)
            for name,field,unit in (('ytm','ytm','DECIMAL_RATE'),('duration','modified_duration','YEARS'),('dv01','dv01_per_100','CNY_PER_1BP')):
                if ready:
                    with arithmetic():
                        v=Decimal(payload['metrics'][field])*(face/100 if name=='dv01'else 1)
                    metrics[key+'.'+name]=make_metric(ctx,v,unit,qdates,refs,
                        inputs={'derived_snapshot':derived['identity'],'scope':payload['scope'],'quote_date':payload['quote_date']})
                else:
                    readiness=calculation_readiness([l['data']['payload'] for l in leaves
                        if l['model']=='bond_instrument_revision' and l['data']['code']==entity['bond_code']],ctx.valuation_date)
                    unknown(key+'.'+name,unit,refs=refs,dates=qdates,
                        details={'reason':payload['reason']if payload else'CURRENT_CONVENTIONS_UNPROVEN','missing':readiness['missing']if not payload else[]})
            if ready:
                from pam.market.bond_calculation_terms import from_payload
                terms=from_payload(payload['terms'])
                for payment,amount in terms.cashflows:
                    if payment>ctx.valuation_date:
                        with arithmetic():cash_amount=amount*face/100
                        metrics[key+'.cashflow.'+str(payment)]=make_metric(ctx,cash_amount,'CNY',qdates,refs,
                            inputs={'derived_snapshot':derived['identity'],'contractual_payment_date':str(payment),'unadjusted':True})
            if v4:
                from .asymmetric_capital import short_bond_minor
                eligible_bonds += short_bond_minor(entity, leaves, ctx.valuation_date,
                    parameter('survival.short_bond_max_days'), data['face_amount_minor'], value,
                    payload['terms'] if ready else None)
            bond_results.append(dict(value=value,face=face,cost=decimal_scaled(data['total_cost_minor'],2),
                refs=refs,dates=qdates,payload=payload,ready=ready,key=key,lots=data.get('purchase_lots')))
            positions.append(ValuedPosition(revision, 'bond', value, 'CNY', qdates, refs, value is not None,
                None, None, None, reason, calculation_context_hash=ctx.input_hash))
    # New captures bind this output shape into their existing version profile.
    # Legacy captures retain their original metric set for exact replay.
    if p.get('fund_summary_policy') == FUND_SUMMARY_POLICY:
        confirmations = {item['module']: InputDate('account_confirmation',
            EntityRef('account_confirmation', UUID(item['id']), 1), date.fromisoformat(item['as_of_date']))
            for item in p['confirmations'] if item['module'] in fund_results}
        for module, holdings in fund_results.items():
            metrics.update((module + '.' + key, value) for key, value in
                summarize_funds(ctx, module, tuple(holdings), confirmations.get(module)).items())
    from .closure_inputs import CASH_BRIDGE_POLICY, POLICY, cashflow_inputs, closing_reference_current, salary_received_in_cash_book
    from .liabilities import POLICY as LIABILITY_POLICY
    closure = p.get('calculation_closure_policy') == POLICY
    reconciled_cash_policy = p.get('liability_forecast_policy') == LIABILITY_POLICY
    cashflow = {}
    bridge = p['cash_bridge'] if p.get('cash_bridge_policy') == CASH_BRIDGE_POLICY else None
    available_cash = None
    if closure:
        physical_cash = tuple(pos for pos in positions if pos.asset_class == 'cash' and pos.cash_kind != 'FIXED_EXPENSE')
        positions, cashflow, cash_metrics = cashflow_inputs(ctx, p['cashflow'], positions,
            checkpoint=p.get('cashflow_checkpoint'), captured_actual_revisions=p.get('cashflow_actual_revisions', ()),
            unresolved_actual_simulations=p.get('cashflow_pending_actual_changes', ()))
        metrics.update(cash_metrics)
        if cashflow['state'] == 'READY':
            available_cash = (cashflow['balance'] if bridge is None else decimal_scaled(bridge['available_minor'], 2))
        complete = {'equity', 'gold', 'bond'} <= {c['module'] for c in p['confirmations']}
        if bridge is not None and cashflow['state'] == 'READY':
            positions = tuple(replace(pos, value=available_cash)
                if pos.revision_ref.entity_type == 'cashflow_event_revision' and pos.cash_kind == 'EMERGENCY'
                else pos for pos in positions)
        elif deductions:
            if cashflow['state'] == 'READY':
                cash_adjustment = decimal_scaled(sum(cash_deltas.values()), 2)
                positions = tuple(replace(pos, value=pos.value + cash_adjustment)
                    if pos.revision_ref.entity_type == 'cashflow_event_revision' and pos.cash_kind == 'EMERGENCY'
                    else pos for pos in positions)
            elif cashflow['state'] == 'UNSET':
                positions += physical_cash
    for fund in dca_funds.values():
        pending = fund['pending_ref']
        if pending:
            reference = RevisionRef('dca_deduction_revision', UUID(pending['id']), 1)
            pending_day = date.fromisoformat(pending['date'])
            positions = (*positions, ValuedPosition(reference, 'cash', decimal_scaled(fund['pending_minor'], 2),
                'CNY', (InputDate('account', reference, pending_day),), (reference,), True, None,
                'PENDING_INVESTMENT', None, calculation_context_hash=ctx.input_hash))
    from pam.accounts.monthly_expenses import POLICY as EXPENSE_POLICY, RECURRING_POLICY, cash_budget, legacy_cash_budget
    monthly_budget=None
    expense_policy = p.get('expense_budget_policy')
    if expense_policy in (EXPENSE_POLICY, RECURRING_POLICY):
        snapshot=p.get('financial_state')
        configured=(snapshot or {}).get('payload',{}).get('expense_budget')
        legacy=[dict(name=a['data'].get('storage_label') or a['data'].get('planned_use') or '固定生活支出',
                     amount_minor=a['data']['amount_minor']) for a in p['accounts']
            if a['reference']['entity_type']=='cash_position_revision' and a['data']['cash_kind']=='FIXED_EXPENSE'
            and a['data']['as_of_date']<=ctx.valuation_date.isoformat()]
        month=ctx.valuation_date.isoformat()[:7]
        dca=p['dca_budget']['months'].get(month,{})
        budget_inputs = (configured, ctx.valuation_date, legacy, p['cashflow']['events'],
            None if available_cash is None else int(available_cash * 100),
            bridge['future_reserve_minor'] if bridge is not None else dca.get('remaining_minor'))
        monthly_budget = (cash_budget(*budget_inputs, fx_rate=p['fx_rate'], carry_legacy=True)
            if expense_policy == RECURRING_POLICY else legacy_cash_budget(*budget_inputs))
        assumptions=(snapshot or {}).get('payload',{})
        arrived=(salary_received_in_cash_book(p['cashflow'],ctx.valuation_date)
            or (assumptions.get('salary_in_balance') if assumptions.get('salary_balance_month')==month else None))
        monthly_budget.update(accrued_dca_minor=dca.get('accrued_minor'),application_dca_minor=dca.get('application_minor'),
            salary_in_balance=arrived)
        positions=tuple(pos for pos in positions if pos.cash_kind!='FIXED_EXPENSE' or
            (monthly_budget['basis']!='CONFIRMED' and all(d.as_of_date<=ctx.valuation_date for d in pos.input_dates)))
        if monthly_budget['basis']=='CONFIRMED':
            reference=RevisionRef('financial_state_revision',UUID(snapshot['id']),1)
            dates=(InputDate('account',reference,date.fromisoformat(snapshot['payload']['as_of'])),)
            coverage_minor = monthly_budget.get('coverage_monthly_minor', monthly_budget['total_minor'])
            positions+=(ValuedPosition(reference,'cash',decimal_scaled(coverage_minor,2),'CNY',dates,
                (reference,),True,None,'FIXED_EXPENSE',None,calculation_context_hash=ctx.input_hash),)
    floor = None
    if v4:
        from .asymmetric_capital import captured_floor
        floor = captured_floor(positions, p.get('financial_state'), ctx.valuation_date, eligible_bonds, parameter)
    allocation = calculate_allocation(ctx, AllocationInput(AllocationStrategy(ctx.strategy_version_ref,
        parameter('cash.emergency.include_in_strategic_denominator')), tuple(positions), tuple(transit), complete,
        cash_configured=not closure or cashflow['state'] == 'READY'
            or bool(deductions and cashflow['state'] == 'UNSET' and physical_cash), cashflow_semantics=closure),
        independent_cash=closure and reconciled_cash_policy, floor=floor)
    for f in fields(allocation):
        value = getattr(allocation, f.name)
        if isinstance(value, CalculatedMetric):
            metrics['allocation.' + f.name] = value
    for name, value in (*allocation.top_level_weights, *allocation.equity_bucket_weights):
        metrics['weight.' + name] = value
    goal = dict(p['strategy_configuration']['goal'])
    for name in ('target_assets', 'monthly_living_expense', 'planning_return', 'annual_contribution'):
        goal[name] = None if goal[name] is None else Decimal(goal[name])
    for name in ('target_date', 'age_reference_date'):
        goal[name] = None if goal[name] is None else date.fromisoformat(goal[name])
    financial={}
    net=None
    from pam.accounts.financial_state import POLICY as FINANCE_POLICY
    if p.get('financial_state_policy')==FINANCE_POLICY:
        from .liabilities import COVERAGE_POLICY, PREVIOUS_COVERAGE_POLICY, outstanding_principal, forecast_liabilities
        snapshot=p.get('financial_state')
        state=None if snapshot is None else snapshot['payload']
        principal=outstanding_principal(state)
        value=None if principal is None or allocation.personal_total.value is None else allocation.personal_total.value-Decimal(principal)/100
        net=make_metric(ctx,value,'CNY',allocation.personal_total.input_dates,allocation.personal_total.provenance,
            inputs={'policy':FINANCE_POLICY,'financial_state':snapshot,'gross_hash':allocation.personal_total.input_hash},
            reason=Reason.INPUT_MISSING if value is None else None)
        metrics['finance.net_assets']=net
        dated_coverage = p.get('coverage_evidence_policy') in (COVERAGE_POLICY, PREVIOUS_COVERAGE_POLICY)
        bond_confirmed = any(item['module'] == 'bond' for item in p['confirmations'])
        flows = [] if (bond_confirmed or not dated_coverage) and all(b['ready'] for b in bond_results if b['face']) else None
        if flows is not None:
            from pam.market.bond_calculation_terms import from_payload
            for bond in bond_results:
                if bond['face']:
                    for day,amount in from_payload(bond['payload']['terms']).cashflows:
                        flows.append(dict(code=bond['payload']['terms']['code'],date=day.isoformat(),amount_minor=int((amount*bond['face']).quantize(Decimal('1'),rounding='ROUND_HALF_UP'))))
        balance = available_cash if bridge is not None else cashflow.get('balance')
        unavailable = None
        received_salary = False
        if reconciled_cash_policy and closure:
            if cashflow['state'] == 'READY':
                received_salary = salary_received_in_cash_book(p['cashflow'], ctx.valuation_date)
            else:
                balance = None
                unavailable = next(iter(cashflow['missing_reasons']), 'CASH_BASELINE_UNSET')
        fixed=allocation.monthly_fixed_expense.value
        financial=forecast_liabilities(state,None if balance is None else int(balance*100),
            None if fixed is None else int(fixed*100),flows,ctx.valuation_date,
            settled_coupons=p.get('settled_bond_coupons',()),dca_budget=p.get('dca_budget'),
            policy=p.get('liability_forecast_policy'), salary_in_cash_book=received_salary,
            cash_unavailable_reason=unavailable,cash_budget=monthly_budget,preserve_known_payments=dated_coverage)
        if monthly_budget is not None:
            financial['cash_budget']=monthly_budget
        financial.update(financial_state_id=None if snapshot is None else snapshot['id'],
            valuation_date=ctx.valuation_date.isoformat(),cashflow_date_basis='CONTRACTUAL_UNADJUSTED_ESTIMATE')
    assessed_goal = assess_goal(ctx, allocation, GoalDefinition(ctx.strategy_version_ref, **goal),current_assets=net)
    if closure:
        from .goals import cash_living_expense_coverage
        metrics['goal.cash_coverage_months'] = cash_living_expense_coverage(ctx,
            allocation.cash_total, allocation.monthly_fixed_expense)
    for f in fields(assessed_goal):
        value = getattr(assessed_goal, f.name)
        if isinstance(value, CalculatedMetric):
            metrics['goal.' + f.name] = value
    leaf_by_id = {l['identity']: l for l in leaves}
    for w in p['windows']:
        selected = [leaf_by_id[i] for i in w['sample_ids']]
        series_ref = EntityRef('investment_series', UUID(w['series_id']), 1)
        series = DrawdownSeries(series_ref, 'INVESTMENT_NAV' if selected and selected[0]['data']['kind'] == 'nav'
            else 'INVESTMENT_INDEX', tuple(SeriesPoint(date.fromisoformat(l['data']['as_of_date']),
                Decimal(l['data']['payload'].get('unit_nav', l['data']['payload'].get('value')))) for l in selected),
            date.fromisoformat(w['start']), date.fromisoformat(w['end']), w['adjustment_basis'], w['return_basis'],
            w['history_complete'], all(not l['conflicted'] for l in selected),
            bool(selected) and selected[0]['data']['as_of_date'] == w['start'] and selected[-1]['data']['as_of_date'] == w['end'],
            (SourceRef('market_source', UUID(w['source_id']), 1),))
        metrics['drawdown.' + w['series_id']] = maximum_drawdown(ctx, series).loss_magnitude_fraction
    rules = []
    deviations = []
    def interval_rule(rule_id, domain, metric, prefix, scope, unit=None, active=True, mode=None, enabled=True, benchmark=None):
        unit = unit or metric.unit
        target = IntervalTarget(*(parameter(prefix + '.' + suffix) for suffix in
            ('lower', 'upper', 'lower_tolerance', 'upper_tolerance')), unit)
        weighted = domain == RiskDomain.BOND_YTM and mode is not None and mode.value == 'WEIGHTED_BENCHMARK'
        reference = benchmark.value if benchmark is not None else None
        if weighted:
            target = IntervalTarget(reference, reference, parameter(prefix + '.lower_tolerance'),
                parameter(prefix + '.upper_tolerance'), unit)
        applicability = Applicability.DISABLED if not enabled else (
            Applicability.APPLICABLE if active else Applicability.NO_EXPOSURE)
        definition = RuleDefinition(rule_id, 'wu021.v1', domain, scope, True, ('current', 'configuration'), unit,
            applicability, None if active and enabled else 'DISABLED_BY_STRATEGY' if not enabled else 'NO_EXPOSURE')
        rule = IntervalRule(definition, target, 'current', 'configuration')
        dep_status = status if metric.value is not None else DataStatus.MISSING
        dependencies = (DependencyInput('current', metric, dep_status,
            metric.value is not None, status_reason if metric.value is not None else None, (), ()),)
        if weighted:
            reference_fresh = reference is not None and (
                frozen_benchmark_freshness if frozen_benchmark_freshness is not None
                else closing_reference_current(benchmark.as_of_date, ctx.valuation_at))
            dependencies += (DependencyInput('configuration', benchmark,
                DataStatus.MISSING if reference is None else DataStatus.FRESH if reference_fresh else DataStatus.STALE,
                reference_fresh, None if reference_fresh else 'YIELD_NO_COMPLETE_BUNDLE' if reference is None
                else 'WEIGHTED_REFERENCE_OLDER_DATE', (), ()),)
        result = evaluate_interval(rule, strategy_version_ref=ctx.strategy_version_ref,
            dependencies=dependencies, ytm_mode=mode)
        rules.append(result)
        return result
    for name, metric in (*allocation.top_level_weights, *allocation.equity_bucket_weights):
        if v4 and name == 'cash':
            continue
        prefix = ('equity.' if name in ('sp500', 'nasdaq100', 'china_low_vol_dividend') else 'allocation.') + (
            'investment_cash' if name == 'cash' else name)
        active = name not in ('sp500', 'nasdaq100', 'china_low_vol_dividend') or allocation.equity.value != 0
        enabled = group_enabled('equity' if name in ('sp500', 'nasdaq100', 'china_low_vol_dividend') else 'allocation')
        if name == 'cash':
            enabled = enabled and group_enabled('cash')
        result = interval_rule('allocation_' + name, RiskDomain.ALLOCATION, metric, prefix, name,
            active=active, enabled=enabled)
        deviations.append(dict(scope=name, current=packed(metric.value), target=packed(result.target),
            deviation=packed(distance_to_interval(metric.value, result.target.lower, result.target.upper))
                if metric.value is not None and result.target.lower is not None and result.target.upper is not None else None,
            status=result.status, reason=result.reason))
    bond_refs = tuple(ref(a['reference']) for a in p['accounts'] if a['reference']['entity_type'] == 'bond_holding_revision')
    from .bonds.market_metrics import PORTFOLIO_POLICY, VERSION as bond_policy, effective_annual_metrics
    derived_mode=p.get('bond_metric_policy_version')==bond_policy or any(l['model']=='bond_metric_snapshot'for l in leaves)
    effective_basis = p.get('bond_portfolio_policy') == PORTFOLIO_POLICY
    bond_dates=tuple({d for r in bond_results for d in r['dates']})
    all_bond_refs=tuple({ref for r in bond_results for ref in r['refs']})
    facts_complete=any(c['module']=='bond'for c in p['confirmations'])
    bond_complete=facts_complete and bool(bond_results)
    contributing_bonds = [r for r in bond_results if r['face'] > 0] if (
        effective_basis or p.get('bond_presentation_policy') == 'BOND_PRESENTATION_V1') else bond_results
    all_ready=bond_complete and all(r['ready']and r['value']is not None for r in contributing_bonds)
    bases={(r['payload']['metrics']['compounding'],r['payload']['metrics']['frequency'],r['payload']['quote_date'])
        for r in contributing_bonds if r['ready']}
    compatible=len(bases)<=1
    portfolio={}
    legacy_aggregation = {'aggregation': 'WU011_FULL_COVERAGE_MARKET_VALUE_WEIGHTED', 'compatible_yield_basis': compatible}
    aggregation = legacy_aggregation
    annual_metrics = {}
    portfolio_reasons = {}
    if derived_mode:
        if effective_basis:
            from pam.market.bond_calculation_terms import from_payload
            quote_dates = {item[2] for item in bases}
            basis_issue = ('BOND_QUOTE_DATES_DIFFER' if len(quote_dates) > 1 else
                           'BOND_PORTFOLIO_COVERAGE_MISSING' if not all_ready or not contributing_bonds else None)
            if basis_issue is None:
                try:
                    for bond in contributing_bonds:
                        payload = bond['payload']
                        annual_metrics[bond['key']] = effective_annual_metrics(from_payload(payload['terms']),
                            date.fromisoformat(payload['quote_date']), payload['metrics'])
                except (ValueError, DecimalException):
                    annual_metrics.clear()
                    basis_issue = 'BOND_ANNUAL_BASIS_UNAVAILABLE'
            aggregation = {'aggregation': PORTFOLIO_POLICY, 'compatible_yield_basis': basis_issue is None,
                           'quote_date': next(iter(quote_dates)) if len(quote_dates) == 1 else None,
                           'reason': basis_issue}
        with arithmetic():
            total=sum((r['value']for r in contributing_bonds),Decimal(0))if all_ready else None
            position_metrics = (annual_metrics or None) if effective_basis else (
                {r['key']: r['payload']['metrics'] for r in contributing_bonds} if all_ready and compatible else None)
            for name,field in (('ytm','ytm'),('duration','modified_duration')):
                portfolio[name] = None
                if total and position_metrics is not None:
                    if effective_basis:
                        if all(row[field] is not None for row in position_metrics.values()):
                            portfolio[name], portfolio_reasons[name] = evaluate_decimal(lambda: sum(
                                (r['value'] / total * position_metrics[r['key']][field] for r in contributing_bonds), Decimal(0)))
                        else:
                            portfolio_reasons[name] = Reason.NUMERIC_RANGE
                    else:
                        portfolio[name] = sum((r['value'] * Decimal(position_metrics[r['key']][field])
                            for r in contributing_bonds), Decimal(0)) / total
            portfolio['dv01'] = None
            if position_metrics is not None:
                if effective_basis:
                    if all(row['dv01_per_100'] is not None for row in position_metrics.values()):
                        portfolio['dv01'], portfolio_reasons['dv01'] = evaluate_decimal(lambda: sum(
                            (position_metrics[r['key']]['dv01_per_100'] * r['face'] / 100 for r in contributing_bonds), Decimal(0)))
                    else:
                        portfolio_reasons['dv01'] = Reason.NUMERIC_RANGE
                else:
                    portfolio['dv01'] = sum((Decimal(position_metrics[r['key']]['dv01_per_100']) * r['face'] / 100
                        for r in contributing_bonds), Decimal(0))
            portfolio['face_amount']=sum((r['face']for r in bond_results),Decimal(0))if facts_complete else None
            portfolio['total_cost']=sum((r['cost']for r in bond_results),Decimal(0))if facts_complete else None
        for name,unit in (('dv01','CNY_PER_1BP'),('face_amount','CNY'),('total_cost','CNY')):
            metrics['bond_portfolio.'+name]=make_metric(ctx,portfolio[name],unit,bond_dates,all_bond_refs,
                inputs=aggregation if name == 'dv01' else legacy_aggregation,
                reason=portfolio_reasons.get(name, Reason.INPUT_MISSING) if portfolio[name] is None else None)
    if p.get('financial_state_policy')==FINANCE_POLICY:
        from .bonds.portfolio_trial import portfolio_cost_return
        from pam.market.bond_calculation_terms import from_payload
        rate=None;cost_detail='PORTFOLIO_COST_COVERAGE_MISSING'
        if facts_complete and all(r['ready'] for r in bond_results if r['face']):
            try:
                rate=portfolio_cost_return([(from_payload(r['payload']['terms']),r['lots']) for r in bond_results if r['face']],ctx.valuation_date)
                cost_detail=None
            except (ValueError,DecimalException) as exc:cost_detail=str(exc)
        metrics['bond_portfolio.cost_xirr']=make_metric(ctx,rate,'DECIMAL_RATE',bond_dates,all_bond_refs,
            inputs={'method':'MERGED_ACT365_COST_CASHFLOWS_V1','positions':[(r['key'],r['lots']) for r in bond_results],
                'reason':cost_detail},reason=Reason.COST_BASIS_UNRESOLVED if rate is None else None)
    from .bonds.presentation import POLICY as PRESENTATION_POLICY, summarize
    if p.get('bond_presentation_policy') == PRESENTATION_POLICY:
        from pam.market.bond_calculation_terms import from_payload
        rows = [dict(key=r['key'], value=r['value'], face=r['face'],
            maturity=from_payload(r['payload']['terms']).maturity if r['ready'] else None,
            duration=metrics[r['key']+'.duration'].value, dv01=metrics[r['key']+'.dv01'].value) for r in bond_results]
        if effective_basis:
            with arithmetic():
                for row in rows:
                    annual = annual_metrics.get(row['key'])
                    row['duration'] = annual['modified_duration'] if annual else None
                    dv01 = annual['dv01_per_100'] if annual else None
                    row['dv01'], reason = (evaluate_decimal(lambda: dv01 * row['face'] / 100) if dv01 is not None else
                                          (None, Reason.NUMERIC_RANGE if annual else Reason.INPUT_MISSING))
                    metrics[row['key'] + '.portfolio_dv01'] = make_metric(ctx, row['dv01'], 'CNY_PER_1BP',
                        bond_dates, all_bond_refs, inputs=aggregation | {'holding_metric': row['key']}, reason=reason)
        display = summarize(rows, ctx.valuation_date)
        for band, proportion in display['bands']:
            metrics['bond_portfolio.maturity.'+band] = make_metric(ctx, proportion if facts_complete else None,
                'fraction', bond_dates, all_bond_refs, inputs={'policy': PRESENTATION_POLICY, 'band': band,
                    'day_count': 'ACT/365', 'upper_inclusive': True},
                reason=None if facts_complete and proportion is not None else Reason.INPUT_MISSING)
        for key, parts in display['positions'].items():
            for suffix, proportion in parts.items():
                metrics[key+'.'+suffix] = make_metric(ctx, proportion if facts_complete else None,
                    'years' if suffix == 'duration_contribution' else 'fraction', bond_dates, all_bond_refs,
                    inputs={'policy': PRESENTATION_POLICY, 'holding_metric': key, 'full_portfolio': True},
                    reason=None if facts_complete and proportion is not None else Reason.INPUT_MISSING)
    benchmark_metric = None
    if closure:
        bounds = (parameter('bond.duration.lower'), parameter('bond.duration.upper'))
        with arithmetic():
            target_duration = parameter('bond.duration.target')
            if target_duration is None and all(v is not None for v in bounds):
                target_duration = sum(bounds) / 2
        metrics['bond_reference.duration_target'] = make_metric(ctx, target_duration, 'years', (), (),
            inputs={'policy': POLICY, 'lower': bounds[0], 'upper': bounds[1], 'explicit_target': parameter('bond.duration.target')},
            reason=Reason.TARGET_MISSING if target_duration is None else None)
        bundles = [l for l in leaves if l['model'] == 'yield_benchmark_snapshot']
        bundle = bundles[0] if len(bundles) == 1 else None
        bref = EntityRef('yield_benchmark_observation', UUID(bundle['identity']), 1) if bundle else None
        from pam.market.weighted_yield import benchmark_for_strategy
        weighted_payload = benchmark_for_strategy(bundle['data']['payload'], parameters) if bundle else None
        benchmark_metric = make_metric(ctx,
            Decimal(weighted_payload['rate_fraction']) if weighted_payload else None, 'fraction',
            (InputDate('market', bref, date.fromisoformat(bundle['data']['business_date'])),) if bundle else (),
            (bref,) if bundle else (), inputs={'policy': POLICY, 'snapshot_id': bundle['identity'] if bundle else None,
                'payload_hash': bundle['data']['payload_hash'] if bundle else None,
                'benchmark': weighted_payload},
            reason=Reason.INPUT_MISSING if bundle is None else None)
        metrics['bond_reference.weighted_ytm'] = benchmark_metric
    for name, unit, domain, prefix in (('duration', 'years', RiskDomain.BOND_DURATION, 'bond.duration'),
            ('ytm', 'fraction', RiskDomain.BOND_YTM, 'bond.ytm')):
        if derived_mode:
            metric=make_metric(ctx,portfolio[name],unit,bond_dates,all_bond_refs,
                inputs=aggregation,
                reason=portfolio_reasons.get(name, Reason.INPUT_MISSING) if portfolio[name] is None else None)
            metrics['bond_portfolio.'+name]=metric
        else:
            metric = unknown('bond_portfolio.' + name, unit, refs=bond_refs,
                details={'reason': 'CURRENT_CONVENTIONS_UNPROVEN'})
        mode = parameter('bond.ytm.mode')
        interval_rule('bond_' + name, domain, metric, prefix, 'bond_portfolio',
            active=bool(contributing_bonds if effective_basis else bond_refs),
            enabled=group_enabled('bond'),
            mode=YTMMode(mode) if name == 'ytm' and mode is not None else None,
            benchmark=benchmark_metric if name == 'ytm' else None)
    from .purchase_scope import POLICY as PURCHASE_SCOPE_POLICY, purchase_accounts
    from pam.market.fund_disclosure_store import disclosure_index, select_current_constraint
    from pam.market.purchase_rules import resolve_purchase
    from pam.market.fund_return_contracts import share_scope
    constraints = []
    baselines, disclosures = {}, []
    for leaf in leaves:
        if leaf['model'] == 'purchase_constraint':
            baselines.setdefault(leaf['data']['share_code'], []).append(leaf)
        elif leaf['model'] == 'fund_disclosure':
            disclosures.append(leaf)
    indexed = disclosure_index(disclosures, ctx.valuation_date)
    capital = p.get('capital_state', {})
    resolved = {}
    accounts = purchase_accounts(p['accounts'], ctx.valuation_date,
        include_plans=p.get('purchase_scope_policy') == PURCHASE_SCOPE_POLICY)
    for kind, a, channel, notices, multiple in _execution_accounts(accounts, capital.get('notices', {})):
        code = a['entity']['fund_code']
        matches = baselines.get(code, ())
        fact = matches[0] if len(matches) == 1 else None
        decision = None
        if 'notices' in capital:
            key = code, channel
            if key not in resolved:
                events = [dict(row['data']['payload'], disclosure_identity=row['identity'],
                               input_kind='purchase_constraint') for row in matches]
                events.extend(indexed.get(code, ()))
                resolved[key] = resolve_purchase(code, channel, ctx.valuation_date, events,
                    notices, capital['spent_by_channel'], allow_untracked=code not in share_scope())
            decision = resolved[key]
            selected = decision['fact']
            fact = next((row for row in matches if row['identity'] == selected.get('disclosure_identity')), None)
            if fact and selected.get('parser_version') == 'SOURCE04_REVIEWED_V2':
                fact = dict(fact, data=dict(selected, constraint_scope=selected['scope'], limit_text=selected['limit']))
            if selected.get('input_kind') == 'fund_disclosure':
                fact = dict(model='fund_disclosure', identity=selected['disclosure_identity'], data=dict(
                    selected, constraint_scope=selected.get('scope'), limit_text=selected.get('limit')))
        elif disclosures or fact:
            selected = select_current_constraint(code, on_date=ctx.valuation_date, baseline=fact, indexed=indexed)
            if selected and selected.get('parser_version') == 'SOURCE04_REVIEWED_V2':
                fact = dict(fact, data=dict(selected, constraint_scope=selected['scope'], limit_text=selected['limit']))
            if selected and selected.get('input_kind')=='fund_disclosure':
                fact=dict(model='fund_disclosure',identity=selected['disclosure_identity'],data=dict(
                    status=selected['status'],effective_date=selected['effective_date'],source_date=selected['source_date'],
                    constraint_scope=selected['scope'],channel=selected['channel'],limit_text=selected['limit'],limit_unit=selected['limit_unit'],
                    threshold_inclusive=selected['threshold_inclusive'],aggregation_codes=selected['aggregation_codes']))
            elif selected and selected.get('reason')=='CONFLICTING_DISCLOSURES':fact=None
        raw = fact['data']['status'] if fact else 'UNKNOWN'
        state = {'OPEN': ExecutionState.NORMAL, 'LIMITED': ExecutionState.CONSTRAINED,
            'SUSPENDED': ExecutionState.SUSPENDED}.get(raw)
        if decision:
            if decision['reason']:
                state = ExecutionState.SUSPENDED if decision['reason'] == 'DCA_PURCHASE_SUSPENDED' else None
            elif decision['boundaries'] and state == ExecutionState.NORMAL:
                state = ExecutionState.CONSTRAINED
        scope = kind + '_' + a['data']['logical_entity_id'].replace('-', '')
        if multiple:
            scope += '_direct' if channel == 'MANAGER_OWN_DIRECT' else '_agent'
        definition = RuleDefinition('purchase_execution', 'wu021.v1', RiskDomain.EXECUTION, scope,
            False, ('current', 'configuration'), 'execution_state', Applicability.APPLICABLE, None)
        policy = ExecutionPolicy(tuple((ExecutionState(k), RiskLevel(v)) for k, v in p['execution_policy'])) if p['execution_policy'] else None
        rule = ExecutionRule(definition, policy, 'current', 'configuration')
        fact_ref = EntityRef('fund_disclosure_observation' if fact.get('model')=='fund_disclosure' else
            'purchase_constraint_observation', UUID(fact['identity']), 1) if fact else None
        fact_day = (fact['data']['effective_date'] or fact['data']['source_date']) if fact else None
        fact_dates = (InputDate('purchase_constraint', fact_ref, date.fromisoformat(fact_day)),) if fact_day else ()
        if fact_dates and fact_dates[0].as_of_date > ctx.valuation_date:
            state = None
        dep = ExecutionInput('current', state, status if state is not None else DataStatus.MISSING,
            state is not None,
            status_reason if state else 'PURCHASE_CONSTRAINT_MISSING', fact_dates,
            (ctx.strategy_version_ref, fact_ref) if fact_ref else (ctx.strategy_version_ref,))
        rules.append(evaluate_execution(rule, strategy_version_ref=ctx.strategy_version_ref, dependencies=(dep,)))
        constraints.append(dict(code=code, state=state, reason=rules[-1].reason,
            identity=fact['identity'] if fact else None,
            constraint_scope=fact['data']['constraint_scope'] if fact else None,
            channel=fact['data']['channel'] if fact else None,
            limit_text=fact['data']['limit_text'] if fact else None,
            limit_unit=fact['data']['limit_unit'] if fact else None,
            threshold_inclusive=fact['data'].get('threshold_inclusive',fact['data'].get('payload',{}).get('threshold_inclusive')) if fact else None,
            aggregation_codes=fact['data'].get('aggregation_codes',fact['data'].get('payload',{}).get('aggregation_codes')) if fact else None))
        if decision:
            constraints[-1].update(purchase_channel=decision['channel'], boundaries=decision['boundaries'],
                aggregation_codes=decision['codes'], restriction=decision['reason'])
    data = DataEvaluation(aggregate_data_status((status,
        DataStatus.FRESH if allocation.coverage_complete else DataStatus.MISSING)), ())
    risk = aggregate_risk(tuple(rules), strategy_version_ref=ctx.strategy_version_ref, data_evaluation=data)
    if v4:
        from .asymmetric_capital import capital_generation, capital_report
        with arithmetic() if capital_generation(p) else nullcontext():
            financial['capital'] = capital_report(p, parameter, floor, allocation, positions, constraints,
                net.value if net is not None else None, status == DataStatus.FRESH, goal,
                fmsa=p['capital_state'].get('fmsa'))
    rebalance = json_text(dict(strategy_version_id=str(ctx.strategy_version_ref.id), context_hash=ctx.input_hash,
        enabled=group_enabled('rebalance'), cash_settings_enabled=group_enabled('cash'),
        deviations=deviations if group_enabled('rebalance') else [], execution_constraints=constraints, major_risks=[packed(r.definition.key)
            for r in risk.known_findings if r.status in ('RED', 'YELLOW')],
        funding_order=['NEW_CASH', 'COUPON_OR_MATURITY'] if v4 else ['NEW_CASH', 'COUPON_OR_MATURITY', 'EXISTING_ASSETS'], assessment_only=True,
        cashflows_received=False, intended_attributions=packed(allocation.intended_attributions)))
    return AssessmentCalculation(capture.pk, ctx, capture.input_hash, tuple(sorted(metrics.items())), tuple(rules), risk,
        rebalance, json_text(packed(cashflow)), json_text(financial))
