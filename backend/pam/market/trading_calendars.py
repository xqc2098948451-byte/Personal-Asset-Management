"""Versioned calendars with a reviewed offline baseline and published revisions.

These rules do not fetch sources, admit a source, schedule a job, or establish
NAV disclosure deadlines. The offline baseline covers 2026 only. A date is a market
session label, not an instant: a fund's documented domestic/overseas date
intersection keeps the original component timezones without converting labels.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time, timedelta
from functools import lru_cache
from types import MappingProxyType
from zoneinfo import ZoneInfo

from .freshness import Calendar


VERSION = 'UDR015-2026-v1'
REVIEWED_ON = date(2026, 11, 3)
GROUPS = ('bond', 'us_index_funds', 'domestic_gold_low_vol')


@dataclass(frozen=True)
class CalendarSource:
    url: str
    published_on: date | None
    reviewed_on: date
    scope: str


@dataclass(frozen=True)
class TradingCalendar:
    identifier: str
    version: str
    group: str
    market: str
    timezone: str
    trading_dates: frozenset[date]
    coverage_start: date
    coverage_end: date
    sources: tuple[CalendarSource, ...]
    components: tuple[TradingCalendar, ...] = ()
    fund_code: str | None = None
    early_closes: tuple[tuple[date, time], ...] = ()
    coverage_periods: tuple[tuple[date, date], ...] | None = None
    uncertain_from: date | None = None

    def __post_init__(self):
        if (any(type(value) is not str or not value for value in
                (self.identifier, self.version, self.group, self.market, self.timezone))
                or type(self.coverage_start) is not date or type(self.coverage_end) is not date
                or self.coverage_start > self.coverage_end
                or type(self.trading_dates) is not frozenset
                or any(type(day) is not date or not self.coverage_start <= day <= self.coverage_end
                       for day in self.trading_dates)
                or type(self.sources) is not tuple or not self.sources
                or any(not isinstance(source, CalendarSource) for source in self.sources)
                or type(self.components) is not tuple
                or any(not isinstance(part, TradingCalendar) for part in self.components)
                or (self.fund_code is not None and (type(self.fund_code) is not str or not self.fund_code))):
            raise ValueError('An explicit immutable calendar, coverage and source evidence are required.')
        ZoneInfo(self.timezone)

    @property
    def source_urls(self):
        return tuple(source.url for source in self.sources)


@dataclass(frozen=True)
class CalendarDecision:
    status: str
    reason: str
    on_date: date
    group: str | None
    market: str | None
    calendar_id: str | None
    calendar_version: str | None
    timezone: str | None
    source_urls: tuple[str, ...] = ()


def _require_date(day):
    if type(day) is not date:
        raise ValueError('An explicit local business date is required.')


@lru_cache(maxsize=1)
def _shared_qdii_markets():
    from .fund_return_contracts import share_scope
    return {code:('nyse'if row['target_index']=='SP500'else'nasdaq')
            for code,row in share_scope().items()}


def _shared_qdii_market(code,day):
    from pam.jobs.calendar_collection_policy import applies_on
    return _shared_qdii_markets().get(code)if applies_on(day)else None


def _shared_subscription_calendar(code,market):
    from hashlib import sha256
    parts=(get_calendar('cn_fund_subscription'),get_calendar('us_nyse'if market=='nyse'else'us_nasdaq'))
    if any(part is None for part in parts)or not _coverage_overlaps(parts):return None
    version='SHARED-CN-US-V2-'+sha256('|'.join(part.version for part in parts).encode()).hexdigest()[:24]
    return intersect_calendars(f'fund_{code}_subscription',version,parts,group='us_index_funds',
                              market=f'fund_{code}_subscription',timezone='Asia/Shanghai',fund_code=code)


def get_calendar(identifier,*,at=None,fresh=False):
    """Return the exact immutable definition, or None for an uncovered identity."""
    if type(identifier) is not str:return None
    from . import calendar_runtime
    return calendar_runtime.resolve(identifier,at=at,fresh=fresh)


def evaluate_calendar(calendar, day):
    """OPEN/CLOSED only within complete coverage; absence always stays UNKNOWN."""
    _require_date(day)
    if isinstance(calendar, str):
        calendar = get_calendar(calendar)
    if calendar is None:
        return CalendarDecision('UNKNOWN', 'CALENDAR_UNKNOWN', day, None, None, None, None, None)
    if not isinstance(calendar, TradingCalendar):
        raise ValueError('An explicit trading calendar is required.')
    identity = (day, calendar.group, calendar.market, calendar.identifier,
                calendar.version, calendar.timezone, calendar.source_urls)
    if calendar.uncertain_from is not None and day>=calendar.uncertain_from:
        return CalendarDecision('UNKNOWN','OFFICIAL_NOTICE_UNRESOLVED',*identity)
    if (not calendar.coverage_start <= day <= calendar.coverage_end or calendar.coverage_periods is not None
            and not any(first<=day<=last for first,last in calendar.coverage_periods)):
        return CalendarDecision('UNKNOWN', 'OUTSIDE_CALENDAR_COVERAGE', *identity)
    opened = day in calendar.trading_dates
    return CalendarDecision('OPEN' if opened else 'CLOSED',
                            'TRADING_DAY' if opened else 'NON_TRADING_DAY', *identity)


def intersect_calendars(identifier, version, calendars, *, group, market, timezone, fund_code=None):
    """Intersect covered business-date labels, never extrapolating a component.

    A caller must explicitly choose the combined calendar's market and timezone.
    This is appropriate for documented fund eligibility, not UTC session overlap.
    """
    calendars = tuple(calendars)
    if not calendars or any(not isinstance(part, TradingCalendar) for part in calendars):
        raise ValueError('At least one complete component calendar is required.')
    start = max(part.coverage_start for part in calendars)
    end = min(part.coverage_end for part in calendars)
    if start > end:
        raise ValueError('Component calendar coverage does not overlap.')
    trading_dates = frozenset.intersection(*(part.trading_dates for part in calendars))
    sources = tuple(dict.fromkeys(source for part in calendars for source in part.sources))
    periods=[]
    for year in range(start.year,end.year+1):
        first,last=max(start,date(year,1,1)),min(end,date(year,12,31))
        if all(p.coverage_periods is None or any(a<=first<=last<=b for a,b in p.coverage_periods)for p in calendars):
            periods.append((first,last))
    return TradingCalendar(identifier, version, group, market, timezone, trading_dates,
        start, end, sources, calendars, fund_code,coverage_periods=tuple(periods),
        uncertain_from=min((p.uncertain_from for p in calendars if p.uncertain_from),default=None))


def _coverage_overlaps(calendars):
    return max(part.coverage_start for part in calendars) <= min(part.coverage_end for part in calendars)


def to_freshness_calendar(calendar, *, disclosure_time):
    """Adapt dates only with a caller's explicit local disclosure time.

    This does not admit the resulting calendar in references.ADMITTED_CALENDARS
    and cannot replace fund_nav.DisclosureSchedule's reviewed per-date deadlines.
    """
    if isinstance(calendar, str):
        calendar = get_calendar(calendar)
    if not isinstance(calendar, TradingCalendar):
        raise ValueError('A known trading calendar is required.')
    if type(disclosure_time) is not time or disclosure_time.tzinfo is not None:
        raise ValueError('An explicit naive local disclosure time is required.')
    return Calendar(calendar.identifier, calendar.version, calendar.timezone, calendar.trading_dates,
                    calendar.coverage_start, calendar.coverage_end, disclosure_time)


def evaluate_group(group, day, *, purpose, market=None, fund_code=None,
                   suspended=False, subscription_allowed=None, fund_calendar=None):
    """Evaluate MARKET dates separately from fund SUBSCRIPTION eligibility.

    Markets are explicit: bond interbank/abc_counter, US nyse/nasdaq, domestic
    sse/sge. A known Morgan fund may select its documented underlying market.
    An unreviewed US fund keeps SUBSCRIPTION unknown even when MARKET is known.
    A dated caller-supplied fund_calendar must bind the exact requested fund.
    Suspension and a disabled subscription override a calendar's open decision;
    True is not permission to bypass a holiday or missing coverage. This result
    says nothing about whether a proposed amount exceeds a monetary limit.
    """
    _require_date(day)
    if purpose not in ('MARKET', 'SUBSCRIPTION'):
        raise ValueError('Calendar purpose must be MARKET or SUBSCRIPTION.')
    if type(suspended) is not bool or (subscription_allowed is not None and type(subscription_allowed) is not bool):
        raise ValueError('Explicit fund suspension/subscription boolean flags are required.')
    if fund_calendar is not None and (not isinstance(fund_calendar, TradingCalendar)
            or not fund_code or fund_calendar.fund_code != fund_code or fund_calendar.group != group):
        raise ValueError('A fund calendar override must bind the exact fund and group.')

    calendar = None
    reason = 'MARKET_REQUIRED' if market is None else 'UNSUPPORTED_MARKET'
    if group == 'bond':
        calendar = get_calendar({'interbank': 'cn_interbank_bond', 'abc_counter': 'abc_counter_bond'}.get(market))
    elif group == 'us_index_funds':
        known_market = {'017641': 'nyse', '019172': 'nasdaq'}.get(fund_code) or _shared_qdii_market(fund_code,day)
        selected = market or known_market
        if purpose == 'MARKET':
            calendar = get_calendar({'nyse': 'us_nyse', 'nasdaq': 'us_nasdaq'}.get(selected))
        else:
            calendar = fund_calendar
            if calendar is None:
                calendar=(get_calendar(f'fund_{fund_code}_subscription')if fund_code in('017641','019172')
                          else _shared_subscription_calendar(fund_code,known_market)if known_market else None)
            reason = 'FUND_CALENDAR_UNKNOWN'
            if calendar is not None:
                underlying = get_calendar({'nyse': 'us_nyse', 'nasdaq': 'us_nasdaq'}.get(selected))
                if known_market is not None and market is not None and market != known_market:
                    calendar, reason = None, 'FUND_MARKET_MISMATCH'
                elif underlying is None:
                    calendar, reason = None, 'MARKET_REQUIRED' if selected is None else 'UNSUPPORTED_MARKET'
                elif fund_calendar is not None:
                    parts = (get_calendar('cn_fund_subscription'), underlying, calendar)
                    if _coverage_overlaps(parts):
                        calendar = intersect_calendars(calendar.identifier, calendar.version, parts,
                            group=group, market=calendar.market, timezone='Asia/Shanghai', fund_code=fund_code)
                    else:
                        calendar, reason = None, 'OUTSIDE_CALENDAR_COVERAGE'
    elif group == 'domestic_gold_low_vol':
        if purpose == 'MARKET':
            calendar = get_calendar({'sse': 'cn_sse', 'sge': 'cn_sge'}.get(market))
        else:
            calendar = get_calendar({'sse': 'cn_sse_fund_subscription', 'sge': 'cn_sge_fund_subscription'}.get(market))
            if calendar is not None and fund_calendar is not None:
                parts = (calendar, fund_calendar)
                if _coverage_overlaps(parts):
                    calendar = intersect_calendars(fund_calendar.identifier, fund_calendar.version,
                        parts, group=group, market=calendar.market, timezone='Asia/Shanghai', fund_code=fund_code)
                else:
                    calendar, reason = None, 'OUTSIDE_CALENDAR_COVERAGE'
    else:
        reason = 'GROUP_UNKNOWN'

    result = (evaluate_calendar(calendar, day) if calendar is not None else
              CalendarDecision('UNKNOWN', reason, day, group, market, None, None, None))
    if purpose == 'SUBSCRIPTION' and (suspended or subscription_allowed is False):
        return CalendarDecision('CLOSED', 'FUND_SUSPENDED' if suspended else 'FUND_SUBSCRIPTION_BLOCKED',
            day, group, result.market, result.calendar_id, result.calendar_version, result.timezone, result.source_urls)
    return result


def evaluate_dca_subscription(module, fund_code, holding_bucket, day):
    """Use the same fund subscription calendar for DCA scheduling and cashflow writes."""
    _require_date(day)
    if module=='equity'and _shared_qdii_market(fund_code,day) is not None:
        return evaluate_group('us_index_funds',day,purpose='SUBSCRIPTION',fund_code=fund_code)
    if module == 'gold':
        from .gold_catalog import catalog
        if catalog()['shares'].get(fund_code,{}).get('group')=='gold_qdii':
            return CalendarDecision('UNKNOWN','GOLD_QDII_OPENING_BASIS_UNKNOWN',day,
                                    'gold_qdii',None,None,None,None)
        return evaluate_group('domestic_gold_low_vol', day, purpose='SUBSCRIPTION',
                              market='sge', fund_code=fund_code)
    if module == 'equity' and (holding_bucket == 'china_low_vol_dividend' or fund_code == '021707'):
        return evaluate_group('domestic_gold_low_vol', day, purpose='SUBSCRIPTION',
                              market='sse', fund_code=fund_code)
    if module == 'equity' and fund_code in ('017641', '019172'):
        return evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION', fund_code=fund_code)
    if module == 'equity' and holding_bucket in ('nasdaq100', 'sp500'):
        dedicated = get_calendar(f'fund_{fund_code}_subscription')
        if dedicated is not None:
            return evaluate_calendar(dedicated, day)
        market = 'nasdaq' if holding_bucket == 'nasdaq100' else 'nyse'
        return _evaluate_dca_market_pair(market, day)
    return CalendarDecision('UNKNOWN', 'FUND_CALENDAR_UNKNOWN', day, None, None, None, None, None)


def _evaluate_dca_market_pair(market, day):
    domestic = evaluate_calendar('cn_sse', day)
    overseas = evaluate_calendar(f'us_{market}', day)
    if domestic.status == overseas.status == 'OPEN':
        status, reason, decision_market = 'OPEN', 'TRADING_DAY', market
    else:
        # A known closure takes precedence over incomplete coverage in the other market.
        blocking, decision_market = min(
            ((domestic, 'sse'), (overseas, market)),
            key=lambda part: ('CLOSED', 'UNKNOWN', 'OPEN').index(part[0].status),
        )
        status, reason = blocking.status, f'{decision_market.upper()}_{blocking.reason}'
    # Confirmation counts through holidays using the same calendar identity and version.
    version = f'SSE-US-V1:{domestic.calendar_version}:{overseas.calendar_version}'
    sources = tuple(dict.fromkeys(domestic.source_urls + overseas.source_urls))
    return CalendarDecision(status, reason, day, 'us_index_funds', decision_market,
                            f'dca_sse_{market}', version, 'Asia/Shanghai', sources)


def _dates(*ranges):
    result = set()
    for first, last in ranges:
        start, end = date.fromisoformat(first), date.fromisoformat(last)
        result.update(start + timedelta(days=offset) for offset in range((end - start).days + 1))
    return frozenset(result)


def _calendar(identifier, group, market, timezone, holidays, sources, *, opening_dates=frozenset(),
              start=date(2026, 1, 1), end=date(2026, 12, 31), fund_code=None,early_closes=()):
    dates = frozenset(start + timedelta(days=offset) for offset in range((end - start).days + 1))
    trading = frozenset(day for day in dates if (day.weekday() < 5 or day in opening_dates) and day not in holidays)
    return TradingCalendar(identifier, VERSION, group, market, timezone, trading, start, end, sources,
                           fund_code=fund_code,early_closes=early_closes)


# Offline reviewed annual notices. No network request or runtime admission occurs.
_BOND_SOURCE = CalendarSource('https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254572.html',
    date(2025, 12, 19), REVIEWED_ON, '2026 interbank bond and commercial-bank counter holiday arrangements')
_SSE_SOURCE = CalendarSource('https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml',
    date(2025, 12, 22), REVIEWED_ON, '2026 SSE holiday closures; weekends remain closed')
_SGE_SOURCE = CalendarSource('https://sge.com.cn/jjsnotice/10007108', None, REVIEWED_ON,
    '2026 SGE business dates; this calendar does not describe night-session hours')
_TDX_SOURCE = CalendarSource('https://www.tdx.com.cn/url/holiday/', None, REVIEWED_ON,
    'Owner-selected 2026 NYSE/Nasdaq full closures; flag 2 shortened sessions remain trading days; no 2027 coverage')
_MORGAN_SOURCES = {
    '017641': CalendarSource('https://www.cifm.com/fund/017641/announce/202601/P020260108660207486120.pdf',
        date(2026, 1, 8), REVIEWED_ON, '2026 Morgan S&P500 fund-specific extra subscription closures'),
    '019172': CalendarSource('https://www.cifm.com/fund/019172/announce/202601/P020260108659599256222.pdf',
        date(2026, 1, 8), REVIEWED_ON, '2026 Morgan Nasdaq100 fund-specific extra subscription closures'),
}
_DOMESTIC_HOLIDAYS = _dates(('2026-01-01', '2026-01-03'), ('2026-02-15', '2026-02-23'),
    ('2026-04-04', '2026-04-06'), ('2026-05-01', '2026-05-05'), ('2026-06-19', '2026-06-21'),
    ('2026-09-25', '2026-09-27'), ('2026-10-01', '2026-10-07'))
_INTERBANK_OPENINGS = frozenset(map(date.fromisoformat,
    ('2026-01-04', '2026-02-14', '2026-02-28', '2026-05-09', '2026-09-20', '2026-10-10')))
_COUNTER_EXTRA_CLOSURES = frozenset(map(date.fromisoformat,
    ('2025-12-31', '2026-02-14', '2026-04-03', '2026-04-30', '2026-06-18', '2026-09-24', '2026-09-30')))
_US_HOLIDAYS = frozenset(map(date.fromisoformat, ('2026-01-01', '2026-01-19', '2026-02-16',
    '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25')))
_MORGAN_EXTRA_CLOSURES = frozenset(map(date.fromisoformat,
    ('2026-01-19', '2026-04-03', '2026-05-25', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25')))

_definitions = [
    _calendar('cn_interbank_bond', 'bond', 'interbank', 'Asia/Shanghai', _DOMESTIC_HOLIDAYS,
        (_BOND_SOURCE,), opening_dates=_INTERBANK_OPENINGS),
    _calendar('abc_counter_bond', 'bond', 'abc_counter', 'Asia/Shanghai',
        _DOMESTIC_HOLIDAYS | _COUNTER_EXTRA_CLOSURES, (_BOND_SOURCE,),
        opening_dates=_INTERBANK_OPENINGS, start=date(2025, 12, 31)),
    _calendar('cn_sse', 'domestic_gold_low_vol', 'sse', 'Asia/Shanghai', _DOMESTIC_HOLIDAYS, (_SSE_SOURCE,)),
    _calendar('cn_sge', 'domestic_gold_low_vol', 'sge', 'Asia/Shanghai', _DOMESTIC_HOLIDAYS, (_SGE_SOURCE,)),
    _calendar('cn_fund_subscription', 'domestic_gold_low_vol', 'cn_fund_subscription', 'Asia/Shanghai',
        _DOMESTIC_HOLIDAYS, (_SSE_SOURCE,)),
    _calendar('us_nyse', 'us_index_funds', 'nyse', 'America/New_York', _US_HOLIDAYS, (_TDX_SOURCE,),
        early_closes=((date(2026,11,27),time(13)),(date(2026,12,24),time(13)))),
    _calendar('us_nasdaq', 'us_index_funds', 'nasdaq', 'America/New_York', _US_HOLIDAYS, (_TDX_SOURCE,),
        early_closes=((date(2026,11,27),time(13)),(date(2026,12,24),time(13)))),
]
_by_id = {calendar.identifier: calendar for calendar in _definitions}
for _market in ('sse', 'sge'):
    _definitions.append(intersect_calendars(f'cn_{_market}_fund_subscription', VERSION,
        (_by_id['cn_fund_subscription'], _by_id[f'cn_{_market}']), group='domestic_gold_low_vol',
        market=f'{_market}_fund_subscription', timezone='Asia/Shanghai'))
FUND_COMPONENTS={}
for _code, _market in (('017641', 'nyse'), ('019172', 'nasdaq')):
    _fund_rule = _calendar(f'fund_{_code}_extra_closures', 'us_index_funds', f'fund_{_code}', 'Asia/Shanghai',
        _MORGAN_EXTRA_CLOSURES, (_MORGAN_SOURCES[_code],), fund_code=_code)
    FUND_COMPONENTS[_fund_rule.identifier]=_fund_rule
    _definitions.append(intersect_calendars(f'fund_{_code}_subscription', VERSION,
        (_by_id['cn_fund_subscription'], _by_id[f'us_{_market}'], _fund_rule),
        group='us_index_funds', market=f'fund_{_code}_subscription', timezone='Asia/Shanghai', fund_code=_code))
CALENDARS = MappingProxyType({calendar.identifier: calendar for calendar in _definitions})
FUND_COMPONENTS=MappingProxyType(FUND_COMPONENTS)
