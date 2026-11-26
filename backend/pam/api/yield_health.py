"""Read retained curve collection evidence without fetching or reparsing source bodies."""
from datetime import date
import re

from django.db import DatabaseError
from django.db.models import F, Subquery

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
    from pam.market.yield_runtime import latest_retry_success, retry_receipt
    from pam.market.yield_store import curve_capture_value
    attempt = (YieldCollectionAttempt.objects.filter(source_key=SOURCE_KEY)
        .annotate(curve_capture=Subquery(curve_capture_value()[:1]))
        .order_by('-claimed_at', '-id').values('id', 'claimed_at', 'local_date', 'request_budget', 'curve_capture').first())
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
    retry_success = latest_retry_success()
    if retry_success and (success is None or retry_success['completed_at'] > success['completed_at']):
        success = dict(completed_at=retry_success['completed_at'], snapshot__business_date=retry_success['business_date'])
    retry = retry_receipt(attempt['local_date'])
    if retry is not None:
        attempt.update(id=retry['id'], claimed_at=retry['claimed_at'])
        sequences = range(1, retry['request_count'] + 1)
        result = retry['result']
        if result is not None:
            result = dict(result, snapshot__business_date=result['business_date'])
    value = dict(status='UNKNOWN', reason='YIELD_RESULT_UNVERIFIED', source_key=SOURCE_KEY,
        last_attempt_at=attempt['claimed_at'], last_outcome=None, request_count=len(sequences),
        business_date=success['snapshot__business_date'] if success else None,
        last_success_at=success['completed_at'] if success else None)
    capture = _read_capture(attempt)
    if capture is not None:
        value['latest_capture'] = capture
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


def _read_capture(attempt):
    from pam.market.weighted_yield import CURVE_WEIGHTS, TENOR_WEIGHTS, _NUMBER
    stored = attempt['curve_capture']
    if not isinstance(stored, dict) or stored.get('attempt_id') != str(attempt['id']):
        return None
    try:
        day = date.fromisoformat(stored['business_date'])
        curves = stored['curves']
        if day > attempt['local_date'] or not isinstance(curves, dict):
            return None
        retained = []
        for code, _ in CURVE_WEIGHTS:
            if code not in curves:
                continue
            curve = curves[code]
            if curve.get('failure') == 'YIELD_CURVE_RESPONSE_INVALID':
                retained.append(dict(curve_id=code, failure=curve['failure'], tenors=[]))
                continue
            tenors = []
            for months, _ in TENOR_WEIGHTS:
                point = curve['points'].get(str(months))
                reason = curve['issues'].get(str(months))
                if isinstance(point, str) and _NUMBER.fullmatch(point) and reason is None:
                    tenors.append(dict(months=months, source_percent=point, reason=None))
                elif point is None and reason in ('YIELD_TENOR_MISSING', 'YIELD_TENOR_DUPLICATE',
                        'YIELD_TENOR_AXIS_INVALID', 'YIELD_TENOR_VALUE_INVALID'):
                    tenors.append(dict(months=months, source_percent=None, reason=reason))
                else:
                    return None
            retained.append(dict(curve_id=code, failure=None, tenors=tenors))
        if not retained:
            return None
        return dict(business_date=day, curves=retained,
                    retained_count=sum(t['source_percent'] is not None for c in retained for t in c['tenors']),
                    expected_count=len(CURVE_WEIGHTS) * len(TENOR_WEIGHTS))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
