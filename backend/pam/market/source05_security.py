"""ACR-010/v1 and ACR-019/v2 exact gates; no business or source admission.

The ignored issuerAcct field has user-accepted residual role risk, not a proven
public/account/authentication role. This module returns no upstream data.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException
import hashlib
import json
from pathlib import Path
import re
from .official_profiles import CHINABOND_ABC_0002, quote_profile


_ENDPOINT = "https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation"
_VERSION = "S05-REAL-OBSERVED-STRICT-v1"
_VERSION_V2 = "S05-REAL-OBSERVED-STRICT-v2"
_RISK = "USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK"
_REQUEST_KEYS = frozenset({"quotationDate", "traderCode", "bondFeature", "bondNameAbbr", "remTerm", "sortInfoForFirstTab", "sortInfoForSecondTab"})
_PROFILE_PATH = Path(__file__).with_name("data") / "source05-shape-v1.json"
_PROFILE_SHA256 = "8d5bdc64575db67d1ce8eeb9afa613bea3221c5f4fe09fe582f10bf99edfd54a"
_PROFILE_V2_PATH = Path(__file__).with_name("data") / "source05-shape-v2.json"
_PROFILE_V2_SHA256 = "0d4caafcbe3faa5ec5fb94126eaf29158a0e947d4689c376ecefb7bb7f3826bf"
_LIMIT = 2 * 1024 * 1024
_MAX_DEPTH = 32
_MAX_ARRAY = 10000
_MAX_NODES = 200000
_ISSUER_PATH = "$.cashBondList[].issuerAcct"
_NEWISSUE_ISSUER_PATH = "$.newIssueBondList[].issuerAcct"
_ISSUER_PATTERN = re.compile(r"[A-Za-z][0-9]{10}", re.ASCII)
# Keep the established K01..K19 and V01..V06 semantics. Only K02 at the
# complete, validated exact issuer path is excepted; legacy detectors are intact.
_KEY_WORDS = ("account", "acct", "cookie", "token", "session", "password", "passwd", "secret", "auth", "credential", "customer", "client", "user", "login", "identitycard", "mobile", "telephone", "email", "privatekey")
_VALUE_PATTERNS = tuple(re.compile(pattern, re.I) for pattern in (
    r"\bBearer\s+\S+", r"\bBasic\s+[A-Za-z0-9+/=]+",
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
    r"(?:account|password|cookie|token|session|authorization)\s*[:=]",
    r"\b\d{16,19}\b", r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
))


@dataclass(frozen=True, slots=True)
class SecurityResult:
    """accepted is this gate only; never permission to persist/use a response."""
    accepted: bool
    reason: str
    risk_acceptance: str | None = None


class _Reject(Exception):
    """Only closed local categories; no upstream key, value, path or exception."""


_NON_ABC_STRING_MAX_OVERRIDES = {
    "$.cashBondList[].traderNameAbbrEn": 128,
    "$.cashBondList[].traderNameAbbr": 64,
    "$.cashBondList[].bondNameAbbr": 32,
    "$.cashBondList[].remTerm": 16,
    "$.cashBondList[].remTermEn": 16,
    "$.newIssueBondList[].traderNameAbbrEn": 128,
    "$.newIssueBondList[].traderNameAbbr": 64,
    "$.newIssueBondList[].bondNameAbbr": 32,
    "$.newIssueBondList[].remTerm": 16,
    "$.newIssueBondList[].remTermEn": 16,
}


def _context(endpoint, method, request, mime, schema_version, profile_id):
    try:
        profile = quote_profile(profile_id=profile_id)
    except ValueError:
        raise _Reject("CONTEXT_REJECTED") from None
    if (type(endpoint) is not str or endpoint != _ENDPOINT
            or type(method) is not str or method != "POST"
            or type(schema_version) is not str or schema_version not in (_VERSION, _VERSION_V2)
            or (schema_version == _VERSION and profile != CHINABOND_ABC_0002)
            or type(request) is not dict
            or any(type(key) is not str or type(value) is not str for key, value in request.items())
            or set(request) != _REQUEST_KEYS
            or request["traderCode"] != profile.trader_code
            or any(request[key] != "" for key in _REQUEST_KEYS - {"quotationDate", "traderCode"})):
        raise _Reject("CONTEXT_REJECTED")
    day = request["quotationDate"]
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day, re.ASCII) is None:
        raise _Reject("CONTEXT_REJECTED")
    try:
        date.fromisoformat(day)
    except ValueError:
        raise _Reject("CONTEXT_REJECTED") from None
    if (type(mime) is not str or len(mime) > 128 or re.fullmatch(
            r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?\s*',
            mime, re.I | re.ASCII) is None):
        raise _Reject("MIME_REJECTED")
    return profile


def _parse_json(body):
    if type(body) is not bytes or len(body) > _LIMIT:
        raise _Reject("SIZE_REJECTED")
    try:
        text = body.decode("utf-8", errors="strict")
        depth = 0
        quoted = escaped = False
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
                if depth > _MAX_DEPTH:
                    raise ValueError()
            elif char in "]}":
                depth -= 1

        def pairs(items):
            result = {}
            for key, item in items:
                if key in result:
                    raise ValueError()
                result[key] = item
            return result

        def nonfinite(_):
            raise ValueError()

        value = json.loads(text, object_pairs_hook=pairs, parse_float=Decimal, parse_constant=nonfinite)
        if type(value) is not dict:
            raise ValueError()
        return value
    except (ValueError, UnicodeError, RecursionError, OverflowError, DecimalException):
        raise _Reject("JSON_REJECTED") from None


def _profile(schema_version=_VERSION):
    try:
        if schema_version == _VERSION:
            path, digest = _PROFILE_PATH, _PROFILE_SHA256
        elif schema_version == _VERSION_V2:
            path, digest = _PROFILE_V2_PATH, _PROFILE_V2_SHA256
        else:
            raise ValueError()
        raw = path.read_bytes()
        if len(raw) > 65536:
            raise ValueError()
        profile = _parse_json(raw)
        canonical = json.dumps(profile, ensure_ascii=True, sort_keys=True,
                               separators=(",", ":"), allow_nan=False).encode("ascii")
        if hashlib.sha256(canonical).hexdigest() != digest:
            raise ValueError()
        return profile
    except (OSError, ValueError, TypeError, _Reject):
        raise _Reject("PROFILE_REJECTED") from None


def _kind(value):
    return {dict: "OBJECT", list: "ARRAY", str: "STRING", int: "INTEGER",
            Decimal: "DECIMAL", bool: "BOOLEAN", type(None): "NULL"}.get(type(value), "UNKNOWN")


def _shape(value, profile, *, allow_non_abc_bounds=False):
    pending = [(value, "$", 0)]
    nodes = 0
    while pending:
        item, path, depth = pending.pop()
        nodes += 1
        if nodes > _MAX_NODES or depth > _MAX_DEPTH:
            raise _Reject("BUDGET_REJECTED")
        if type(item) is dict:
            row = profile["objects"].get(path)
            if row is None or set(item) - set(row["fields"]):
                raise _Reject("SHAPE_REJECTED")
            fields = row["fields"]
            if any(info["required_observed"] and key not in item for key, info in fields.items()):
                raise _Reject("SHAPE_REJECTED")
            for key, child in item.items():
                if _kind(child) not in fields[key]["types"]:
                    raise _Reject("SHAPE_REJECTED")
                pending.append((child, path + "." + key, depth + 1))
        elif type(item) is list:
            row = profile["arrays"].get(path)
            if row is None or len(item) > _MAX_ARRAY:
                raise _Reject("SHAPE_REJECTED")
            for child in item:
                if _kind(child) not in row["item_types"]:
                    raise _Reject("SHAPE_REJECTED")
                pending.append((child, path + "[]", depth + 1))
        else:
            row = profile["scalars"].get(path)
            if row is None or _kind(item) not in row["types"]:
                raise _Reject("SHAPE_REJECTED")
            bounds = row["string_length_bounds_observed"]
            max_len = bounds[1] if bounds is not None else None
            if allow_non_abc_bounds and max_len is not None:
                override = _NON_ABC_STRING_MAX_OVERRIDES.get(path)
                if override is not None and override > max_len:
                    max_len = override
            if type(item) is str and (max_len is None or len(item) > max_len):
                raise _Reject("SHAPE_REJECTED")
    if profile["unknown_field_policy"] != "REJECT":
        raise _Reject("PROFILE_REJECTED")


def _sensitive(value, schema_version=_VERSION):
    issuer_paths = (_ISSUER_PATH, _NEWISSUE_ISSUER_PATH) if schema_version == _VERSION_V2 else (_ISSUER_PATH,)
    pending = [(value, "$")]
    key_hit = value_hit = issuer_invalid = role_used = False
    while pending:
        item, path = pending.pop()
        if type(item) is dict:
            for key, child in item.items():
                child_path = path + "." + key
                for index, word in enumerate(_KEY_WORDS, 1):
                    if word in key.lower():
                        exact_exception = (index == 2 and child_path in issuer_paths
                            and type(child) is str and _ISSUER_PATTERN.fullmatch(child) is not None)
                        if exact_exception:
                            role_used = True
                        else:
                            key_hit = True
                pending.append((child, child_path))
        elif type(item) is list:
            pending.extend((child, path + "[]") for child in item)
        elif type(item) is str:
            # Shape upper bounds are <=45 chars. Retain the complete-scan guard
            # explicitly; a long unscanned subject can never pass this gate.
            if len(item) > 2048:
                raise _Reject("BUDGET_REJECTED")
            if path in issuer_paths and _ISSUER_PATTERN.fullmatch(item) is None:
                issuer_invalid = True
            for pattern in _VALUE_PATTERNS:
                if pattern.search(item):
                    value_hit = True
    # No early success on an excepted issuer key: every subsequent value/row
    # is scanned before returning any passing result.
    if issuer_invalid:
        raise _Reject("ISSUER_SHAPE_REJECTED")
    if key_hit:
        raise _Reject("SENSITIVE_KEY_REJECTED")
    if value_hit:
        raise _Reject("SENSITIVE_VALUE_REJECTED")
    return role_used


def validate_source05_response(body: bytes, *, endpoint: str, method: str,
        request: dict, mime: str, schema_version: str, profile_id=None) -> SecurityResult:
    """Validate a fixed versioned gate, ignoring issuerAcct for all business use.

    No caller-supplied schema, allowlist or admission boolean is accepted. A
    positive result does not admit a transport, body, collector, quote or source.
    Formal schema acceptance is a separately reviewed immutable repository record.
    """
    try:
        profile = _context(endpoint, method, request, mime, schema_version, profile_id)
        value = _parse_json(body)
        _shape(value, _profile(schema_version), allow_non_abc_bounds=(profile != CHINABOND_ABC_0002))
        role_used = _sensitive(value, schema_version)
        return SecurityResult(True, "EXACT_SCHEMA_SECURITY_GATE_PASSED", _RISK if role_used else None)
    except _Reject as exc:
        return SecurityResult(False, str(exc))
