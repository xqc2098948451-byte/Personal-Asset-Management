"""Survival-first advisory calculations. Amounts are integer CNY minor units."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .adapters.capital_inputs import clean_fmsa as clean_fmsa, drawdown_policy, us_equity_cap
from .bonds.market_metrics import add_months


ROUND_37 = 'ROUND_3_7'
TRANSITIONAL = 'V3_4_0'


def capital_generation(p):
    if 'capital_ruleset' in p:
        if p['capital_ruleset'] != ROUND_37:
            raise ValueError('Unsupported capital ruleset')
        return ROUND_37
    # v3.4.0 always captured both keys, including null values.
    if {'history', 'fmsa'} <= p['capital_state'].keys():
        return TRANSITIONAL
    return None


def minor(amount):
    return int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))


def short_bond_minor(entity, leaves, day, days, face_minor, sell_value, terms):
    # Domestic interbank instruments may have no yield model or executable bid.
    maturities = {leaf['data']['payload'].get('fields', {}).get('兑付日', {}).get('value')
                  for leaf in leaves if leaf['model'] == 'bond_instrument_revision'
                  and leaf['data']['code'] == entity['bond_code']
                  and leaf['data']['payload'].get('document_date', day.isoformat()) <= day.isoformat()}
    maturities.discard(None)
    if terms:
        maturities.add(terms['maturity'])
    if len(maturities) != 1 or entity.get('currency', 'CNY') != 'CNY':
        return 0
    remaining = (date.fromisoformat(maturities.pop()) - day).days
    if not 0 < remaining <= days:
        return 0
    return minor(sell_value) if sell_value is not None else face_minor * 98 // 100


def survival_floor(cash, bonds, fixed, liabilities, day, tier1=2, tier2=6):
    if fixed is None or cash is None or liabilities is None:
        return dict(state='UNKNOWN')
    def requirement(months):
        limit = add_months(day, months)
        total = fixed * months
        for debt in liabilities:
            for n in range(debt['paid_count'], debt['count']):
                row = debt['schedule']['rows'][n] if 'schedule' in debt else None
                due = date.fromisoformat(row['date']) if row else add_months(date.fromisoformat(debt['first_due']), n)
                if due > limit:
                    break
                total += row['principal_minor'] + row['interest_minor'] if row else debt['payment_minor']
        return total
    first, target = requirement(tier1), requirement(tier2)
    cash_used = min(max(cash, 0), target)
    bond_used = min(bonds, target - cash_used)
    gap = max(first - cash_used, target - cash_used - bond_used)
    return dict(state='SHORTFALL' if gap else 'COVERED', tier1_minor=first, tier2_minor=target,
                tier1_gap_minor=max(0, first - cash_used), cash_used_minor=cash_used,
                bond_used_minor=bond_used, eligible_bond_minor=bonds, shortfall_minor=gap, warn_only=True)


def split_savings(amount, shortfall, tactical_share=Decimal('0.05'), paused=False):
    if type(amount) is not int or amount < 0 or shortfall < 0 or not 0 <= tactical_share <= 1:
        raise ValueError('Invalid savings')
    reserve = min(amount, shortfall)
    available = amount - reserve
    tactical = 0 if paused else int((available * tactical_share).to_integral_value(rounding=ROUND_HALF_UP))
    return dict(top_up_minor=reserve, tactical_minor=tactical, strategic_minor=available - tactical)


def allocate_increment(cash, holdings, bands, remaining, *, trace=None):
    """Allocate pro rata within each priority, deterministic residual cents. Never issue sales."""
    if cash < 0 or any(value < 0 for value in remaining.values()):
        raise ValueError('Negative budget')
    total = sum(holdings.values()) + cash
    pending = cash
    orders = dict.fromkeys(bands, 0)
    for midpoint in (False, True):
        deficits = {key: max(0, int(total * ((low + high) / 2 if midpoint else low))
                              - holdings[key] - orders[key]) for key, (low, high) in bands.items()}
        demand = sum(deficits.values())
        budget = min(pending, demand)
        if trace is not None:
            stage = dict(deficits_minor=deficits, demand_minor=demand, budget_minor=budget,
                         shares_minor=dict.fromkeys(deficits, 0))
            trace['midpoint' if midpoint else 'lower'] = stage
        if not budget:
            continue
        amounts = {key: value * budget // demand for key, value in deficits.items()}
        residual = budget - sum(amounts.values())
        for key in sorted(amounts, key=lambda k: -(deficits[k] * budget % demand))[:residual]:
            amounts[key] += 1
        if trace is not None:
            stage['shares_minor'] = amounts
        for key, value in amounts.items():
            orders[key] += value
        pending -= budget
    queue = {}
    for key, limit in remaining.items():
        if key in orders and orders[key] > limit:
            queue[key] = orders[key] - limit
            orders[key] = limit
    return dict(buy_minor=orders, q1_minor=queue, unallocated_minor=pending)


def captured_floor(positions, snapshot, day, bonds, parameter):
    state = (snapshot or {}).get('payload', {})
    cash = [p.value for p in positions if p.cash_kind in ('EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION')]
    fixed = [p.value for p in positions if p.cash_kind == 'FIXED_EXPENSE']
    return survival_floor(sum(map(minor, cash)) if cash and None not in cash else None, bonds,
        sum(map(minor, fixed)) if fixed and None not in fixed else None,
        state['liabilities'] if state.get('liabilities_confirmed') else None, day,
        parameter('survival.tier1_cash_months'), parameter('survival.tier2_total_months'))


def _legacy_remaining_limits(accounts, constraints, spent, budget, plan_buckets=None):
    # Pre-v3.4.1 captures must replay the original first-match ordering exactly.
    buckets = dict(plan_buckets or {})
    buckets.update({a['entity'].get('fund_code'): a['entity']['bucket'] for a in accounts
                    if a['entity'].get('bucket')})
    limits = {'sp500': 0, 'nasdaq100': 0}
    seen = set()
    for fact in constraints:
        code = fact['code']
        bucket = buckets.get(code)
        if bucket not in limits or code in seen:
            continue
        group = set(fact.get('aggregation_codes') or ()) | {code}
        seen.update(group)
        if fact['state'] == 'NORMAL':
            limits[bucket] += budget
        elif fact['state'] == 'CONSTRAINED' and fact['limit_unit'] == 'CURRENCY_AMOUNT':
            try:
                # Round down monetary caps, including fractional-cent thresholds.
                exact = Decimal(fact['limit_text']) * 100
                cap = int(exact)
            except (ArithmeticError, TypeError, ValueError):
                continue
            if fact.get('threshold_inclusive') is False and exact == cap:
                cap -= 1
            limits[bucket] += max(0, cap - sum(spent.get(key, 0) for key in group))
    return limits


def _constraint_cap(fact):
    if fact['state'] == 'NORMAL':
        return None  # Unlimited
    if fact['state'] != 'CONSTRAINED' or fact.get('limit_unit') != 'CURRENCY_AMOUNT':
        return 0
    try:
        exact = Decimal(fact.get('limit_text')) * 100
        cap = int(exact)
    except (ArithmeticError, TypeError, ValueError):
        return 0
    return cap - int(fact.get('threshold_inclusive') is False and exact == cap)


def remaining_limits(accounts, constraints, spent, budget, plan_buckets=None, *, conflicts=None):
    buckets = {}
    for code, value in (plan_buckets or {}).items():
        buckets[code] = set(value if isinstance(value, list) else [value]) - {None}
    for row in accounts:
        entity = row['entity']
        if entity.get('bucket'):
            buckets.setdefault(entity.get('fund_code'), set()).add(entity['bucket'])
    limits = {'sp500': 0, 'nasdaq100': 0}
    # Overlapping lists describe one pool, including transitive links.
    links, caps, residuals = {}, {}, {}
    for fact in constraints:
        code = fact['code']
        links.setdefault(code, set())
        for member in fact.get('aggregation_codes') or ():
            links[code].add(member)
            links.setdefault(member, set()).add(code)
        if 'boundaries' in fact:
            room = min((item['remaining_minor'] for item in fact['boundaries']), default=budget)
            if fact['state'] not in ('NORMAL', 'CONSTRAINED') or fact.get('restriction'):
                room = 0
            residuals[code] = min(room, residuals.get(code, room))
            continue
        cap = _constraint_cap(fact)
        if cap is not None:
            caps[code] = min(cap, caps.get(code, cap))

    while links:
        pending = {next(iter(links))}
        codes = set()
        while pending:
            code = pending.pop()
            codes.add(code)
            pending.update(links.pop(code) - codes)
        destinations = {bucket for k in codes for bucket in buckets.get(k, ())}
        if len(destinations) > 1 and conflicts is not None:
            conflicts.append(dict(reason='FUND_BUCKET_CONFLICT', codes=sorted(codes), buckets=sorted(destinations)))
        if len(destinations) != 1 or not destinations <= limits.keys():
            continue  # Ambiguous shared pool cannot safely fund either bucket.
        cap = min((caps[k] for k in codes if k in caps), default=None)
        remaining = [residuals[k] for k in codes if k in residuals]
        if cap is not None:
            remaining.append(max(0, cap - sum(spent.get(k, 0) for k in codes)))
        limits[destinations.pop()] += min(remaining, default=budget)
    return limits


def equity_increment(budget, holdings, bands, limits, *, trace=None):
    cap = us_equity_cap()
    us = ('sp500', 'nasdaq100')
    domestic = 'china_low_vol_dividend'
    total = sum(holdings.values())
    current = sum(holdings[k] for k in us)
    capped = bool(total and current >= total * cap)
    detail = allocate_increment(budget, holdings, bands, limits, trace=trace)
    buys = detail['buy_minor']
    if trace is not None:
        trace.update(us_cap=format(cap, 'f'), us_current_minor=current,
                     us_cap_room_minor=0 if capped else max(0, int((total + sum(buys.values())) * cap) - current),
                     before_cap_minor=buys.copy(), before_cap_q1_minor=detail['q1_minor'])
    if capped:
        buys.update(sp500=0, nasdaq100=0, china_low_vol_dividend=budget)
        detail.update(q1_minor={}, unallocated_minor=0)
    else:
        # Queued cash is outside the invested denominator. Redirect only executable excess.
        requested = sum(buys[k] for k in us)
        room = int((total + sum(buys.values())) * cap) - current
        if requested > room:
            capped = True
            buys['sp500'] = buys['sp500'] * room // requested
            buys['nasdaq100'] = room - buys['sp500']
            buys[domestic] += requested - room
    detail.update(us_equity_share=format(Decimal(current) / total, 'f') if total else None,
                  us_equity_capped=capped)
    return detail


def capital_report(p, parameter, floor, allocation, positions, constraints, net, fresh, goal, fmsa=None):
    from .goals import downshift
    state = p['capital_state']
    phase, confirm = downshift(state['phase'], parameter('goal.downshift_mode'), net,
        goal['target_assets'] if goal['enabled'] else None, parameter('goal.downshift_rearm_ratio'), fresh)
    ruleset = capital_generation(p)
    result = dict(floor=floor, phase=phase, can_confirm=confirm, plan=None,
                  tactical_reserved_minor=state['reserved_minor'], previous_phase=state['phase'])
    if ruleset:
        tier, threshold = drawdown_policy(parameter('allocation.equity.lower'), parameter('allocation.equity.upper'))
        history = state.get('history')
        drawdown = None
        if ruleset == TRANSITIONAL:
            if history and allocation.coverage_complete and allocation.personal_total.value is not None:
                adjusted = allocation.personal_total.value - Decimal(history['flow_minor']) / 100
                drawdown = min(Decimal(0), Decimal(history['ratio']) * adjusted / Decimal(history['previous']) - 1)
        elif history and history.get('valid', True) and allocation.coverage_complete:
            current = allocation.personal_total.value
            previous, ratio = Decimal(history['previous']), Decimal(history['ratio'])
            if current is not None and current > 0 and previous > 0 and ratio > 0:
                adjusted = current - Decimal(history['flow_minor']) / 100
                if adjusted > 0:
                    drawdown = min(Decimal(0), ratio * adjusted / previous - 1)
        # No history is a first observation. A broken chain cannot prove recovery.
        alert = drawdown is not None and drawdown <= threshold
        if ruleset == ROUND_37 and history is not None and drawdown is None:
            alert = True
        result.update(can_confirm=confirm and not alert, tier=tier, drawdown_mode='ALERT_ONLY',
                      drawdown_alert=alert, portfolio_drawdown=format(drawdown, 'f') if drawdown is not None else None,
                      drawdown_threshold=str(threshold), tactical_frozen=alert or phase != 'ACTIVE',
                      tier_upshift_allowed=not alert and phase == 'ACTIVE', strategic_dca_continues=True)
        if fmsa is not None:
            result['fmsa'] = fmsa
    if (not allocation.coverage_complete or floor['state'] == 'UNKNOWN'
            or allocation.cash_total.value is None or not parameter('settings.allocation.enabled')):
        return result
    free = max(0, minor(allocation.cash_total.value) - floor['cash_used_minor']
               - floor['tier1_gap_minor'] - state['reserved_minor'])
    assets = {key: minor(getattr(allocation, key).value) for key in ('equity', 'bond', 'gold')}
    assets['bond'] -= floor['bond_used_minor']
    equity = {key: sum(minor(pos.value) for pos in positions if pos.equity_bucket == key)
              for key in ('sp500', 'nasdaq100', 'china_low_vol_dividend')}
    result.update(_allocation_plan(p, parameter, assets, equity, constraints, fresh, free, ruleset))
    return result


def _allocation_plan(p, parameter, assets, equity, constraints, fresh, free, ruleset, *, trace=None):
    state = p['capital_state']
    result = {}
    asset_trace = equity_trace = None
    if trace is not None:
        asset_trace, equity_trace = {}, {}
        trace.update(allocation=asset_trace, equity=equity_trace)

    def bands(group, keys):
        return {key: tuple(parameter(f'{group}.{key}.{side}') for side in ('lower', 'upper')) for key in keys}
    plan = allocate_increment(free, assets, bands('allocation', assets), {}, trace=asset_trace)
    disabled = set()
    for group in ('equity', 'bond', 'gold'):
        try:
            enabled = parameter(f'settings.{group}.enabled')
        except KeyError:
            # Older parameter registries have no independent gold switch.
            if group != 'gold':
                raise
            enabled = True
        if enabled is False:
            disabled.add(group)
            plan['unallocated_minor'] += plan['buy_minor'][group]
            plan['buy_minor'][group] = 0
    budget = plan['buy_minor']['equity']
    conflicts = []
    if 'equity' in disabled:
        limits = {}
        detail = dict(buy_minor=dict.fromkeys(equity, 0), q1_minor={}, unallocated_minor=0)
    else:
        inputs = (p['accounts'], constraints if fresh else [], state['spent'], budget, state.get('plan_buckets'))
        limits = (remaining_limits(*inputs, conflicts=conflicts) if ruleset == ROUND_37
                  else _legacy_remaining_limits(*inputs))
        if conflicts:
            result['limit_conflicts'] = sorted(conflicts, key=lambda row: row['codes'])
        allocate = equity_increment if ruleset else allocate_increment
        detail = allocate(budget, equity, bands('equity', equity), limits, trace=equity_trace)
        if ruleset:
            plan.update(us_equity_share=detail['us_equity_share'], us_equity_capped=detail['us_equity_capped'])
    if trace is not None:
        trace.update(disabled_groups=sorted(disabled), qdii_remaining_minor=limits,
                     limit_conflicts=result.get('limit_conflicts', []))
    plan['q1_destinations'] = ['MMF', 'SHORT_BOND']
    plan.update(equity_minor=detail['buy_minor'], q1_minor=detail['q1_minor'],
                unallocated_minor=plan['unallocated_minor'] + detail['unallocated_minor'])
    plan['buy_minor']['equity'] = sum(detail['buy_minor'].values())
    bond = plan['buy_minor']['bond']
    barbell = {k: 0 if 'bond' in disabled else int(bond * parameter(f'bond.barbell.{k}_share'))
               for k in ('short', 'med', 'long')}
    barbell['short'] += bond - sum(barbell.values())
    plan['barbell_minor'] = barbell
    qdii_codes = {a['entity'].get('fund_code') for a in p['accounts'] if a['entity'].get('bucket') in limits}
    qdii_codes.update(code for code, value in state.get('plan_buckets', {}).items()
                      if any(bucket in limits for bucket in (value if isinstance(value, list) else [value])))
    result.update(plan=plan, resumed=any(limits.get(key, 0) and detail['buy_minor'][key]
                                        for key in state['queue']),
                  anomaly=bool(conflicts) or any(row['state'] in (None, 'SUSPENDED') for row in constraints
                              if row['code'] in qdii_codes))
    return result


class InvalidHandoff(ValueError):
    pass


def scale_handoff_legs(buys, handoff_executable_minor, hypothetical_inflow_minor=0):
    """Largest remainders, breaking ties by the fixed trial leg order."""
    keys = ('sp500', 'nasdaq100', 'china_low_vol_dividend', 'bond', 'gold')
    if set(buys) != set(keys) or any(type(v) is not int or v < 0 for v in
                                     (*buys.values(), hypothetical_inflow_minor)):
        raise InvalidHandoff
    total = sum(buys.values())
    amount = handoff_executable_minor
    if type(amount) is not int or not 0 < amount <= total:
        raise InvalidHandoff
    legs = {k: buys[k] * amount // total for k in keys}
    order = sorted(keys, key=lambda k: -(buys[k] * amount % total))
    for key in order[:amount - sum(legs.values())]:
        legs[key] += 1
    return dict(cash=hypothetical_inflow_minor - amount, **legs)


def explain_allocation_plan(p, captured, amounts, equity, constraints, *,
                            hypothetical_inflow_minor=0, handoff_executable_minor=None):
    """Amounts and per-position-rounded equity buckets are in integer cents."""
    from .context import arithmetic

    inflow = hypothetical_inflow_minor
    if type(inflow) is not int or inflow < 0:
        raise ValueError('Invalid inflow')
    config = p['strategy_configuration']
    result = dict(state='UNAVAILABLE', hypothetical_inflow_minor=inflow,
                  mode='HYPOTHETICAL_INFLOW' if inflow else 'EXISTING_CASH',
                  parity_verified=None, plan=None, executable_minor=None, handoff_legs_minor=None)
    if config['schema_version'] < 4:
        return dict(result, reason='LEGACY_STRATEGY')
    if not captured or captured.get('plan') is None:
        return dict(result, reason='CAPITAL_PLAN_UNAVAILABLE')

    def parameter(key):
        item = config['parameters'].get(key)
        if item is None:
            return None
        return Decimal(item['value']) if item['type'] == 'decimal' else item['value']

    floor = captured['floor']
    reserved = p['capital_state']['reserved_minor']
    free = max(0, amounts['cash_total'] - floor['cash_used_minor'] - floor['tier1_gap_minor'] - reserved)
    assets = {k: amounts[k] for k in ('equity', 'bond', 'gold')}
    assets['bond'] -= floor['bond_used_minor']
    trace = dict(cash_total_minor=amounts['cash_total'], floor_cash_minor=floor['cash_used_minor'],
                 tier1_gap_minor=floor['tier1_gap_minor'], tactical_reserved_minor=reserved,
                 free_cash_minor=free, holdings_minor=assets, equity_holdings_minor=equity,
                 constraints_fresh=p['data_status'] == 'FRESH')
    with arithmetic():
        budget = free
        if inflow:
            paused = captured['phase'] != 'ACTIVE' or captured.get('drawdown_alert', False)
            split = split_savings(inflow, floor['shortfall_minor'], parameter('asymmetric.tactical_share'), paused)
            trace.update(savings_split=split, tactical_paused=paused)
            budget = split['strategic_minor']
        trace['budget_minor'] = budget
        plan = _allocation_plan(p, parameter, assets, equity, constraints, trace['constraints_fresh'],
                                budget, capital_generation(p), trace=trace)['plan']
    if not inflow:
        if plan != captured['plan'] or trace['limit_conflicts'] != captured.get('limit_conflicts', []):
            return dict(result, reason='CAPITAL_PLAN_MISMATCH', parity_verified=False)
        result['parity_verified'] = True
    buys = dict(plan['equity_minor'], bond=plan['buy_minor']['bond'], gold=plan['buy_minor']['gold'])
    executable = sum(buys.values())
    amount = executable if handoff_executable_minor is None else handoff_executable_minor
    if executable or handoff_executable_minor is not None:
        legs = scale_handoff_legs(buys, amount, inflow)
    else:
        legs = dict(buys, cash=inflow)
    return dict(result, state='READY', reason=None, steps=trace, plan=plan,
                executable_minor=executable, handoff_executable_minor=amount, handoff_legs_minor=legs)
