"""Owner-only offline calendar metadata, without account reads or source I/O."""
from zoneinfo import ZoneInfo

from django.utils import timezone

from pam.market.trading_calendars import CALENDARS, GROUPS, evaluate_calendar
from pam.market import nav_disclosure_policy
from .common import owner_get


def _calendar_metadata(calendar, at):
    today = at.astimezone(ZoneInfo(calendar.timezone)).date()
    decision = evaluate_calendar(calendar, today)
    return dict(identifier=calendar.identifier, group=calendar.group, market=calendar.market,
        timezone=calendar.timezone, version=calendar.version, fund_code=calendar.fund_code,
        purpose='SUBSCRIPTION' if 'subscription' in calendar.identifier else 'MARKET',
        coverage=dict(start=calendar.coverage_start.isoformat(), end=calendar.coverage_end.isoformat()),
        today=dict(date=today.isoformat(), status=decision.status, reason=decision.reason),
        evidence=[dict(url=source.url,
            published_on=source.published_on.isoformat() if source.published_on is not None else None,
            reviewed_on=source.reviewed_on.isoformat(), scope=source.scope) for source in calendar.sources],
        components=[dict(identifier=part.identifier, market=part.market, timezone=part.timezone,
                         version=part.version) for part in calendar.components])


@owner_get()
def calendar_metadata(owner_id, query):
    """Read current market-local dates; OPEN describes calendar rules only.

    Current fund suspension, amount limits, actual execution, and NAV disclosure
    deadlines are not inferred from an annual calendar's business-date labels.
    """
    at = timezone.now()
    return dict(schema_version='trading-calendars-read-v1', data=dict(evaluated_at=at.isoformat(),
        groups=[dict(group=group, calendars=[_calendar_metadata(calendar, at)
            for calendar in CALENDARS.values() if calendar.group == group]) for group in GROUPS],
        subscription_constraints=dict(status='UNKNOWN', reason='FUND_STATUS_AND_AMOUNT_LIMITS_REQUIRED'),
        nav_disclosure=(dict(status='NOT_ASSESSED', reason='DISABLED_BY_OWNER',
            policy=nav_disclosure_policy.NOT_ASSESSED) if nav_disclosure_policy.active() else
            dict(status='UNKNOWN', reason='PER_FUND_DEADLINES_REQUIRED'))))
