"""Temporary, bounded portfolio comparisons. No persistence or source IO."""
from copy import deepcopy
from decimal import Decimal, localcontext
import re

from .budget import calculation_budget, check_budget, budgeted
from .cost_xirr import purchase_cashflows, xirr
from .market_metrics import calculate_market_metrics, price_at_yield, add_months

D=Decimal
ZERO=D(0)


@budgeted
def portfolio_cost_return(positions,as_of):
    check_budget()
    if sum(len(lots or []) for _,lots in positions)>256:raise ValueError('AGGREGATE_LOT_BOUND')
    if not 1<=len(positions)<=32:
        raise ValueError('PORTFOLIO_COST_COVERAGE_MISSING')
    merged={}
    with localcontext() as ctx:
        ctx.prec=50
        for terms,lots in positions:
            for day,amount in purchase_cashflows(terms,None if lots is None else [l for l in lots if D(l['face_amount']['value']) or D(l['total_cost']['value'])],as_of):
                check_budget()
                merged[day]=merged.get(day,ZERO)+amount
        return xirr(tuple((day,value) for day,value in sorted(merged.items()) if value))


def exact(value,*,maximum=D('1e12'),scale=6):
    if type(value) is not str or len(value)>40 or not re.fullmatch(r'\d+(?:\.\d+)?',value):
        raise ValueError('TRIAL_EXACT_DECIMAL_REQUIRED')
    result=D(value)
    if not result.is_finite() or not ZERO<=result<=maximum or result.as_tuple().exponent < -scale:
        raise ValueError('TRIAL_NUMBER_RANGE')
    return result


def interpolate_curve(points,years):
    if not 2<=len(points)<=8 or any(a[0]>=b[0] for a,b in zip(points,points[1:])):
        raise ValueError('CURVE_POINTS_INVALID')
    if not points[0][0]<=years<=points[-1][0]:
        raise ValueError('CURVE_TENOR_OUTSIDE')
    for x,y in points:
        if years==x:return y
    for (a,x),(b,y) in zip(points,points[1:]):
        if a<years<b:return x+(y-x)*(years-a)/(b-a)
    raise ValueError('CURVE_TENOR_OUTSIDE')


def curve_freshness(curve_date, as_of):
    if curve_date is None or as_of is None:
        return 'UNAVAILABLE'
    if curve_date == as_of:
        return 'SAME_DAY_CLOSE'
    if 0 < (as_of - curve_date).days <= 7:
        return 'PREVIOUS_CLOSE_SHAPE'
    return 'STALE'


def _lot(face,cost,day):
    money=lambda value:dict(value=format(value,'f'),unit='CNY',scale=2)
    return dict(settlement_date=day.isoformat(),face_amount=money(face),total_cost=money(cost))


def portfolio_metrics(holdings,instruments,as_of,market=True):
    with localcontext() as ctx:
        ctx.prec=50
        value=duration=dv01=weighted_yield=cost=ZERO;bases=set()
        for row in holdings:
            check_budget()
            if not row['face']:continue
            item=instruments[row['code']]
            if item['date']!=as_of:raise ValueError('MIXED_QUOTE_DATE')
            m=calculate_market_metrics(item['terms'],as_of,item['sell'])
            current=row['face']/100*item['sell']
            value+=current;duration+=current*m['modified_duration'];dv01+=row['face']/100*m['dv01_per_100']
            weighted_yield+=current*m['ytm'];bases.add((m['compounding'],m['frequency']))
            cost+=sum((D(l['total_cost']['value']) for l in row['lots']),ZERO)
        try:rate=portfolio_cost_return([(instruments[h['code']]['terms'],h['lots']) for h in holdings if h['face']],as_of);reason=None
        except ValueError as exc:rate=None;reason=str(exc)
        result=dict(cost=cost,market_value=value,cost_xirr=rate,cost_reason=reason,
            duration=duration/value if value else None,dv01=dv01)
        if market:result.update(market_ytm=weighted_yield/value if value and len(bases)==1 else None)
        return result


def _terminal(holdings,data,end,shift,multiplier):
    total=ZERO
    basis = curve_freshness(data.get('curve_date'), data['as_of'])
    if basis == 'UNAVAILABLE':
        raise ValueError('APPLICABLE_CURVE_MISSING')
    if basis == 'STALE':
        raise ValueError('CURVE_QUOTE_DATE_MISMATCH')
    for row in holdings:
        check_budget()
        if not row['face']:continue
        item=data['instruments'][row['code']];terms=item['terms']
        cash=sum((amount for day,amount in terms.cashflows if data['as_of']<day<=end),ZERO)
        if terms.maturity>end:
            points=data['curves'].get(item['curve_id'])
            if points is None:raise ValueError('APPLICABLE_CURVE_MISSING')
            before=D((terms.maturity-data['as_of']).days)/365
            after=D((terms.maturity-end).days)/365
            mid=(item['buy']+item['sell'])/2
            spread=calculate_market_metrics(terms,data['as_of'],mid)['ytm']-interpolate_curve(points,before)
            scenario_yield=interpolate_curve(points,after)+spread+shift
            price=price_at_yield(terms,end,scenario_yield)-(item['buy']-item['sell'])/2*multiplier
            if price<0:raise ValueError('SCENARIO_PRICE_NONPOSITIVE')
            cash+=price
        total+=cash*row['face']/100
    return total


@budgeted
def _face_minor(amount):
    minor = amount * 100
    if minor % 1:
        raise ValueError('FACE_BELOW_MINOR_UNIT')
    return int(minor.to_integral_exact())


