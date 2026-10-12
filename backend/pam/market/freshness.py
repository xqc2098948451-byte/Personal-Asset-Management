"""Disclosure-aware calendar evaluation independent of retention and HTTP success."""
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from pam.core.values import require_utc


@dataclass(frozen=True)
class Calendar:
    identifier: str
    version: str
    timezone: str
    trading_dates: frozenset[date]
    coverage_start: date
    coverage_end: date
    disclosure_time: time


@dataclass(frozen=True)
class DataEvaluation:
    status: str
    reason: str
    as_of_date: date | None


def evaluate(as_of_date, now, calendar, max_trading_age, *, conflict=False, disclosure_lag=0):
    require_utc(now)
    if conflict:
        return DataEvaluation("CONFLICT", "UNRESOLVED_CONFLICT", as_of_date)
    if as_of_date is None:
        return DataEvaluation("MISSING", "NO_ACCEPTED_OBSERVATION", None)
    if type(max_trading_age) is not int or max_trading_age < 0 or type(disclosure_lag) is not int or disclosure_lag < 0:
        raise ValueError("A configured non-negative calendar threshold is required.")
    if calendar is None:
        return DataEvaluation("STALE", "CALENDAR_UNKNOWN", as_of_date)
    local = now.astimezone(ZoneInfo(calendar.timezone))
    if (not calendar.identifier or not calendar.version or not calendar.coverage_start <= as_of_date <= local.date() <= calendar.coverage_end):
        return DataEvaluation("STALE", "CALENDAR_UNKNOWN", as_of_date)
    due_dates = sorted(d for d in calendar.trading_dates if as_of_date < d <= local.date()
                       and (d < local.date() or local.time().replace(tzinfo=None) >= calendar.disclosure_time))
    age = max(0, len(due_dates) - disclosure_lag)
    return DataEvaluation("FRESH" if age <= max_trading_age else "STALE",
                          "WITHIN_DISCLOSURE_WINDOW" if age <= max_trading_age else "DISCLOSURE_OVERDUE", as_of_date)
