"""Offline complete-bundle publication; GET/read paths never collect or write."""
from datetime import date
from hashlib import sha256
from itertools import islice
import json
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from .contracts import canonical
from .weighted_yield import CURVE_WEIGHTS, YIELD_KIND, parse_closing_curve, calculate_weighted_benchmark


VERSION = "UDR015_PUBLIC_BUNDLE_V1"
METADATA_URL = "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvCurvData"
SHANGHAI = ZoneInfo("Asia/Shanghai")
_MAX_BODY = 1024 * 1024
_CURVE_CAPTURE_KEY = 'market.yield.latest_curve_capture'


def digest(payload):
    return sha256(canonical(payload).encode("utf-8")).hexdigest()


def parse_metadata(body):
    if type(body) is not bytes or not body or len(body) > _MAX_BODY:
        raise ValueError("YIELD_METADATA_BODY_BOUND")

    def unique(pairs):
        values = {}
        for key, value in pairs:
            if key in values:
                raise ValueError("YIELD_METADATA_DUPLICATE_KEY")
            values[key] = value
        return values

    def nonfinite(_):
        raise ValueError("YIELD_METADATA_NONFINITE")

    try:
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique, parse_constant=nonfinite)
        if (type(payload) is not dict or set(payload) != {"head", "data", "records"}
                or payload["records"] != [] or payload["head"]["rep_code"] != "200"
                or payload["head"]["provider"] != "CWAP" or payload["head"]["version"] != "2.0"
                or type(payload["data"]) is not dict or payload["data"].get("maturityYield") != "1"):
            raise ValueError("YIELD_METADATA_SCHEMA")
        data = payload["data"]
        text = data["interestRateDateCN"]
        business_date = date.fromisoformat(text)
        if type(text) is not str or text != business_date.isoformat():
            raise ValueError("YIELD_METADATA_DATE_INVALID")
        # EN is corroboration when present, never a fallback for absent CN date.
        if "interestRateDateEN" in data:
            months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
            expected = f"{business_date.day:02} {months[business_date.month - 1]} {business_date.year}"
            if data["interestRateDateEN"] != expected:
                raise ValueError("YIELD_METADATA_DATE_CONFLICT")
        return business_date
    except (UnicodeError, json.JSONDecodeError, TypeError, KeyError, RecursionError) as exc:
        raise ValueError("YIELD_METADATA_INVALID") from exc


def _raw(body):
    if type(body) is not bytes or not body or len(body) > _MAX_BODY:
        raise ValueError("YIELD_RAW_BODY_BOUND")
    return {"raw_body": body.decode("utf-8"), "body_sha256": sha256(body).hexdigest()}


def build_bundle_payload(metadata_body, captures, *, trace=False):
    """Bind source metadata date to all five exact URLs and original raw bytes."""
    business_date = parse_metadata(metadata_body)
    captures = tuple(islice(captures, 6))
    if len(captures) != 5:
        raise ValueError("YIELD_BUNDLE_COMPLETE_REQUIRED")
    parsed, by_code = [], {}
    for capture in captures:
        if type(capture) not in {tuple, list} or len(capture) != 2:
            raise ValueError("YIELD_CAPTURE_INVALID")
        url, body = capture
        if type(url) is not str:
            raise ValueError("YIELD_CAPTURE_URL_INVALID")
        pairs = parse_qsl(urlsplit(url).query, keep_blank_values=True)
        code = dict(pairs).get("bondType")
        if trace:
            from pam.jobs.collection_diagnostics import request_item, stage
            with request_item(code), stage('parse', default_error='VALIDATION'):
                curve = parse_closing_curve(body, code, business_date, request_url=url)
        else:
            curve = parse_closing_curve(body, code, business_date, request_url=url)
        parsed.append(curve)
        by_code[code] = {"request_url": url, "request_method": "POST", **_raw(body), "parsed": curve.payload()}
    benchmark = calculate_weighted_benchmark(parsed)
    return {"version": VERSION, "business_date": business_date.isoformat(), "yield_kind": YIELD_KIND,
        "date_binding": "OFFICIAL_METADATA_AND_EXACT_REQUEST_CONTEXT",
        "publication_scope": "PUBLIC_CAPTURE_NOT_RUNTIME_SOURCE_ADMISSION",
        "metadata": {"request_url": METADATA_URL, "request_method": "POST", **_raw(metadata_body),
                     "business_date": business_date.isoformat()},
        "captures": [by_code[code] for code, _ in CURVE_WEIGHTS], "benchmark": benchmark.payload()}


