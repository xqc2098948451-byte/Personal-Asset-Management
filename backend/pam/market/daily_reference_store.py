"""Pure source-bound validation and read-only current references."""
from datetime import date, time, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo
from pam.core.values import require_utc
from .contracts import canonical
from .daily_reference_contracts import VERSION, feed_catalog, feed, source_spec, sge_path
from .daily_reference_parsers import parse_close
from .trading_calendars import get_calendar

SHANGHAI = ZoneInfo("Asia/Shanghai")
REASONS = frozenset({"REFERENCE_PUBLISHED", "REFERENCE_SOURCE_LAG", "REFERENCE_SAME_DAY_CONFLICT",
    "REFERENCE_HTTP_REJECTED", "REFERENCE_PARSE_FAILED", "REFERENCE_NETWORK_FAILED", "REFERENCE_RETRY_AFTER"})


def digest(payload):
    return sha256(canonical(payload).encode()).hexdigest()


def target_date(key, at):
    require_utc(at)
    if key=='XAU_CFD':
        local=at.astimezone(ZoneInfo('America/New_York'))
        cutoff=local.date()-timedelta(days=local.time()<time(18))
        while cutoff.weekday()>=5: cutoff-=timedelta(days=1)
        return cutoff
    calendar = get_calendar(feed(key)["calendar"])
    local = at.astimezone(ZoneInfo(calendar.timezone))
    cutoff = local.date() - timedelta(days=local.time() < time(18 if key == "SGE_AU9999" else 16))
    if not calendar.coverage_start <= cutoff <= calendar.coverage_end:
        raise ValueError("REFERENCE_CALENDAR_UNCOVERED")
    return max(day for day in calendar.trading_dates if day <= cutoff)


def request_url(key, day, *, legacy=False):
    if legacy:
        from .daily_reference_legacy_contracts import source_spec as specs
        spec=specs(key)
    else: spec = source_spec(key)
    path = sge_path(day) if key == "SGE_AU9999" else spec.paths[0]
    if path not in spec.paths:
        raise ValueError("REFERENCE_REQUEST_OUTSIDE_SCOPE")
    return f"https://{spec.host}{path}"


def validate_attempt(row):
    require_utc(row.claimed_at)
    local = row.claimed_at.astimezone(SHANGHAI)
    legacy=row.host=='fred.stlouisfed.org'
    if legacy:
        from .daily_reference_legacy_contracts import source_spec as specs
        spec=specs(row.feed_key)
    else: spec=source_spec(row.feed_key)
    if (row.local_date != local.date() or type(row.requested_date) is not date
            or row.requested_date != target_date(row.feed_key, row.claimed_at)
            or type(row.sequence) is not int or row.sequence not in (1, 2)
            or type(row.initial) is not bool or row.host != spec.host
            or row.request_url != request_url(row.feed_key, row.requested_date,legacy=legacy)
            or not row.initial and not time(8) <= local.time() < time(19, 15)
            or not row.initial and local.hour < (18 if row.feed_key == "SGE_AU9999" else 10)):
        raise ValueError("REFERENCE_ATTEMPT_BINDING")


def build_payload(key, url, body, *, captured_at, requested_date, legacy=False):
    if url != request_url(key, requested_date,legacy=legacy):
        raise ValueError("REFERENCE_REQUEST_BINDING")
    parser=parse_close
    if legacy:
        from .daily_reference_legacy_parsers import parse_close as parser
    parsed = parser(key, body, captured_at=captured_at, requested_date=requested_date)
    if date.fromisoformat(parsed["business_date"]) > requested_date:
        raise ValueError("REFERENCE_SOURCE_DATE_AHEAD")
    return dict(version='DAILY_MARKET_REFERENCE_V1' if legacy else VERSION, source_url=url, source_id=source_spec(key).identifier,
        requested_date=requested_date.isoformat(), raw_body=body.decode("utf-8"),
        body_sha256=sha256(body).hexdigest(), parsed=parsed)


