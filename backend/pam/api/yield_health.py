"""Read retained curve collection metadata without parsing payloads or collecting."""
from datetime import date
import re

from django.db import DatabaseError
from django.db.models import F

SOURCE_KEY = 'UDR015_CLOSING_YIELD'


def _unknown(reason):
    return dict(status='UNKNOWN', reason=reason, source_key=SOURCE_KEY,
        last_attempt_at=None, last_outcome=None, request_count=None,
        business_date=None, last_success_at=None)


def read_yield_health():
    """Independent evidence; never changes SOURCE03 admission or SOURCE06 results."""
    try:
        return _read()
    except (DatabaseError, ValueError, TypeError, KeyError):
        # A missing migration or unreadable metadata cannot hide other sources.
        return _unknown('YIELD_HEALTH_METADATA_UNVERIFIED')


def _read():
    from pam.market.yield_models import YieldCollectionAttempt, YieldCollectionResult, YieldWireReceipt
    attempt = (YieldCollectionAttempt.objects.filter(source_key=SOURCE_KEY)
        .order_by('-claimed_at', '-id').values('id', 'claimed_at', 'local_date', 'request_budget').first())
    if attempt is None:
        return _unknown('YIELD_NOT_COLLECTED')
    sequences = list(YieldWireReceipt.objects.filter(attempt_id=attempt['id']).order_by('sequence')
        .values_list('sequence', flat=True)[:7])
    if attempt['request_budget'] != 6 or len(sequences) > 6 or sequences != list(range(1, len(sequences) + 1)):
        raise ValueError('Invalid bounded request metadata.')
    result = YieldCollectionResult.objects.filter(attempt_id=attempt['id']).values(
        'status', 'reason', 'request_count', 'completed_at', 'snapshot__business_date').first()
    success = (YieldCollectionResult.objects.filter(attempt__source_key=SOURCE_KEY, status='SUCCEEDED',
        snapshot__isnull=False, completed_at__gte=F('attempt__claimed_at'),
        snapshot__business_date__lte=F('attempt__local_date'))
        .order_by('-completed_at', '-id').values('completed_at', 'snapshot__business_date').first())
    value = dict(status='UNKNOWN', reason='YIELD_RESULT_UNVERIFIED', source_key=SOURCE_KEY,
        last_attempt_at=attempt['claimed_at'], last_outcome=None, request_count=len(sequences),
        business_date=success['snapshot__business_date'] if success else None,
        last_success_at=success['completed_at'] if success else None)
    if result is None:
        return value
    if (result['status'] not in ('SUCCEEDED', 'FAILED', 'SKIPPED')
            or not isinstance(result['reason'], str) or not re.fullmatch(r'YIELD_[A-Z0-9_]{1,58}', result['reason'])
            or result['request_count'] != len(sequences) or result['completed_at'] < attempt['claimed_at']):
        raise ValueError('Unverified result metadata.')
    value.update(last_outcome=result['status'], reason=result['reason'])
    if result['status'] == 'FAILED':
        value['status'] = 'DEGRADED'
    elif result['status'] == 'SUCCEEDED':
        business_date = result['snapshot__business_date']
        if type(business_date) is not date or business_date > attempt['local_date'] or len(sequences) != 6:
            raise ValueError('Successful result needs a dated complete request receipt.')
        value.update(status='HEALTHY', business_date=business_date, last_success_at=result['completed_at'])
    return value
