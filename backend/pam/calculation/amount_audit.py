"""Independent, read-only arithmetic audit of ONE immutable captured batch.

No ORM, current-price lookup or publication. Results contain names/states only;
the audit never repairs or substitutes missing personal facts or metrics.
This checks monetary arithmetic, not contract validity or investment advice.
"""
from datetime import date
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
from hashlib import sha256
import json
from pam.core.references import UUID

from .bond_quote_inputs import captured_sell_quote

ZERO = Decimal(0)


def number(value):
    if isinstance(value,(bool,float)) or not isinstance(value,(str,int,Decimal)):
        raise ValueError('INVALID_DECIMAL')
    result = Decimal(value)
    if not result.is_finite() or len(result.as_tuple().digits)>50 or abs(result.adjusted())>100:
        raise ValueError('INVALID_DECIMAL')
    return result


def total(values):
    return None if any(v is None for v in values) else sum(values,ZERO)


def cash_book(snapshot, day):
    """Separate event arithmetic; no use of the production projection function."""
    balance = income = expense = None
    pending = {}
    for row in snapshot['events']:
        event_day = date.fromisoformat(row['as_of_date'])
        if event_day>day:continue
        kind=row['kind']; amount=number(row['amount_minor'])/100
        same_month=(event_day.year,event_day.month)==(day.year,day.month)
        if kind in ('SIMULATION_PLAN','DISABLE_SIMULATION_PLAN'):continue
        if kind in ('BASELINE','BALANCE_CHECK'):
            balance=amount
        elif balance is None:
            return None,None,None,None
        elif kind in ('INCOME','SALARY'):
            balance+=amount
            if same_month:income=(income or ZERO)+amount
        elif kind in ('EXPENSE','SIMULATED_INVESTMENT'):
            balance-=amount
            if same_month:expense=(expense or ZERO)+amount
            if kind=='SIMULATED_INVESTMENT':pending[row['id']]=amount
        elif kind in ('RECONCILE_INVESTMENT','CANCEL_SIMULATION'):
            source=pending.pop(row['simulation_id'])
            if source!=amount:raise ValueError('CASH_BINDING')
            if kind=='CANCEL_SIMULATION':
                balance+=amount
                if same_month:expense=(expense or ZERO)-amount
        else:raise ValueError('CASH_KIND')
    return balance,(sum(pending.values(),ZERO) if balance is not None else None),income,expense


