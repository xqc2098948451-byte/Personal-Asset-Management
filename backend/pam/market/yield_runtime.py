"""UDR015 anonymous closing-curve wire and durable daily accounting.

Invocation requires the caller's live scope and DB lease guards. Importing this
module registers no source or job and sends nothing. SOURCE03 admission and the
other official-source budgets are deliberately independent of these records.
"""
from contextlib import contextmanager
from datetime import date, time as wall_time
from time import monotonic, sleep
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

import h11

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.collection_diagnostics import error_code, record, response_status, source_result, stage
from .official_network import TransportRejected, _resolve_public, _connect_tls, _remaining
from .official_transport import _receive
from .source_policy import ClockSample
from .trading_calendars import evaluate_calendar
from .weighted_yield import CURVE_WEIGHTS, SOURCE_PAGE, _request_binding
from .yield_collector import collect_benchmark
from .yield_store import METADATA_URL, SHANGHAI


SOURCE_KEY = "UDR015_CLOSING_YIELD"
MAX_BYTES = 1024 * 1024
MAX_REQUESTS = 6
HOST_INTERVAL = 5
_REASONS = {"YIELD_COMPLETE", "YIELD_COLLECTION_FAILED", "YIELD_TRANSPORT_REJECTED",
    "YIELD_SCOPE_OR_WINDOW_REVOKED", "YIELD_METADATA_INVALID", "YIELD_CAPTURE_DAY_ALREADY_SUCCEEDED",
    "YIELD_BUSINESS_DATE_ALREADY_PRESENT"}
# Only these fixed internal messages may be translated into diagnostic codes.
_REQUEST_REASONS = {
    "Independent collection callback window expired.": "YIELD_CALLBACK_WINDOW_EXPIRED",
    "COLLECTION_WORKER_EXPIRED": "YIELD_WORKER_WINDOW_EXPIRED",
    "Trial STOP requested.": "YIELD_TRIAL_STOP_REQUESTED",
    "Trial profile changed during operation.": "YIELD_TRIAL_PROFILE_CHANGED",
    "Trial callback configuration differs.": "YIELD_CALLBACK_CONFIGURATION_CHANGED",
    "Run is outside the admitted trial handler set.": "YIELD_CALLBACK_HANDLER_NOT_ADMITTED",
    "COLLECTION_CONFIG_REMOVED": "YIELD_COLLECTION_CONFIG_REMOVED",
    "COLLECTION_CONFIG_CHANGED": "YIELD_COLLECTION_CONFIG_CHANGED",
    "COLLECTION_SETTING_MISMATCH": "YIELD_COLLECTION_SETTING_MISMATCH",
    "COLLECTION_DEFINITION_MISMATCH": "YIELD_COLLECTION_DEFINITION_MISMATCH",
    "CALCULATION_CLOSURE_SETTING_MISMATCH": "YIELD_CALCULATION_SETTING_MISMATCH",
    "INVALID_YIELD_PREPAID_WIRE": "YIELD_PREPAID_WIRE_CONSTRAINT",
    "CLOCK": "YIELD_CLOCK_SAMPLE_INVALID",
    "YIELD_CLOCK_NOT_PROGRESSING": "YIELD_CLOCK_NOT_PROGRESSING",
    "YIELD_WALL_CLOCK_REVERSED": "YIELD_WALL_CLOCK_REVERSED",
    "YIELD_MONOTONIC_CLOCK_REVERSED": "YIELD_MONOTONIC_CLOCK_REVERSED",
    "YIELD_BUSINESS_DAY_CHANGED": "YIELD_BUSINESS_DAY_CHANGED",
    "YIELD_OUTSIDE_COLLECTION_WINDOW": "YIELD_OUTSIDE_COLLECTION_WINDOW",
    "YIELD_CALENDAR_NOT_OPEN": "YIELD_CALENDAR_NOT_OPEN",
}
_REQUEST_ERROR_TYPES = {
    "FenceLost": "FENCE_LOST", "VersionChanged": "VERSION_CHANGED", "RunUnavailable": "RUN_UNAVAILABLE",
}


