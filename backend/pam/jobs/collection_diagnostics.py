"""Bounded collection evidence, independent of Django, SQLite and the network."""
import argparse
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone
import json
from itertools import count as sequence_counter
import os
from pathlib import Path
import re
import socket
import sqlite3
import stat
from time import monotonic
from uuid import UUID


SHANGHAI = timezone(timedelta(hours=8))
MAX_FILE_BYTES = 256 * 1024
MAX_LINE_BYTES = 1024
LANE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,40}")
FILE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,40}-(?:worker|scheduler|service)-(?:progress|failures|terminal|limit)\.jsonl")
ITEM = re.compile(
    r"(?:[0-9]{5,12}|CYCC[A-Z0-9]{3}|(?:request|document|curve|bond|calendar|feed)-[0-9]{1,5}"
    r"|METADATA|SP500|NASDAQ100|SGE_AU9999|XAU_CFD|chinamoney|sse|sge|nyse|nasdaq|cifm|VOO|QQQM)"
)
PHASES = frozenset({
    "schedule", "dispatch", "worker", "process", "handler", "queue", "budget", "dns", "connect",
    "wire", "send", "headers", "receive", "parse", "validate", "update", "persist", "publish", "finish",
    "transaction_begin", "transaction_write", "transaction_commit", "protection",
    "request_guard", "request_binding", "request_interval", "request_reserve",
})
STATES = frozenset({
    "START", "OK", "WAIT", "RETRY", "SKIPPED", "UNCHANGED", "EMPTY", "PUBLISHED",
    "PARTIAL", "FAILED", "INTERRUPTED", "UNKNOWN",
})
FAILURES = {"FAILED", "PARTIAL", "INTERRUPTED", "UNKNOWN", "RETRY"}
CODES = frozenset({
    "HTTP_FORBIDDEN", "HTTP_PRECONDITION_FAILED", "HTTP_REDIRECT",
    "EID_CATALOGUE_BACKOFF", "EID_NOTICE_CATALOGUE_BACKOFF", "EID_NOTICE_SOURCE_BACKOFF",
    "EID_NOTICE_SOURCE_BUDGET", "EID_NOTICE_INCOMPLETE_CATALOG", "EID_NOTICE_VALIDATION_FAILED",
    "PDF_TIMEOUT", "PDF_EXTRACTION_FAILED", "PDF_LIMIT",
    "PDF_ENCRYPTED", "PDF_PAGE_LIMIT", "PDF_EMPTY_TEXT", "PDF_CORRUPT",
    "EID_NOTICE_NETWORK_TIMEOUT", "EID_NOTICE_NETWORK_TRANSPORT",
    "UNCLASSIFIED", "VALIDATION", "HTTP_STATUS", "HTTP_LIMIT", "HTTP_SERVER", "NETWORK",
    "TIMEOUT", "IO", "DB_LOCKED", "DATABASE_ERROR", "DB_CONNECTION_WAIT", "RESOURCE_WAIT", "MISSED_SLOT",
    "WORKER_LAUNCH", "WORKER_EXIT", "WORKER_SIGNAL", "SCHEDULER_STOP", "JOB_ERROR", "SOURCE_FAILED",
    "REPORT_MISSING", "RECEIPT_WRITE", "BUDGET_DENIED", "CLOCK_OR_WINDOW", "DNS",
    "TLS", "CONNECT", "RESPONSE_SIZE", "RESPONSE_FORMAT", "SOURCE_NOT_UPDATED",
    "PUBLISH_INCOMPLETE", "EID_DOCUMENT", "CALENDAR_FORMAT", "CURRENCY_IDENTITY",
    "DISK_FULL", "DB_IO_ERROR", "DB_ERROR", "IO_ERROR", "FENCE_LOST", "VERSION_CHANGED",
    "INCOMPLETE", "RUN_UNAVAILABLE",
    "EVIDENCE_LIMIT", "FORMAL_SINGLE_ROUND_PAUSED",
})
SOURCE_REASONS = re.compile(
    r"(?!.*(?:TOKEN|PASSWORD|SECRET|CREDENTIAL|ACCOUNT|OWNER|AMOUNT|[0-9]{5}))"
    r"(?:EID_NOTICE_HTTP_[345][0-9]{2}|(?:FUND_RETURN_|EID_SUMMARY_|CALENDAR_|INTRADAY_|YIELD_|EXACT_CNY_NAV_|"
    r"CURRENT_METADATA_|SOURCE0[12456]_|BOND_REFERENCE_)[A-Z0-9_]{1,72})"
)
_trace = ContextVar("collection_diagnostic_trace", default=None)
_item = ContextVar("collection_diagnostic_item", default=None)
_operation = ContextVar("collection_diagnostic_operation", default=None)
_sequence = ContextVar("collection_diagnostic_sequence", default=None)


