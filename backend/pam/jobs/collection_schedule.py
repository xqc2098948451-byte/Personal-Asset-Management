"""Approved independent lanes; pure UTC slots, no registration or I/O."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from pam.market.intraday_reference_contracts import session
from pam.market.trading_calendars import evaluate_calendar

SHANGHAI=ZoneInfo('Asia/Shanghai')
FUND_LANES=('fund-nav','fund-metadata','fund-announcements','fund-fees','dividend-nav')
REFERENCE_LANES=('SP500','NASDAQ100','SGE_AU9999','XAU_CFD')
LANES=FUND_LANES+('abc-bond','yield-curve','valuation','fund-returns','dividend-returns')+REFERENCE_LANES
JOB_LANES={'fund-nav-refresh':'fund-nav','fund-universe-refresh':'fund-metadata',
    'purchase-constraint-refresh':'fund-announcements','fund-product-summary-refresh':'fund-fees',
    'dividend-nav-refresh':'dividend-nav',
    'bond-quote-refresh':'abc-bond','yield-curve-refresh':'yield-curve','valuation-risk-refresh':'valuation',
    'fund-return-refresh':'fund-returns','dividend-return-refresh':'dividend-returns'}


def slots(lane: str, day: date) -> tuple[datetime,...]:
    if lane not in LANES or type(day)is not date:
        raise ValueError('COLLECTION_LANE_OR_DAY')
    start=datetime.combine(day,time(),tzinfo=SHANGHAI)
    if lane=='dividend-returns':
        from .report_collection_schedule import report_check_due
        # Same report-check dates as the existing lane, shifted before the
        # 18–22 EID queues so a 67-parent batch cannot starve NAV requests.
        at=(start+timedelta(hours=17)).astimezone(timezone.utc)
        report_at=(start+timedelta(hours=20)).astimezone(timezone.utc)
        return (at,) if any(report_check_due(report_at,report_kind=kind,period_complete=False)
                            for kind in ('QUARTERLY','ANNUAL')) else ()
    if lane=='fund-returns':
        from .report_collection_schedule import report_check_due
        at=(start+timedelta(hours=20)).astimezone(timezone.utc)
        return (at,) if any(report_check_due(at,report_kind=kind,period_complete=False) for kind in ('QUARTERLY','ANNUAL')) else ()
    if lane in FUND_LANES:
        local=[start+timedelta(hours=h)for h in range(18,23)]
    elif lane in ('abc-bond','yield-curve'):
        if evaluate_calendar('abc_counter_bond' if lane=='abc-bond' else 'cn_interbank_bond',day).status!='OPEN':return ()
        local=[start+timedelta(hours=h,minutes=30)for h in range(9,18)]if lane=='abc-bond' else[start+timedelta(hours=18)]
    else:
        interval=5 if lane=='valuation' else 30
        if lane=='valuation':start+=timedelta(minutes=3,seconds=25,microseconds=531503)
        local=[start+timedelta(minutes=m)for m in range(0,1440,interval)]
        if lane!='valuation':local=[at for at in local if session(lane,at.astimezone(timezone.utc))is not None]
    return tuple(at.astimezone(timezone.utc)for at in local)


def deadline(lane: str, slot: datetime, E: datetime) -> datetime:
    require_utc(slot);require_utc(E)
    if lane not in LANES:raise ValueError('COLLECTION_LANE')
    seconds=180 if lane in REFERENCE_LANES else 120 if lane=='valuation' else 900
    return min(slot+timedelta(seconds=seconds),E)


def eligible(lane: str, slot: datetime, now: datetime) -> bool:
    require_utc(slot);require_utc(now)
    return (slot in slots(lane,slot.astimezone(SHANGHAI).date())and
        slot<=now<deadline(lane,slot,slot+timedelta(days=1)))


def next_slot(lane: str, after: datetime) -> datetime:
    require_utc(after)
    day=after.astimezone(SHANGHAI).date()
    for offset in range(370):
        for at in slots(lane,day+timedelta(days=offset)):
            if at>=after:return at
    raise ValueError('COLLECTION_CALENDAR_UNCOVERED')
