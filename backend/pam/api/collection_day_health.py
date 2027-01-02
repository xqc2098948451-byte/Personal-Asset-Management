"""Read-only today's schedule projection; never starts jobs or invents freshness.

Window phase and latest attempt outcome are independent: a failed previous
attempt remains visible while the next attempt's window is still pending.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.db import DatabaseError

from pam.core.values import require_utc
from pam.jobs import collection_schedule as schedule
from pam.jobs.collection_scope import TRIAL_END
from pam.market.trading_calendars import evaluate_calendar


def _calendar_known(lane, day):
    calendar = {schedule.FX_LANE: 'cn_interbank_bond', 'abc-bond': 'abc_counter_bond', 'yield-curve': 'cn_interbank_bond',
                'dividend-nav': 'cn_sse_fund_subscription', 'dividend-fees': 'cn_sse_fund_subscription'}
    if lane in calendar:
        return evaluate_calendar(calendar[lane], day).status != 'UNKNOWN'
    if lane in ('SP500', 'NASDAQ100'):
        key = 'us_nyse' if lane == 'SP500' else 'us_nasdaq'
        start = datetime.combine(day, time(), schedule.SHANGHAI)
        dates = {at.astimezone(ZoneInfo('America/New_York')).date()
                 for at in (start, start + timedelta(days=1, microseconds=-1))}
        return all(evaluate_calendar(key, value).status != 'UNKNOWN' for value in dates)
    if lane == 'SGE_AU9999':
        # Night sessions may carry the previous/next trading business day.
        previous, following = day - timedelta(days=1), day + timedelta(days=1)
        while following.weekday() >= 5:
            following += timedelta(days=1)
        return all(evaluate_calendar('cn_sge', value).status != 'UNKNOWN'
                   for value in (previous, day, following))
    return True


def day_state(row, *, at, enabled=True, start_at=None, run=None, unresolved=None, active_from=None):
    require_utc(at)
    day = at.astimezone(schedule.SHANGHAI).date()
    value = dict(date=day, evaluated_at=at, phase='UNKNOWN', status='UNKNOWN',
                 window_start=None, window_end=None, next_start=None,
                 continuing=False, reason=None, unresolved=unresolved)
    if enabled is None:
        return {**value, 'reason': 'TODAY_DEFINITION_UNAVAILABLE'}
    if not enabled or (active_from is None and at >= TRIAL_END):
        return {**value, 'phase': 'DISABLED', 'status': 'DISABLED',
                'reason': 'TODAY_DISABLED' if not enabled else 'COLLECTION_AUTHORIZATION_ENDED'}
    lane = row['lane']
    def instant(value):
        if value is None:return None
        value=datetime.fromisoformat(value) if isinstance(value,str) else value
        require_utc(value)
        return value
    try:
        checked=instant(row.get('checked_at'))
        scheduled=instant(row.get('scheduled_slot'))
        stamp=instant(unresolved.get('checked_at') or unresolved.get('scheduled_slot')) if unresolved else checked or scheduled
    except (ValueError,TypeError,AttributeError):
        return {**value,'reason':'TODAY_SCHEDULE_UNAVAILABLE'}
    failed = row['status'] == 'FAILED'
    incomplete = row['status'] in ('PENDING', 'UNKNOWN') and bool(row.get('reason'))
    recovery_unknown=unresolved and unresolved.get('recovery_status')=='UNKNOWN'
    value['continuing'] = bool(not recovery_unknown and (failed or incomplete or unresolved) and stamp and
        stamp.astimezone(schedule.SHANGHAI).date() < day)
    try:
        from pam.jobs import weekly_fund_policy as weekly
        weekend = weekly.weekend_active_at(at)
        legacy_weekly = lane in weekly.HOURS and weekly.active_at(at) and not weekend
        if legacy_weekly:
            first,unknown = schedule.weekly_calendar(lane,day)
            if first is None and unknown:
                return {**value,'reason':'TODAY_CALENDAR_UNAVAILABLE'}
        if not (weekend and lane in weekly.FEE_LANES) and not _calendar_known(lane, day):
            return {**value, 'reason': 'TODAY_CALENDAR_UNAVAILABLE'}
        midnight = datetime.combine(day, time(), schedule.SHANGHAI)
        horizon = TRIAL_END if active_from is None else midnight.astimezone(at.tzinfo) + timedelta(days=2)
        if active_from is not None:
            start_at = max(start_at or active_from, active_from)
        previous = schedule.slots(lane, day - timedelta(days=1))[-1:]
        carry = tuple(slot for slot in previous if schedule.deadline(lane, slot, horizon) > midnight)
        windows = [(slot, schedule.deadline(lane, slot, horizon)) for slot in carry + schedule.slots(lane, day)
                   if (start_at is None or slot >= start_at) and slot < horizon]
    except (DatabaseError, ValueError, TypeError, KeyError):
        return {**value, 'reason': 'TODAY_SCHEDULE_UNAVAILABLE'}
    if not windows:
        if legacy_weekly:
            first,unknown = schedule.weekly_calendar(lane,day,whole_week=True)
            value['reason'] = 'WEEKLY_FUND_NO_OPEN_DAY' if first is None and not unknown else 'WEEKLY_FUND_NO_SLOT_TODAY'
        return {**value, 'phase': 'NOT_DUE', 'status': 'FAILED' if failed else 'NOT_DUE'}
    due = [(start, end) for start, end in windows if start <= at]
    value['next_start'] = next((start for start, _ in windows if start > at), None)
    fx_collected = (lane == schedule.FX_LANE and row['status'] in ('CHANGED', 'UNCHANGED')
                    and row.get('business_date') in (day, day.isoformat()) and not unresolved)
    if fx_collected:
        value['next_start'] = None
    if not due:
        return {**value, 'phase': 'BEFORE', 'status': 'FAILED' if failed else 'WAITING',
                'window_start': windows[0][0], 'window_end': windows[0][1]}
    start, end = due[-1]
    value.update(window_start=start, window_end=end,
                 phase='WITHIN' if at < end else 'BETWEEN' if value['next_start'] else 'AFTER')
    if fx_collected:
        return {**value, 'status': 'COMPLETED'}
    same_slot = scheduled == start
    if active_from is not None and run is not None and run.scheduled_slot == start and run.status == 'SKIPPED':
        from pam.market.formal_collection_window import PAUSED_REASON
        if run.error_category == PAUSED_REASON:
            return {**value, 'status': 'NOT_DUE', 'reason': PAUSED_REASON}
    if (same_slot and run is not None and run.scheduled_slot == start and run.status == 'SUCCEEDED'
            and row.get('reason') in ('CALENDAR_NO_CHECK_DUE', 'NO_ACTIVE_NAV_TARGETS', 'NAV_MARKET_CLOSED')):
        return {**value, 'status': 'NOT_DUE', 'reason': row['reason']}
    if same_slot and row.get('reason') in ('NAV_SOURCE_UNMAPPED','NAV_CALENDAR_UNKNOWN'):
        return {**value,'status':'UNKNOWN','reason':row['reason']}
    if (lane == 'yield-curve' and start.astimezone(schedule.SHANGHAI).time() == schedule.YIELD_RETRY_LOCAL_TIME
            and row['status'] in ('CHANGED', 'UNCHANGED') and row.get('business_date') in (day, day.isoformat())
            and not unresolved and (run is None or run.scheduled_slot != start or run.status != 'FAILED')):
        return {**value, 'status': 'COMPLETED'}
    covered_month = (row.get('verified_fee_month') == day.strftime('%Y-%m') and lane.endswith('-fees')
                     and row['status'] in ('CHANGED','UNCHANGED') and not unresolved)
    if covered_month and run is not None and run.scheduled_slot == start and run.status == 'SKIPPED':
        return {**value,'status':'NOT_DUE','reason':'FEE_MONTH_VERIFIED'}
    if run is not None and run.scheduled_slot == start:
        if run.status == 'FAILED':
            status = 'FAILED'
            value['reason'] = getattr(run, 'error_category', None) or 'TODAY_ATTEMPT_FAILED'
        elif run.status == 'SUCCEEDED' and run.finished_at and run.finished_at <= at:
            if active_from is not None and row['status'] in ('PENDING', 'UNKNOWN'):
                return {**value, 'status': 'UNKNOWN', 'reason': row.get('reason')}
            status = 'COMPLETED'
        elif at >= end:
            status = 'OVERDUE'
        else:
            status = 'RUNNING' if run.status == 'RUNNING' else 'WAITING'
    elif same_slot and row['status'] in ('CHANGED', 'UNCHANGED') and checked and checked <= at:
        status = 'COMPLETED'
    elif failed:
        status = 'FAILED'
    elif covered_month:
        status = 'NOT_DUE'
        value['reason'] = 'FEE_MONTH_VERIFIED'
    elif at >= end:
        status = 'OVERDUE'
    else:
        status = 'WAITING'
    value['status'] = status
    if status == 'OVERDUE':
        value['reason'] = 'TODAY_WINDOW_MISSED'
    return value
