"""Stress one published valuation without modifying its inputs or contractual flows."""
from datetime import date
from decimal import Decimal

from pam.market.bond_calculation_terms import from_payload
from .asymmetric_capital import minor, short_bond_minor, survival_floor
from .bond_quote_inputs import captured_sell_quote
from .bonds.market_metrics import add_months, calculate_market_metrics, price_at_yield
from .liabilities import coverage_timeline, net_asset_amount
from .portfolio_trial import _coverage_summary


def equity_positions(p):
    positions = {a['reference']['id']: a['entity']['fund_code'] for a in p['accounts']
                 if a['reference'].get('entity_type') == 'holding_revision'
                 and a['entity'].get('module') == 'equity'}
    for fund in p.get('dca_deduction_effects', {}).get('funds', {}).values():
        if (fund['module'] == 'equity' and fund['bucket'] is not None
                and not fund['manual_holding'] and fund['confirmed_ref']):
            positions[fund['confirmed_ref']['id']] = fund['fund_code']
    return positions


def replay(timeline, start, end, interrupt=False, pause=False):
    """Replay verified reserve/payment/receipt batches, including the known prefix only."""
    steps = []
    balance = None
    for event in timeline['steps']:
        day = date.fromisoformat(event['date'])
        opening = event['opening_minor'] if balance is None else balance
        reserved = event['fixed_reserve_minor'] + (0 if pause else event['dca_reserve_minor'])
        available = opening - reserved
        low = available - event['payment_minor']
        salary = 0 if interrupt and start <= day <= end else event['salary_minor']
        balance = low + salary + event['net_bond_minor']
        steps.append(dict(date=event['date'], intraday_after_payment_minor=low,
                          shortfall_minor=max(0, event['payment_minor'] - max(0, available)),
                          closing_minor=balance))
    exclusions = [k.upper() + '_EXCLUDED' for k in ('cash', 'bonds') if timeline.get('include_' + k) is False]
    summary = _coverage_summary(timeline['state'], timeline['reason'], steps,
                                timeline.get('first_unknown_month'), exclusions)
    summary['horizon_end_date'] = steps[-1]['date'] if steps else None
    return summary, steps


def reprice(account, leaves, day, days):
    entity = account['entity']
    face = account['data']['face_amount_minor']
    detail = dict(holding_id=account['reference']['id'], bond_code=entity['bond_code'], status='SKIPPED')
    quote = captured_sell_quote(entity, leaves)
    if not quote or quote['data']['price_basis'] != 'DIRTY':
        return dict(detail, reason='SELL_QUOTE_UNAVAILABLE'), 0, 0
    matches = [l['data']['payload'] for l in leaves if l['model'] == 'bond_metric_snapshot'
               and l['data']['quote_id'] == quote['identity']]
    if len(matches) != 1 or matches[0]['status'] != 'READY':
        return dict(detail, reason='BOND_TERMS_UNAVAILABLE'), 0, 0
    payload = matches[0]
    try:
        terms = from_payload(payload['terms'])
        settlement = date.fromisoformat(quote['business_date'])
        if (terms.code != entity['bond_code'] or settlement > day or terms.maturity <= day
                or payload['quote_date'] != quote['business_date']):
            return dict(detail, reason='QUOTE_TERMS_MISMATCH'), 0, 0
        dirty = Decimal(quote['data']['price'])
        if (payload['side'] != 'CLIENT_SELL' or payload['quote_id'] != quote['identity']
                or payload['code'] != terms.code or Decimal(payload['price']) != dirty):
            return dict(detail, reason='QUOTE_TERMS_MISMATCH'), 0, 0
        ytm = calculate_market_metrics(terms, settlement, dirty)['ytm']
        if abs(price_at_yield(terms, settlement, ytm) - dirty) > Decimal('1e-20'):
            return dict(detail, reason='ROUNDTRIP_FAILED'), 0, 0
        shocked = price_at_yield(terms, settlement, ytm + Decimal('.015'))
        before, after = (price * face / 10000 for price in (dirty, shocked))

        def eligible(value):
            return short_bond_minor(entity, leaves, day, days, face, value, payload['terms'])

        return (dict(detail, status='REPRICED', reason=None, quote_date=settlement.isoformat(),
                     ytm=ytm, dirty_price=dirty, shocked_dirty_price=shocked,
                     delta_minor=minor(after) - minor(before)), after - before, eligible(after) - eligible(before))
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return dict(detail, reason='INVALID_TERMS_OR_PRICE'), 0, 0


