"""Decode fixed source bodies without evaluating JavaScript or inventing time."""
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal, localcontext
import re
from pam.core.values import require_utc
from .daily_reference_parsers import _json
from .daily_reference_legacy_parsers import _number, _Page
from .intraday_reference_contracts import VERSION, MAX_BYTES, SHANGHAI, NEW_YORK, SINA_INDEX, feed, session


def _decimal(value):
    return format(value, 'f')


def parse_quote(key, body, *, captured_at, sina_index=False):
    require_utc(captured_at)
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES:
        raise ValueError('INTRADAY_BODY_BOUND')
    source_at = None
    previous = None
    if sina_index:
        symbol, name = SINA_INDEX[key]
        text = body.decode('gb18030').strip()
        match = re.fullmatch(r'var hq_str_gb_\$' + symbol + r'="([^"\r\n]+)";', text)
        if not match:
            raise ValueError('INTRADAY_INDEX_WRAPPER')
        values = match[1].split(',')
        if len(values) not in (30, 38) or values[0] != name:
            raise ValueError('INTRADAY_INDEX_IDENTITY')
        # Sina's US quote page maps the regular quote, previous close and
        # Beijing update time to these fields, separately from after-hours.
        price, previous, opening, high, low = (_number(values[i], positive=True) for i in (1, 26, 5, 6, 7))
        source_at = datetime.strptime(values[3], '%Y-%m-%d %H:%M:%S').replace(tzinfo=SHANGHAI).astimezone(timezone.utc)
        source_date = source_at.astimezone(NEW_YORK).date()
        current_session = session(key, captured_at)
        if current_session is not None and source_date != current_session:
            raise ValueError('INTRADAY_INDEX_STALE_SESSION')
    elif key in ('SP500', 'NASDAQ100'):
        obj = _json(body.decode('utf-8'))
        if type(obj) is not dict or type(obj.get('data')) is not dict:
            raise ValueError('INTRADAY_INDEX_SHAPE')
        values = obj['data']
        code, name = ('SPX', '标普500') if key == 'SP500' else ('NDX100', '纳斯达克100')
        if obj.get('rc') != 0 or values.get('f57') != code or values.get('f58') != name or type(values.get('f59')) is not int or not 0 <= values['f59'] <= 8:
            raise ValueError('INTRADAY_INDEX_IDENTITY')
        if any(type(values.get(k)) is not int for k in ('f43','f44','f45','f46','f60','f86','f169','f170')):
            raise ValueError('INTRADAY_INDEX_FIELDS')
        scale = Decimal(10) ** values['f59']
        price, previous = Decimal(values['f43'])/scale, Decimal(values['f60'])/scale
        high, low, opening = (Decimal(values[k])/scale for k in ('f44','f45','f46'))
        if Decimal(values['f169'])/scale != price-previous:
            raise ValueError('INTRADAY_INDEX_CHANGE')
        source_at = datetime.fromtimestamp(values['f86'], timezone.utc)
        source_date = source_at.astimezone(NEW_YORK).date()
    elif key == 'XAU_CFD':
        text = body.decode('gb18030').strip()
        match = re.fullmatch(r'var hq_str_hf_XAU="([^"\r\n]+)";', text)
        if not match:
            raise ValueError('INTRADAY_CFD_WRAPPER')
        values = match[1].split(',')
        if len(values) != 14 or values[13] != '伦敦金（现货黄金）':
            raise ValueError('INTRADAY_CFD_IDENTITY')
        price, previous, high, low, opening = (_number(values[i], positive=True) for i in (0,7,4,5,8))
        source_at = datetime.strptime(values[12]+' '+values[6], '%Y-%m-%d %H:%M:%S').replace(tzinfo=SHANGHAI).astimezone(timezone.utc)
        source_date = source_at.astimezone(SHANGHAI).date()
    elif key == 'SGE_AU9999':
        text = body.decode('utf-8')
        page = _Page()
        page.feed(text)
        page.close()
        if page.table is not None or '延时行情' not in text or '上海黄金交易所' not in text:
            raise ValueError('INTRADAY_SGE_IDENTITY')
        dates = re.findall(r'时间:</i>\s*(\d{4})年(\d{2})月(\d{2})日', text)
        if len(dates) != 1:
            raise ValueError('INTRADAY_SGE_DATE')
        source_date = date(*map(int, dates[0]))
        tables = [t for t in page.tables if t['rows'] and t['rows'][0] == ['合约','最新价','最高价','最低价','今开盘']]
        rows = [row for table in tables for row in table['rows'][1:] if row[:1] == ['Au99.99']]
        if len(rows) != 1:
            raise ValueError('INTRADAY_SGE_ROWS')
        values = rows[0]
        if len(values) != 5:
            raise ValueError('INTRADAY_SGE_FIELDS')
        price, high, low, opening = (_number(v, positive=True) for v in values[1:])
        if source_date > captured_at.astimezone(SHANGHAI).date() and source_date != session(key,captured_at,fresh_calendar=True):
            raise ValueError('INTRADAY_SOURCE_FUTURE')
    else:
        raise ValueError('INTRADAY_FEED_UNKNOWN')
    if price <= 0 or previous is not None and previous <= 0 or not low <= min(price,opening) <= max(price,opening) <= high:
        raise ValueError('INTRADAY_PRICE_RANGE')
    if source_at is not None and source_at > captured_at+timedelta(seconds=30):
        raise ValueError('INTRADAY_SOURCE_FUTURE')
    with localcontext() as ctx:
        ctx.prec = 40
        change = price-previous if previous is not None else None
        percent = (change/previous*100).quantize(Decimal('.000000000001')) if previous is not None else None
    return dict(version=VERSION, feed_key=key, price=_decimal(price),
        previous_close=_decimal(previous) if previous is not None else None,
        change=_decimal(change) if change is not None else None,
        change_percent=_decimal(percent) if percent is not None else None,
        source_at=source_at.isoformat() if source_at is not None else None, source_date=source_date.isoformat(),
        precision='SECOND' if source_at is not None else 'DAY', delayed=key == 'SGE_AU9999', unit=feed(key)['unit'])