@contextmanager
def collection_trace(data_root, lane, slot, run_id=None, attempt=None, *, origin="worker"):
    identity = None
    if data_root is not None and LANE.fullmatch(lane) and slot.utcoffset() is not None and origin in ("worker", "scheduler", "service"):
        run = str(UUID(str(run_id))) if run_id is not None else None
        identity = (Path(data_root), lane, slot, run, attempt, origin, sequence_counter(1), Counter())
    token = _trace.set(identity)
    try:
        yield
    finally:
        _trace.reset(token)


@contextmanager
def request_item(item):
    token = _item.set(item if isinstance(item, str) and ITEM.fullmatch(item) else _item.get())
    try:
        yield
    finally:
        _item.reset(token)


@contextmanager
def request(item=None):
    trace = _trace.get()
    if trace is None:
        yield
        return
    token = _sequence.set(next(trace[-2]))
    try:
        with request_item(item):
            yield
    finally:
        _sequence.reset(token)


def enabled():
    return _trace.get() is not None


_KNOWN_ERRORS = {
    "EID_CATALOGUE_BACKOFF": "EID_CATALOGUE_BACKOFF",
    "EID_NOTICE_CATALOGUE_BACKOFF": "EID_NOTICE_CATALOGUE_BACKOFF",
    "EID request rejected or source backoff active.": "EID_NOTICE_SOURCE_BACKOFF",
    "SOURCE_BUDGET_HOST_BACKOFF": "EID_NOTICE_SOURCE_BACKOFF",
    "Host rate budget is unavailable within the bounded request wait.": "BUDGET_DENIED",
    "EID security response rejected.": "HTTP_FORBIDDEN",
    "FUND_RETURN_REQUEST_BUDGET": "BUDGET_DENIED",
    "PURCHASE_MONITOR_REQUEST_BUDGET": "BUDGET_DENIED",
    "FUND_RETURN_REDIRECT": "HTTP_REDIRECT",
    "EID redirect rejected.": "HTTP_REDIRECT",
    "Redirect requires separate source review.": "HTTP_REDIRECT",
    "Bounded PDF body required.": "PDF_LIMIT",
    "PDF extraction timed out.": "PDF_TIMEOUT",
    "PDF text unavailable or exceeds bound.": "PDF_EXTRACTION_FAILED",
    "Invalid extracted text.": "PDF_EXTRACTION_FAILED",
    "Missing/bounded PDF text required.": "PDF_LIMIT",
}


def _http_code(status):
    if type(status) is not int or not 300 <= status <= 599:
        return None
    if status < 400:
        return "HTTP_REDIRECT"
    if status >= 500:
        return "HTTP_SERVER"
    return {403: "HTTP_FORBIDDEN", 412: "HTTP_PRECONDITION_FAILED", 429: "HTTP_LIMIT"}.get(status, "HTTP_STATUS")


class RedirectRejected(ValueError):
    """Only retain a bounded status, never a Location or response object."""

    def __init__(self, message, status):
        super().__init__(message)
        self.http_status = status if _http_code(status) == "HTTP_REDIRECT" else None


def _status(exc):
    for error in (exc, exc.__cause__):
        if isinstance(error, RedirectRejected):
            return error.http_status
        if type(error).__name__ == "HTTPStatusError":
            status = getattr(getattr(error, "response", None), "status_code", None)
            if _http_code(status):
                return status