def validate_snapshot(row):
    require_utc(row.captured_at)
    payload = row.payload
    expected = build_payload(row.feed_key, payload["source_url"], payload["raw_body"].encode("utf-8"),
        captured_at=row.captured_at, requested_date=date.fromisoformat(payload["requested_date"]),legacy=payload.get('version')=='DAILY_MARKET_REFERENCE_V1')
    if row.business_date.isoformat() != expected["parsed"]["business_date"] or payload != expected or row.payload_hash != digest(expected):
        raise ValueError("REFERENCE_SNAPSHOT_BINDING")


def validate_result(row):
    row.attempt.clean()
    require_utc(row.completed_at)
    if (row.status not in {"SUCCEEDED", "FAILED"} or row.reason not in REASONS
            or row.completed_at < row.attempt.claimed_at
            or row.retry_at is not None and row.retry_at < row.completed_at):
        raise ValueError("REFERENCE_RESULT_BINDING")
    if row.status == "SUCCEEDED":
        if row.reason not in {"REFERENCE_PUBLISHED", "REFERENCE_SOURCE_LAG"} or row.snapshot is None:
            raise ValueError("REFERENCE_RESULT_SNAPSHOT_REQUIRED")
        if row.snapshot.feed_key != row.attempt.feed_key or row.snapshot.captured_at > row.completed_at:
            raise ValueError("REFERENCE_RESULT_SNAPSHOT_BINDING")
    elif row.snapshot_id is not None:
        raise ValueError("REFERENCE_RESULT_SNAPSHOT_UNEXPECTED")


def read_daily_references(*, at):
    from .daily_reference_models import DailyReferenceSnapshot, DailyReferenceAttempt, DailyReferenceResult
    require_utc(at)
    items=[]
    for item in feed_catalog():
        row = dict(key=item["key"], name=item["name"], group=item["group"], unit=item["unit"],
            source=item["source"], source_url=item["source_url"], status="MISSING", issue="REFERENCE_NOT_COLLECTED",
            close=None, change=None, change_percent=None, business_date=None, captured_at=None, request_count=0)
        if not item["enabled"]:
            row.update(status="AWAITING_ACCESS", issue="LBMA_AUTHORIZED_ACCESS_REQUIRED")
            items.append(row)
            continue
        latest = DailyReferenceSnapshot.objects.filter(feed_key=item["key"], captured_at__lte=at).order_by("-business_date").first()
        attempt = DailyReferenceAttempt.objects.filter(feed_key=item["key"], claimed_at__lte=at).order_by("-claimed_at").first()
        if latest:
            if latest.payload['version']=='DAILY_MARKET_REFERENCE_V1':
                from .daily_reference_legacy_contracts import feed as old_feed
                prior=old_feed(item['key'])
                row.update(source=prior['source'],source_url=prior['source_url'])
            # Snapshot is immutable and validated at publication/restore; GET
            # reads stored normalized values, never reparses full source pages.
            row.update({key: latest.payload["parsed"][key] for key in ("close", "change", "change_percent", "business_date")})
            row.update(captured_at=latest.captured_at.isoformat(), status="AVAILABLE", issue=None)
            try:
                if latest.business_date < target_date(item["key"], at):
                    row.update(status="STALE", issue="REFERENCE_SOURCE_LAG")
            except ValueError:
                row.update(status="STALE", issue="REFERENCE_CALENDAR_UNCOVERED")
        if attempt:
            result = DailyReferenceResult.objects.filter(attempt=attempt).first()
            if result is None:
                row.update(issue="REFERENCE_ATTEMPT_INCOMPLETE")
            elif result.status == "FAILED":
                row.update(issue=result.reason)
            row["request_count"] = DailyReferenceAttempt.objects.filter(feed_key=item["key"], local_date=at.astimezone(SHANGHAI).date()).count()
        items.append(row)
    return dict(evaluated_at=at.isoformat(), items=items)
