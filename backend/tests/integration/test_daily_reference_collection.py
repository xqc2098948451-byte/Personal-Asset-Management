from datetime import datetime, timedelta, timezone
from django.db import connection
import pytest
from pam.market import daily_reference_runtime as runtime, daily_reference_scope as scope
from pam.market.daily_reference_models import DailyReferenceAttempt, DailyReferenceSnapshot, DailyReferenceResult
from pam.market.daily_reference_store import read_daily_references
from tests.unit.test_daily_reference_parsers import fred, sge

AT = datetime(2026, 11, 4, 10, tzinfo=timezone.utc)


@pytest.fixture
def active(strategy_disk, monkeypatch):
    from pam.jobs.models import SystemSetting
    monkeypatch.setattr(scope, "_sealed", None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY, version=1, value=scope.expected_manifest())
    clock = [AT, 1000.]
    monkeypatch.setattr(runtime, "utc_now", lambda: clock[0])
    monkeypatch.setattr(runtime, "monotonic", lambda: clock[1])
    def advance(seconds):
        clock[0] += timedelta(seconds=seconds)
        clock[1] += seconds
    monkeypatch.setattr(runtime, "sleep", advance)
    return clock, advance


def transport(clock, *, fail=None, day="2026-11-04", changed=False):
    calls = []
    def fetch(key, url):
        assert not connection.in_atomic_block
        assert DailyReferenceAttempt.objects.filter(feed_key=key).exists()
        calls.append((key, url, clock[0]))
        if key == fail:
            raise OSError("secret upstream error")
        body = sge(day=day) if key == "SGE_AU9999" else fred(series=key,
            values=[("2026-11-03", "12" if changed else "10"), ("2026-11-02", "9")])
        return dict(status=200, body=body, mime="text/html; charset=UTF-8", feedback=())
    fetch.calls = calls
    return fetch


def run(fetch, **kwargs):
    return runtime.run_daily_references(at=runtime.utc_now(), guard=lambda: None,
        write_guard=lambda: None, transport=fetch, **kwargs)


def test_three_durable_independent_feeds_and_daily_dedup(active):
    clock, _ = active
    fetch = transport(clock)
    result = run(fetch)
    assert result["requests"] == 3
    assert DailyReferenceSnapshot.objects.count() == 3
    assert (fetch.calls[1][2] - fetch.calls[0][2]).total_seconds() >= 5
    assert run(fetch)["requests"] == 0
    data = read_daily_references(at=clock[0])
    assert [r["status"] for r in data["items"]] == ["AVAILABLE"] * 3 + ["AWAITING_ACCESS"]
    assert data["items"][-1]["close"] is None and data["items"][-1]["request_count"] == 0


def test_failure_retry_hour_and_daily_cap_persist(active):
    clock, advance = active
    fetch = transport(clock, fail="SP500")
    assert run(fetch)["requests"] == 3
    assert DailyReferenceSnapshot.objects.count() == 2
    assert "secret" not in str(read_daily_references(at=clock[0]))
    assert run(fetch)["requests"] == 0
    advance(3601)
    assert run(fetch)["requests"] == 1
    advance(3590)
    assert run(fetch)["requests"] == 0
    assert DailyReferenceAttempt.objects.filter(feed_key="SP500").count() == 2


def test_stale_source_keeps_real_date_and_conflict_preserves_first(active):
    clock, advance = active
    run(transport(clock, day="2026-11-04"))
    advance(86400)
    changed = transport(clock, day="2026-11-05", changed=True)
    run(changed)
    data = read_daily_references(at=clock[0])
    item = data["items"][0]
    assert item["close"] == "10" and item["business_date"] == "2026-11-03"
    assert item["status"] == "STALE" and item["issue"] == "REFERENCE_SAME_DAY_CONFLICT"


def test_scope_disabled_no_writes_or_wire(strategy_disk, monkeypatch):
    monkeypatch.setattr(scope, "_sealed", None)
    assert run(lambda *a: pytest.fail("no wire"))["requests"] == 0
    assert DailyReferenceAttempt.objects.count() == 0


def test_guard_revoked_after_http_does_not_publish(active):
    clock, _ = active
    revoked = [False]
    fetch = transport(clock)
    def wire(key, url):
        body = fetch(key, url)
        revoked[0] = True
        return body
    def guard():
        if revoked[0]:
            raise ValueError("lease revoked")
    with pytest.raises(ValueError, match="lease revoked"):
        runtime.run_daily_references(at=clock[0], guard=guard, write_guard=guard, transport=wire)
    assert DailyReferenceAttempt.objects.count() == 1
    assert DailyReferenceSnapshot.objects.count() == DailyReferenceResult.objects.count() == 0


