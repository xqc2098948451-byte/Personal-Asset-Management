"""Bounded public collector plumbing; runtime admission belongs to its caller.

The injected transport(url, method='POST', timeout=25) must apply the existing
host policy, lease, resource and source budgets and return original bytes. This
module supplies no HTTP client, permanent job, retry loop or source registration.
"""
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlencode

from pam.core.errors import PersistenceBusy
from pam.core.values import require_utc, utc_now
from pam.jobs.collection_diagnostics import request, source_result, stage
from .weighted_yield import CURVE_WEIGHTS, SOURCE_ENDPOINT, inspect_closing_curve
from .yield_store import METADATA_URL, SHANGHAI, parse_metadata, publish_bundle, retain_curve_capture


def collect_benchmark(transport, *, at, guard=lambda: None, write_guard=lambda: None, clock=None,
                      attempt_id=None):
    """At most one metadata + five serial curve POSTs, after 17:15 Shanghai."""
    from .yield_models import YieldBenchmarkSnapshot
    require_utc(at)
    guard()
    local = at.astimezone(SHANGHAI)
    if local.time() < time(17, 15):
        return {"status": "SKIPPED", "reason": "YIELD_BEFORE_CLOSE_WINDOW", "requests": 0}
    start = datetime.combine(local.date(), time.min, SHANGHAI).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    if YieldBenchmarkSnapshot.objects.filter(captured_at__gte=start, captured_at__lt=end).exists():
        return {"status": "SKIPPED", "reason": "YIELD_CAPTURE_DAY_ALREADY_SUCCEEDED", "requests": 0}
    requests = 0

    def fetch(url):
        nonlocal requests
        guard()
        if requests >= 6:
            raise ValueError("YIELD_REQUEST_BUDGET_EXHAUSTED")
        requests += 1
        raw = transport(url, method="POST", timeout=25)
        guard()
        return raw

    with request('METADATA'):
        metadata = fetch(METADATA_URL)
        with stage('parse', default_error='VALIDATION'):
            business_date = parse_metadata(metadata)
    if business_date > local.date():
        raise ValueError("YIELD_METADATA_FUTURE_DATE")
    existing = YieldBenchmarkSnapshot.objects.filter(business_date=business_date).order_by("-captured_at", "-id").first()
    if existing is not None:
        existing.clean()
        source_result('METADATA', 'update', 'UNCHANGED', 'YIELD_BUSINESS_DATE_ALREADY_PRESENT',
                      business_date=business_date)
        return {"status": "SKIPPED", "reason": "YIELD_BUSINESS_DATE_ALREADY_PRESENT", "requests": requests,
                "business_date": business_date.isoformat()}
    captures = []
    for code, _ in CURVE_WEIGHTS:
        query = urlencode({"lang": "CN", "bondType": code, "interestRateDate": business_date.isoformat(),
                           "maturityYield": "1", "currentYield": "", "futureYield": ""})
        url = SOURCE_ENDPOINT + "?" + query
        with request(code):
            body = fetch(url)
            captures.append((url, body))
            if attempt_id is None:
                continue
            try:
                with stage('parse', default_error='VALIDATION'):
                    capture = inspect_closing_curve(body, code, business_date, request_url=url)
            except ValueError:
                capture = {'points': {}, 'issues': {}, 'failure': 'YIELD_CURVE_RESPONSE_INVALID'}
            if capture.get('failure'):
                source_result(code, 'validate', 'FAILED', capture['failure'], business_date=business_date)
            for months, reason in capture['issues'].items():
                source_result(code, 'validate', 'PARTIAL' if capture['points'] else 'FAILED', reason,
                              tenor_months=int(months), business_date=business_date)
            try:
                with stage('persist'):
                    saved = retain_curve_capture(code, business_date, (clock or utc_now)(), attempt_id, capture,
                                                 write_guard=write_guard)
            except PersistenceBusy:
                source_result(code, 'persist', 'FAILED', 'YIELD_CURVE_CAPTURE_DB_LOCKED',
                              business_date=business_date)
                continue
            if saved and capture['points']:
                source_result(code, 'persist', 'OK', 'YIELD_CURVE_POINTS_RETAINED',
                              count=len(capture['points']), business_date=business_date)
    completed_at = (clock or utc_now)()
    row = publish_bundle(metadata, captures, captured_at=completed_at, guard=guard, write_guard=write_guard)
    source_result(None, 'publish', 'PUBLISHED', 'YIELD_COMPLETE', count=1, business_date=row.business_date)
    return {"status": "PUBLISHED", "reason": None, "requests": requests,
            "snapshot_id": str(row.pk), "business_date": row.business_date.isoformat()}