def trial_portfolio(data,request):
    if type(request) is not dict or set(request)!={'mode','buys','sells','months','shift_bp','spread_multiplier','extra_cash'}:
        raise ValueError('TRIAL_FIELDS_DIFFER')
    mode=request['mode']
    if mode not in ('ADD','EMPTY','RIDE') or type(request['months']) is not int or not 1<=request['months']<=600:
        raise ValueError('TRIAL_MODE_OR_HORIZON')
    if any(type(request[k]) is not list or len(request[k])>(20 if k=='buys' else 32) for k in ('buys','sells')):
        raise ValueError('TRIAL_LINE_BOUND')
    if request['sells'] and mode!='RIDE':raise ValueError('SELL_REQUIRES_RIDING')
    if type(request['shift_bp']) is not str or len(request['shift_bp'])>20 or not re.fullmatch(r'-?\d+(?:\.\d+)?',request['shift_bp']):
        raise ValueError('SHIFT_BOUND')
    shift=D(request['shift_bp'])
    if not shift.is_finite() or abs(shift)>2000:raise ValueError('SHIFT_BOUND')
    multiplier=exact(request['spread_multiplier'],maximum=D(10))
    extra=exact(request['extra_cash'],scale=2)
    original=deepcopy(data['holdings']) if mode!='EMPTY' else []
    if sum(len(h['lots']) for h in original)+len(request['buys'])>256:raise ValueError('AGGREGATE_LOT_BOUND')
    if len(original)>32:raise ValueError('HOLDING_BOUND')
    holdings=deepcopy(original);by_code={h['code']:h for h in holdings}
    proceeds=paid=ZERO
    with localcontext() as ctx:
        ctx.prec=50
        seen=set()
        for sale in request['sells']:
            if type(sale) is not dict or set(sale)!={'code','units'} or sale['code'] in seen:
                raise ValueError('SALE_FIELDS_OR_DUPLICATE')
            seen.add(sale['code']);row=by_code.get(sale['code'])
            face=exact(sale['units'],maximum=D('1e9'))*100
            sold_minor = _face_minor(face)
            if not row or face<=0 or face>row['face']:raise ValueError('OVERSELL')
            from pam.accounts.investment_settlement import resize_purchase_lots, remaining_cost
            old_cost=sum(int(D(l['total_cost']['value'])*100) for l in row['lots'])
            old_minor = _face_minor(row['face'])
            new_minor = old_minor - sold_minor
            cost=remaining_cost(old_cost,old_minor,new_minor)
            row['lots']=resize_purchase_lots(row['lots'],old_minor,new_minor,cost)
            row['face']=D(new_minor)/100
            proceeds+=face/100*data['instruments'][sale['code']]['sell']
        seen=set()
        for buy in request['buys']:
            if type(buy) is not dict or set(buy)!={'code','units','total'} or buy['code'] in seen:
                raise ValueError('BUY_FIELDS_OR_DUPLICATE')
            code=buy['code'];seen.add(code)
            if code not in data['instruments']:raise ValueError('QUOTE_OR_TERMS_MISSING')
            face=exact(buy['units'],maximum=D('1e9'))*100
            if face<=0:raise ValueError('BUY_QUANTITY_NONPOSITIVE')
            _face_minor(face)
            cost=exact(buy['total'],scale=2) if buy['total'] else (face/100*data['instruments'][code]['buy']).quantize(D('.01'),rounding='ROUND_HALF_UP')
            if cost<=0:raise ValueError('BUY_TOTAL_NONPOSITIVE')
            if code not in by_code:
                by_code[code]=dict(code=code,face=ZERO,lots=[]);holdings.append(by_code[code])
            row=by_code[code];row['face']+=face;row['lots'].append(_lot(face,cost,data['as_of']));paid+=cost
            row['lots']=[l for l in row['lots'] if D(l['face_amount']['value'])>0]
        if len([h for h in holdings if h['face']])>32:raise ValueError('HOLDING_BOUND')
        cash=extra+proceeds-paid if mode=='RIDE' else ZERO
        if mode=='RIDE' and cash<0:raise ValueError('SCENARIO_FUNDS_INSUFFICIENT')
        summaries={}
        def summarize(rows):
            import json
            key=tuple((h['code'],str(h['face']),json.dumps(h['lots'],sort_keys=True)) for h in rows)
            if key not in summaries:summaries[key]=portfolio_metrics(rows,data['instruments'],data['as_of'],mode=='RIDE')
            return deepcopy(summaries[key])
        result=dict(mode=mode,as_of=data['as_of'].isoformat(),benchmark=data['benchmark'],
            before=summarize(original),
            after=summarize(holdings),
            purchase_total=paid,sale_total=proceeds,cash_after=cash,scenario=None,
            basis='FEE_INCLUSIVE_QUOTES_MANUAL_TOTAL_FIRST_ACT365_CONTRACTUAL_T0')
        if mode=='RIDE':
            end=add_months(data['as_of'],request['months'])
            try:
                before=_terminal(original,data,end,shift/10000,multiplier)+extra
                after=_terminal(holdings,data,end,shift/10000,multiplier)+cash
                initial=result['before']['market_value']+extra
                result['scenario']=dict(state='READY',reason=None,end=end.isoformat(),hold_terminal=before,switched_terminal=after,
                    initial_capital=initial,hold_net_return=before/initial-1 if initial else None,
                    switched_net_return=after/initial-1 if initial else None,excess_profit=after-before)
            except ValueError as exc:result['scenario']=dict(state='UNKNOWN',reason=str(exc),end=end.isoformat())
            curve_date = data.get('curve_date')
            result['scenario'].update(curve_date=curve_date, curve_basis=curve_freshness(curve_date, data['as_of']))
        return result