def scenarios(ctx, amounts, floor_inputs, include_emergency, pause_window_months=6):
    p = ctx.manifest
    day = date.fromisoformat(ctx.valuation_date)
    end = add_months(day, pause_window_months)
    financial = ctx.assessment.get('financial')
    timeline = coverage_timeline(p, financial, day)
    state = (p.get('financial_state') or {}).get('payload')
    cash = (p.get('cash_bridge') or {}).get('available_minor')
    mismatches = []
    _, verified = replay(timeline, day, end)
    if timeline['state'] == 'UNAVAILABLE' or any(
            any(row[k] != original[k] for k in row) for row, original in zip(verified, timeline['steps'])):
        mismatches.append('coverage')

    positions = [ctx.metrics['fund.' + identity + '.market_value'] for identity in equity_positions(p)]
    equity = sum((Decimal(m['value']) for m in positions if m['state'] == 'EVALUATED'), Decimal(0))
    if equity != amounts['equity'] or any(m['state'] != 'EVALUATED' for m in positions):
        mismatches.append('equity')
    days = p['strategy_configuration']['parameters'].get('survival.short_bond_max_days', {}).get('value', 0)
    shocks = [reprice(a, p['market'], day, days) for a in p['accounts']
              if a['reference']['entity_type'] == 'bond_holding_revision' and a['data']['face_amount_minor']]
    details = [d for d, _, _ in shocks]

    def row(name, interrupt=False, rate=False, drawdown=False, pause=False):
        coverage, _ = replay(timeline, day, end, interrupt, pause)
        delta = -equity * Decimal('.40') if drawdown else Decimal(0)
        if rate:
            delta += sum(change for _, change, _ in shocks)
        total = minor(amounts['personal_total'] + delta)
        net = net_asset_amount(total, state)
        base = sum(amounts[k] for k in ('cash_total', 'equity', 'bond', 'gold', 'pending_investment')) + delta
        floor = None
        if floor_inputs:
            eligible = floor_inputs['eligible'] + (sum(e for _, _, e in shocks) if rate else 0)
            floor = survival_floor(minor(amounts['cash_total']), eligible, **floor_inputs['requirements'])
            if floor['state'] == 'UNKNOWN':
                base = None
            elif not include_emergency:
                base -= Decimal(floor['cash_used_minor'] + floor['bond_used_minor']) / 100
        elif not include_emergency:
            base -= amounts['emergency_cash']
        caveats = []
        if cash is None:
            caveats.append('CASH_BRIDGE_UNAVAILABLE')
        if net is None:
            caveats.append('NET_ASSETS_UNAVAILABLE')
        if not floor:
            caveats.append('FLOOR_UNAVAILABLE')
        if rate and any(d['status'] == 'SKIPPED' for d in details):
            caveats.append('SKIPPED_BONDS_HELD_AT_BASELINE')
        if coverage['state'] != 'READY':
            caveats.append(coverage['reason'])
        return dict(scenario=name, personal_total_minor=total, net_assets_minor=net,
                    strategic_base_minor=minor(base) if base is not None else None, cash_available_minor=cash,
                    floor_shortfall_minor=(floor or {}).get('shortfall_minor'),
                    eligible_bond_minor=(floor or {}).get('eligible_bond_minor'), coverage=coverage,
                    caveats=caveats, exclusions=coverage['exclusions'], rate_shock_details=details if rate else [])

    baseline = row('BASELINE')
    if baseline['personal_total_minor'] != minor(sum(amounts[k] for k in (
            'cash_total', 'equity', 'bond', 'gold', 'pending_investment'))):
        mismatches.append('personal_total_minor')
    if baseline['strategic_base_minor'] != minor(amounts['strategic_base']):
        mismatches.append('strategic_base_minor')
    net_metric = ctx.metrics.get('finance.net_assets')
    if net_metric and net_metric['state'] == 'EVALUATED' and baseline['net_assets_minor'] != minor(Decimal(net_metric['value'])):
        mismatches.append('net_assets_minor')
    if floor_inputs and baseline['floor_shortfall_minor'] != financial['capital']['floor'].get('shortfall_minor'):
        mismatches.append('floor_shortfall_minor')
    return dict(baseline_parity_ok=not mismatches, parity_mismatches=mismatches,
                interruption_end_date=end.isoformat(), scenarios=[
                    baseline, row('INCOME_INTERRUPTION', interrupt=True), row('RATE_UP_150BP', rate=True),
                    row('EQUITY_DRAWDOWN_40', drawdown=True),
                    row('COMBINED_WITH_DCA', interrupt=True, rate=True, drawdown=True),
                    row('COMBINED_PAUSE_DCA', interrupt=True, rate=True, drawdown=True, pause=True)])
