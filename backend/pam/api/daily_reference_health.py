"""Project optional references without claiming FX or complete SOURCE03 admission."""
from pam.market.daily_reference_store import read_daily_references, SHANGHAI
from pam.market.daily_reference_models import DailyReferenceAttempt, DailyReferenceResult


def reference_health(*, at):
    from pam.market.intraday_reference_scope import enabled
    if enabled():
        return dict(status='SKIPPED', reason='INTRADAY_REFERENCE_RETIRED', enabled=False,
                    expected_count=0, item_count=0, publication_count=0)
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
