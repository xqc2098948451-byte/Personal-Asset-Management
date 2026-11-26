"""Read source receipts from the formal application database."""
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db.models import F, FilteredRelation, Q, Subquery

from pam.authentication import managed_accounts
from pam.core.values import require_utc

from .formal_collection_window import PAUSED_REASON, slot_allowed
from .intraday_reference_contracts import SINA_INDEX, bucket, feed_catalog, is_sina_index, session
from .intraday_reference_models import IntradayReferenceAttempt


def read_formal_reference_lanes(*, at):
    """Only an actual attempt connects a lane. Schedule admission is separate."""
    if not managed_accounts.enabled() or settings.ENVIRONMENT != 'formal':
        raise ValueError('FORMAL_REFERENCE_MODE_REQUIRED')
    require_utc(at)

    keys = tuple(feed['key'] for feed in feed_catalog())
    attempts = IntradayReferenceAttempt.objects.filter(claimed_at__lte=at)
    # One bounded lookup on each feed's (feed_key, slot_at) index, even as the
    # receipt history grows. Fetch the terminal rows in the same statement.
    latest = [Subquery(attempts.filter(feed_key=key).order_by('-slot_at').values('pk')[:1]) for key in keys]
    receipts = attempts.filter(pk__in=latest).annotate(
        terminal=FilteredRelation('intradayreferenceresult', condition=Q(intradayreferenceresult__completed_at__lte=at)),
    ).values('feed_key', 'slot_at', 'request_url', checked_at=F('terminal__completed_at'), result=F('terminal__status'),
             reason=F('terminal__reason'), business_date=F('terminal__snapshot__payload__parsed__source_date'))

    by_feed = {}
    for receipt in receipts:
        status, reason = receipt['result'], receipt['reason']
        if status == 'SUCCEEDED':
            status = 'UNCHANGED' if reason == 'INTRADAY_UNCHANGED' else 'CHANGED'
            reason = None
        elif status is None:
            status, reason = 'UNKNOWN', 'INTRADAY_ATTEMPT_INCOMPLETE'
        key = receipt['feed_key']
        by_feed[key] = dict(lane=key, status=status, reason=reason, scheduled_slot=receipt['slot_at'],
                            checked_at=receipt['checked_at'], business_date=receipt['business_date'], next_slot=None)
        if key in SINA_INDEX:
            by_feed[key]['source_label'] = '新浪财经' if is_sina_index(key, receipt['request_url']) else '东方财富'
    return [by_feed[key] for key in keys if key in by_feed]


def scheduled_reference_lanes(receipts, *, at, active_from):
    """Bind existing receipts to the active schedule and detect an overdue open slot."""
    current = {row['lane']: row for row in receipts if row['scheduled_slot'] >= active_from}
    slot = bucket(at)
    configured_root = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None)
    paused = not slot_allowed(Path(configured_root) if configured_root else None, slot)
    rows = []
    for feed in feed_catalog():
        key = feed['key']
        row = current.get(key)
        if row is None or key in SINA_INDEX and row.get('source_label') != '新浪财经':
            row = dict(lane=key, status='PENDING', reason='FORMAL_REFERENCE_FIRST_RECEIPT_PENDING',
                       scheduled_slot=None, checked_at=None, business_date=None, next_slot=None)
            if key in SINA_INDEX:
                row['source_label'] = '新浪财经'
        if paused and row['status'] == 'PENDING':
            row = {**row, 'reason': PAUSED_REASON}
        if (not paused and slot >= active_from and at >= slot + timedelta(minutes=3) and row['scheduled_slot'] != slot
                and session(key, slot + timedelta(seconds=5)) is not None):
            row = {**row, 'status': 'UNKNOWN', 'reason': 'FORMAL_REFERENCE_DUE_RECEIPT_MISSING'}
        rows.append(row)
    return rows