@pytest.mark.parametrize("response", [dict(status=302,body=b"",mime="text/html",feedback=()),
    dict(status=200,body=b"x"*(2*1024*1024+1),mime="text/html",feedback=()),
    dict(status=200,body=b"<table>",mime="text/html",feedback=()),
    dict(status=200,body=fred(),mime="application/json",feedback=())])
def test_invalid_wire_does_not_publish(active, response):
    result = run(lambda *a: response)
    assert result["requests"] == 3 and DailyReferenceSnapshot.objects.count() == 0


def test_retry_after_blocks_both_fred_series(active):
    clock, advance = active
    calls=[]
    def limited(key,url):
        calls.append(key)
        return dict(status=429,body=b"",mime="text/html",feedback=("7200",))
    run(limited)
    assert calls == ["SP500", "SGE_AU9999"]
    advance(3601)
    run(limited)
    assert len(calls) == 2


def test_unknown_attempt_and_rollback_clock_are_not_free_retry(active):
    clock, advance = active
    def interrupted(*args):
        raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        run(interrupted)
    assert DailyReferenceAttempt.objects.count() == 1
    clock[0] -= timedelta(seconds=1)
    with pytest.raises(ValueError, match="CLOCK"):
        run(transport(clock))
    assert DailyReferenceAttempt.objects.count() == 1


def test_default_tls_wire_is_exact_get_and_ignores_proxy(active, monkeypatch):
    from tests.market.test_yield_runtime import TLS
    tls = TLS(body=fred())
    tls.response = tls.response.replace(b"Content-Type: application/json", b"Content-Type: text/html")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setattr(runtime, "_resolve_public", lambda *a: "93.184.216.34")
    monkeypatch.setattr(runtime, "_connect_tls", lambda *a: tls)
    fetch = runtime.BoundedReferenceTransport(guard=lambda: None)
    result = fetch("SP500", "https://fred.stlouisfed.org/series/SP500")
    assert result["status"] == 200 and result["body"] == fred() and tls.closed
    assert tls.sent[0].startswith(b"GET /series/SP500 HTTP/1.1\r\n")
    assert b"Cookie:" not in tls.sent[0] and b"Authorization:" not in tls.sent[0]
    with pytest.raises(ValueError, match="REQUEST_REJECTED"):
        fetch("SP500", "https://fred.stlouisfed.org/series/SP500?extra=1")


def test_raw_sql_cannot_modify_or_exceed_daily_cap(active):
    from django.db import DatabaseError
    clock, advance = active
    run(transport(clock, fail="SP500"))
    with connection.cursor() as cursor:
        with pytest.raises(DatabaseError, match="IMMUTABLE"):
            cursor.execute("UPDATE market_dailyreferenceattempt SET sequence=2")
        with pytest.raises(DatabaseError, match="IMMUTABLE"):
            cursor.execute("DELETE FROM market_dailyreferencesnapshot")
        with pytest.raises(DatabaseError, match="INVALID_DAILY_REFERENCE_ATTEMPT"):
            cursor.execute("INSERT INTO market_dailyreferenceattempt SELECT '11111111111111111111111111111111',feed_key,local_date,3,host,request_url,requested_date,claimed_at,initial FROM market_dailyreferenceattempt LIMIT 1")


def test_display_health_does_not_claim_full_source03_or_lbma(active):
    from pam.api.daily_reference_health import reference_health
    clock, _ = active
    run(transport(clock))
    health = reference_health(at=clock[0])
    assert health["status"] == "PARTIAL"
    assert health["reason"] == "REFERENCE_DISPLAY_ONLY_LBMA_PENDING"
    assert health["scope"] == "DAILY_CLOSE_DISPLAY_ONLY" and health["expected_count"] == 3
    assert health["publication_count"] == 3


def test_broken_fred_html_does_not_abort_other_sources(active):
    clock, _ = active
    normal = transport(clock)
    def broken(key,url):
        if key == 'SP500':
            return dict(status=200,body=b'<table><tr><td>x</tr></td></table>',mime='text/html',feedback=())
        return normal(key,url)
    assert run(broken)['requests'] == 3
    assert DailyReferenceResult.objects.get(attempt__feed_key='SP500').reason == 'REFERENCE_PARSE_FAILED'
    assert DailyReferenceSnapshot.objects.count() == 2


def test_reviewed_one_time_initial_capture_after_regular_window_is_prepaid_once(active):
    clock, advance = active
    advance(3 * 3600)  # 21:00 Shanghai; regular callbacks still skip.
    fetch = transport(clock)
    assert run(fetch)['requests'] == 0
    assert run(fetch, initial=True)['requests'] == 3
    assert run(fetch, initial=True)['requests'] == 0
    assert DailyReferenceAttempt.objects.filter(initial=True).count() == 3