def _knowledge_date(business_date, captured_at):
    require_utc(captured_at)
    if type(business_date) is not date or business_date > captured_at.astimezone(SHANGHAI).date():
        raise ValueError("YIELD_CAPTURE_DATE_INVALID")


def validate_snapshot(row):
    _knowledge_date(row.business_date, row.captured_at)
    payload = row.payload
    metadata = payload["metadata"]["raw_body"].encode("utf-8")
    captures = [(item["request_url"], item["raw_body"].encode("utf-8")) for item in payload["captures"]]
    expected = build_bundle_payload(metadata, captures)
    if (payload != expected or row.business_date.isoformat() != expected["business_date"]
            or row.payload_hash != digest(expected)):
        raise ValueError("YIELD_SNAPSHOT_BINDING")


def publish_bundle(metadata_body, captures, *, captured_at, guard=lambda: None, write_guard=lambda: None):
    """Parse before the DB boundary; one immutable insert bumps market generation."""
    from .yield_models import YieldBenchmarkSnapshot
    from pam.jobs.collection_diagnostics import stage
    with stage('validate', default_error='VALIDATION'):
        payload = build_bundle_payload(metadata_body, captures, trace=True)
    business_date = date.fromisoformat(payload["business_date"])
    _knowledge_date(business_date, captured_at)
    identity = digest(payload)
    guard()

    def save():
        write_guard()
        existing = YieldBenchmarkSnapshot.objects.filter(payload_hash=identity).first()
        if existing is not None:
            existing.clean()
            return existing
        return YieldBenchmarkSnapshot.objects.create(business_date=business_date, payload=payload,
            payload_hash=identity, captured_at=captured_at)
    with stage('persist'):
        return run_short_write(save)


def curve_capture_value():
    """Reusable scalar read for the bounded operational record."""
    from pam.jobs.models import SystemSetting
    return SystemSetting.objects.filter(key=_CURVE_CAPTURE_KEY).values_list('value', flat=True)


def latest_curve_capture():
    """Operational evidence for the latest captured round, not an input to valuation."""
    return curve_capture_value().first()


def retain_curve_capture(curve_id, business_date, observed_at, attempt_id, capture, *, write_guard):
    """One bounded record; preserve each response before proceeding to the next request."""
    from pam.jobs.models import SystemSetting
    _knowledge_date(business_date, observed_at)
    day = business_date.isoformat()

    def save():
        write_guard()
        row = SystemSetting.objects.select_for_update().filter(key=_CURVE_CAPTURE_KEY).first()
        prior = row.value if row else None
        if prior and prior['business_date'] > day:
            return False
        if prior and prior['attempt_id'] == attempt_id:
            if prior['business_date'] != day:
                raise ValueError('YIELD_CAPTURE_DATE_INVALID')
            if prior['curves'].get(curve_id) == capture:
                return True
            value = prior
        else:
            value = {'attempt_id': attempt_id, 'business_date': day, 'curves': {}}
        value['curves'][curve_id] = capture
        if row is None:
            SystemSetting.objects.create(key=_CURVE_CAPTURE_KEY, value=value)
        else:
            row.value = value
            row.version += 1
            row.save(update_fields=['value', 'version', 'updated_at'])
        return True

    return run_short_write(save, idempotent=True, max_attempts=2)


def current_benchmark(on_date):
    """Read last valid business date at/before on_date; retain its actual date."""
    from .yield_models import YieldBenchmarkSnapshot
    if type(on_date) is not date:
        raise ValueError("YIELD_QUERY_DATE_REQUIRED")
    row = YieldBenchmarkSnapshot.objects.filter(business_date__lte=on_date).order_by(
        "-business_date", "-captured_at", "-id").first()
    if row is None:
        return {"status": "MISSING", "business_date": None, "rate_fraction": None,
                "reason": "YIELD_NO_COMPLETE_BUNDLE"}
    row.clean()
    return {"status": "READY" if row.business_date == on_date else "STALE",
        "business_date": row.business_date.isoformat(), "rate_fraction": row.payload["benchmark"]["rate_fraction"],
        "rate_unit": "FRACTION", "yield_kind": YIELD_KIND, "snapshot_id": str(row.pk),
        "payload_hash": row.payload_hash, "captured_at": row.captured_at.isoformat(),
        "provenance": row.payload["benchmark"]["provenance"], "reason": None}
