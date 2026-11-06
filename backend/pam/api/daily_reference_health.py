"""Project optional references without claiming FX or complete SOURCE03 admission."""
from pam.market.daily_reference_store import read_daily_references, SHANGHAI
from pam.market.daily_reference_models import DailyReferenceAttempt, DailyReferenceResult


def reference_health(*, at):
    from pam.market.intraday_reference_scope import enabled
    if enabled():
        return _intraday_health(at=at)
    items = read_daily_references(at=at)["items"]
    active = items
    attempts = DailyReferenceAttempt.objects.filter(local_date=at.astimezone(SHANGHAI).date())
    results = DailyReferenceResult.objects.filter(attempt__in=attempts)
    available = sum(row["close"] is not None for row in active)
    issues = [row["issue"] for row in active if row["issue"]]
    failed = results.filter(status="FAILED").count()
    latest = attempts.order_by("-claimed_at").first()
    captures = [row["captured_at"] for row in active if row["captured_at"]]
    return dict(status="DEGRADED" if failed else "UNKNOWN" if not available else "HEALTHY" if available==4 and not issues else "PARTIAL",
        reason=issues[0] if issues else "REFERENCE_DISPLAY_ONLY",
        scope="DAILY_CLOSE_DISPLAY_ONLY", expected_count=4, enabled=True,
        last_attempt_at=latest.claimed_at if latest else None,
        checked_at=at, captured_at=max(captures, default=None),
        last_outcome="PUBLISHED" if available==4 and not issues else "PARTIAL", business_dates=sorted({row["business_date"] for row in active if row["business_date"]}),
        counts=dict(requested=attempts.count(), received=results.filter(status="SUCCEEDED").count(),
                    published=results.filter(status="SUCCEEDED").count(), failed=failed),
        item_count=4, publication_count=available,
        item_status_counts={"PUBLISHED": available, "SKIPPED": 4-available},
        timezone="Asia/Shanghai", active_start="10:00:00", active_end="19:15:00",
        min_interval_seconds=3600, max_opportunities_per_day=8)


def _intraday_health(*, at):
    from pam.market.intraday_reference_store import read_intraday_references
    from pam.market.intraday_reference_models import IntradayReferenceAttempt, IntradayReferenceResult
    items=read_intraday_references(at=at)['items']
    attempts=IntradayReferenceAttempt.objects.filter(claimed_at__date=at.date())
    results=IntradayReferenceResult.objects.filter(attempt__in=attempts)
    available=sum(r['price'] is not None for r in items)
    issues=[r['issue'] for r in items if r['issue']]
    last=attempts.order_by('-claimed_at').first()
    captured=[r['captured_at'] for r in items if r['captured_at']]
    return dict(status='DEGRADED' if any(r['issue'] in ('INTRADAY_NETWORK_FAILED','INTRADAY_PARSE_FAILED','INTRADAY_HTTP_REJECTED') for r in items)
            else 'HEALTHY' if available==4 and not issues else 'PARTIAL' if available else 'UNKNOWN',
        reason=issues[0] if issues else 'REFERENCE_DISPLAY_ONLY', scope='INTRADAY_REFERENCE_DISPLAY_ONLY',
        expected_count=4,enabled=True,last_attempt_at=last.claimed_at if last else None,checked_at=at,
        captured_at=max(captured,default=None),last_outcome='PUBLISHED' if available==4 and not issues else 'PARTIAL',
        business_dates=sorted({r['source_date'] for r in items if r['source_date']}),
        counts=dict(requested=attempts.count(),received=results.filter(status='SUCCEEDED').count(),
            published=results.filter(status='SUCCEEDED').count(),failed=results.filter(status='FAILED').count()),
        item_count=4,publication_count=available,item_status_counts={'PUBLISHED':available,'SKIPPED':4-available},
        timezone='UTC',active_start='00:00:00',active_end='23:59:59',min_interval_seconds=1800,max_opportunities_per_day=192)