def error_code(exc, *, default="UNCLASSIFIED"):
    for error in (exc, exc.__cause__):
        if getattr(error, "sqlstate", None) in {"55P03", "40P01", "40001"}:
            return "DB_LOCKED"
        number = getattr(error, "sqlite_errorcode", None)
        if type(number) is int and number & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return "DB_LOCKED"
    status = _status(exc)
    if status:
        return _http_code(status)
    for error in (exc, exc.__cause__):
        if type(error).__name__ == "BudgetUnavailable":
            return "BUDGET_DENIED"
        if isinstance(error, ValueError) and len(error.args) == 1 and type(error.args[0]) is str:
            message = error.args[0]
            if message in _KNOWN_ERRORS:
                return _KNOWN_ERRORS[message]
            pdf = re.fullmatch(r"(?:FUND_RETURN|EID_SUMMARY|PORTFOLIO)_PDF_"
                               r"(TIMEOUT|UNAVAILABLE|LIMIT|TEXT_LIMIT|ENCRYPTED|PAGE_LIMIT|EMPTY_TEXT|CORRUPT)", message)
            if pdf:
                return {"UNAVAILABLE": "PDF_EXTRACTION_FAILED", "TEXT_LIMIT": "PDF_LIMIT"}.get(pdf[1], "PDF_" + pdf[1])
    name = type(exc).__name__
    if name in ("ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout"):
        return "TIMEOUT"
    if name in ("ConnectError", "ReadError", "WriteError", "RemoteProtocolError"):
        return "NETWORK"
    if name == "PersistenceBusy":
        return "DB_LOCKED"
    if isinstance(exc, TimeoutError):
        return "TIMEOUT"
    if name in ("OperationalError", "DatabaseError", "PersistenceError"):
        return "DATABASE_ERROR"
    if isinstance(exc, OSError):
        return default if default in ("DNS", "TLS", "CONNECT", "NETWORK") else "IO"
    return default


def record_failure(phase, exc, *, item=None):
    with request_item(item):
        record(phase, "FAILED", code=error_code(exc, default="VALIDATION"), http_status=_status(exc))


def response_status(status):
    code = _http_code(status)
    record("headers", "FAILED" if code else "OK", code=code, http_status=status)


def source_result(item, phase, state, reason=None, *, count=None, business_date=None, tenor_months=None, http_status=None):
    # Only use canonical adapter/result codes here. Never pass exception text.
    if http_status is None and isinstance(reason, str):
        match = re.fullmatch(r"(?:EID_NOTICE|FUND_RETURN|EID_SUMMARY)_HTTP_([345][0-9]{2})", reason)
        if match:
            http_status = int(match[1])
    with request_item(item):
        record(phase, state, code=reason, count=count, business_date=business_date, tenor_months=tenor_months,
               http_status=http_status, _source_reason=True)


def record(phase, state, *, code=None, elapsed_ms=None, count=None, http_status=None,
           sqlite_code=None, sqlstate=None, retry=None, business_date=None, tenor_months=None, _source_reason=False):
    identity = _trace.get()
    if identity is None or phase not in PHASES or state not in STATES:
        return
    root, lane, slot, run_id, attempt, origin, _, saturated = identity
    if phase in ("worker", "process", "finish") and state != "START":
        suffix, limit = "terminal", MAX_FILE_BYTES // 16
    elif state in FAILURES:
        suffix, limit = "failures", MAX_FILE_BYTES // 4
    else:
        suffix, limit = "progress", MAX_FILE_BYTES * 11 // 16
    now = datetime.now(timezone.utc)
    event = dict(at=now.isoformat(), slot=slot.isoformat(), lane=lane, origin=origin,
                 phase=phase, state=state)
    if run_id is not None:
        event.update(run_id=run_id, attempt=attempt)
    if _item.get() is not None:
        event["item"] = _item.get()
    if _sequence.get() is not None:
        event["request"] = _sequence.get()
    if phase.startswith("transaction_") and _operation.get() is not None:
        event["operation"] = _operation.get()
    if code is not None:
        safe = isinstance(code, str) and (code in CODES or (_source_reason and SOURCE_REASONS.fullmatch(code)))
        event["code"] = code if safe else "UNCLASSIFIED"
    for key, value in (("elapsed_ms", elapsed_ms), ("count", count), ("http_status", http_status),
                       ("sqlite_code", sqlite_code), ("retry", retry)):
        if key == "http_status" and (type(value) is not int or not 100 <= value <= 599):
            continue
        if type(value) is int and 0 <= value <= 2**31 - 1:
            event[key] = value
    if type(business_date) is date:
        event["business_date"] = business_date.isoformat()
    if type(tenor_months) is int and tenor_months in (3, 6, 12, 24, 36, 60, 84, 120):
        event["tenor_months"] = tenor_months
    if type(sqlstate) is str and re.fullmatch(r"[0-9A-Z]{5}", sqlstate):
        event["sqlstate"] = sqlstate
    path = root / "source-collection" / "diagnostics" / slot.astimezone(SHANGHAI).date().isoformat()
    if saturated[suffix]:
        _journal_fallback(event, suffix, saturated, 'EVIDENCE_LIMIT')
        return
    try:
        if any(part.is_symlink() or part.is_junction() for part in (path, *path.parents)):
            _journal_fallback(event, suffix, saturated, 'DIAGNOSTIC_PATH_REJECTED')
            return
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = path / f"{lane}-{origin}-{suffix}.jsonl"
        if not _append(target, event, limit):
            saturated[suffix] = 1
            _journal_fallback(event, suffix, saturated, 'EVIDENCE_LIMIT')
            limit_event = dict(event, state='UNKNOWN', code='EVIDENCE_LIMIT')
            _append(path / f"{lane}-{origin}-limit.jsonl", limit_event, 4096)
    except OSError as exc:
        _journal_fallback(event, suffix, saturated, 'DIAGNOSTIC_FILE_IO', exc.errno)


