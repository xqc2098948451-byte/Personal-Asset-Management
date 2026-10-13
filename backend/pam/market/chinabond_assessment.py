"""ACR-002/003/004 manual private assessment, never a business source or adapter.

Only quote() and detail(code) can perform network requests. No database imports,
source registration, financial normalization, scheduler or generic POST surface.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import ipaddress
import json
import math
from pathlib import Path
import re
import stat
import subprocess
import threading
import time
from zoneinfo import ZoneInfo

import httpx

from .http import public_addresses


_HOST = "www.chinabond.com.cn"
_QUOTE = "https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation"
_DETAIL = "https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode"
_CODES = frozenset({"250420", "230407", "250220", "269953", "2604103", "260016"})
_LIMIT = 2 * 1024 * 1024
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_monotonic = time.monotonic
_sleep = time.sleep
# Conservative raw-storage fieldsets read by the retained official renderers:
# quote HTML 45067cf0...d2f6 (lines 184-188, 268-353), detail HTML
# 51fae21a...d1fe (lines 125-211). These are not a validated response schema
# or financial normalization rules. Any unreviewed field is hash-only denial.
_CASH_FIELDS = frozenset({
    "bondCode", "bondFeature", "bondMaturityStr", "bondNameAbbr", "buyDirtyPrice",
    "couponIntrstRate", "curTimeStr", "remTerm", "sellDirtyPrice", "traderNameAbbr",
})
_NEW_ISSUE_FIELDS = frozenset({
    "bondCode", "bondFeature", "bondMaturityStr", "bondNameAbbr", "couponIntrstRate",
    "curTimeStr", "distEndDateStr", "distStartDateStr", "fxcs", "issueInfoStr",
    "issuePrice", "remTerm", "traderNameAbbr",
})
_DETAIL_FIELDS = frozenset({
    "actTotalIssueFaceAmount", "annualIntrstDayCode", "baseIntrstRate", "basicSpread",
    "birateTypeDesc", "bondAccruedDate", "bondCode", "bondCredRateDesc",
    "bondCredRateInstName", "bondFeatureDesc", "bondMaturityDate", "bondName",
    "bondNameAbbr", "bondTerm", "couponIntrstRate", "credDebtRecordDate", "currencyDesc",
    "firstIssuePrice", "firstIssueRangeDesc", "installmentPrcplRepayFlag",
    "intrstAccrlMethDesc", "intrstN229Flag", "intrstPayPeriod", "isinCode", "issueDate",
    "issuer", "leapYearIntrstDayCode", "lstTranscDate", "optionTypeDesc",
    "planTotalIssueFaceAmount", "prcpl", "prptlBondFlag", "redempDate", "remark",
    "subjCredRateDesc", "transcStatusDesc", "transcVenueName",
})
_NUMERIC_FIELDS = frozenset({
    "buyDirtyPrice", "sellDirtyPrice", "issuePrice", "firstIssuePrice",
    "couponIntrstRate", "baseIntrstRate", "basicSpread", "actTotalIssueFaceAmount",
    "planTotalIssueFaceAmount", "bondTerm", "intrstPayPeriod", "prcpl",
})
_PRICE_FIELDS = frozenset({"buyDirtyPrice", "sellDirtyPrice", "issuePrice", "firstIssuePrice"})
_RATE_FIELDS = frozenset({"couponIntrstRate", "baseIntrstRate", "basicSpread"})
_TIME_FIELDS = frozenset({"curTimeStr"})
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,6})?\Z")
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})\Z")
_TIME_ONLY = re.compile(r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?\Z")
_DATETIME_UNZONED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}(?::[0-9]{2})?\Z")


class _DateRollover(Exception):
    pass


def _utcnow():
    return datetime.now(timezone.utc)


def _secure_path(path):
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
            raise ValueError("Assessment path contains a link/reparse/shared file.")


def _write_once(path, body):
    _secure_path(path)
    with path.open("xb") as output:
        output.write(body)
        output.flush()
        # Exclusive artifacts remain durable without replacing any earlier file.
        import os
        os.fsync(output.fileno())


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _quote_body(day):
    return _json_bytes({"quotationDate": day.isoformat(), "bondFeature": "", "bondNameAbbr": "",
                        "remTerm": "", "traderCode": "0002", "sortInfoForFirstTab": "",
                        "sortInfoForSecondTab": ""})


def _parse(body):
    # Check depth before json.loads, so excessively nested input cannot consume
    # the interpreter's recursive parser stack. Braces inside strings do not count.
    text = body.decode("utf-8", errors="strict")
    depth, quoted, escaped = 0, False, False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > 32:
                raise ValueError("JSON depth exceeded.")
        elif char in "]}":
            depth -= 1

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key.")
            result[key] = value
        return result

    def nonfinite(_):
        raise ValueError("Nonfinite JSON number.")

    def exact_decimal(text):
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError("Invalid JSON decimal.") from exc
        if not value.is_finite():
            raise ValueError("Nonfinite JSON decimal.")
        return value

    value = json.loads(text, object_pairs_hook=pairs, parse_constant=nonfinite, parse_float=exact_decimal)
    if not isinstance(value, dict):
        raise ValueError("JSON root is not an object.")
    return value


def _schema(value, code):
    if code is None:
        for key in ("cashBondList", "newIssueBondList"):
            rows = value.get(key)
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise ValueError("Unknown quote structure.")
        return not value["cashBondList"] and not value["newIssueBondList"]
    if type(value.get("success")) is not bool:
        raise ValueError("Unknown detail success discriminator.")
    if value["success"] is False:
        return True
    data = value.get("data")
    rows = data.get("list") if isinstance(data, dict) else None
    if (not isinstance(rows, list) or len(rows) > 1
            or any(not isinstance(row, dict) or type(row.get("bondCode")) is not str
                   or row["bondCode"] != code for row in rows)):
        raise ValueError("Unknown detail structure or identity.")
    return not rows


def _safe_decimal(item, key):
    if type(item) not in {int, Decimal, str}:
        return None
    if type(item) is Decimal:
        if not item.is_finite() or item.adjusted() > 14 or item.as_tuple().exponent < -6:
            return None
        source = format(item, "f")
    else:
        source = str(item)
    if _DECIMAL.fullmatch(source) is None:
        return None
    number = Decimal(source)
    ceiling = (Decimal("1000") if key in _RATE_FIELDS else
               Decimal("1000000") if key in _PRICE_FIELDS else Decimal("1000000000000000"))
    return source if number <= ceiling else None


def _project_field(key, item):
    if item is None:
        return {"status": "PRESENT_UNPROJECTED"}
    if key in _NUMERIC_FIELDS:
        safe = _safe_decimal(item, key)
        return {"status": "PROJECTED", "value": safe, "unit_status": "NOT_VALIDATED"} if safe is not None else {"status": "INVALID"}
    if key == "traderNameAbbr":
        return ({"status": "PROJECTED", "value": "ABC_MATCH"}
                if type(item) is str and item in {"0002", "农业银行", "中国农业银行"}
                else {"status": "PRESENT_UNPROJECTED"})
    if key in _TIME_FIELDS:
        if type(item) is not str or len(item) > 25:
            return {"status": "INVALID"}
        try:
            if _TIMESTAMP.fullmatch(item):
                # datetime.fromisoformat normalizes offsets such as +08:60;
                # keep the wire value only if its literal offset is valid.
                if not item.endswith("Z") and (int(item[-5:-3]) > 23 or int(item[-2:]) > 59):
                    return {"status": "INVALID"}
                parsed = datetime.fromisoformat(item.replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    return {"status": "INVALID"}
                kind = "DATETIME_ZONED"
            elif _DATETIME_UNZONED.fullmatch(item):
                datetime.strptime(item, "%Y-%m-%d %H:%M:%S" if len(item) == 19 else "%Y-%m-%d %H:%M")
                kind = "DATETIME_UNZONED"
            elif _TIME_ONLY.fullmatch(item):
                datetime.strptime(item, "%H:%M:%S" if len(item) == 8 else "%H:%M")
                kind = "TIME_ONLY_UNZONED"
            else:
                return {"status": "INVALID"}
        except ValueError:
            return {"status": "INVALID"}
        return {"status": "PROJECTED", "value": item, "time_kind": kind, "time_status": "NOT_VALIDATED"}
    return {"status": "PRESENT_UNPROJECTED"}


def _projection(value, code, body_sha256, fetched_at):
    rows = []
    detail_data = value.get("data")
    detail_rows = detail_data.get("list", []) if value.get("success") is True and isinstance(detail_data, dict) else []
    groups = (("data.list", detail_rows, _DETAIL_FIELDS),) if code is not None else (
        ("cashBondList", value["cashBondList"], _CASH_FIELDS),
        ("newIssueBondList", value["newIssueBondList"], _NEW_ISSUE_FIELDS),
    )
    for group, source_rows, fields in groups:
        for index, row in enumerate(source_rows):
            row_code = row.get("bondCode")
            if type(row_code) is not str or row_code not in _CODES or (code is not None and row_code != code):
                continue
            if len(rows) >= 64:
                raise ValueError("Projection row limit exceeded.")
            projected = {}
            for key in sorted(fields - {"bondCode"}):
                if key not in row:
                    continue
                projected[key] = {"path": f"$.{group}[{index}].{key}", **_project_field(key, row[key])}
            rows.append({"bond_code": row_code, "bond_code_path": f"$.{group}[{index}].bondCode",
                         "body_sha256": body_sha256, "fetched_at": fetched_at,
                         "projection_version": "chinabond-six-bond-v2", "fields": projected})
    return {"projection_version": "chinabond-six-bond-v2", "body_sha256": body_sha256,
            "fetched_at": fetched_at, "source_status": "NOT_VALIDATED", "rows": rows}


class ChinaBondAssessment:
    """One exclusive, non-resumable phase with at most two quotes and six details."""

    def __init__(self, phase_dir):
        self._phase = Path(phase_dir).absolute()
        _secure_path(self._phase)
        self._phase.mkdir(mode=0o700, exist_ok=False)
        self._date = _utcnow().astimezone(_SHANGHAI).date()
        self._git_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[3],
            text=True, encoding="ascii").strip()
        if re.fullmatch(r"[a-f0-9]{40}", self._git_sha) is None:
            raise ValueError("Unknown execution Git identity.")
        self._lock = threading.Lock()
        self._count, self._quotes = 0, 0
        self._details = set()
        self._last_send = self._last_quote = None
        self._blocked = False
        self._blocked_endpoints = set()
        _write_once(self._phase / "phase.json", _json_bytes({
            "contract_version": "ACR-004-v1", "git_sha": self._git_sha,
            "assessment_day": self._date.isoformat(), "timezone": "Asia/Shanghai",
            "source_status": "NOT_VALIDATED", "resume_allowed": False,
        }))

    def quote(self):
        return self._request(_QUOTE, _quote_body(self._date), "application/json", None)

    def detail(self, bond_code):
        if type(bond_code) is not str or bond_code not in _CODES:
            raise ValueError("Unapproved bond identity.")
        return self._request(_DETAIL, ("bondCode=" + bond_code).encode("ascii"),
                             "application/x-www-form-urlencoded; charset=UTF-8", bond_code)

    def _request(self, target, request_body, request_mime, code):
        # A leading underscore is not an allowlist. Independently bind all four
        # components before any DNS, attempt reservation or evidence write.
        if type(target) is not str or type(request_mime) is not str:
            raise ValueError("Exact literal target and MIME strings are required.")
        quote = (target == _QUOTE and code is None and request_mime == "application/json"
                 and type(request_body) is bytes and request_body == _quote_body(self._date))
        detail = (target == _DETAIL and type(code) is str and code in _CODES
                  and request_mime == "application/x-www-form-urlencoded; charset=UTF-8"
                  and type(request_body) is bytes and request_body == ("bondCode=" + code).encode("ascii"))
        if not quote and not detail:
            raise ValueError("Unapproved exact assessment request.")
        # Serializing the whole bounded attempt makes reservations, intervals,
        # failure latch and exclusive evidence writes atomic across callers.
        with self._lock:
            if (self._blocked or target in self._blocked_endpoints or self._count >= 8 or (code is None and self._quotes >= 2)
                    or (code is not None and code in self._details)):
                raise ValueError("Phase is blocked or its fixed request budget is spent.")
            self._count += 1  # No failure can refund/rebuild a reserved attempt.
            if code is None:
                self._quotes += 1
            else:
                self._details.add(code)
            attempt_dir = self._phase / f"{self._count:02d}"
            _secure_path(attempt_dir)
            attempt_dir.mkdir(mode=0o700, exist_ok=False)
            record = {
                "method": "POST", "target": target, "request_body": request_body.decode("ascii"),
                "request_body_sha256": hashlib.sha256(request_body).hexdigest(),
                "request_content_type": request_mime, "started_at": _utcnow().isoformat(),
                "completed_at": None, "dns_addresses": [], "status_code": None,
                "http_success": False, "mime_type": None, "location": None,
                "location_present": False,
                "content_encoding": None,
                "encoding_supported": None, "wire_complete": False,
                "location_redacted": False, "schema_valid": False, "missing": False,
                "body_sha256": None, "prefix_sha256": None, "body_path": None,
                "projection_path": None, "projection_sha256": None,
                "body_retention": "NO_RESPONSE",
                "truncated": False, "size": 0, "reason": None, "git_sha": self._git_sha,
                "contract_version": "ACR-004-v1", "parser_version": "chinabond-assessment-json-v3",
                "source_status": "NOT_VALIDATED", "tls_verify": True, "trust_env": False,
                "transport_retries": 0, "attempt_limit": 1,
            }
            body = bytearray()
            received, complete = False, False
            now = _monotonic()
            deadlines = [now]
            if self._last_send is not None:
                deadlines.append(self._last_send + 5)
            if code is None and self._last_quote is not None:
                deadlines.append(self._last_quote + 60)
            deadline = max(deadlines)
            delay = deadline - now
            if not math.isfinite(now) or not math.isfinite(delay) or delay > 60 or delay < 0:
                record["reason"] = "CLOCK_BUDGET"
            elif delay:
                _sleep(delay)
                wake = _monotonic()
                if not math.isfinite(wake) or wake < deadline:
                    record["reason"] = "CLOCK_BUDGET"
            if record["reason"] is None and _utcnow().astimezone(_SHANGHAI).date() != self._date:
                record["reason"] = "DATE_ROLLOVER"
            if record["reason"] is None:
                try:
                    addresses = public_addresses(_HOST)
                    record["dns_addresses"] = sorted({str(ipaddress.ip_address(address)) for address in addresses})
                    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
                        raise ValueError("Not wholly public.")
                except (OSError, ValueError, TypeError):
                    record["reason"] = "DNS_BLOCK"
                    self._blocked = True
            if record["reason"] is None and _utcnow().astimezone(_SHANGHAI).date() != self._date:
                record["reason"] = "DATE_ROLLOVER"
            if record["reason"] is None:
                try:
                    # Explicit transport settings matter: Client trust_env cannot
                    # alter an already-created transport's SSL context.
                    limits = httpx.Limits(max_connections=1, max_keepalive_connections=0)
                    transport = httpx.HTTPTransport(verify=True, trust_env=False, retries=0, limits=limits)
                    with httpx.Client(transport=transport, auth=None, cookies={}, trust_env=False,
                                      follow_redirects=False, timeout=httpx.Timeout(10, connect=5)) as client:
                        if _utcnow().astimezone(_SHANGHAI).date() != self._date:
                            raise _DateRollover
                        with client.stream("POST", target, content=request_body,
                                           headers={"Content-Type": request_mime, "Accept": "application/json",
                                                    "Accept-Encoding": "identity"}) as response:
                            received = True
                            record["status_code"] = response.status_code
                            record["http_success"] = 200 <= response.status_code <= 299
                            mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                            record["mime_type"] = "application/json" if mime == "application/json" else "UNKNOWN"
                            encoding = response.headers.get("Content-Encoding", "")
                            record["content_encoding"] = encoding if encoding in {"", "identity", "gzip", "deflate", "br"} else "UNKNOWN"
                            record["encoding_supported"] = encoding in {"", "identity"}
                            if not record["encoding_supported"]:
                                record["reason"] = "UNSUPPORTED_ENCODING"
                                self._blocked_endpoints.add(target)
                            # Location is an arbitrary upstream string; even a
                            # hostname can carry a token. Retain presence only.
                            record["location_present"] = bool(response.headers.get("Location", ""))
                            record["location_redacted"] = record["location_present"]
                            if not record["http_success"]:
                                self._blocked_endpoints.add(target)
                                if response.status_code in {401, 403, 412, 429} or response.status_code >= 500:
                                    self._blocked = True
                            stream_start = _monotonic()
                            # No HTTPX content decoder is ever invoked. Each
                            # response is bounded in wire bytes, and only identity
                            # bytes can be interpreted as UTF-8 JSON.
                            for chunk in response.iter_raw():
                                room = _LIMIT - len(body)
                                body.extend(chunk[:room])
                                if len(chunk) > room:
                                    record["reason"] = "SIZE_LIMIT"
                                    break
                                if _monotonic() - stream_start > 30:
                                    record["reason"] = "STREAM_TIMEOUT"
                                    self._blocked = True
                                    break
                            else:
                                complete = True
                except _DateRollover:
                    record["reason"] = "DATE_ROLLOVER"
                except httpx.HTTPError:
                    record["reason"] = "TRANSPORT_BLOCK"
                    self._blocked = True
                finally:
                    # Reserve the next interval from completion, after any
                    # transport/client construction. This is conservative
                    # relative to the actual wire send, including failures.
                    self._last_send = _monotonic()
                    if code is None:
                        self._last_quote = self._last_send
            if received:
                record["truncated"] = not complete
                record["wire_complete"] = complete
                record["size"] = len(body)
                digest = hashlib.sha256(body).hexdigest()
                unsupported_encoding = record["encoding_supported"] is False
                record["body_sha256" if complete else "prefix_sha256"] = digest
                record["body_retention"] = "NOT_RETAINED"
                # Never persist response bytes, even if all fields look safe.
                # Only a reviewed fixed-path/closed-type projection may be
                # written after a complete successful identity-encoded JSON.
                if record["reason"] is None:
                    if unsupported_encoding:
                        record["reason"] = "UNSUPPORTED_ENCODING"
                    elif not record["http_success"]:
                        record["reason"] = "HTTP_REJECTED"
                    elif record["mime_type"] != "application/json":
                        record["reason"] = "MIME_UNKNOWN"
                    else:
                        try:
                            value = _parse(bytes(body))
                        except (ValueError, UnicodeError, RecursionError):
                            record["reason"] = "JSON_INVALID"
                        else:
                            try:
                                record["missing"] = _schema(value, code)
                            except ValueError:
                                record["reason"] = "SCHEMA_UNKNOWN"
                            else:
                                record["schema_valid"] = True
                                record["reason"] = "MISSING" if record["missing"] else "SCHEMA_VALID_ONLY"
                                try:
                                    projected = _projection(value, code, digest, _utcnow().isoformat())
                                except ValueError:
                                    record["reason"] = "PROJECTION_REJECTED"
                                    record["schema_valid"] = False
                                else:
                                    projection_bytes = _json_bytes(projected)
                                    projection_path = attempt_dir / "projection.json"
                                    _write_once(projection_path, projection_bytes)
                                    record["projection_path"] = str(projection_path)
                                    record["projection_sha256"] = hashlib.sha256(projection_bytes).hexdigest()
            record["completed_at"] = _utcnow().isoformat()
            if record["reason"] in {"MIME_UNKNOWN", "JSON_INVALID", "SCHEMA_UNKNOWN", "PROJECTION_REJECTED", "SIZE_LIMIT"}:
                self._blocked_endpoints.add(target)
            metadata_path = attempt_dir / "metadata.json"
            record["metadata_path"] = str(metadata_path)
            _write_once(metadata_path, _json_bytes(record))
            return record
