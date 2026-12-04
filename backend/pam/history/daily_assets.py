"""Owner-scoped daily amounts derived from the current valuation publication."""
from calendar import monthrange
from datetime import date
from decimal import Decimal, DecimalException
import json

from django.db import DatabaseError, connection, transaction

from pam.calculation.context import arithmetic
from pam.calculation.models import CalculatedMetric, CurrentAssessment, ValuationRun
from pam.core.errors import PersistenceError
from pam.core.transactions import run_short_write

from .models import DailyAssetSnapshot


AMOUNTS = ('total_assets', 'net_worth', 'debt_principal', 'equity', 'bond', 'gold', 'cash')
METRIC_KEY_TO_FIELD = {
    'allocation.personal_total': 'total_assets',
    'finance.net_assets': 'net_worth',
    'allocation.equity': 'equity',
    'allocation.bond': 'bond',
    'allocation.gold': 'gold',
    'allocation.cash_total': 'cash',
}


def record_published_daily_snapshot(run):
    """Automatically persist a daily snapshot right after a valuation run is published."""
    if run is None or type(run.valuation_date) is not date:
        return
    try:
        rows = CalculatedMetric.objects.filter(
            run_id=run.pk,
            metric_key__in=METRIC_KEY_TO_FIELD.keys(),
        ).values('metric_key', 'state', 'unit', 'value')
        amounts = {field: None for field in METRIC_KEY_TO_FIELD.values()}
        for row in rows:
            if row['state'] == 'EVALUATED' and row['unit'] == 'CNY' and row['value'] is not None:
                amounts[METRIC_KEY_TO_FIELD[row['metric_key']]] = format(Decimal(row['value']), 'f')
        amounts['debt_principal'] = debt_principal(run.owner_id, run.pk, run.valuation_date)
        upsert_daily_snapshot(run.owner_id, run.pk, run.valuation_date, amounts)
    except (DatabaseError, PersistenceError, ValueError, DecimalException, TypeError):
        return


def ensure_daily_snapshots_for_owners(owner_ids):
    """Best-effort daily snapshot sync for active formal owners during scheduled refresh."""
    if not owner_ids:
        return
    try:
        pointers = CurrentAssessment.objects.filter(owner_id__in=owner_ids).select_related('assessment__run')
        for pointer in pointers:
            record_published_daily_snapshot(pointer.assessment.run)
    except (DatabaseError, PersistenceError, ValueError, TypeError):
        return


def debt_principal(owner_id, run_id, business_date):
    if not run_id:
        return None
    try:
        with transaction.atomic():
            compact = ValuationRun.objects.filter(owner_id=owner_id, pk=run_id,
                valuation_date=business_date).values_list('compact_manifest', flat=True).first()
        minor = json.loads(compact).get('financial', {}).get('outstanding_principal_minor') if compact else None
        return format(Decimal(minor).scaleb(-2), 'f') if minor is not None else None
    except (DatabaseError, ValueError, DecimalException, TypeError):
        return None


def upsert_daily_snapshot(owner_id, run_id, business_date, amounts):
    """Keep same-day refreshes ordered by the committed publication pointer."""
    if type(business_date) is not date or not run_id or connection.in_atomic_block:
        return

    rows = DailyAssetSnapshot.objects.filter(owner_id=owner_id, business_date=business_date)

    def save():
        if not CurrentAssessment.objects.filter(owner_id=owner_id, assessment__run_id=run_id,
                assessment__run__valuation_date=business_date).exists():
            return
        if rows.values(*AMOUNTS).first() != amounts:
            DailyAssetSnapshot.objects.update_or_create(owner_id=owner_id, business_date=business_date, defaults=amounts)

    try:
        if rows.values(*AMOUNTS).first() != amounts:
            run_short_write(save, operation='daily_asset_snapshot')
    except (DatabaseError, PersistenceError, ValueError):
        # A disposable read projection must never make the valuation unavailable.
        return


def previous_delta(owner_id, business_date, amounts):
    with transaction.atomic():
        prior = DailyAssetSnapshot.objects.filter(owner_id=owner_id,
            business_date__lt=business_date).order_by('-business_date').values('business_date', *amounts).first()
    if prior is None:
        return None
    with arithmetic():
        return {'business_date': prior['business_date'], **{
            key: None if value is None or prior[key] is None else Decimal(value) - Decimal(prior[key])
            for key, value in amounts.items()
        }}


def daily_series(owner_id, end, *, start=None):
    rows = DailyAssetSnapshot.objects.filter(owner_id=owner_id, business_date__lte=end)
    if start is not None:
        rows = rows.filter(business_date__gte=start)
    try:
        with transaction.atomic():
            return list(rows.order_by('business_date').values('business_date', *AMOUNTS))
    except DatabaseError:
        return []


def period_daily_series(owner_id, start_period, end_period):
    start = date.fromisoformat(start_period + '-01')
    end = date.fromisoformat(end_period + '-01')
    return daily_series(owner_id, end.replace(day=monthrange(end.year, end.month)[1]), start=start)
