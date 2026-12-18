"""Owner-confirmed report checks, independent of exchange trading calendars."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from pam.core.values import require_utc

SHANGHAI = ZoneInfo('Asia/Shanghai')
WEEKDAY_TIMES = {'fund-returns': time(10, 10), 'gold-returns': time(14, 10), 'dividend-returns': time(16, 10)}
SUNDAY_TIMES = {
    'fund-returns': (time(9), time(16)),
    'gold-returns': (time(10), time(16)),
    'dividend-returns': (time(11), time(14), time(16)),
}
GAP_TIME = time(16)


def staggered_report_times(lane, day):
    if day.weekday() < 5:
        return (WEEKDAY_TIMES[lane],)
    return SUNDAY_TIMES[lane] if day.weekday() == 6 else ()


def report_gap_slot(at):
    from .weekly_fund_policy import staggered_active_at
    local = at.astimezone(SHANGHAI)
    return staggered_active_at(at) and local.weekday() == 6 and local.time() == GAP_TIME


def _validate(at, report_kind, period_complete):
    require_utc(at)
    if report_kind not in ('QUARTERLY', 'ANNUAL') or type(period_complete) is not bool:
        raise ValueError('FUND_RETURN_SCHEDULE_INPUT')


def report_check_due(at: datetime, *, report_kind: str, period_complete: bool, lane='fund-returns') -> bool:
    from .weekly_fund_policy import staggered_active_at

    _validate(at, report_kind, period_complete)
    local = at.astimezone(SHANGHAI)
    if staggered_active_at(at):
        if local.time() not in staggered_report_times(lane, local.date()):
            return False
        if local.weekday() == 6:
            return not period_complete or not report_gap_slot(at)
    elif local.time() != time(20):
        return False
    quarterly = local.month in (1, 4, 7, 10) and local.day >= 20
    annual = (local.month == 3 and local.day >= 25) or (local.month == 4 and local.day <= 5)
    concentrated = quarterly if report_kind == 'QUARTERLY' else annual
    return local.weekday() == 6 or (not period_complete and concentrated)


def next_report_check(after: datetime, *, report_kind: str, period_complete: bool, lane='fund-returns') -> datetime:
    _validate(after, report_kind, period_complete)
    day = after.astimezone(SHANGHAI).date()
    for offset in range(370):
        candidate = day + timedelta(days=offset)
        for when in sorted({time(20), *staggered_report_times(lane, candidate)}):
            slot = datetime.combine(candidate, when, SHANGHAI).astimezone(timezone.utc)
            if slot >= after and report_check_due(slot, report_kind=report_kind, period_complete=period_complete, lane=lane):
                return slot
    raise ValueError('FUND_RETURN_SCHEDULE_UNCOVERED')


def portfolio_periods(at):
    """Check the last completed quarter and half-year on the report calendar."""
    from datetime import date
    local = require_utc(at).astimezone(SHANGHAI)
    if local.time() == time(10, 30):
        at -= timedelta(minutes=20)  # align the weekday 10:10 check with catch-up slots
    elif local.time() == time(10, 10):
        return ()
    day = local.date()
    periods = []
    for kind, months, report in (('QUARTERLY', 3, 'FB030'), ('ANNUAL', 6, 'FB010')):
        end = date(day.year, (day.month-1)//months*months+1, 1) - timedelta(days=1)
        if (report_check_due(at, report_kind=kind, period_complete=False)
                or report == 'FB010' and day.month == 8 and day.day >= 20
                and local.time() == time(10, 30) and day.weekday() < 5):
            periods.append((report, end))
    return tuple(periods)