@contextmanager
def _request_check(phase, fallback):
    try:
        yield
    except Exception as exc:
        reason = _REQUEST_REASONS.get(str(exc))
        if reason is None:
            reason = _REQUEST_ERROR_TYPES.get(type(exc).__name__) or error_code(exc, default=fallback)
        source_result(None, phase, "FAILED", reason)
        raise


def _window(at):
    require_utc(at)
    local = at.astimezone(SHANGHAI)
    if not wall_time(17, 15) <= local.time() <= wall_time(19):
        return "YIELD_OUTSIDE_COLLECTION_WINDOW"
    if evaluate_calendar("cn_interbank_bond", local.date()).status != "OPEN":
        return "YIELD_CALENDAR_NOT_OPEN"
    return None


def _url(url):
    if url == METADATA_URL:
        return None, None
    try:
        if type(url) is not str or len(url) > 1024:
            raise ValueError()
        query = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True, strict_parsing=True))
        code, text = query.get("bondType"), query.get("interestRateDate")
        day = date.fromisoformat(text)
        _request_binding(url, code, day)
        return code, day
    except (TypeError, ValueError) as exc:
        raise ValueError("YIELD_REQUEST_URL_REJECTED") from exc


class BoundedYieldTransport:
    """One pinned TLS exchange; durable opportunities are owned by run_daily."""
    def __init__(self, *, guard):
        self.guard = guard

    def __call__(self, url, *, method, timeout):
        _url(url)
        if method != "POST" or type(timeout) is not int or timeout != 25:
            raise ValueError("YIELD_REQUEST_POLICY_REJECTED")
        parts = urlsplit(url)
        from pam.jobs.collection_context import wait_for_host
        wait_for_host('www.chinamoney.com.cn',self.guard)
        target = parts.path + ("?" + parts.query if parts.query else "")
        profile = SimpleNamespace(host="www.chinamoney.com.cn", port=443, dns_timeout=5,
                                  connect_timeout=5, read_timeout=10, max_bytes=MAX_BYTES)
        sample = lambda: ClockSample(utc_now(), monotonic()).validate()
        deadline = sample().mono + 25
        protocol = h11.Connection(h11.CLIENT, max_incomplete_event_size=16384)
        headers = [(b"Host", b"www.chinamoney.com.cn"), (b"Accept", b"application/json"),
            (b"Accept-Encoding", b"identity"), (b"Connection", b"close"),
            (b"User-Agent", b"PAM-Official-Transport/1"), (b"Referer", SOURCE_PAGE.encode("ascii")),
            (b"Content-Type", b"application/x-www-form-urlencoded; charset=UTF-8"), (b"Content-Length", b"0")]
        wire = protocol.send(h11.Request(method=b"POST", target=target.encode("ascii"), headers=headers))
        wire += protocol.send(h11.EndOfMessage())
        tls = None
        try:
            self.guard()
            with stage('dns', default_error='DNS'):
                selected = _resolve_public(profile, deadline, sample)
            with stage('connect', default_error='CONNECT'):
                tls = _connect_tls(profile, selected, deadline, sample)
            tls.settimeout(_remaining(deadline, sample, 10))
            record('send', 'START')
            self.guard()
            _remaining(deadline, sample, 10)
            tls.sendall(wire)
            record('send', 'OK')
            with stage('receive', default_error='RESPONSE_FORMAT'):
                status, body, mime, feedback = _receive(tls, protocol, profile, deadline, sample)
            response_status(status)
            if feedback:
                from pam.jobs.collection_context import current
                if current() is not None:
                    from .host_admission import defer
                    from .daily_reference_runtime import _retry
                    defer('www.chinamoney.com.cn',_retry(feedback,utc_now()))
            if status != 200 or feedback or mime.split(";", 1)[0].strip().lower() != "application/json":
                raise TransportRejected("YIELD_HTTP_REJECTED")
            self.guard()
            return body
        except TransportRejected as exc:
            code = str(exc)
            raise TransportRejected(code if code.startswith("YIELD_") else "YIELD_WIRE_REJECTED") from None
        except Exception:
            raise TransportRejected("YIELD_NETWORK_FAILED") from None
        finally:
            if tls is not None:
                try:
                    tls.close()
                except Exception:
                    raise TransportRejected("YIELD_CLOSE_UNKNOWN") from None


