"""Materialize inside owner_get's single read_transaction, also for export."""
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from pam.accounts.cashflow_settlement import SALARY_INCLUDED_LABEL
from pam.accounts.models import CashflowEvent, FinancialStateRevision
from pam.calculation.performance import WINDOWS, calculate_performance, window_start
from pam.history.models import DailyAssetSnapshot
from pam.market.daily_reference_contracts import feed_catalog
from pam.market.daily_reference_models import DailyReferenceSnapshot
from .common import AssetReadError, CurrentAssetReadContext, owner_get
from .metrics import ASSET_READ_SCHEMA_VERSION, metric_dto, public_value

EXTERNAL = {'SALARY': 1, 'INCOME': 1, 'EXPENSE': -1}


def _amount(raw):
    try:
        return Decimal(raw) if raw is not None else None
    except InvalidOperation:
        return None


# Cash-book movements include internal trades, which are never external performance flows.
BOOK = {**EXTERNAL, 'INVESTMENT_SELL': 1, 'BOND_COUPON': 1, 'BOND_REDEMPTION': 1,
        'INVESTMENT_BUY': -1, 'SIMULATED_INVESTMENT': -1, 'CANCEL_SIMULATION': 1}


def _cash_changes(owner_id, start, end, ctx):
    events = CashflowEvent.objects.filter(owner_id=owner_id, as_of_date__lte=end)
    states = FinancialStateRevision.objects.filter(owner_id=owner_id)
    if ctx:
        cutoff = ctx.valuation_at or datetime.fromisoformat(ctx.calculated_at)
        if cutoff.tzinfo is None:
            cutoff = cutoff.replace(tzinfo=timezone.utc)
        cutoff = cutoff.astimezone(timezone.utc)
        events = events.filter(created_at__lte=cutoff)
        states = states.filter(created_at__lte=cutoff)
    # Include prior evidence for opening balances, same-month salaries and cumulative payments.
    rows = list(events.order_by('published_generation').values_list(
        'id', 'published_generation', 'as_of_date', 'kind', 'amount_minor', 'label'))
    revisions = dict(states.filter(published_generation__in=events.filter(
        kind__in=['BASELINE', 'BALANCE_CHECK']).values('published_generation')
    ).values_list('published_generation', 'payload'))
    salaries = {day.strftime('%Y-%m') for _, _, day, kind, _, _ in rows if kind == 'SALARY'}
    flows = defaultdict(int)
    paid = {}
    expenses = {}
    balance = None
    residual = 0
    unknown = False
    for identity, generation, day, kind, amount, label in rows:
        if kind == 'EXPENSE':
            expenses[str(identity)] = (generation, amount)
        if kind not in ('BASELINE', 'BALANCE_CHECK'):
            if day > start and kind in EXTERNAL:
                flows[day] += EXTERNAL[kind] * amount
            if balance is not None:
                balance += BOOK.get(kind, 0) * amount
            continue

        state = revisions.get(generation, {})
        month = day.strftime('%Y-%m')
        adjustment = 0
        if label == SALARY_INCLUDED_LABEL and month not in salaries:
            if (state.get('salary_in_balance') is True and state.get('salary_balance_month', month) == month
                    and state.get('salary_minor') is not None):
                adjustment += state['salary_minor']
            salaries.add(month)
        for item in state.get('expense_budget', {}).get('items', []):
            if item.get('calibration_event_id') != str(identity):
                continue
            key = (item['id'], item.get('paid_period') or month)
            previous, cutoff_generation = paid.get(key, (0, 0))
            # A calibration replaces the cumulative paid total, including linked EXPENSE receipts.
            receipts = (expenses.get(i, (0, 0)) for i in item.get('expense_event_ids', []))
            previous += sum(value for gen, value in receipts if gen > cutoff_generation)
            calibrated = item['calibrated_paid_minor']
            adjustment -= calibrated - previous
            paid[key] = (calibrated, generation)
        if day > start:
            flows[day] += adjustment
            if balance is None:
                unknown = True
            else:
                residual += amount - balance - adjustment
        balance = amount
    return flows, None if unknown or balance is None else Decimal(residual).scaleb(-2)


