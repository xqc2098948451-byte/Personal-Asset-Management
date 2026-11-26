"""UDR015 anonymous closing-curve wire and durable daily accounting.

Invocation requires the caller's live scope and DB lease guards. Importing this
module registers no source or job and sends nothing. SOURCE03 admission and the
other official-source budgets are deliberately independent of these records.
"""
from contextlib import contextmanager
from datetime import date, datetime, time as wall_time
from time import monotonic, sleep
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit
from uuid import uuid4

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
EXPECTED_REQUEST_CODES = (None, *(code for code, _ in CURVE_WEIGHTS))
RETRYABLE_TRANSPORT = frozenset(("YIELD_NETWORK_FAILED", "YIELD_DNS_TRANSIENT", "YIELD_HTTP_TRANSIENT"))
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
            if status in (502, 503, 504) and not feedback:
                raise TransportRejected("YIELD_HTTP_TRANSIENT")
            if status != 200 or feedback or mime.split(";", 1)[0].strip().lower() != "application/json":
                raise TransportRejected("YIELD_HTTP_REJECTED")
            self.guard()
            return body
        except TransportRejected as exc:
            code = str(exc)
            if code in ("DNS_TIME", "DNS_BUSY"):
                raise TransportRejected("YIELD_DNS_TRANSIENT") from None
            raise TransportRejected(code if code.startswith("YIELD_") else "YIELD_WIRE_REJECTED") from None
        except (TimeoutError, ConnectionError):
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


def _retry_key(day):
    return 'yield-retry-v1:' + day.isoformat()


def _retry_ticket(day):
    from pam.jobs.models import SystemSetting

    return SystemSetting.objects.filter(pk=_retry_key(day)).values_list('value', flat=True).first()


def retry_is_due(slot):
    """The second ordinary slot is conditional on a completed first attempt."""
    ticket = _retry_ticket(slot.astimezone(SHANGHAI).date())
    return bool(ticket and 'attempt_id' not in ticket and datetime.fromisoformat(ticket['completed_at']) < slot)


def retry_receipt(day):
    value = _retry_ticket(day)
    if not value or 'attempt_id' not in value:
        return None
    claimed = datetime.fromisoformat(value['claimed_at'])
    slot = datetime.fromisoformat(value['slot'])
    if claimed.astimezone(SHANGHAI).date() != day or claimed < slot:
        raise ValueError("YIELD_RETRY_RECEIPT_INVALID")
    last = None
    for index, wire in enumerate(value['wires']):
        code, target = _url(wire['url'])
        stamp = datetime.fromisoformat(wire['at'])
        if (index >= MAX_REQUESTS or code != EXPECTED_REQUEST_CODES[index] or target is not None and target > day
                or stamp < claimed or stamp.astimezone(SHANGHAI).date() != day
                or last is not None and (stamp - last).total_seconds() < HOST_INTERVAL):
            raise ValueError("YIELD_RETRY_RECEIPT_INVALID")
        last = stamp
    receipt = dict(id=value['attempt_id'], claimed_at=claimed, local_date=day, slot=slot,
                   request_count=len(value['wires']), result=None)
    result = value.get('result')
    if result is not None:
        completed = datetime.fromisoformat(result['completed_at'])
        if (result['status'] not in ('SUCCEEDED', 'FAILED', 'SKIPPED') or result['reason'] not in _REASONS
                or result['request_count'] != receipt['request_count'] or completed < (last or claimed)):
            raise ValueError("YIELD_RETRY_RESULT_INVALID")
        business_date = None
        if result['status'] == 'SUCCEEDED':
            from .yield_models import YieldBenchmarkSnapshot

            snapshot = YieldBenchmarkSnapshot.objects.filter(pk=result['snapshot_id']).first()
            if (snapshot is None or receipt['request_count'] != MAX_REQUESTS or result['reason'] != 'YIELD_COMPLETE'
                    or not claimed <= snapshot.captured_at <= completed or snapshot.business_date > day):
                raise ValueError("YIELD_RETRY_RESULT_INVALID")
            snapshot.clean()
            if [wire['url'] for wire in value['wires']] != [
                    METADATA_URL, *(capture['request_url'] for capture in snapshot.payload['captures'])]:
                raise ValueError("YIELD_RETRY_RESULT_INVALID")
            business_date = snapshot.business_date
        elif result['snapshot_id'] is not None:
            raise ValueError("YIELD_RETRY_RESULT_INVALID")
        receipt['result'] = dict(result, completed_at=completed, business_date=business_date)
    return receipt


def latest_retry_success():
    from pam.jobs.models import SystemSetting

    key = (SystemSetting.objects.filter(key__startswith='yield-retry-v1:', value__result__status='SUCCEEDED')
           .order_by('-key').values_list('key', flat=True).first())
    if key is None:
        return None
    return retry_receipt(date.fromisoformat(key.rsplit(':', 1)[1]))['result']


