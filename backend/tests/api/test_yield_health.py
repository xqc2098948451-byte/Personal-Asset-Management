"""Read-only curve health uses durable metadata, never a fresh collection."""
from datetime import date, datetime, timedelta, timezone

from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.market.test_yield_store import actual_bundle

AT = datetime(2026, 11, 3, 10, tzinfo=timezone.utc)


def attempt(day=AT):
    from pam.market.yield_models import YieldCollectionAttempt
    return YieldCollectionAttempt.objects.create(local_date=day.date(), claimed_at=day)


def receipts(row, count=1):
    from pam.market.yield_models import YieldWireReceipt
    from pam.market.yield_store import METADATA_URL
    urls = [METADATA_URL, *(url for url, _ in actual_bundle()[1])]
    for index, url in enumerate(urls[:count]):
        YieldWireReceipt.objects.create(attempt=row, sequence=index + 1, request_url=url,
            claimed_at=row.claimed_at + timedelta(seconds=index * 5))


def success(row):
    from pam.market.yield_models import YieldCollectionResult
    from pam.market.yield_store import publish_bundle
    receipts(row, 6)
    snapshot = publish_bundle(*actual_bundle(), captured_at=row.claimed_at + timedelta(seconds=31))
    YieldCollectionResult.objects.create(attempt=row, status='SUCCEEDED', reason='YIELD_COMPLETE',
        request_count=6, snapshot=snapshot, completed_at=row.claimed_at + timedelta(seconds=32))


def test_no_curve_attempt_stays_unknown_even_if_an_old_bundle_exists(strategy_disk):
    from pam.api.yield_health import read_yield_health
    from pam.market.yield_store import publish_bundle
    publish_bundle(*actual_bundle(), captured_at=AT)
    value = read_yield_health()
    assert value == dict(status='UNKNOWN', reason='YIELD_NOT_COLLECTED', source_key='UDR015_CLOSING_YIELD',
        last_attempt_at=None, last_outcome=None, request_count=None, business_date=None, last_success_at=None)


def test_attempt_without_result_reports_spent_receipts_as_unknown_and_never_retries(strategy_disk, monkeypatch):
    from pam.api.yield_health import read_yield_health
    from pam.market.yield_models import YieldCollectionAttempt, YieldWireReceipt
    row = attempt()
    receipts(row)
    def forbidden(*args, **kwargs):
        raise AssertionError('health must not validate or collect')
    monkeypatch.setattr(YieldCollectionAttempt, 'clean', forbidden)
    monkeypatch.setattr(YieldWireReceipt, 'clean', forbidden)
    with CaptureQueriesContext(connection) as queries:
        value = read_yield_health()
    assert value['status'] == 'UNKNOWN' and value['reason'] == 'YIELD_RESULT_UNVERIFIED'
    assert value['last_attempt_at'] == AT and value['last_outcome'] is None and value['request_count'] == 1
    assert len(queries) <= 4 and all('payload' not in query['sql'] for query in queries)


def test_new_failure_preserves_earlier_success_business_date_and_time(strategy_disk):
    from pam.api.yield_health import read_yield_health
    from pam.market.yield_models import YieldCollectionResult
    original = attempt()
    success(original)
    row = attempt(AT + timedelta(days=1))
    receipts(row)
    YieldCollectionResult.objects.create(attempt=row, status='FAILED', reason='YIELD_COLLECTION_FAILED',
        request_count=1, snapshot=None, completed_at=row.claimed_at + timedelta(seconds=1))
    value = read_yield_health()
    assert value['status'] == 'DEGRADED' and value['last_outcome'] == 'FAILED'
    assert value['business_date'] == date(2026, 11, 2)
    assert value['last_success_at'] == AT + timedelta(seconds=32)
    assert value['last_attempt_at'] == AT + timedelta(days=1)


def test_success_keeps_source_business_date_and_avoids_snapshot_clean_or_payload_read(strategy_disk, monkeypatch):
    from pam.api.yield_health import read_yield_health
    from pam.market.yield_models import YieldBenchmarkSnapshot, YieldCollectionResult
    success(attempt())
    def forbidden(*args, **kwargs):
        raise AssertionError('health must use only retained metadata')
    monkeypatch.setattr(YieldBenchmarkSnapshot, 'clean', forbidden)
    monkeypatch.setattr(YieldCollectionResult, 'clean', forbidden)
    with CaptureQueriesContext(connection) as queries:
        value = read_yield_health()
    assert value['status'] == 'HEALTHY' and value['request_count'] == 6
    assert value['business_date'] == date(2026, 11, 2)
    assert value['last_attempt_at'].date() == date(2026, 11, 3)
    assert len(queries) <= 4 and all('payload' not in query['sql'] for query in queries)
