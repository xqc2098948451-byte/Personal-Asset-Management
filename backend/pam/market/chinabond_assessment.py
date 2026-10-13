"""ACR-002 manual private assessment, never a business source or production adapter.

Only quote() and detail(code) can perform network requests. No database imports,
source registration, financial normalization, scheduler or generic POST surface.
"""
from datetime import datetime, timezone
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
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import httpx

from .http import public_addresses


_HOST = "www.chinabond.com.cn"
_QUOTE = "https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation"
_DETAIL = "https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode"
_CODES = frozenset({"250420", "230407", "250220", "269953", "2604106", "260016"})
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
_OPAQUE_TEXT_FIELDS = frozenset({"remark", "issueInfoStr"})
_REVIEWED_TEXT = re.compile(r"[\u3400-\u9fffA-Z0-9 .,:/%％()+\-—·]{0,128}\Z")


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


def _secret_key(value):
    key = re.sub(r"[^a-z0-9]", "", value.lower())
    return (key in {"authorization", "cookie", "setcookie", "password", "passwd", "secret",
                    "credentials", "credential", "otp", "session", "sessionid", "sessionkey",
                    "apikey", "accesskey", "csrf", "xsrf"}
            or any(marker in key for marker in ("token", "password", "credential", "session", "csrf", "xsrf",
                                             "secret", "apikey", "accesskey", "privatekey", "cookie", "authorization")))