def run_daily_yield_collection(*, at, guard, write_guard, transport=None):
    """Allow one fresh batch in a later scheduled slot after a clean transient failure."""
    from pam.jobs.collection_context import current
    from pam.jobs.collection_schedule import YIELD_RETRY_LOCAL_TIME, slots
    from pam.jobs.models import SystemSetting
    from .yield_models import YieldCollectionAttempt, YieldWireReceipt, YieldCollectionResult
    require_utc(at)
    guard()
    reason = _window(at)
    if reason:
        return {"status": "SKIPPED", "reason": reason, "requests": 0, "source_key": SOURCE_KEY}
    day = at.astimezone(SHANGHAI).date()
    worker = current()
    slot = worker[1] if worker and worker[0] == 'yield-curve' and worker[1] in slots('yield-curve', day) else None
    is_retry_slot = slot is not None and slot.astimezone(SHANGHAI).time() == YIELD_RETRY_LOCAL_TIME
    retry_key = _retry_key(day)

    def claim():
        write_guard()
        now = utc_now()
        if _window(now) or now.astimezone(SHANGHAI).date() != day or now < at:
            raise ValueError("YIELD_SCOPE_OR_WINDOW_REVOKED")
        if not is_retry_slot and not YieldCollectionAttempt.objects.filter(local_date=day).exists():
            attempt = YieldCollectionAttempt.objects.create(local_date=day, claimed_at=now)
            return attempt, None
        if not is_retry_slot or not slot <= now < worker[2]:
            return None, None
        ticket = SystemSetting.objects.filter(pk=retry_key).first()
        if ticket is None or 'attempt_id' in ticket.value:
            return None, None
        if datetime.fromisoformat(ticket.value['completed_at']) >= slot:
            return None, None
        result = YieldCollectionResult.objects.filter(
            attempt__local_date=day, attempt_id=ticket.value['initial_attempt'],
            status='FAILED', reason='YIELD_TRANSPORT_REJECTED').first()
        if result is None or result.completed_at.isoformat() != ticket.value['completed_at']:
            return None, None
        retry = dict(ticket.value, attempt_id=str(uuid4()), claimed_at=now.isoformat(),
                     slot=slot.isoformat(), wires=[])
        ticket.value = retry
        ticket.version += 1
        ticket.save(update_fields=['value', 'version', 'updated_at'])
        return SimpleNamespace(pk=retry['attempt_id'], claimed_at=now), retry
    attempt, retry = run_short_write(claim)
    if attempt is None:
        return {"status": "SKIPPED", "reason": "YIELD_DAILY_ALREADY_SPENT", "requests": 0, "source_key": SOURCE_KEY}
    highest = attempt.claimed_at
    highest_mono = monotonic()
    last_closed = None
    sequence = 0

    def update_retry(**changes):
        ticket = SystemSetting.objects.get(pk=retry_key)
        if ticket.value['attempt_id'] != str(attempt.pk) or 'result' in ticket.value:
            raise ValueError("YIELD_RETRY_FENCE")
        ticket.value = dict(ticket.value, **changes)
        ticket.version += 1
        ticket.save(update_fields=['value', 'version', 'updated_at'])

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
            code, target = _url(url)
            if (sequence >= MAX_REQUESTS or code != EXPECTED_REQUEST_CODES[sequence]
                    or target is not None and target > day):
                raise ValueError("YIELD_REQUEST_SEQUENCE")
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
            now = utc_now()
            reason = _window(now)
            if reason:
                raise ValueError(reason)
            if retry is not None:
                if (not slot <= now < worker[2] or next_sequence > MAX_REQUESTS
                        or next_sequence != len(retry['wires']) + 1
                        or retry['wires'] and (now - datetime.fromisoformat(retry['wires'][-1]['at'])).total_seconds() < HOST_INTERVAL):
                    raise ValueError("YIELD_RETRY_REQUEST_BUDGET")
                wires = [*retry['wires'], dict(url=url, at=now.isoformat())]
                update_retry(wires=wires)
                return wires
            return YieldWireReceipt.objects.create(attempt=attempt, sequence=next_sequence,
                request_url=url, claimed_at=now)
        with _request_check("request_reserve", "YIELD_REQUEST_RESERVATION_FAILED"), stage("budget"):
            reserved = run_short_write(reserve_wire)
            if retry is not None:
                retry['wires'] = reserved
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

    def finish(status, reason, snapshot_id=None, *, transient=False):
        guard()
        completed_at = utc_now()
        def save():
            write_guard()
            if retry is not None:
                if status == 'SUCCEEDED' and (sequence != MAX_REQUESTS or snapshot_id is None):
                    raise ValueError("YIELD_RESULT_SNAPSHOT_REQUIRED")
                update_retry(result=dict(status=status, reason=reason, request_count=sequence,
                                         snapshot_id=snapshot_id, completed_at=completed_at.isoformat()))
                return SimpleNamespace(status=status, reason=reason, request_count=sequence)
            result = YieldCollectionResult.objects.create(attempt=attempt, status=status, reason=reason,
                request_count=YieldWireReceipt.objects.filter(attempt=attempt).count(), snapshot_id=snapshot_id,
                completed_at=completed_at)
            if transient and slot is not None and not is_retry_slot:
                SystemSetting.objects.create(key=retry_key, value=dict(
                    initial_attempt=str(attempt.pk), completed_at=completed_at.isoformat()))
            return result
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
                finish("FAILED", reason, transient=isinstance(exc, TransportRejected) and str(exc) in RETRYABLE_TRANSPORT)
                persisted = True
            except Exception:
                persisted = False
        return {"status": "FAILED", "reason": reason, "requests": min(sequence, MAX_REQUESTS),
                "source_key": SOURCE_KEY, "attempt_id": str(attempt.pk), "result_persisted": persisted}
