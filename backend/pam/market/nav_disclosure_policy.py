"""Conservative timeliness estimates for admitted formal NAV observations."""
from datetime import timedelta
import re
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from .freshness import DataEvaluation
from .trading_calendars import evaluate_calendar, get_calendar

NOT_ASSESSED = 'nav-disclosure-not-assessed-v1'
REASON = 'NAV_DISCLOSURE_NOT_ASSESSED'
SHANGHAI = ZoneInfo('Asia/Shanghai')


def _basis(contract):
    """Return valuation calendar, lag, and whether the lag uses business days."""
    if contract.parser in ('EFUND_HTML', 'FULLGOAL_HTML'):
        return ('cn_sge' if contract.code == '000307' else 'cn_sse'), 1, False
    if contract.parser in ('SOUTH_BIFF8', 'MORGAN_XML'):
        rule = contract.metadata.get('disclosure_cycle', {}).get('rule', '')
        offset = re.search(r'disclose [^;]*?within T\+([12])\b|([12])个工作日内', rule)
        if offset:
            lag = int(offset.group(1) or offset.group(2))
            return ('us_nyse' if contract.code == '017641' else 'us_nasdaq'), lag, True
        return None
    if contract.parser == 'DIVIDEND_EID_DETAIL_NAV_V1':
        return 'cn_sse', 1, False
    if contract.parser == 'GOLD_EID_DETAIL_NAV_V1':
        from .gold_catalog import catalog

        group = catalog()['shares'][contract.code]['group']
        if group in ('domestic_gold', 'shanghai_gold'):
            return 'cn_sge', 1, False
    return None


def evaluate(contract, as_of_date, at):
    """Evaluate the first later valuation day and keep the admitted NAV date."""
    require_utc(at)
    today = at.astimezone(SHANGHAI).date()
    basis = _basis(contract)
    if basis is None:
        return DataEvaluation('STALE', 'NAV_DISCLOSURE_POLICY_UNKNOWN', as_of_date)
    calendar_id, lag, business_lag = basis
    valuation = get_calendar(calendar_id, at=at)
    domestic = get_calendar('cn_fund_subscription', at=at) if business_lag else None
    first = as_of_date + timedelta(days=1)
    pending = False
    for offset in range(max(0, (today - first).days + 1)):
        day = first + timedelta(days=offset)
        state = evaluate_calendar(valuation, day).status
        if business_lag and state == 'OPEN':
            state = evaluate_calendar(domestic, day).status
        if state == 'UNKNOWN':
            return DataEvaluation('STALE', 'NAV_DISCLOSURE_CALENDAR_UNKNOWN', as_of_date)
        if state == 'CLOSED':
            continue
        pending = True
        if business_lag:
            elapsed = 0
            while day < today and elapsed < lag:
                day += timedelta(days=1)
                state = evaluate_calendar(domestic, day).status
                if state == 'UNKNOWN':
                    return DataEvaluation('STALE', 'NAV_DISCLOSURE_CALENDAR_UNKNOWN', as_of_date)
                elapsed += state == 'OPEN'
            overdue = elapsed == lag and day < today
        else:
            overdue = day + timedelta(days=lag) < today
        if overdue:
            return DataEvaluation('STALE', 'NAV_DISCLOSURE_OVERDUE', as_of_date)
        break
    return DataEvaluation('FRESH', 'NAV_DISCLOSURE_PENDING' if pending else 'NAV_DISCLOSURE_CURRENT', as_of_date)


def active():
    """Only the sealed nonproduction CNY launcher enables the display policy."""
    from . import fund_live_scope
    return fund_live_scope._sealed is not None
