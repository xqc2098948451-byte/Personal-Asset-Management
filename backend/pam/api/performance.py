"""Materialize inside owner_get's single read_transaction, also for export."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

from pam.accounts.models import CashflowEvent
from pam.calculation.performance import WINDOWS, calculate_performance, window_start
from pam.history.models import DailyAssetSnapshot
from .common import AssetReadError, CurrentAssetReadContext, owner_get
from .metrics import ASSET_READ_SCHEMA_VERSION, metric_dto, public_value

EXTERNAL = {'SALARY': 1, 'INCOME': 1, 'EXPENSE': -1}


def _amount(raw):
    try:
        return Decimal(raw) if raw is not None else None
    except InvalidOperation:
        return None


def performance_body(owner_id, window):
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

    flows = defaultdict(int)
    if len(points) > 1:
        events = CashflowEvent.objects.filter(owner_id=owner_id, kind__in=tuple(EXTERNAL),
            as_of_date__gt=min(points), as_of_date__lte=end)
        for day, kind, amount in events.values_list('as_of_date', 'kind', 'amount_minor'):
            flows[day] += EXTERNAL[kind] * amount
    data = calculate_performance(list(points.items()), {d: Decimal(v).scaleb(-2) for d, v in flows.items()})
    data['window'] = window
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
    return performance_body(owner_id, query.get('window', 'ALL'))
