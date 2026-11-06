"""Owner-confirmed report checks, independent of exchange trading calendars."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from pam.core.values import require_utc

SHANGHAI = ZoneInfo('Asia/Shanghai')


def _validate(at, report_kind, period_complete):
    require_utc(at)
    if report_kind not in ('QUARTERLY', 'ANNUAL') or type(period_complete) is not bool:
        raise ValueError('FUND_RETURN_SCHEDULE_INPUT')


def report_check_due(at: datetime, *, report_kind: str, period_complete: bool) -> bool:
    _validate(at, report_kind, period_complete)
    local = at.astimezone(SHANGHAI)
    if local.time() != time(20):
        return False
    quarterly = local.month in (1, 4, 7, 10) and local.day >= 20
    annual = (local.month == 3 and local.day >= 25) or (local.month == 4 and local.day <= 5)
    concentrated = quarterly if report_kind == 'QUARTERLY' else annual
    return local.weekday() == 6 or (not period_complete and concentrated)


def next_report_check(after: datetime, *, report_kind: str, period_complete: bool) -> datetime:
    _validate(after, report_kind, period_complete)
    day = after.astimezone(SHANGHAI).date()
    for offset in range(370):
        slot = datetime.combine(day + timedelta(days=offset), time(20), SHANGHAI).astimezone(timezone.utc)
        if slot >= after and report_check_due(slot, report_kind=report_kind, period_complete=period_complete):
            return slot
    raise ValueError('FUND_RETURN_SCHEDULE_UNCOVERED')
