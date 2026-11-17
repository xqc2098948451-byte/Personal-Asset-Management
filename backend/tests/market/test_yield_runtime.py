"""No real network: real h11 framing and durable daily accounting over fake IO."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

from django.db import connection
import pytest

from tests.market.test_yield_store import actual_bundle


AT = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self, now=AT):
        self.now, self.mono = now, 1000.0

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)
        self.mono += seconds


class TLS:
    def __init__(self, body=b"{}", status=b"200 OK", headers=b"", close_error=False):
        self.response = (b"HTTP/1.1 " + status + b"\r\nContent-Type: application/json;charset=UTF-8\r\n"
                         + b"Content-Length: " + str(len(body)).encode() + b"\r\n" + headers + b"\r\n" + body)
        self.sent, self.closed, self.timeouts, self.close_error = [], False, [], close_error

    def sendall(self, wire):
        assert not connection.in_atomic_block
        self.sent.append(wire)

    def recv(self, size):
        block, self.response = self.response[:size], self.response[size:]
        return block

    def settimeout(self, timeout):
        self.timeouts.append(timeout)

    def close(self):
        if self.close_error:
            raise OSError("synthetic close uncertainty")
        self.closed = True


@pytest.fixture
def runtime(monkeypatch):
    from pam.market import yield_runtime
    clock = Clock()
    monkeypatch.setattr(yield_runtime, "utc_now", lambda: clock.now)
    monkeypatch.setattr(yield_runtime, "monotonic", lambda: clock.mono)
    monkeypatch.setattr(yield_runtime, "sleep", clock.advance)
    return yield_runtime, clock


def fake_wire(runtime, monkeypatch, tls):
    module, clock = runtime
    selected = []
    def resolve(profile, deadline, sample):
        selected.append((profile.host, profile.port, deadline - sample().mono))
        return "93.184.216.34"
    monkeypatch.setattr(module, "_resolve_public", resolve)
    monkeypatch.setattr(module, "_connect_tls", lambda *args: tls)
    return module.BoundedYieldTransport(guard=lambda: None), selected


def test_import_does_not_start_a_job_or_network(monkeypatch):
    import importlib
    from pam.market import official_network
    def forbidden(*args, **kwargs):
        raise AssertionError("import must remain offline")
    original = official_network._resolve_public
    monkeypatch.setattr(official_network, "_resolve_public", forbidden)
    module = importlib.import_module("pam.market.yield_runtime")
    module._resolve_public = original


def test_default_transport_uses_exact_anonymous_post_and_fixed_tls_host(runtime, monkeypatch):
    from pam.market.yield_store import METADATA_URL
    tls = TLS()
    transport, selected = fake_wire(runtime, monkeypatch, tls)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    assert transport(METADATA_URL, method="POST", timeout=25) == b"{}"
    assert selected == [("www.chinamoney.com.cn", 443, 25)]
    assert len(tls.sent) == 1 and tls.closed
    wire = tls.sent[0]
    assert wire.startswith(b"POST /ags/ms/cm-u-bk-currency/ClsYldCurvCurvData HTTP/1.1\r\n")
    assert b"Host: www.chinamoney.com.cn\r\n" in wire
    assert b"Content-Length: 0\r\n" in wire
    assert b"Authorization:" not in wire and b"Cookie:" not in wire and b"Proxy-Authorization:" not in wire
    assert all(0 < timeout <= 25 for timeout in tls.timeouts)


@pytest.mark.parametrize("url", [
    "https://example.com/ags/ms/cm-u-bk-currency/ClsYldCurvCurvData",
    "http://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvCurvData",
    "https://user:pass@www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvCurvData",
    "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvCurvGO",
    "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvCurvData?extra=1",
])
def test_unapproved_url_never_resolves_or_sends(runtime, monkeypatch, url):
    tls = TLS()
    transport, selected = fake_wire(runtime, monkeypatch, tls)
    with pytest.raises(ValueError, match="YIELD_"):
        transport(url, method="POST", timeout=25)
    assert selected == [] and tls.sent == []


@pytest.mark.parametrize("status,headers", [
    (b"302 Found", b"Location: https://example.com/\r\n"),
    (b"429 Too Many Requests", b"Retry-After: 60\r\n"),
    (b"200 OK", b"Content-Encoding: gzip\r\n"),
    (b"200 OK", b"Retry-After: 60\r\n"),
])
def test_redirect_encoding_and_retry_feedback_stop_without_second_request(runtime, monkeypatch, status, headers):
    from pam.market.yield_store import METADATA_URL
    tls = TLS(status=status, headers=headers)
    transport, _ = fake_wire(runtime, monkeypatch, tls)
    with pytest.raises(Exception, match="YIELD_"):
        transport(METADATA_URL, method="POST", timeout=25)
    assert len(tls.sent) == 1 and tls.closed


def test_oversized_body_and_unknown_socket_close_are_rejected(runtime, monkeypatch):
    from pam.market.yield_store import METADATA_URL
    tls = TLS(body=b" " * (1024 * 1024 + 1))
    transport, _ = fake_wire(runtime, monkeypatch, tls)
    with pytest.raises(Exception, match="YIELD_"):
        transport(METADATA_URL, method="POST", timeout=25)
    assert tls.closed
    tls = TLS(close_error=True)
    transport, _ = fake_wire(runtime, monkeypatch, tls)
    with pytest.raises(Exception, match="YIELD_CLOSE_UNKNOWN"):
        transport(METADATA_URL, method="POST", timeout=25)


class Captures:
    def __init__(self, clock, fail_at=None):
        metadata, curves = actual_bundle()
        self.responses = [metadata, *(body for _, body in curves)]
        self.calls, self.clock, self.fail_at = [], clock, fail_at

    def __call__(self, url, *, method, timeout):
        from pam.market.yield_models import YieldCollectionAttempt, YieldWireReceipt
        assert not connection.in_atomic_block
        assert YieldCollectionAttempt.objects.count() == 1
        assert YieldWireReceipt.objects.count() == len(self.calls) + 1
        self.calls.append((url, self.clock.now, self.clock.mono))
        self.clock.advance(.2)
        if len(self.calls) == self.fail_at:
            raise TimeoutError("private upstream text must not escape")
        return self.responses[len(self.calls) - 1]


def test_daily_success_has_six_prepaid_receipts_spacing_and_real_completion_time(strategy_disk, runtime):
    from pam.market.yield_models import YieldCollectionAttempt, YieldCollectionResult, YieldWireReceipt, YieldBenchmarkSnapshot
    module, clock = runtime
    transport = Captures(clock)
    writes = []
    def write_guard():
        assert connection.in_atomic_block
        writes.append(True)
    result = module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=write_guard, transport=transport)
    assert result["status"] == "SUCCEEDED" and result["requests"] == 6
    assert YieldCollectionAttempt.objects.count() == 1
    assert YieldWireReceipt.objects.count() == 6
    assert YieldCollectionResult.objects.get().status == "SUCCEEDED"
    assert YieldBenchmarkSnapshot.objects.get().captured_at == clock.now > AT
    assert all(right[2] - left[2] >= 5.199 for left, right in zip(transport.calls, transport.calls[1:]))
    assert len(writes) >= 9
    again = module.run_daily_yield_collection(at=clock.now, guard=lambda: None, write_guard=write_guard, transport=Captures(clock))
    assert again["status"] == "SKIPPED" and again["reason"] == "YIELD_DAILY_ALREADY_SPENT"


def test_failed_batch_is_spent_and_does_not_leak_upstream_text(strategy_disk, runtime):
    from pam.market.yield_models import YieldCollectionResult, YieldBenchmarkSnapshot
    module, clock = runtime
    transport = Captures(clock, fail_at=3)
    result = module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=lambda: None, transport=transport)
    assert result["status"] == "FAILED" and result["requests"] == 3
    assert "private upstream" not in json.dumps(result)
    assert YieldCollectionResult.objects.get().status == "FAILED"
    assert YieldBenchmarkSnapshot.objects.count() == 0
    from pam.market.yield_store import latest_curve_capture
    capture = latest_curve_capture()
    assert list(capture['curves']) == ['CYCC000']
    assert len(capture['curves']['CYCC000']['points']) == 8
    assert module.run_daily_yield_collection(at=clock.now, guard=lambda: None,
        write_guard=lambda: None, transport=Captures(clock))["reason"] == "YIELD_DAILY_ALREADY_SPENT"


def test_diagnostic_write_contention_does_not_prevent_complete_benchmark(strategy_disk, runtime, monkeypatch):
    from pam.core.errors import PersistenceBusy
    from pam.market import yield_collector
    from pam.market.yield_store import latest_curve_capture

    module, clock = runtime
    original = yield_collector.retain_curve_capture

    def lock_one_curve(code, *args, **kwargs):
        if code == 'CYCC021':
            raise PersistenceBusy()
        return original(code, *args, **kwargs)

    monkeypatch.setattr(yield_collector, 'retain_curve_capture', lock_one_curve)
    result = module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=lambda: None,
                                              transport=Captures(clock))
    assert result['status'] == 'SUCCEEDED' and result['requests'] == 6
    assert set(latest_curve_capture()['curves']) == {'CYCC000', 'CYCC023', 'CYCC024', 'CYCC84A'}


def test_invalid_tenor_keeps_other_points_and_previous_benchmark(strategy_disk, runtime, tmp_path):
    from datetime import date
    import xml.etree.ElementTree as ET
    from pam.api.yield_health import read_yield_health
    from pam.jobs.collection_diagnostics import collection_trace, read_events
    from pam.market.yield_store import current_benchmark, latest_curve_capture, publish_bundle

    module, clock = runtime
    publish_bundle(*actual_bundle(), captured_at=AT)
    clock.advance(86400)
    transport = Captures(clock)
    metadata = json.loads(transport.responses[0])
    metadata['data'].update(interestRateDateCN='2026-11-03', interestRateDateEN='03 Nov 2026')
    transport.responses[0] = json.dumps(metadata).encode()
    item = json.loads(transport.responses[2])
    root = ET.fromstring(item['data']['dataXml'])
    xid = next(node.get('xid') for node in root.find('xaxis') if node.text == '1')
    root.find(f"graphs/graph/value[@xid='{xid}']").text = '---'
    item['data']['dataXml'] = ET.tostring(root, encoding='unicode')
    transport.responses[2] = json.dumps(item).encode()

    with collection_trace(tmp_path, 'curve', clock.now):
        result = module.run_daily_yield_collection(at=clock.now, guard=lambda: None, write_guard=lambda: None, transport=transport)
    assert result['status'] == 'FAILED' and result['requests'] == 6
    capture = latest_curve_capture()
    assert capture['business_date'] == '2026-11-03'
    assert sum(len(curve['points']) for curve in capture['curves'].values()) == 39
    assert capture['curves']['CYCC021']['issues'] == {'12': 'YIELD_TENOR_VALUE_INVALID'}
    benchmark = current_benchmark(date(2026, 11, 3))
    assert benchmark['status'] == 'STALE' and benchmark['business_date'] == '2026-11-02'
    latest = read_yield_health()['latest_capture']
    assert latest['business_date'] == date(2026, 11, 3) and latest['retained_count'] == 39
    assert 'request_url' not in json.dumps(latest, default=str)
    day = clock.now.astimezone(timezone(timedelta(hours=8))).date()
    issue = next(row for row in read_events(tmp_path, day, lane='curve', item='CYCC021', failures=True)
                 if row.get('code') == 'YIELD_TENOR_VALUE_INVALID')
    assert issue['request'] == 3 and issue['tenor_months'] == 12 and issue['business_date'] == '2026-11-03'


def test_unknown_crash_is_not_retried_by_new_process(strategy_disk, runtime):
    from pam.market.yield_models import YieldCollectionAttempt, YieldCollectionResult
    module, clock = runtime
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=lambda: None, transport=interrupted)
    assert YieldCollectionAttempt.objects.count() == 1 and YieldCollectionResult.objects.count() == 0
    script = "\n".join([
        'import json,os', 'os.environ.setdefault("DJANGO_SETTINGS_MODULE","pam.config.settings")',
        'import django', 'django.setup()', 'from datetime import datetime,timezone',
        'from pam.market import yield_runtime as runtime', 'now=datetime(2026,11,3,10,tzinfo=timezone.utc)',
        'runtime.utc_now=lambda:now',
        'def forbidden(*args,**kwargs):raise AssertionError("no restarted network")',
        'print(json.dumps(runtime.run_daily_yield_collection(at=now,guard=lambda:None,write_guard=lambda:None,transport=forbidden)))',
    ])
    env = dict(os.environ, PAM_DB_PATH=str(strategy_disk), PAM_ENVIRONMENT="test", PAM_SECRET_KEY="synthetic-yield-restart-key")
    env.pop("PAM_AUTH_DB_PATH", None)
    child = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[2],
                           env=env, capture_output=True, text=True, timeout=20)
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout)["reason"] == "YIELD_DAILY_ALREADY_SPENT"


@pytest.mark.parametrize("at", [AT.replace(hour=9, minute=14), AT.replace(hour=11, minute=1),
    datetime(2026, 11, 1, 10, tzinfo=timezone.utc), datetime(2027, 1, 4, 10, tzinfo=timezone.utc)])
def test_window_closed_calendar_closed_or_unknown_has_zero_attempts(strategy_disk, runtime, at):
    from pam.market.yield_models import YieldCollectionAttempt
    module, clock = runtime
    clock.now = at
    transport = Captures(clock)
    result = module.run_daily_yield_collection(at=at, guard=lambda: None, write_guard=lambda: None, transport=transport)
    assert result["status"] == "SKIPPED" and result["requests"] == 0
    assert transport.calls == [] and YieldCollectionAttempt.objects.count() == 0


def test_write_guard_revocation_rolls_back_opportunity_before_any_network(strategy_disk, runtime):
    from pam.market.yield_models import YieldCollectionAttempt
    module, clock = runtime
    def revoked():
        assert connection.in_atomic_block
        raise ValueError("lease revoked")
    transport = Captures(clock)
    with pytest.raises(ValueError, match="lease revoked"):
        module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=revoked, transport=transport)
    assert YieldCollectionAttempt.objects.count() == 0 and transport.calls == []


def test_mid_batch_lease_revocation_counts_only_durably_claimed_wires(strategy_disk, runtime):
    from pam.market.yield_models import YieldCollectionResult, YieldWireReceipt, YieldBenchmarkSnapshot
    module, clock = runtime
    transport = Captures(clock)
    writes = 0
    def write_guard():
        nonlocal writes
        writes += 1
        if writes >= 3:
            raise ValueError("lease revoked in second request transaction")
    result = module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=write_guard, transport=transport)
    assert result["status"] == "FAILED" and result["requests"] == 1
    assert len(transport.calls) == YieldWireReceipt.objects.count() == 1
    assert YieldBenchmarkSnapshot.objects.count() == YieldCollectionResult.objects.count() == 0


def test_close_uncertainty_retains_spent_receipt_without_further_db_write(strategy_disk, runtime, monkeypatch):
    from pam.market.yield_models import YieldCollectionAttempt, YieldCollectionResult, YieldWireReceipt
    module, clock = runtime
    transport, _ = fake_wire(runtime, monkeypatch, TLS(close_error=True))
    writes = []
    result = module.run_daily_yield_collection(at=AT, guard=lambda: None,
        write_guard=lambda: writes.append(True), transport=transport)
    assert result["status"] == "FAILED" and result["result_persisted"] is False
    assert len(writes) == 2
    assert YieldCollectionAttempt.objects.count() == YieldWireReceipt.objects.count() == 1
    assert YieldCollectionResult.objects.count() == 0


def test_a_stopped_monotonic_clock_cannot_wait_forever_between_requests(strategy_disk, runtime, monkeypatch, tmp_path):
    from pam.jobs.collection_diagnostics import collection_trace, read_events

    module, clock = runtime
    sleeps = []
    def broken_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) > 12:
            raise AssertionError("would wait forever")
    monkeypatch.setattr(module, "sleep", broken_sleep)
    transport = Captures(clock)
    with collection_trace(tmp_path, "yield-curve", AT):
        result = module.run_daily_yield_collection(
            at=AT, guard=lambda: None, write_guard=lambda: None, transport=transport)
    assert result["status"] == "FAILED" and len(transport.calls) == 1
    assert len(sleeps) <= 11
    failures = read_events(tmp_path, AT.date(), lane="yield-curve", item="CYCC000", failures=True)
    assert any(row["phase"] == "request_interval" and row["code"] == "YIELD_CLOCK_NOT_PROGRESSING"
               for row in failures)


def test_last_curve_wait_can_expire_during_guard(strategy_disk, runtime, monkeypatch):
    from pam.market.yield_models import YieldWireReceipt

    module, clock = runtime
    transport = Captures(clock)
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        clock.advance(seconds)

    def slow_guard():
        if len(transport.calls) == 5 and 4.5 <= clock.mono - (transport.calls[-1][2] + .2) < 5:
            clock.advance(.75)

    monkeypatch.setattr(module, "sleep", sleep)
    result = module.run_daily_yield_collection(
        at=AT, guard=slow_guard, write_guard=lambda: None, transport=transport)

    assert all(delay >= 0 for delay in sleeps), (sleeps, result)
    assert result["status"] == "SUCCEEDED" and result["requests"] == 6
    assert YieldWireReceipt.objects.count() == 6


def test_last_curve_guard_rejection_retains_condition_and_request(strategy_disk, runtime, tmp_path):
    from uuid import uuid4

    from pam.jobs.collection_diagnostics import collection_trace, read_events
    from pam.market.yield_models import YieldWireReceipt

    module, clock = runtime
    transport = Captures(clock)
    run = uuid4()

    def guard():
        if len(transport.calls) == 5 and clock.mono - transport.calls[-1][2] >= 1:
            raise ValueError("Independent collection callback window expired.")

    with collection_trace(tmp_path, "yield-curve", AT, run, 1):
        result = module.run_daily_yield_collection(
            at=AT, guard=guard, write_guard=lambda: None, transport=transport)

    assert result["status"] == "FAILED" and YieldWireReceipt.objects.count() == 5
    assert len(transport.calls) == 5
    failures = read_events(tmp_path, AT.date(), lane="yield-curve", run_id=run, item="CYCC84A", failures=True)
    assert any(row["phase"] == "request_guard" and row["code"] == "YIELD_CALLBACK_WINDOW_EXPIRED"
               and row["request"] == 6 for row in failures)
    assert all("Independent collection callback window expired." not in json.dumps(row) for row in failures)


def test_collection_ledgers_remain_valid_after_completion_and_sql_immutable(strategy_disk, runtime):
    from django.db import DatabaseError
    from pam.market.yield_models import YieldCollectionAttempt, YieldCollectionResult, YieldWireReceipt
    module, clock = runtime
    result = module.run_daily_yield_collection(at=AT, guard=lambda: None, write_guard=lambda: None, transport=Captures(clock))
    assert result["status"] == "SUCCEEDED"
    for model in (YieldCollectionAttempt, YieldWireReceipt, YieldCollectionResult):
        for row in model.objects.all():
            row.clean()
        row = model.objects.first()
        table = model._meta.db_table
        original = model.objects.filter(pk=row.pk).values().get()
        with connection.cursor() as cursor:
            for sql, reason in ((f'UPDATE "{table}" SET id=id WHERE id=%s', "IMMUTABLE"),
                (f'DELETE FROM "{table}" WHERE id=%s', "IMMUTABLE"),
                (f'INSERT OR REPLACE INTO "{table}" SELECT * FROM "{table}" WHERE id=%s', "IMMUTABLE|INVALID_YIELD_")):
                with pytest.raises(DatabaseError, match=reason):
                    cursor.execute(sql, [row.pk.hex])
                assert model.objects.filter(pk=row.pk).values().get() == original
