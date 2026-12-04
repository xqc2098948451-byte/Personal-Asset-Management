"""Period comparisons projected from the selected owner's frozen valuation evidence."""
from datetime import date, timedelta
from decimal import Decimal
import json

from pam.calculation.context import arithmetic
from pam.calculation.models import ValuationRun, checked_manifest
from .models import MonthlySnapshot
from .snapshots import validate_snapshot_integrity


def metric_value(publication, key):
    for metric in (publication or {}).get('metrics', []):
        if metric['metric_key'] == key and metric['state'] == 'EVALUATED' and metric['value'] is not None:
            return Decimal(metric['value'])
    return None


def difference(end, start):
    return None if end is None or start is None else format(end - start, 'f')


def pair(opening, closing):
    return dict(opening=format(opening, 'f') if opening is not None else None,
        closing=format(closing, 'f') if closing is not None else None, change=difference(closing, opening))


def cash_reconciliation(opening, closing):
    def components(publication):
        book = metric_value(publication, 'cashflow.balance')
        allocated = metric_value(publication, 'allocation.cash_total')
        pending = metric_value(publication, 'allocation.pending_investment')
        simulated = metric_value(publication, 'cashflow.pending_investment')
        return dict(pending_investment=pending, simulated_pending_investment=simulated,
            cash_reconciliation=None if book is None or allocated is None else allocated - book)

    before, after = components(opening), components(closing)
    return {key: pair(before[key], value) for key, value in after.items()}


def frozen_inputs(owner_id, publication):
    if not publication:
        return None
    run = ValuationRun.objects.filter(owner_id=owner_id, pk=publication['run_id'],
        input_hash=publication['input_hash']).only('input_manifest', 'input_hash').first()
    if run is None:
        return None
    checked_manifest(run.input_manifest, run.input_hash)
    return json.loads(run.input_manifest)


def cash_movements(inputs, first, last):
    if not inputs or not first or not last:
        return None
    ledger = inputs.get('cashflow')
    if not ledger or not any(row['kind'] == 'BASELINE' and row['as_of_date'] <= first for row in ledger['events']):
        return None
    # A matched prior simulation is shown as an actual purchase on its settlement date.
    # The reconciliation residual retains differences in booking vs. settlement timing.
    signs = {'SALARY': 1, 'INCOME': 1, 'EXPENSE': -1, 'INVESTMENT_SELL': 1,
             'BOND_COUPON': 1, 'BOND_REDEMPTION': 1, 'INVESTMENT_BUY': -1, 'RECONCILE_INVESTMENT': -1}
    totals = {}
    for event in ledger['events']:
        kind = event['kind']
        if kind in signs and first < event['as_of_date'] <= last:
            category = 'INVESTMENT_BUY' if kind == 'RECONCILE_INVESTMENT' else kind
            totals[category] = totals.get(category, 0) + signs[kind] * event['amount_minor']
    return {key: format(Decimal(minor).scaleb(-2), 'f') for key, minor in totals.items()}


def liability_details(inputs):
    captured = (inputs or {}).get('financial_state')
    state = captured and captured['payload']
    if not state or not state['liabilities_confirmed']:
        return None
    return [dict(name=debt['name'], first_due=debt['first_due'], paid=debt['paid_count'], periods=debt['count'],
                 principal=None if debt['principal_minor'] is None else format(Decimal(debt['principal_minor']).scaleb(-2), 'f'))
            for debt in state['liabilities']]


def review_periods(payload):
    if 'period' in payload:
        return payload['period'], payload['period']
    return payload['report_start_period'], payload['report_end_period']


def preceding_period(start):
    return (date.fromisoformat(start + '-01') - timedelta(days=1)).strftime('%Y-%m')


def opening_snapshot(row, start, owner_id):
    captured = getattr(row, 'captured_at', None) or row.created_at
    return MonthlySnapshot.objects.filter(owner_id=owner_id, period=preceding_period(start),
        snapshot_kind='INITIAL', captured_at__lte=captured).first()


_LOOKUP_OPENING = object()


def period_review(row, payload, owner_id, *, prior=_LOOKUP_OPENING):
    start, end = review_periods(payload)
    if 'period' in payload:
        closing = payload
    else:
        closing = payload['periods'].get(end, {}).get('frozen_payload', {})
    previous = preceding_period(start)
    if prior is _LOOKUP_OPENING:
        prior = opening_snapshot(row, start, owner_id)
    opening = None
    if prior:
        validate_snapshot_integrity(prior, owner_id=owner_id)
        opening = json.loads(prior.payload)['publication']
    publication = closing.get('publication')
    first, last = (opening or {}).get('valuation_date'), (publication or {}).get('valuation_date')
    first = first if first and first.startswith(previous) else None
    last = last if last and last.startswith(end) else None
    if not first:
        opening = None
    if not last:
        publication = None
    deviations = {d['scope']: d for d in (publication or {}).get('rebalance_assessment', {}).get('deviations', [])}
    assets = []
    with arithmetic():
        reconciliation = cash_reconciliation(opening, publication)
        for scope in ('equity', 'bond', 'gold', 'cash'):
            key = 'cashflow.balance' if scope == 'cash' else 'allocation.' + scope
            begin, close = metric_value(opening, key), metric_value(publication, key)
            deviation = deviations.get(scope, {})
            assets.append(dict(scope=scope, opening=format(begin, 'f') if begin is not None else None,
                closing=format(close, 'f') if close is not None else None, change=difference(close, begin),
                strategy_weight=deviation.get('current'), target=deviation.get('target'), status=deviation.get('status')))
        movement_from = first or (date.fromisoformat(start + '-01') - timedelta(days=1)).isoformat()
        inputs = frozen_inputs(owner_id, publication)
        flows = cash_movements(inputs, movement_from, last)
        totals = {}
        for name, key in [('gross', 'allocation.personal_total'), ('net', 'finance.net_assets')]:
            begin, close = metric_value(opening, key), metric_value(publication, key)
            totals[name] = dict(closing=format(close, 'f') if close is not None else None,
                                change=difference(close, begin))
        debts = liability_details(inputs)
        cash_change = assets[-1]['change']
        residual = None if cash_change is None or flows is None else difference(
            Decimal(cash_change), sum(map(Decimal, flows.values()), Decimal(0)))
    return dict(opening_period=previous, closing_period=end, opening_date=first, closing_date=last, movement_after=movement_from,
        opening_hash=prior.payload_hash if prior else None, assets=assets, cash_movements=flows,
        unexplained_cash_change=residual, totals=totals, liabilities=debts, **reconciliation)
