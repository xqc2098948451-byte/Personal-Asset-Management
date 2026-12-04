"""Owner-scoped daily amounts derived from the current valuation publication."""
from calendar import monthrange
from datetime import date
from decimal import Decimal, DecimalException
import json

from django.db import DatabaseError, connection, transaction

from pam.calculation.context import arithmetic
from pam.calculation.models import CurrentAssessment, ValuationRun
from pam.core.errors import PersistenceError
from pam.core.transactions import run_short_write

from .models import DailyAssetSnapshot


AMOUNTS = ('total_assets', 'net_worth', 'debt_principal', 'equity', 'bond', 'gold', 'cash')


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