def _journal_fallback(event, suffix, counts, reason, error_number=None):
    key = ('journal', suffix)
    limit = 32 if suffix == 'failures' else 1
    if counts[key] >= limit:
        return
    counts[key] += 1
    entry = dict(event, diagnostic_sink_error=reason)
    if type(error_number) is int and 0 < error_number < 4096:
        entry['diagnostic_errno'] = error_number
    _send_journal(entry)


def _send_journal(entry):
    # The scheduler discards the worker's stderr. Use journald's local socket directly.
    if os.name != 'posix':
        return
    payload = ('SYSLOG_IDENTIFIER=pam-collection-diagnostics\nPRIORITY=4\nMESSAGE=' +
               json.dumps(entry, separators=(',', ':')) + '\n').encode('ascii')
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as journal:
            journal.setblocking(False)
            journal.sendto(payload, '/run/systemd/journal/socket')
    except OSError:
        pass


def _append(target, event, limit):
    if target.is_symlink():
        return False
    line = (json.dumps(event, separators=(",", ":")) + "\n").encode("ascii")
    if len(line) > MAX_LINE_BYTES:
        return False
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(target, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size + len(line) > limit:
            return False
        return os.write(fd, line) == len(line)
    finally:
        os.close(fd)


@contextmanager
def stage(phase, *, default_error="UNCLASSIFIED"):
    if not enabled():
        yield
        return
    started = monotonic()
    record(phase, "START")
    token = _operation.set(phase)
    try:
        yield
    except Exception as exc:
        code = default_error if default_error == "WORKER_LAUNCH" else error_code(exc, default=default_error)
        record(phase, "FAILED", code=code, http_status=_status(exc),
               elapsed_ms=int((monotonic() - started) * 1000))
        raise
    else:
        record(phase, "OK", elapsed_ms=int((monotonic() - started) * 1000))
    finally:
        _operation.reset(token)


WORKER_MESSAGES = {
    'WORKER_LAUNCH': re.compile(r'Worker launch failed'),
    'WORKER_EXIT': re.compile(r'Worker exited with status [0-9]{1,10}'),
    'WORKER_SIGNAL': re.compile(r'Worker terminated by signal [1-9][0-9]{0,2}'),
}


def safe_category(value):
    if isinstance(value, str) and (value in CODES or value in {
            'INTERRUPTED', 'UNKNOWN_HANDLER', 'SKIPPED', 'SOURCE_PERMISSION', 'SOURCE_SCHEMA',
            'SOURCE_CONFLICT', 'SOURCE_TIMEOUT', 'SOURCE_HTTP', 'SOURCE_ADAPTER_REJECTED'}
            or re.fullmatch(r'SOURCE_HTTP_[45][0-9]{2}', value)):
        return value
    return 'UNCLASSIFIED' if value else None


def safe_job_summary(run):
    from .error_summary import job_error_summary
    value = job_error_summary(run)
    if value and (value == 'Request timed out' or safe_category(value) == value
                  or re.fullmatch(r'HTTP [45][0-9]{2}(?: from \[redacted\])?', value)
                  or any(pattern.fullmatch(value) for pattern in WORKER_MESSAGES.values())):
        return value
    if run and run.status == 'FAILED' and run.error_category in WORKER_MESSAGES.keys() | {
            'JOB_ERROR', 'TIMEOUT', 'DB_LOCKED'}:
        return run.error_category
    return None


def read_events(data_root, day, **filters):
    return read_events_with_status(data_root, day, **filters)[0]


def read_events_with_status(data_root, day, *, lane=None, slot=None, run_id=None, item=None, failures=False):
    if type(day) is not date or (lane is not None and not LANE.fullmatch(lane)):
        raise ValueError("Invalid diagnostics day or lane")
    if item is not None and not ITEM.fullmatch(item):
        raise ValueError("Invalid diagnostics item")
    if slot is not None and slot.utcoffset() is None:
        raise ValueError("Diagnostics slot requires a timezone")
    path = Path(data_root) / "source-collection" / "diagnostics" / day.isoformat()
    if any(part.is_symlink() or part.is_junction() for part in (path, *path.parents)):
        return [], "UNREADABLE"
    matches = []
    truncated = unreadable = False
    try:
        files = sorted(path.iterdir())
    except FileNotFoundError:
        return [], "MISSING"
    except OSError:
        return [], "UNREADABLE"
    for file in files:
        if not FILE_NAME.fullmatch(file.name) or (lane and file.name.rsplit("-", 2)[0] != lane):
            continue
        if file.is_symlink() or not file.is_file():
            unreadable = True
            continue
        try:
            with file.open("rb") as stream:
                raw = stream.read(MAX_FILE_BYTES + 1)
        except OSError:
            unreadable = True
            continue
        truncated |= len(raw) > MAX_FILE_BYTES
        raw = raw[:MAX_FILE_BYTES]
        for line in raw.splitlines(keepends=True):
            if not line.endswith(b"\n") or len(line) > MAX_LINE_BYTES:
                truncated = True
                continue
            try:
                row = json.loads(line)
            except (ValueError, RecursionError):
                unreadable = True
                continue
            try:
                if not isinstance(row, dict):
                    unreadable = True
                    continue
                if ((lane is not None and row.get("lane") != lane)
                        or (run_id is not None and row.get("run_id") != str(run_id))
                        or (item is not None and row.get("item") != item)
                        or (failures and row["state"] not in FAILURES)):
                    continue
                if row.get("phase") not in PHASES or row.get("state") not in STATES:
                    unreadable = True
                    continue
                observed = datetime.fromisoformat(row["at"])
                scheduled = datetime.fromisoformat(row["slot"])
                if (observed.utcoffset() is None or scheduled.utcoffset() is None
                        or scheduled.astimezone(SHANGHAI).date() != day or (slot is not None and slot != scheduled)
                        or not LANE.fullmatch(row["lane"]) or row["origin"] not in ("worker", "scheduler", "service")):
                    continue
                result = dict(at=observed.astimezone(timezone.utc).isoformat(), slot=scheduled.isoformat(),
                              lane=row["lane"], origin=row["origin"], phase=row["phase"], state=row["state"])
                if "run_id" in row:
                    result["run_id"] = str(UUID(row["run_id"]))
                    if row["origin"] != "service" and re.fullmatch(r"[a-z][a-z0-9-]{0,40}", row["lane"]):
                        result["systemd_unit"] = f'pam-collection-{row["lane"]}-{UUID(row["run_id"]).hex}.service'
                if ITEM.fullmatch(row.get("item", "")):
                    result["item"] = row["item"]
                if row.get("operation") in PHASES:
                    result["operation"] = row["operation"]
                if isinstance(row.get("code"), str) and (row["code"] in CODES or SOURCE_REASONS.fullmatch(row["code"])):
                    result["code"] = row["code"]
                if isinstance(row.get("reason"), str) and SOURCE_REASONS.fullmatch(row["reason"]):
                    result["reason"] = row["reason"]
                if "business_date" in row:
                    result["business_date"] = date.fromisoformat(row["business_date"]).isoformat()
                if type(row.get("tenor_months")) is int and row["tenor_months"] in (3, 6, 12, 24, 36, 60, 84, 120):
                    result["tenor_months"] = row["tenor_months"]
                sqlstate = row.get("sqlstate")
                if type(sqlstate) is str and re.fullmatch(r"[0-9A-Z]{5}", sqlstate):
                    result["sqlstate"] = sqlstate
                for key in ("attempt", "request", "elapsed_ms", "count", "http_status", "sqlite_code", "retry"):
                    if key == "http_status" and (type(row.get(key)) is not int or not 100 <= row[key] <= 599):
                        continue
                    if type(row.get(key)) is int and 0 <= row[key] <= 2**31 - 1:
                        result[key] = row[key]
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                unreadable = True
                continue
            matches.append(result)
    truncated |= any(row.get("code") == "EVIDENCE_LIMIT" for row in matches)
    status = "TRUNCATED" if truncated else "UNREADABLE" if unreadable else "OK" if matches else "MISSING"
    return sorted(matches, key=lambda row: row["at"]), status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    parser.add_argument("--lane")
    parser.add_argument("--slot", type=datetime.fromisoformat)
    parser.add_argument("--run", type=UUID)
    parser.add_argument("--item")
    parser.add_argument("--failures", action="store_true")
    args = parser.parse_args()
    for row in read_events(args.data_root, args.day, lane=args.lane, slot=args.slot, run_id=args.run,
                           item=args.item, failures=args.failures):
        print(json.dumps(row, separators=(",", ":")))


if __name__ == "__main__":
    main()