def _benchmarks(curve):
    if len(curve) < 2:
        return []
    dates = {point['date'] for point in curve}
    feeds = {item['key']: item for item in feed_catalog()
             if item['enabled'] and item['group'] == 'equity' and item['unit'] == 'POINTS'}
    rows = DailyReferenceSnapshot.objects.filter(
        feed_key__in=feeds, business_date__range=(min(dates), max(dates))
    ).order_by('business_date').values_list('feed_key', 'business_date', 'payload__parsed')
    series = defaultdict(list)
    for key, day, parsed in rows:
        if day not in dates or not isinstance(parsed, dict):
            continue
        if (parsed.get('variant') != 'PRICE' or parsed.get('currency') != feeds[key]['currency']
                or parsed.get('business_date') != day.isoformat() or parsed.get('feed_key') != key
                or not isinstance(parsed.get('close'), str)):
            continue
        close = _amount(parsed['close'])
        if close is not None and close.is_finite() and close > 0:
            series[key].append((day, close))
    return [dict(name=feeds[key]['name'], currency=feeds[key]['currency'], price_only=True,
                 curve=[dict(date=day, rate=close / values[0][1] - 1) for day, close in values])
            for key in feeds if len(values := series[key]) >= 2]


def performance_body(owner_id, window, *, include_benchmarks=False):
    if window not in WINDOWS:
        raise AssetReadError('INVALID_REQUEST')
    try:
        ctx = CurrentAssetReadContext.load(owner_id)
    except AssetReadError as exc:
        if exc.code != 'CURRENT_ASSESSMENT_UNAVAILABLE':
            raise
        ctx = None
    history = DailyAssetSnapshot.objects.filter(owner_id=owner_id).order_by('business_date')
    last = history.values_list('business_date', flat=True).last()
    current = date.fromisoformat(ctx.valuation_date) if ctx else None
    end = max(filter(None, (current, last)), default=None)
    points = {}
    if end:
        rows = history.filter(business_date__gte=window_start(end, window))
        points = {d: _amount(v) for d, v in rows.values_list('business_date', 'total_assets')}
    if ctx and current == end:
        row = ctx.metrics.get('allocation.personal_total') or {}
        valid = row.get('state') == 'EVALUATED' and row.get('unit') == 'CNY'
        points[current] = _amount(row['value']) if valid else None

    flows, residual = {}, None
    if len(points) > 1:
        flows, residual = _cash_changes(owner_id, min(points), end, ctx if current == end else None)
    data = calculate_performance(list(points.items()), {d: Decimal(v).scaleb(-2) for d, v in flows.items()})
    data.update(window=window, unattributed_cash_change=residual)
    if include_benchmarks:
        data['benchmarks'] = _benchmarks(data['curve'])
    mwr_reason = data.pop('mwr_reason')
    for key in ('twr', 'annualized_mwr', 'max_drawdown'):
        reason = mwr_reason if key == 'annualized_mwr' else data['not_evaluated_reason']
        data[key] = metric_dto(dict(metric_key='performance.' + key, unit='RATIO', value=data[key],
            state='NOT_EVALUATED' if reason else 'EVALUATED', as_of_date=data['end_date'],
            input_dates=[], provenance=[], not_evaluated_reason=reason))
    if ctx and current == end:
        return ctx.envelope(data)
    # Historical-only series has no corresponding publication identity.
    return public_value(dict(schema_version=ASSET_READ_SCHEMA_VERSION, data=data, run_id=None,
        strategy_version_id=None, data_generation=None, calculated_at=None, valuation_date=end, input_dates=[]))


@owner_get(selectors=('window',))
def performance(owner_id, query):
    return performance_body(owner_id, query.get('window', 'ALL'), include_benchmarks=True)