def _has_secret(body):
    # Inspect keys even in duplicate-key, malformed, non-UTF8 or truncated JSON.
    # Unicode JSON escapes must not bypass key recognition. Never save values.
    text = body.decode("utf-8", errors="replace")
    for match in re.finditer(r'"(?:[^"\\]|\\.)*"\s*:', text):
        try:
            key = json.loads(match.group().rsplit(":", 1)[0].strip())
        except (ValueError, RecursionError):
            return True
        if _secret_key(key):
            return True
    # Explicit credentials can occur in an otherwise reviewed scalar field.
    # Decode JSON strings before scanning so escaped delimiters cannot bypass
    # denial. This detects obvious markers, not arbitrary encoded secrets.
    for match in re.finditer(r'"(?:[^"\\]|\\.)*"', text):
        try:
            value = json.loads(match.group())
        except (ValueError, RecursionError):
            return True
        assignments = re.finditer(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9_-]{0,63})\s*[:=]\s*\S+", value)
        letters = re.sub(r"[^a-z]", "", value.lower())
        if (any(_secret_key(item.group(1)) for item in assignments)
                or any(marker in letters for marker in ("password", "passwd", "secret", "token", "cookie",
                                                      "authorization", "credential", "session", "apikey",
                                                      "accesskey", "privatekey", "csrf", "xsrf"))
                or re.search(r"\b(?:bearer|basic)\s+\S+", value, re.I)
                or re.search(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\b", value)
                or "PRIVATE KEY" in value.upper()):
            return True
    return False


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

    def finite_float(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError("JSON number overflowed into a nonfinite value.")
        return value

    value = json.loads(text, object_pairs_hook=pairs, parse_constant=nonfinite, parse_float=finite_float)
    if not isinstance(value, dict):
        raise ValueError("JSON root is not an object.")
    return value


def _raw_fields_approved(value, code):
    def scalar_approved(key, item):
        if item is None or type(item) in {int, float, bool}:
            return True
        if type(item) is not str or _REVIEWED_TEXT.fullmatch(item) is None:
            return False
        if key == "bondCode":
            return re.fullmatch(r"[0-9]{6,7}", item) is not None
        if key == "isinCode":
            return re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", item) is not None
        return True

    def rows_approved(rows, fields):
        return (isinstance(rows, list) and all(
            isinstance(row, dict) and row.keys() <= fields
            and all(scalar_approved(key, item) for key, item in row.items())
            # Opaque disclosure text cannot be proven secret-free by a lexical
            # blacklist. Keep its full response hash, never a raw/projection.
            and all(key not in _OPAQUE_TEXT_FIELDS or item is None or (type(item) is str and item == "")
                    for key, item in row.items())
            for row in rows))

    if code is None:
        return (value.keys() == {"cashBondList", "newIssueBondList"}
                and rows_approved(value["cashBondList"], _CASH_FIELDS)
                and rows_approved(value["newIssueBondList"], _NEW_ISSUE_FIELDS))
    if not value.keys() <= {"success", "data"} or type(value.get("success")) is not bool:
        return False
    data = value.get("data")
    if data is None:
        return value["success"] is False
    return (isinstance(data, dict) and data.keys() == {"list"}
            and rows_approved(data["list"], _DETAIL_FIELDS))


def _schema(value, code):
    if not _raw_fields_approved(value, code):
        raise ValueError("Unreviewed response fields or structure.")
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


def _safe_location(value):
    if not value:
        return None, False
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or any(ord(char) < 32 for char in value)):
            return None, True
        host = parsed.hostname
        if ":" in host:
            host = "[" + host + "]"
        if parsed.port:
            host += ":" + str(parsed.port)
        # Path segments can carry one-time login/challenge tokens too. Only the
        # new origin is needed for separate review; no redirect is followed.
        safe = urlunsplit((parsed.scheme, host, "", "", ""))
        return safe, True
    except ValueError:
        return None, True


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
            "contract_version": "ACR-002-v1", "git_sha": self._git_sha,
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
                "content_encoding": None, "content_encoding_sha256": None,
                "encoding_supported": None, "wire_complete": False,
                "location_redacted": False, "schema_valid": False, "missing": False,
                "body_sha256": None, "prefix_sha256": None, "body_path": None,
                "body_retention": "NO_RESPONSE",
                "truncated": False, "size": 0, "reason": None, "git_sha": self._git_sha,
                "contract_version": "ACR-002-v1", "parser_version": "chinabond-assessment-json-v1",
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
                            record["mime_type"] = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                            encoding = response.headers.get("Content-Encoding", "")
                            record["content_encoding"] = encoding if encoding in {"", "identity", "gzip", "deflate", "br"} else "UNKNOWN"
                            record["content_encoding_sha256"] = hashlib.sha256(encoding.encode("utf-8")).hexdigest()
                            record["encoding_supported"] = encoding in {"", "identity"}
                            if not record["encoding_supported"]:
                                record["reason"] = "UNSUPPORTED_ENCODING"
                                self._blocked_endpoints.add(target)
                            record["location"], record["location_redacted"] = _safe_location(response.headers.get("Location", ""))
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
                record["body_sha256" if complete and not unsupported_encoding else "prefix_sha256"] = digest
                secret = not unsupported_encoding and _has_secret(body)
                if secret:
                    record["reason"] = "SECRET_REJECTED"
                    record["body_retention"] = "HASH_ONLY_SECRET_REJECTED"
                    self._blocked = True
                elif unsupported_encoding:
                    # This hash describes only captured encoded wire bytes, not
                    # a decoded body. wire_complete separately records EOF.
                    record["body_retention"] = "HASH_ONLY_UNSUPPORTED_WIRE_ENCODING"
                else:
                    # Unexpected MIME and unparseable bytes cannot reliably be
                    # checked for HTML/form/session secrets. Hash-only denial is
                    # not described as preserved raw evidence. A safe structured
                    # JSON prefix can be archived but is never a complete hash.
                    # Parsing alone does not exclude unknown credential fields:
                    # raw retention also requires the reviewed field allowlist.
                    value = None
                    if record["mime_type"] == "application/json":
                        try:
                            value = _parse(bytes(body))
                        except (ValueError, UnicodeError, RecursionError):
                            pass
                    approved = value is not None and _raw_fields_approved(value, code)
                    if approved:
                        raw_path = attempt_dir / (digest + (".body" if complete else ".prefix"))
                        _write_once(raw_path, bytes(body))
                        record["body_path"] = str(raw_path)
                        record["body_retention"] = "SAFE_JSON_RAW" if complete else "SAFE_JSON_PREFIX"
                    elif value is not None:
                        record["body_retention"] = "HASH_ONLY_UNREVIEWED_FIELDS"
                    else:
                        record["body_retention"] = "HASH_ONLY_UNSAFE_OR_UNPARSEABLE"
                    if record["reason"] is None:
                        if not record["http_success"]:
                            record["reason"] = "HTTP_REJECTED"
                        elif record["mime_type"] != "application/json":
                            record["reason"] = "MIME_UNKNOWN"
                        elif value is None:
                            record["reason"] = "JSON_INVALID"
                        else:
                            try:
                                record["missing"] = _schema(value, code)
                            except ValueError:
                                record["reason"] = "SCHEMA_UNKNOWN"
                            else:
                                record["schema_valid"] = True
                                record["reason"] = "MISSING" if record["missing"] else "SCHEMA_VALID_ONLY"
            record["completed_at"] = _utcnow().isoformat()
            if record["reason"] in {"MIME_UNKNOWN", "JSON_INVALID", "SCHEMA_UNKNOWN", "SIZE_LIMIT"}:
                self._blocked_endpoints.add(target)
            metadata_path = attempt_dir / "metadata.json"
            record["metadata_path"] = str(metadata_path)
            _write_once(metadata_path, _json_bytes(record))
            return record
