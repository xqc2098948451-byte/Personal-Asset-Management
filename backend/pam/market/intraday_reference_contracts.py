"""Four fixed display-only feeds and source-specific sessions; no I/O."""
from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from .daily_reference_contracts import DailyWireSpec, feed_catalog as daily_catalog
from .registry import SourceSpec
from .trading_calendars import get_calendar
from pam.core.values import require_utc

VERSION = 'INTRADAY_MARKET_REFERENCE_V1'
MAX_BYTES = 2 * 1024 * 1024
SHANGHAI = ZoneInfo('Asia/Shanghai')
NEW_YORK = ZoneInfo('America/New_York')
TARGETS = {
    'SP500': ('push2.eastmoney.com', '/api/qt/stock/get?secid=100.SPX&fields=f43,f44,f45,f46,f47,f48,f57,f58,f59,f60,f86,f169,f170'),
    'NASDAQ100': ('push2.eastmoney.com', '/api/qt/stock/get?secid=100.NDX100&fields=f43,f44,f45,f46,f47,f48,f57,f58,f59,f60,f86,f169,f170'),
    'SGE_AU9999': ('www.sge.com.cn', '/sjzx/yshqbg'),
    'XAU_CFD': ('hq.sinajs.cn', '/?list=hf_XAU'),
}
SINA_INDEX = {
    'SP500': ('inx', '标普500指数'),
    'NASDAQ100': ('ndx', '纳斯达克100'),
}
FORMAL_TARGETS = {**TARGETS, **{
    key: ('hq.sinajs.cn', '/?list=gb_$' + symbol)
    for key, (symbol, _) in SINA_INDEX.items()
}}


class IntradayWireSpec(SourceSpec):
    def __post_init__(self):
        value = asdict(self)
        value['paths'] = ('/reviewed-intraday-reference',)
        SourceSpec(**value)
        key = self.identifier.removeprefix('INTRADAY_')
        target = (FORMAL_TARGETS if self.version == '2' and key in SINA_INDEX else TARGETS).get(key)
        if (self.version not in ('1', '2') or self.version == '2' and key not in SINA_INDEX
                or target is None or (self.host, self.paths) != (target[0], (target[1],))):
            raise ValueError('INTRADAY_WIRE_NOT_LITERAL')


def feed_catalog():
    return tuple(dict(item, source_url='https://www.sge.com.cn/sjzx/yshqbg')
                 if item['key'] == 'SGE_AU9999' else item for item in daily_catalog())


def feed(key):
    return next(item for item in feed_catalog() if item['key'] == key)


def source_spec(key, *, formal=False):
    host, path = (FORMAL_TARGETS if formal else TARGETS)[key]
    return IntradayWireSpec(identifier='INTRADAY_'+key, version='2' if formal and key in SINA_INDEX else '1', host=host, paths=(path,),
        mime_types=('text/html',) if key == 'SGE_AU9999' else
            ('text/plain', 'application/javascript', 'text/javascript') if host == 'hq.sinajs.cn' else ('application/json', 'text/plain'),
        max_bytes=MAX_BYTES, terms_review='OWNER_INTRADAY_REFERENCE_20261106_PERSONAL_NONCOMMERCIAL',
        min_interval_seconds=5, calendar_id=feed(key)['calendar'],
        timezone='America/New_York' if key in ('SP500', 'NASDAQ100') else 'Asia/Shanghai')


def request_url(key, *, formal=False):
    host, path = (FORMAL_TARGETS if formal else TARGETS)[key]
    return 'https://'+host+path


def is_sina_index(key, url):
    return key in SINA_INDEX and url == request_url(key, formal=True)


def sina_index_page(key):
    symbol, _ = SINA_INDEX[key]
    return f'https://stock.finance.sina.com.cn/usstock/quotes/.{symbol.upper()}.html'


def bucket(at):
    require_utc(at)
    return at.replace(minute=at.minute//30*30, second=0, microsecond=0)


def _sge_night(day,*,at=None,fresh=False):
    if day.weekday() >= 5:
        return None
    next_day = day + timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += timedelta(days=1)
    calendar = get_calendar('cn_sge',at=at,fresh=fresh)
    from .trading_calendars import evaluate_calendar
    return next_day if all(evaluate_calendar(calendar,value).status=='OPEN'for value in(day,next_day))else None


def session(key, at,*,fresh_calendar=False):
    """Return source session label or None. Final close is checked for five minutes."""
    require_utc(at)
    if key in ('SP500', 'NASDAQ100'):
        local = at.astimezone(NEW_YORK)
        calendar = get_calendar('us_nyse' if key == 'SP500' else 'us_nasdaq',at=at,fresh=fresh_calendar)
        from .trading_calendars import evaluate_calendar
        official_close=dict(calendar.early_closes).get(local.date(),time(16))
        close=(datetime.combine(local.date(),official_close)+timedelta(minutes=5)).time()
        return local.date() if evaluate_calendar(calendar,local.date()).status=='OPEN'and time(9,30) <= local.time() < close else None
    local = at.astimezone(SHANGHAI)
    day, clock = local.date(), local.time()
    if key == 'SGE_AU9999':
        from .trading_calendars import evaluate_calendar
        calendar=get_calendar('cn_sge',at=at,fresh=fresh_calendar)
        if evaluate_calendar(calendar,day).status=='OPEN'and time(9) <= clock < time(15,35):
            return day
        if clock >= time(20):
            return _sge_night(day,at=at,fresh=fresh_calendar)
        if clock < time(2,35):
            return _sge_night(day-timedelta(days=1),at=at,fresh=fresh_calendar)
        return None
    if key != 'XAU_CFD':
        raise ValueError('INTRADAY_FEED_UNKNOWN')
    # Sina's own weekly window: Sunday 17:15 through Friday 16:55 NY,
    # equivalent to Beijing Mon 05:15/06:15 through Sat 04:55/05:55.
    ny = at.astimezone(NEW_YORK)
    if ny.weekday() == 5 or ny.weekday() == 6 and ny.time() < time(17,15) or ny.weekday() == 4 and ny.time() >= time(16,55):
        return None
    return day
