"""Collector transport is injected, public-only, sequential and finitely bounded."""
from datetime import date, datetime, timezone
import json

from django.db import connection
import pytest

from tests.market.test_yield_store import actual_bundle


AT = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)


class CapturedTransport:
    def __init__(self, metadata=None, fail_at=None):
        original, captures = actual_bundle()
        self.bodies = [original if metadata is None else metadata] + [body for _, body in captures]
        self.calls = []
        self.fail_at = fail_at

    def __call__(self, url, *, method, timeout):
        assert not connection.in_atomic_block
        self.calls.append((url, method, timeout))
        if len(self.calls) == self.fail_at:
            raise TimeoutError("controlled external failure")
        return self.bodies[len(self.calls) - 1]


def test_before_1715_shanghai_has_no_requests_or_publication(strategy_disk):
    from pam.market.yield_collector import collect_benchmark
    from pam.market.models import YieldBenchmarkSnapshot
    transport = CapturedTransport()
    result = collect_benchmark(transport, at=AT.replace(hour=9, minute=14))
    assert result == {"status": "SKIPPED", "reason": "YIELD_BEFORE_CLOSE_WINDOW", "requests": 0}
    assert transport.calls == [] and YieldBenchmarkSnapshot.objects.count() == 0


def test_six_exact_public_posts_publish_complete_bundle_once_per_capture_day(strategy_disk):
    from pam.market.yield_collector import collect_benchmark
    from pam.market.yield_store import METADATA_URL
    from pam.market.models import YieldBenchmarkSnapshot
    transport = CapturedTransport()
    result = collect_benchmark(transport, at=AT, clock=lambda: AT)
    assert result["status"] == "PUBLISHED" and result["requests"] == 6
    assert result["business_date"] == "2026-11-02"
    assert transport.calls[0] == (METADATA_URL, "POST", 25)
    expected_urls = [url for url, _ in actual_bundle()[1]]
    assert [url for url, _, _ in transport.calls[1:]] == expected_urls
    assert all(method == "POST" and timeout == 25 for _, method, timeout in transport.calls)
    assert YieldBenchmarkSnapshot.objects.count() == 1
    again = collect_benchmark(transport, at=AT.replace(hour=11))
    assert again == {"status": "SKIPPED", "reason": "YIELD_CAPTURE_DAY_ALREADY_SUCCEEDED", "requests": 0}
    assert len(transport.calls) == 6


def test_existing_business_date_uses_only_metadata_check_on_next_day(strategy_disk):
    from pam.market.yield_collector import collect_benchmark
    from pam.market.yield_store import publish_bundle
    publish_bundle(*actual_bundle(), captured_at=AT)
    transport = CapturedTransport()
    result = collect_benchmark(transport, at=AT.replace(day=4))
    assert result["reason"] == "YIELD_BUSINESS_DATE_ALREADY_PRESENT" and result["requests"] == 1
    assert len(transport.calls) == 1


def test_failed_fifth_curve_does_not_publish_partial_bundle_or_retry(strategy_disk):
    from pam.market.yield_collector import collect_benchmark
    from pam.market.models import YieldBenchmarkSnapshot
    transport = CapturedTransport(fail_at=6)
    with pytest.raises(TimeoutError):
        collect_benchmark(transport, at=AT)
    assert len(transport.calls) == 6
    assert YieldBenchmarkSnapshot.objects.count() == 0


def test_future_or_missing_official_date_stops_before_curve_requests(strategy_disk):
    from pam.market.yield_collector import collect_benchmark
    payload = json.loads(actual_bundle()[0])
    payload["data"]["interestRateDateCN"] = "2026-11-04"
    payload["data"]["interestRateDateEN"] = "04 Nov 2026"
    transport = CapturedTransport(metadata=json.dumps(payload).encode())
    with pytest.raises(ValueError, match="DATE"):
        collect_benchmark(transport, at=AT)
    assert len(transport.calls) == 1


def test_revoked_guard_stops_before_network(strategy_disk):
    from pam.market.yield_collector import collect_benchmark
    transport = CapturedTransport()
    def denied():
        raise ValueError("YIELD_RUNTIME_SCOPE_NOT_AUTHORIZED")
    with pytest.raises(ValueError, match="NOT_AUTHORIZED"):
        collect_benchmark(transport, at=AT, guard=denied)
    assert transport.calls == []
