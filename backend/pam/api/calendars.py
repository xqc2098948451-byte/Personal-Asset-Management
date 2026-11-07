"""Owner-only offline calendar metadata, without account reads or source I/O."""
from zoneinfo import ZoneInfo

from django.utils import timezone

from pam.market.trading_calendars import CALENDARS, GROUPS, evaluate_calendar, get_calendar
from pam.market import calendar_runtime, nav_disclosure_policy
from pam.market.calendar_store import read_status
from .common import owner_get


def _calendar_metadata(calendar, at):
    today = at.astimezone(ZoneInfo(calendar.timezone)).date()
    decision = evaluate_calendar(calendar, today)
    return dict(identifier=calendar.identifier, group=calendar.group, market=calendar.market,
        timezone=calendar.timezone, version=calendar.version, fund_code=calendar.fund_code,
        purpose='SUBSCRIPTION' if 'subscription' in calendar.identifier else 'MARKET',
        coverage=dict(start=calendar.coverage_start.isoformat(), end=calendar.coverage_end.isoformat()),
        coverage_periods=[dict(start=first.isoformat(), end=last.isoformat()) for first, last in
            (calendar.coverage_periods if calendar.coverage_periods is not None else
                ((calendar.coverage_start, calendar.coverage_end),))],
        today=dict(date=today.isoformat(), status=decision.status, reason=decision.reason),
        early_closes=[dict(date=day.isoformat(), time=close.isoformat(timespec='minutes'))
            for day, close in calendar.early_closes],
        today_early_close=next((close.isoformat(timespec='minutes') for day, close in calendar.early_closes
            if day == today and decision.status == 'OPEN'), None),
        evidence=[dict(url=source.url,
            published_on=source.published_on.isoformat() if source.published_on is not None else None,
            reviewed_on=source.reviewed_on.isoformat(), scope=source.scope) for source in calendar.sources],
        components=[dict(identifier=part.identifier, market=part.market, timezone=part.timezone,
                         version=part.version) for part in calendar.components])


def _update_metadata(at):
    try:
        runtime = calendar_runtime.status()
    except Exception:
        return dict(status='UNKNOWN', reason='CALENDAR_RUNTIME_UNAVAILABLE', runtime=None, store=None)
    if not runtime['enabled']:
        # Older deployments may not have 0035 yet. Disabled reads never touch it.
        return dict(status='DISABLED', reason='CALENDAR_AUTO_REFRESH_DISABLED', runtime=runtime, store=None)
    try:
        stored = read_status(at)
    except Exception:
        return dict(status='UNKNOWN', reason='CALENDAR_STATUS_UNAVAILABLE', runtime=runtime, store=None)
    if runtime['read_error'] or not runtime['last_read_succeeded']:
        state, reason = 'DEGRADED', 'CALENDAR_RUNTIME_READ_FAILED'
    elif any(check['status'] == 'FAILED' for check in stored['checks']):
        state, reason = 'DEGRADED', 'CALENDAR_SOURCE_CHECK_FAILED'
    elif stored['uncovered']:
        state, reason = 'PARTIAL', 'ANNUAL_EVIDENCE_MISSING'
    elif not stored['revisions']:
        state, reason = 'PARTIAL', 'CALENDAR_NOT_PUBLISHED'
    else:
        state, reason = 'ACTIVE', 'CALENDAR_PUBLISHED'
    return dict(status=state, reason=reason, runtime=runtime, store=stored)


@owner_get()
def calendar_metadata(owner_id, query):
    """Read current market-local dates; OPEN describes calendar rules only.

    Current fund suspension, amount limits, actual execution, and NAV disclosure
    deadlines are not inferred from an annual calendar's business-date labels.
    """
    at = timezone.now()
    calendars = [get_calendar(identifier) for identifier in CALENDARS]
    return dict(schema_version='trading-calendars-read-v1', data=dict(evaluated_at=at.isoformat(),
        groups=[dict(group=group, calendars=[_calendar_metadata(calendar, at)
            for calendar in calendars if calendar is not None and calendar.group == group]) for group in GROUPS],
        updates=_update_metadata(at),
        subscription_constraints=dict(status='UNKNOWN', reason='FUND_STATUS_AND_AMOUNT_LIMITS_REQUIRED'),
        nav_disclosure=(dict(status='NOT_ASSESSED', reason='DISABLED_BY_OWNER',
            policy=nav_disclosure_policy.NOT_ASSESSED) if nav_disclosure_policy.active() else
            dict(status='UNKNOWN', reason='PER_FUND_DEADLINES_REQUIRED'))))
