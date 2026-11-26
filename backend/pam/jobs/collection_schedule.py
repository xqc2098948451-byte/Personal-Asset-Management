"""Approved independent lanes; pure UTC slots, no registration or I/O."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from pam.market.formal_collection_window import supplemental_slots
from pam.market.intraday_reference_contracts import session
from pam.market.trading_calendars import evaluate_calendar

SHANGHAI=ZoneInfo('Asia/Shanghai')
YIELD_RETRY_LOCAL_TIME = time(18, 30)
FUND_LANES=('fund-nav','fund-metadata','fund-announcements','fund-fees','dividend-nav','dividend-fees')
REFERENCE_LANES=('SP500','NASDAQ100','SGE_AU9999','XAU_CFD')
GOLD_LANES=('gold-nav','gold-fees','gold-returns')
WEEKLY_LANES=('dividend-metadata','gold-metadata')
LANES=FUND_LANES+WEEKLY_LANES+('abc-bond','yield-curve','valuation','fund-returns','dividend-returns','calendar')+REFERENCE_LANES+GOLD_LANES
JOB_LANES={'fund-nav-refresh':'fund-nav','fund-universe-refresh':'fund-metadata',
    'purchase-constraint-refresh':'fund-announcements','fund-product-summary-refresh':'fund-fees',
    'dividend-nav-refresh':'dividend-nav','dividend-fee-refresh':'dividend-fees',
    'bond-quote-refresh':'abc-bond','yield-curve-refresh':'yield-curve','valuation-risk-refresh':'valuation',
    'fund-return-refresh':'fund-returns','dividend-return-refresh':'dividend-returns','calendar-refresh':'calendar'}


def dividend_report_due(day,*,at=None):
    from .report_collection_schedule import report_check_due
    from . import calendar_collection_policy as policy
    candidate=at or datetime.combine(day,time(20),SHANGHAI).astimezone(timezone.utc)
    if policy.active_at(candidate):
        due_at=datetime.combine(day,time(20),SHANGHAI).astimezone(timezone.utc)
        return any(report_check_due(due_at,report_kind=kind,period_complete=False)for kind in('QUARTERLY','ANNUAL'))
    if evaluate_calendar('cn_sse_fund_subscription',day).status!='OPEN':return False
    for offset in range(15):
        candidate=day-timedelta(days=offset)
        if offset and evaluate_calendar('cn_sse_fund_subscription',candidate).status=='OPEN':break
        if any(report_check_due(datetime.combine(candidate,time(20),SHANGHAI).astimezone(timezone.utc),
                report_kind=kind,period_complete=False)for kind in('QUARTERLY','ANNUAL')):return True
    return False


JOB_LANES.update({'dividend-metadata-refresh':'dividend-metadata','gold-metadata-refresh':'gold-metadata'})
JOB_LANES.update({'gold-nav-refresh':'gold-nav','gold-fee-refresh':'gold-fees','gold-return-refresh':'gold-returns'})


def weekly_calendar(lane, day, *, whole_week=False):
    '''First confirmed open day of this Beijing week after activation.'''
    from . import weekly_fund_policy as weekly
    monday = day - timedelta(days=day.weekday())
    end = monday + timedelta(days=6) if whole_week else day
    unknown = False
    for offset in range((end-monday).days + 1):
        value = monday + timedelta(days=offset)
        candidate = datetime.combine(value,time(weekly.HOURS[lane]),SHANGHAI).astimezone(timezone.utc)
        if weekly.active_at(candidate):
            status = evaluate_calendar('cn_fund_subscription',value).status
            if status=='OPEN':
                return value,unknown
            unknown |= status=='UNKNOWN'
    return None,unknown


def slots(lane: str, day: date) -> tuple[datetime,...]:
    ordinary = _regular_slots(lane, day)
    extra = supplemental_slots(lane, day)
    return tuple(sorted(set(ordinary).union(extra))) if extra else ordinary


def _regular_slots(lane, day):
    if lane not in LANES or type(day)is not date:
        raise ValueError('COLLECTION_LANE_OR_DAY')
    start=datetime.combine(day,time(),tzinfo=SHANGHAI)
    from . import weekly_fund_policy as weekly
    weekend = weekly.weekend_active_at(start.astimezone(timezone.utc))
    if weekend and lane in weekly.WEEKEND_MATERIAL_HOURS:
        if day.weekday() < 5:
            return ()
        hour = weekly.WEEKEND_MATERIAL_HOURS[lane][day.weekday() - 5]
        return ((start + timedelta(hours=hour)).astimezone(timezone.utc),)
    if weekend and lane in weekly.FEE_LANES:
        candidates = tuple((start + timedelta(hours=hour)).astimezone(timezone.utc)
                           for hour in weekly.weekend_fee_hours(day))
        if lane == 'gold-fees':
            from pam.market import gold_scope
            return tuple(slot for slot in candidates if gold_scope.enabled() and gold_scope.active_at(slot))
        return candidates
    if lane in weekly.HOURS:
        hour = weekly.HOURS[lane]
        candidate = (start + timedelta(hours=hour)).astimezone(timezone.utc)
        if weekly.active_at(candidate):
            first,_ = weekly_calendar(lane,day)
            return (candidate,) if first == day else ()
        if lane in WEEKLY_LANES:
            return ()
    if lane in GOLD_LANES:
        from pam.market import gold_scope
        if not gold_scope.enabled():return ()
        from .report_collection_schedule import report_check_due
        hours=(20,) if lane=='gold-returns' else range(18,23)
        candidates=tuple((start+timedelta(hours=h)).astimezone(timezone.utc)for h in hours)
        return tuple(at for at in candidates if gold_scope.active_at(at) and
            (lane!='gold-returns' or any(report_check_due(at,report_kind=kind,period_complete=False)
             for kind in ('QUARTERLY','ANNUAL'))))
    if lane=='calendar':
        return tuple((start+timedelta(hours=h,minutes=15)).astimezone(timezone.utc)for h in range(24))
    if lane=='dividend-returns':
        hours = (18, 19, 21, 22) if weekend else range(18, 23)
        candidates=tuple((start+timedelta(hours=h)).astimezone(timezone.utc)for h in hours)
        return tuple(at for at in candidates if dividend_report_due(day,at=at))
    if lane=='fund-returns':
        from .report_collection_schedule import report_check_due
        at=(start+timedelta(hours=20)).astimezone(timezone.utc)
        return (at,) if any(report_check_due(at,report_kind=kind,period_complete=False) for kind in ('QUARTERLY','ANNUAL')) else ()
    if lane in FUND_LANES:
        from . import calendar_collection_policy as policy
        local=[start+timedelta(hours=h)for h in range(18,23)]
        if lane in('dividend-nav','dividend-fees') and evaluate_calendar('cn_sse_fund_subscription',day).status!='OPEN':
            local=[at for at in local if policy.active_at(at.astimezone(timezone.utc))]
    elif lane in ('abc-bond','yield-curve'):
        if evaluate_calendar('abc_counter_bond' if lane=='abc-bond' else 'cn_interbank_bond',day).status!='OPEN':return ()
        local = ([start + timedelta(hours=h, minutes=30) for h in range(9, 18)] if lane == 'abc-bond'
                 else [start + timedelta(hours=18), datetime.combine(day, YIELD_RETRY_LOCAL_TIME, SHANGHAI)])
    else:
        interval=5 if lane=='valuation' else 30
        if lane=='valuation':start+=timedelta(minutes=3,seconds=25,microseconds=531503)
        local=[start+timedelta(minutes=m)for m in range(0,1440,interval)]
        if lane!='valuation':local=[at for at in local if session(lane,at.astimezone(timezone.utc))is not None]
    return tuple(at.astimezone(timezone.utc)for at in local)


def deadline(lane: str, slot: datetime, E: datetime) -> datetime:
    require_utc(slot);require_utc(E)
    if lane not in LANES:raise ValueError('COLLECTION_LANE')
    from .calendar_collection_policy import effective_deadline
    return effective_deadline(lane,slot,end=E)


def eligible(lane: str, slot: datetime, now: datetime) -> bool:
    require_utc(slot);require_utc(now)
    return (slot in slots(lane,slot.astimezone(SHANGHAI).date())and
        slot<=now<deadline(lane,slot,slot+timedelta(days=1)))


def dispatch_eligible(lane, slot, now):
    from . import weekly_fund_policy as weekly
    if lane == 'fund-fees' and weekly.weekend_active_at(slot) and now >= slot + timedelta(minutes=15):
        return False
    return eligible(lane, slot, now)


def fund_fee_evidence_eligible(slot, claimed_at):
    """Validate the recorded fee slot even when the live dispatch grid moves."""
    require_utc(slot)
    require_utc(claimed_at)
    local = slot.astimezone(SHANGHAI)
    return (local.hour in range(18, 23) and not any((local.minute, local.second, local.microsecond))
            and slot <= claimed_at < deadline('fund-fees', slot, slot + timedelta(days=1)))


def next_slot(lane: str, after: datetime) -> datetime:
    require_utc(after)
    day=after.astimezone(SHANGHAI).date()
    for offset in range(370):
        for at in slots(lane,day+timedelta(days=offset)):
            if at>=after:return at
    raise ValueError('COLLECTION_CALENDAR_UNCOVERED')