def validate_attempt(row):
    require_utc(row.claimed_at)
    if (type(row.local_date) is not date or row.local_date != row.claimed_at.astimezone(SHANGHAI).date()
            or _window(row.claimed_at) or row.source_key != SOURCE_KEY
            or type(row.request_budget) is not int or row.request_budget != MAX_REQUESTS):
        raise ValueError("YIELD_ATTEMPT_INVALID")


def validate_receipt(row):
    from .yield_models import YieldWireReceipt
    row.attempt.clean()
    require_utc(row.claimed_at)
    code, day = _url(row.request_url)
    expected_code = None if row.sequence == 1 else dict(enumerate((c for c, _ in CURVE_WEIGHTS), 2)).get(row.sequence)
    if (type(row.sequence) is not int or not 1 <= row.sequence <= MAX_REQUESTS or code != expected_code
            or (row.sequence == 1) != (row.request_url == METADATA_URL)
            or day is not None and day > row.attempt.local_date or _window(row.claimed_at)
            or row.claimed_at < row.attempt.claimed_at
            or row.claimed_at.astimezone(SHANGHAI).date() != row.attempt.local_date):
        raise ValueError("YIELD_RECEIPT_INVALID")
    previous = YieldWireReceipt.objects.filter(attempt=row.attempt, sequence__lt=row.sequence).order_by("sequence")
    rows = list(previous)
    if [item.sequence for item in rows] != list(range(1, row.sequence)):
        raise ValueError("YIELD_RECEIPT_SEQUENCE")
    if rows and (row.claimed_at - rows[-1].claimed_at).total_seconds() < HOST_INTERVAL:
        raise ValueError("YIELD_HOST_INTERVAL")


def validate_result(row):
    from .yield_models import YieldWireReceipt
    row.attempt.clean()
    require_utc(row.completed_at)
    if (row.status not in {"SUCCEEDED", "SKIPPED", "FAILED"} or row.reason not in _REASONS
            or type(row.request_count) is not int or not 0 <= row.request_count <= MAX_REQUESTS
            or row.request_count != YieldWireReceipt.objects.filter(attempt=row.attempt).count()
            or row.completed_at < row.attempt.claimed_at):
        raise ValueError("YIELD_RESULT_INVALID")
    if row.status == "SUCCEEDED":
        if row.snapshot_id is None or row.request_count != MAX_REQUESTS or row.reason != "YIELD_COMPLETE":
            raise ValueError("YIELD_RESULT_SNAPSHOT_REQUIRED")
        row.snapshot.clean()
        if not row.attempt.claimed_at <= row.snapshot.captured_at <= row.completed_at:
            raise ValueError("YIELD_RESULT_TIME")
    elif row.snapshot_id is not None:
        raise ValueError("YIELD_RESULT_SNAPSHOT_UNEXPECTED")


