"""Approved independent lanes; pure UTC slots, no registration or I/O."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from pam.market.formal_collection_window import supplemental_slots
from pam.market.trading_calendars import evaluate_calendar

SHANGHAI=ZoneInfo('Asia/Shanghai')
YIELD_RETRY_LOCAL_TIME = time(18, 30)
FX_JOB = 'fx-rate-refresh'
FX_LANE = 'fx-rate'
FX_RETRY_LOCAL_TIME = time(10)
ANNOUNCEMENT_JOB = 'purchase-constraint-refresh'
ANNOUNCEMENT_LANE = 'fund-announcements'
ANNOUNCEMENT_GROUP_JOBS = {
    'purchase-constraint-sp500-refresh': 'SP500',
    'purchase-constraint-nasdaq100-refresh': 'NASDAQ100',
}
ANNOUNCEMENT_GROUP_LANES = {
    'SP500': 'fund-announcements-sp500',
    'NASDAQ100': 'fund-announcements-nasdaq100',
}
ROLLING_ANNOUNCEMENT_JOBS = {
    'purchase-constraint-dividend-refresh': 'DIVIDEND',
    'purchase-constraint-gold-refresh': 'GOLD',
}
ROLLING_ANNOUNCEMENT_LANES = {'DIVIDEND': 'dividend-announcements', 'GOLD': 'gold-announcements'}
ROLLING_ANNOUNCEMENT_TIMES = {
    'dividend-announcements': (time(8, 38), time(12, 8), time(15, 8), time(17, 8),
                               time(19, 40), time(21, 40), time(22, 40)),
    'gold-announcements': (time(11, 8), time(20, 40), time(23, 8)),
}
ANNOUNCEMENT_LANES = frozenset((ANNOUNCEMENT_LANE, *ANNOUNCEMENT_GROUP_LANES.values(),
                                *ROLLING_ANNOUNCEMENT_LANES.values()))
_ANNOUNCEMENT_TIMES = {
    ANNOUNCEMENT_GROUP_LANES['NASDAQ100']: (time(18, 20), time(20, 20)),
    ANNOUNCEMENT_GROUP_LANES['SP500']: (time(19, 20), time(21, 20)),
    ANNOUNCEMENT_LANE: (time(22, 20),),
}
ANNOUNCEMENT_EXPANSION_DATE = date(2026, 12, 22)
_EXPANDED_ANNOUNCEMENT_TIMES = {
    **_ANNOUNCEMENT_TIMES,
    **ROLLING_ANNOUNCEMENT_TIMES,
    ANNOUNCEMENT_GROUP_LANES['NASDAQ100']: (time(10, 20), time(14, 20), time(18, 20), time(20, 20)),
    ANNOUNCEMENT_GROUP_LANES['SP500']: (time(11, 20), time(15, 20), time(19, 20), time(21, 20)),
    ROLLING_ANNOUNCEMENT_LANES['GOLD']: (time(11, 8), time(14, 38), time(20, 40), time(23, 8)),
}


def announcement_times(lane, day):
    if day >= ANNOUNCEMENT_EXPANSION_DATE:
        return _EXPANDED_ANNOUNCEMENT_TIMES[lane]
    return (ROLLING_ANNOUNCEMENT_TIMES if lane in ROLLING_ANNOUNCEMENT_TIMES else _ANNOUNCEMENT_TIMES)[lane]


FUND_LANES=('fund-nav','fund-metadata','fund-announcements','fund-fees','dividend-nav','dividend-fees')
REFERENCE_LANES=('SP500','NASDAQ100','SGE_AU9999','XAU_CFD')
GOLD_LANES=('gold-nav','gold-fees','gold-returns')
WEEKLY_LANES=('dividend-metadata','gold-metadata')
LANES=('fund-portfolio',)+FUND_LANES+WEEKLY_LANES+('abc-bond','yield-curve','valuation','fund-returns','dividend-returns','calendar',FX_LANE)+GOLD_LANES+tuple(ANNOUNCEMENT_GROUP_LANES.values())+tuple(ROLLING_ANNOUNCEMENT_LANES.values())
JOB_LANES={'fund-portfolio-refresh':'fund-portfolio','fund-nav-refresh':'fund-nav','fund-universe-refresh':'fund-metadata',
    ANNOUNCEMENT_JOB:ANNOUNCEMENT_LANE,'fund-product-summary-refresh':'fund-fees',
    **{job: ANNOUNCEMENT_GROUP_LANES[group] for job, group in ANNOUNCEMENT_GROUP_JOBS.items()},
    **{job: ROLLING_ANNOUNCEMENT_LANES[group] for job, group in ROLLING_ANNOUNCEMENT_JOBS.items()},
    'dividend-nav-refresh':'dividend-nav','dividend-fee-refresh':'dividend-fees',
    'bond-quote-refresh':'abc-bond','yield-curve-refresh':'yield-curve','valuation-risk-refresh':'valuation',
    'fund-return-refresh':'fund-returns','dividend-return-refresh':'dividend-returns','calendar-refresh':'calendar',
    FX_JOB: FX_LANE}
WEEKDAY_NAV_TIMES = {
    'gold-nav': (time(18), time(22)),
    'dividend-nav': (time(19), time(20), time(21)),
    'fund-nav': (time(19, 15), time(20, 15), time(21, 15), time(22, 15)),
}
WEEKDAY_NAV_CATCHUP = (time(9, 5), time(23, 30))
WEEKEND_NAV_CATCHUP = (time(19), time(21))
REPORT_LANES = frozenset(('fund-returns', 'gold-returns', 'dividend-returns'))
STAGGERED_LANES = frozenset(FUND_LANES + WEEKLY_LANES + GOLD_LANES + ('calendar',)) | REPORT_LANES


def nav_catchup_slot(slot):
    from .weekly_fund_policy import staggered_active_at
    local = slot.astimezone(SHANGHAI)
    return staggered_active_at(slot) and local.time() in (
        WEEKDAY_NAV_CATCHUP if local.weekday() < 5 else WEEKEND_NAV_CATCHUP)


def uses_gap_window(lane, slot):
    from .weekly_fund_policy import staggered_active_at, staggered_fee_slot
    from .report_collection_schedule import report_gap_slot
    return (lane in REPORT_LANES and report_gap_slot(slot)
            or lane in ('dividend-fees', 'gold-fees') and staggered_active_at(slot)
            and slot.astimezone(SHANGHAI).weekday() == 6 and staggered_fee_slot(lane, slot))


def dividend_report_due(day,*,at=None):
    from .report_collection_schedule import report_check_due
    from . import calendar_collection_policy as policy
    from .weekly_fund_policy import staggered_active_at
    candidate=at or datetime.combine(day,time(20),SHANGHAI).astimezone(timezone.utc)
    if staggered_active_at(candidate) and at is not None:
        return any(report_check_due(at, report_kind=kind, period_complete=False, lane='dividend-returns')
                   for kind in ('QUARTERLY', 'ANNUAL'))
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
    if lane in REFERENCE_LANES and type(day) is date:
        return ()  # Recognize historical feed IDs without scheduling new work.
    if lane == 'fund-portfolio' and type(day) is date:
        from pam.market.fund_portfolio_policy import enabled
        if not enabled():
            return ()
        start = datetime.combine(day, time(), SHANGHAI).astimezone(timezone.utc)
        return tuple(start + timedelta(minutes=30*i) for i in range(48))
    if lane in ANNOUNCEMENT_LANES and type(day) is date:
        return _announcement_slots(lane, day)
    ordinary = _regular_slots(lane, day)
    extra = supplemental_slots(lane, day)
    return tuple(sorted(set(ordinary).union(extra))) if extra else ordinary


def _announcement_slots(lane, day):
    from .formal_collection_scope import announcement_split_activation, rolling_announcement_activation

    if lane in ROLLING_ANNOUNCEMENT_TIMES:
        cutoff = rolling_announcement_activation()
        if cutoff is None or day.weekday() >= 5:
            return ()
        slots = (datetime.combine(day, when, SHANGHAI).astimezone(timezone.utc)
                 for when in announcement_times(lane, day))
        return tuple(slot for slot in slots if slot >= cutoff)

    cutoff = announcement_split_activation()
    ordinary = ()
    if lane == ANNOUNCEMENT_LANE:
        ordinary = tuple(sorted(set(_regular_slots(lane, day)).union(supplemental_slots(lane, day))))
    if cutoff is None:
        return ordinary
    candidates = (datetime.combine(day, when, SHANGHAI).astimezone(timezone.utc)
                  for when in announcement_times(lane, day)) if day.weekday() < 5 else ()
    return (*[slot for slot in ordinary if slot < cutoff], *[slot for slot in candidates if slot >= cutoff])


def _staggered_slots(lane, day):
    from . import weekly_fund_policy as weekly
    from .report_collection_schedule import report_check_due, staggered_report_times

    saturday = day.weekday() == 5
    sunday = day.weekday() == 6
    if lane in WEEKDAY_NAV_TIMES:
        times = WEEKEND_NAV_CATCHUP if saturday or sunday else (
            WEEKDAY_NAV_CATCHUP[0], *WEEKDAY_NAV_TIMES[lane], WEEKDAY_NAV_CATCHUP[1])
    elif lane in weekly.SATURDAY_MATERIAL_HOURS:
        times = (time(weekly.SATURDAY_MATERIAL_HOURS[lane]),) if saturday else ()
    elif lane in weekly.FEE_LANES:
        times = weekly.staggered_fee_times(lane, day)
    elif lane in REPORT_LANES:
        times = staggered_report_times(lane, day)
    elif lane == 'calendar':
        times = (time(8, 15), time(13, 15), time(20, 15))
    else:
        times = () if saturday or sunday else (time(18, 20), time(20, 20), time(22, 20))
    for when in times:
        slot = datetime.combine(day, when, SHANGHAI).astimezone(timezone.utc)
        if not weekly.staggered_active_at(slot):
            continue
        if lane.startswith('gold-'):
            from pam.market import gold_scope
            if not gold_scope.enabled() or not gold_scope.active_at(slot):
                continue
        if lane not in REPORT_LANES or any(report_check_due(
                slot, report_kind=kind, period_complete=False, lane=lane) for kind in ('QUARTERLY', 'ANNUAL')):
            yield slot


def staggered_lane_slot(lane, slot):
    return lane in STAGGERED_LANES and slot in _staggered_slots(lane, slot.astimezone(SHANGHAI).date())


def _regular_slots(lane, day):
    if lane not in STAGGERED_LANES or type(day) is not date:
        return _legacy_slots(lane, day)
    from .weekly_fund_policy import staggered_active_at
    start = datetime.combine(day, time(), SHANGHAI).astimezone(timezone.utc)
    active_at_start = staggered_active_at(start)
    active_at_end = staggered_active_at(start + timedelta(days=1, microseconds=-1))
    if active_at_start and active_at_end:
        return tuple(_staggered_slots(lane, day))
    legacy = _legacy_slots(lane, day)
    if not active_at_start and not active_at_end:
        return legacy
    return tuple(sorted((*[slot for slot in legacy if not staggered_active_at(slot)],
                        *_staggered_slots(lane, day))))


def _legacy_slots(lane, day):
    if lane not in LANES or type(day)is not date:
        raise ValueError('COLLECTION_LANE_OR_DAY')
    if lane == FX_LANE:
        if evaluate_calendar('cn_interbank_bond', day).status != 'OPEN':
            return ()
        return tuple(datetime.combine(day, when, SHANGHAI).astimezone(timezone.utc)
            for when in (time(9, 30), FX_RETRY_LOCAL_TIME))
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
        start+=timedelta(minutes=3,seconds=25,microseconds=531503)
        local=[start+timedelta(minutes=m)for m in range(0,1440,5)]
    return tuple(at.astimezone(timezone.utc)for at in local)


def deadline(lane: str, slot: datetime, E: datetime) -> datetime:
    require_utc(slot);require_utc(E)
    if lane not in LANES:raise ValueError('COLLECTION_LANE')
    if lane == FX_LANE:
        return min(slot + timedelta(minutes=15), E)
    from .calendar_collection_policy import effective_deadline
    return effective_deadline(lane,slot,end=E)


def eligible(lane: str, slot: datetime, now: datetime) -> bool:
    require_utc(slot);require_utc(now)
    return (slot in slots(lane,slot.astimezone(SHANGHAI).date())and
        slot<=now<deadline(lane,slot,slot+timedelta(days=1)))


def dispatch_eligible(lane, slot, now):
    from . import weekly_fund_policy as weekly
    from .calendar_collection_policy import fund_fee_claim_deadline
    if (lane == 'fund-fees' and (weekly.weekend_active_at(slot) or weekly.staggered_active_at(slot))
            and now >= fund_fee_claim_deadline(slot)):
        return False
    return eligible(lane, slot, now)


def fund_fee_evidence_eligible(slot, claimed_at):
    """Validate the recorded fee slot even when the live dispatch grid moves."""
    require_utc(slot)
    require_utc(claimed_at)
    from .weekly_fund_policy import staggered_fee_slot
    from .calendar_collection_policy import fund_fee_claim_deadline
    if staggered_fee_slot('fund-fees', slot):
        return slot <= claimed_at < fund_fee_claim_deadline(slot)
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
