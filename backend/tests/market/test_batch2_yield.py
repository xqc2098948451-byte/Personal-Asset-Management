from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from pam.jobs.collection_context import worker_context
from pam.market import yield_runtime
from pam.market.yield_models import YieldBenchmarkSnapshot, YieldCollectionAttempt
from tests.market.test_yield_store import actual_bundle


def test_transient_failure_retries_once_in_later_slot_with_five_new_curves(strategy_disk):
    at = datetime(2026, 11, 3, 10, tzinfo=timezone.utc)
    now, monotonic = at, 1000.0
    metadata, curves = actual_bundle()
    responses = dict([(yield_runtime.METADATA_URL, metadata), *curves])
    calls = []

    def advance(seconds):
        nonlocal now, monotonic
        now += timedelta(seconds=seconds)
        monotonic += seconds

    def transport(url, **kwargs):
        calls.append(url)
        if len(calls) == 2:
            raise yield_runtime.TransportRejected('YIELD_NETWORK_FAILED')
        return responses[url]

    def run(slot):
        with worker_context('yield-curve', slot, slot + timedelta(minutes=15), lambda: None):
            return yield_runtime.run_daily_yield_collection(at=now, guard=lambda: None,
                                                             write_guard=lambda: None, transport=transport)

    with (patch.object(yield_runtime, 'utc_now', side_effect=lambda: now),
          patch.object(yield_runtime, 'monotonic', side_effect=lambda: monotonic),
          patch.object(yield_runtime, 'sleep', side_effect=advance)):
        failed = run(at)
        assert (failed['status'], failed['requests']) == ('FAILED', 2)
        assert not YieldBenchmarkSnapshot.objects.exists()
        assert run(at)['status'] == 'SKIPPED'
        retry_slot = at + timedelta(minutes=30)
        advance((retry_slot - now).total_seconds())
        result = run(retry_slot)
        assert (result['status'], result['requests']) == ('SUCCEEDED', 6)
        assert calls[2:] == list(responses)
        assert run(retry_slot)['status'] == 'SKIPPED'
    assert YieldBenchmarkSnapshot.objects.count() == 1
    assert YieldCollectionAttempt.objects.count() == 1
    assert yield_runtime.retry_receipt(at.date())['result']['status'] == 'SUCCEEDED'