def run_daily_yield_collection(*, at, guard, write_guard, transport=None):
    """One durable batch per open local day, never retry a failed/unknown batch."""
    from .yield_models import YieldCollectionAttempt, YieldWireReceipt, YieldCollectionResult
    require_utc(at)
    guard()
    reason = _window(at)
    if reason:
        return {"status": "SKIPPED", "reason": reason, "requests": 0, "source_key": SOURCE_KEY}
    day = at.astimezone(SHANGHAI).date()

    def claim():
        write_guard()
        now = utc_now()
        if _window(now) or now.astimezone(SHANGHAI).date() != day or now < at:
            raise ValueError("YIELD_SCOPE_OR_WINDOW_REVOKED")
        if YieldCollectionAttempt.objects.filter(local_date=day).exists():
            return None
        return YieldCollectionAttempt.objects.create(local_date=day, claimed_at=now)
    attempt = run_short_write(claim)
    if attempt is None:
        return {"status": "SKIPPED", "reason": "YIELD_DAILY_ALREADY_SPENT", "requests": 0, "source_key": SOURCE_KEY}
    highest = attempt.claimed_at
    highest_mono = monotonic()
    last_closed = None
    sequence = 0

    def checked_guard():
        nonlocal highest, highest_mono
        with _request_check("request_guard", "YIELD_REQUEST_GUARD_REJECTED"):
            guard()
            sample = ClockSample(utc_now(), monotonic()).validate()
            now = sample.utc
            if now < highest:
                raise ValueError("YIELD_WALL_CLOCK_REVERSED")
            if sample.mono < highest_mono:
                raise ValueError("YIELD_MONOTONIC_CLOCK_REVERSED")
            if now.astimezone(SHANGHAI).date() != day:
                raise ValueError("YIELD_BUSINESS_DAY_CHANGED")
            reason = _window(now)
            if reason:
                raise ValueError(reason)
            highest = now
            highest_mono = sample.mono

    wire_transport = transport if transport is not None else BoundedYieldTransport(guard=checked_guard)

    def fetch(url, *, method, timeout):
        nonlocal sequence, last_closed
        checked_guard()
        with _request_check("request_binding", "YIELD_REQUEST_URL_REJECTED"):
            _url(url)
        if last_closed is not None:
            until = last_closed + HOST_INTERVAL
            waits = 0
            with _request_check("request_interval", "YIELD_REQUEST_INTERVAL_FAILED"):
                while monotonic() < until:
                    checked_guard()
                    remaining = until - monotonic()
                    if remaining <= 0:
                        break
                    waits += 1
                    if waits > 11:
                        raise ValueError("YIELD_CLOCK_NOT_PROGRESSING")
                    sleep(min(.5, remaining))
        checked_guard()
        next_sequence = sequence + 1
        def reserve_wire():
            write_guard()
            reason = _window(utc_now())
            if reason:
                raise ValueError(reason)
            return YieldWireReceipt.objects.create(attempt=attempt, sequence=next_sequence,
                request_url=url, claimed_at=utc_now())
        with _request_check("request_reserve", "YIELD_REQUEST_RESERVATION_FAILED"), stage("budget"):
            run_short_write(reserve_wire)
        sequence = next_sequence
        checked_guard()
        body = wire_transport(url, method=method, timeout=timeout)
        last_closed = monotonic()
        if type(body) is not bytes or len(body) > MAX_BYTES:
            raise ValueError("YIELD_RESPONSE_BOUND")
        checked_guard()
        return body

    def publish_guard():
        write_guard()
        if _window(utc_now()):
            raise ValueError("YIELD_SCOPE_OR_WINDOW_REVOKED")

    def finish(status, reason, snapshot_id=None):
        guard()
        completed_at = utc_now()
        def save():
            write_guard()
            return YieldCollectionResult.objects.create(attempt=attempt, status=status, reason=reason,
                request_count=YieldWireReceipt.objects.filter(attempt=attempt).count(), snapshot_id=snapshot_id,
                completed_at=completed_at)
        return run_short_write(save)

    try:
        outcome = collect_benchmark(fetch, at=at, guard=checked_guard, write_guard=publish_guard, clock=utc_now,
                                    attempt_id=str(attempt.pk))
        if outcome["status"] == "PUBLISHED":
            result = finish("SUCCEEDED", "YIELD_COMPLETE", outcome["snapshot_id"])
        else:
            result = finish("SKIPPED", outcome["reason"])
        return {"status": result.status, "reason": result.reason, "requests": result.request_count,
                "source_key": SOURCE_KEY, "attempt_id": str(attempt.pk),
                "business_date": outcome.get("business_date"), "snapshot_id": outcome.get("snapshot_id")}
    except Exception as exc:
        reason = "YIELD_TRANSPORT_REJECTED" if isinstance(exc, TransportRejected) else "YIELD_COLLECTION_FAILED"
        if str(exc) == "YIELD_CLOSE_UNKNOWN":
            # Close uncertainty cannot justify further DB/network work. The
            # pre-wire receipt and daily opportunity remain spent indefinitely.
            persisted = False
        else:
            try:
                finish("FAILED", reason)
                persisted = True
            except Exception:
                persisted = False
        return {"status": "FAILED", "reason": reason, "requests": min(sequence, MAX_REQUESTS),
                "source_key": SOURCE_KEY, "attempt_id": str(attempt.pk), "result_persisted": persisted}