def audit_amounts(capture, metrics, *, valuation_date, batch):
    """Return PASS/PARTIAL/MISMATCH with redacted per-formula coverage."""
    checks=[]
    def check(key, expected, unit='CNY'):
        row=metrics.get(key)
        if expected is None:
            status,reason='UNVERIFIED','EXPECTED_INPUTS_UNAVAILABLE'
        elif row is None or row.get('state')!='EVALUATED':
            status,reason='MISMATCH','EXPECTED_METRIC_UNAVAILABLE'
        else:
            try:
                actual=number(row['value'])
                equal=abs(actual-expected)<=(Decimal('1e-48') if unit=='fraction' else ZERO)
                status,reason=('PASS',None) if equal and row['unit']==unit else ('MISMATCH','VALUE_OR_UNIT_DIFFERS')
            except (ValueError,DecimalException,KeyError,TypeError):
                status,reason='MISMATCH','INVALID_METRIC'
        checks.append(dict(check=key,status=status,reason=reason))
    try:
        canonical=json.dumps(capture,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
        run=UUID(batch['run_id']).hex
        context=json.loads(batch['context_manifest'])
        if (sha256(canonical.encode('ascii')).hexdigest()!=batch['input_hash']
            or sha256(batch['context_manifest'].encode('ascii')).hexdigest()!=batch['context_hash']
            or capture['context_hash']!=batch['context_hash']
            or valuation_date!=batch['valuation_date'] or context['valuation_date']!=valuation_date
            or any(UUID(row['run_id']).hex!=run or row['context_hash']!=batch['context_hash'] for row in metrics.values())):
            raise ValueError('MIXED_BATCH')
        day=date.fromisoformat(valuation_date)
        config=capture['strategy_configuration'];parameters=config['parameters']
        v4 = config.get('schema_version') == 4
        eligible = 0
        accounts=capture['accounts'];leaves=capture['market'];selected=capture['selected_observation_ids']
        if len(accounts)>1024 or len(leaves)>20000 or len(metrics)>10000:raise ValueError('AUDIT_BOUND')
        confirmed={r['module'] for r in capture['confirmations']}
        fund={name:[] for name in ('equity','gold')};bonds=[];fixed=[]
        with localcontext() as ctx:
            ctx.prec=50
            for account in accounts:
                ref=account['reference'];kind=ref['entity_type'];data=account['data'];entity=account['entity']
                if kind=='holding_revision':
                    module=entity['module'];cost=number(data['total_cost_minor'])/100 if data['total_cost_minor'] is not None else None
                    units=number(data['units_scaled'])/1000000
                    nav=[r for r in leaves if r['model']=='observation' and r['identity'] in selected
                        and r['data']['kind']=='nav' and r['data']['payload']['instrument']==entity['fund_code']]
                    value=None
                    if len(nav)==1 and not nav[0]['conflicted'] and nav[0]['data']['payload'].get('currency','CNY')=='CNY':
                        value=units*number(nav[0]['data']['payload']['unit_nav'])
                    if capture.get('active_nav_only') is True and units == 0 and data['pending_kind'] == 'NONE':
                        value=Decimal(0)
                    # Pending ownership requires its separate proof. Do not
                    # certify an apparently plausible settled-only aggregate.
                    eligible=data['pending_kind']=='NONE'
                    profit=value-cost if value is not None and cost is not None and eligible else None
                    returned=profit/cost if profit is not None and cost else None
                    prefix='fund.'+ref['id']
                    check(prefix+'.market_value',value);check(prefix+'.unrealized_pl',profit)
                    check(prefix+'.unrealized_return',returned,'fraction')
                    fund[module].append((value if eligible else None,cost if eligible else None,profit,units))
                elif kind=='bond_holding_revision':
                    face=number(data['face_amount_minor'])/100;cost=number(data['total_cost_minor'])/100
                    quote = captured_sell_quote(entity, leaves)
                    value=(face*number(quote['data']['price'])/100 if quote is not None
                        and quote['data']['price_basis']=='DIRTY' else None)
                    profit=value-cost if value is not None else None
                    prefix='bond.'+ref['id']
                    check(prefix+'.market_value',value);check(prefix+'.unrealized_pl',profit)
                    check(prefix+'.unrealized_return',profit/cost if profit is not None and cost else None,'fraction')
                    if v4:
                        from .asymmetric_capital import short_bond_minor
                        terms = [leaf['data']['payload'].get('terms') for leaf in leaves
                                 if quote and leaf['model'] == 'bond_metric_snapshot'
                                 and leaf['data']['quote_id'] == quote['identity']
                                 and leaf['data']['payload']['status'] == 'READY']
                        eligible += short_bond_minor(entity, leaves, day,
                            parameters['survival.short_bond_max_days']['value'], data['face_amount_minor'],
                            value, terms[0] if len(terms) == 1 else None)
                    bonds.append((value,face,cost))
                elif kind=='cash_position_revision' and data['cash_kind']=='FIXED_EXPENSE':
                    fixed.append(number(data['amount_minor'])/100)
            amounts={}
            for module,rows in fund.items():
                values,costs,profits,units=([row[i] for row in rows] for i in range(4))
                cost=total(costs) if module in confirmed else None
                profit=total(profits) if module in confirmed else None
                check(module+'.total_cost',cost);check(module+'.unrealized_pl',profit)
                check(module+'.unrealized_return',profit/cost if profit is not None and cost else None,'fraction')
                if module=='gold':check('gold.units',total(units) if module in confirmed else None,'fund_units')
                amounts[module]=total(values) if {'equity','gold','bond'}<=confirmed else None
            complete={'equity','gold','bond'}<=confirmed
            amounts['bond']=total([r[0] for r in bonds]) if complete else None
            check('bond_portfolio.face_amount',total([r[1] for r in bonds]) if complete else None)
            check('bond_portfolio.total_cost',total([r[2] for r in bonds]) if complete else None)
            balance,pending,income,expense=cash_book(capture['cashflow'],day)
            actual={row['actual_revision_id'] for row in capture['cashflow']['events']
                if row['kind']=='RECONCILE_INVESTMENT' and date.fromisoformat(row['as_of_date'])<=day}
            missing_actual=actual-set(capture.get('cashflow_actual_revisions',()))
            cash_ready=(balance is not None and not missing_actual and not capture.get('cashflow_pending_actual_changes'))
            for key,value in [('balance',balance),('pending_investment',None if missing_actual else pending),('monthly_income',income),('monthly_expense',expense)]:
                check('cashflow.'+key,value)
            from .liabilities import POLICY as LIABILITY_POLICY
            cash_complete = complete or capture.get('liability_forecast_policy') == LIABILITY_POLICY
            cash_allocation=balance if cash_complete and cash_ready else None
            pending_allocation=pending if cash_complete and cash_ready else None
            check('allocation.cash_total',cash_allocation);check('allocation.pending_investment',pending_allocation)
            monthly=total(fixed) if fixed and cash_complete else None
            from .adapters.accounts import expense_policies, recurring_items
            expense_policy_v1, recurring_policy = expense_policies()
            expense_policy = capture.get('expense_budget_policy')
            if expense_policy in (expense_policy_v1, recurring_policy):
                configured=(capture.get('financial_state') or {}).get('payload',{}).get('expense_budget')
                if expense_policy == recurring_policy and configured and configured['month'] <= valuation_date[:7]:
                    fx = capture['fx_rate']
                    rate = None
                    if fx is not None:
                        from .adapters.market import expense_fx_source
                        identifier, version, key, pair = expense_fx_source()

                        source = next((leaf for leaf in leaves if leaf['model'] == 'observation'
                            and leaf['identity'] == fx['observation_id']), None)
                        if source is None:
                            raise ValueError('MISSING_CAPTURED_FX')
                        observed = source['data']
                        payload = observed['payload']
                        if (source['source_identity']['identifier'] != identifier
                                or source['source_identity']['version'] != version
                                or observed['semantic_key'] != key or fx['pair'] != pair
                                or fx['rate'] != payload['rate'] or fx['published_at'] != payload['published_at']
                                or fx['as_of_date'] != observed['as_of_date'] or fx['as_of_date'] > valuation_date
                                or fx['stale'] is not (fx['as_of_date'] < valuation_date)):
                            raise ValueError('CAPTURED_FX_MISMATCH')
                        rate = number(fx['rate'])
                    expense_totals = {'MONTHLY': ZERO, 'ANNUAL': ZERO}
                    for item in recurring_items(configured):
                        amount = number(item['amount_minor'])
                        if item['currency'] == 'USD' and rate is not None:
                            amount = (number(item['original_amount_minor']) * rate).to_integral_value(rounding=ROUND_HALF_UP)
                        expense_totals[item['cadence']] += amount
                    annual_equivalent = (expense_totals['ANNUAL'] / 12).to_integral_value(rounding=ROUND_HALF_UP)
                    monthly = (expense_totals['MONTHLY'] + annual_equivalent) / 100
                elif configured and configured['month']==valuation_date[:7]:
                    monthly=sum(number(i['amount_minor']) for i in configured['items'])/Decimal(100)
                else:
                    eligible=[number(a['data']['amount_minor'])/100 for a in accounts
                        if a['reference']['entity_type']=='cash_position_revision' and a['data']['cash_kind']=='FIXED_EXPENSE'
                        and a['data']['as_of_date']<=valuation_date]
                    monthly=total(eligible) if eligible and cash_complete else None
            check('allocation.monthly_fixed_expense',monthly,'CNY_PER_MONTH')
            for module,value in amounts.items():check('allocation.'+module,value)
            personal=total([*amounts.values(),cash_allocation,pending_allocation])
            include=parameters.get('cash.emergency.include_in_strategic_denominator',{}).get('value')
            base=(total([*amounts.values(),pending_allocation,cash_allocation if include else ZERO])
                if type(include) is bool and cash_allocation is not None else None)
            cash_numerator=total([pending_allocation,cash_allocation if include else ZERO]) if type(include) is bool and cash_allocation is not None else None
            if v4:
                from .asymmetric_capital import survival_floor, minor
                state = (capture.get('financial_state') or {}).get('payload', {})
                floor = survival_floor(None if cash_allocation is None else minor(cash_allocation), eligible,
                    None if monthly is None else minor(monthly),
                    state.get('liabilities') if state.get('liabilities_confirmed') else None, day,
                    parameters['survival.tier1_cash_months']['value'], parameters['survival.tier2_total_months']['value'])
                if floor['state'] == 'UNKNOWN' or personal is None:
                    base = None
                elif not include:
                    amounts['bond'] -= Decimal(floor['bond_used_minor']) / 100
                    cash_numerator = cash_allocation + pending_allocation - Decimal(floor['cash_used_minor']) / 100
                    base = total([*amounts.values(), cash_numerator])
            check('allocation.personal_total',personal);check('allocation.strategic_base',base)
            for module,value in amounts.items():
                check('weight.'+module,value/base if value is not None and base else None,'fraction')
            check('weight.cash',cash_numerator/base if cash_numerator is not None and base else None,'fraction')
            check('goal.cash_coverage_months',cash_allocation/monthly if cash_allocation is not None and monthly and monthly>0 else None,'months')
            goal=config['goal'];enabled=goal.get('enabled') is True
            if v4 and capture.get('financial_state_policy'):
                from .liabilities import outstanding_principal
                principal = outstanding_principal(state or None)
                personal = None if personal is None or principal is None else personal - Decimal(principal) / 100
            check('goal.current_assets',personal if enabled else None)
            target=number(goal['target_assets']) if goal.get('target_assets') is not None else None
            check('goal.completion',personal/target if enabled and personal is not None and target and target>0 else None,'fraction')
    except (ValueError,KeyError,TypeError,DecimalException,IndexError):
        checks.append(dict(check='audit.input_contract',status='MISMATCH',reason='INVALID_CAPTURE'))
    counts={name:sum(r['status']==name for r in checks) for name in ('PASS','MISMATCH','UNVERIFIED')}
    return dict(kind='PAMCoreAmountAuditV1',status='MISMATCH' if counts['MISMATCH'] else 'PARTIAL' if counts['UNVERIFIED'] else 'PASS',
        checked=counts['PASS'],mismatched=counts['MISMATCH'],unverified=counts['UNVERIFIED'],checks=checks,
        money_values_disclosed=False, database_writes=0, source_http=0)
