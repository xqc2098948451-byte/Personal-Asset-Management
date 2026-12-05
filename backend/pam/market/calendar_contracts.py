"""Pure normalized official calendar contracts. No network or database access."""
from datetime import date, datetime, time
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
from types import MappingProxyType
from urllib.parse import unquote, urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo


SCHEMA_VERSION = 1
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
NASDAQ_RSS_URL = 'https://www.nasdaqtrader.com/rss.aspx?feed=currentheadlines&categorylist=2,6,7'
NASDAQ_HEADLINES_PAGE = 'https://www.nasdaqtrader.com/Trader.aspx?id=currentheadlines'
NASDAQ_HEADLINES_RPC = 'https://www.nasdaqtrader.com/RPCHandler.axd'
NASDAQ_HEADLINES_REQUEST = MappingProxyType(dict(id='2', version='1.1', params='["2,6,7"]',
    method='BL_NewsListing.GetCurrentHeadlinesPageDataByCategory'))
SOURCE_HOSTS = MappingProxyType({
    'chinamoney': ('www.chinamoney.com.cn',),
    'sse': ('www.sse.com.cn',),
    'sge': ('sge.com.cn', 'www.sge.com.cn'),
    'nyse': ('www.nyse.com',),
    'nasdaq': ('www.nasdaq.com', 'www.nasdaqtrader.com'),
    'cifm': ('www.cifm.com',),
})
CALENDAR_SPECS = MappingProxyType({
    'cn_interbank_bond': ('chinamoney', 'Asia/Shanghai'),
    'abc_counter_bond': ('chinamoney', 'Asia/Shanghai'),
    'cn_sse': ('sse', 'Asia/Shanghai'),
    'cn_sge': ('sge', 'Asia/Shanghai'),
    'us_nyse': ('nyse', 'America/New_York'),
    'us_nasdaq': ('nasdaq', 'America/New_York'),
    'fund_017641_extra_closures': ('cifm', 'Asia/Shanghai'),
    'fund_019172_extra_closures': ('cifm', 'Asia/Shanghai'),
})
METADATA_KEYS = frozenset(('calendar_id', 'year', 'timezone', 'kind', 'published_on',
    'complete', 'coverage_start', 'coverage_end', 'closed_dates', 'open_dates', 'early_closes'))
PAYLOAD_KEYS = frozenset(('schema_version', 'calendar_id', 'year', 'timezone', 'complete',
    'coverage_start', 'coverage_end', 'closed_dates', 'open_dates', 'early_closes',
    'document_ids', 'annual_document_id', 'evidence'))


class CalendarHTMLNode:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []


class BoundedCalendarHTML(HTMLParser):
    _void_tags = frozenset(('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
                            'link', 'meta', 'param', 'source', 'track', 'wbr'))

    def __init__(self, text, *, node_type, max_nodes, bound_error):
        super().__init__(convert_charrefs=True)
        self._node_type, self._max_nodes, self._bound_error = node_type, max_nodes, bound_error
        self.root, self.count = node_type(), 0
        self.stack = [self.root]
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.count += 1
        if self.count > self._max_nodes or len(self.stack) > 100:
            raise ValueError(self._bound_error)
        node = self._node_type(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in self._void_tags:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def require_year(year):
    if type(year) is not int or not 1900 <= year <= 2200:
        raise ValueError('CALENDAR_YEAR')


def calendar_metadata(identifier, year, *, closed=(), opened=(), early=None, published=None, annual=False):
    return dict(calendar_id=identifier, year=year, timezone=CALENDAR_SPECS[identifier][1],
                kind='ANNUAL' if annual else 'NOTICE', published_on=published,
                complete=annual, coverage_start=f'{year}-01-01' if annual else None,
                coverage_end=f'{year}-12-31' if annual else None,
                closed_dates=sorted({day.isoformat() for day in closed}),
                open_dates=sorted({day.isoformat() for day in opened}),
                early_closes=dict(sorted((day.isoformat(), clock) for day, clock in (early or {}).items())))


def iso_date(value):
    if type(value) is not str or re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) is None:
        raise ValueError('CALENDAR_DATE')
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError('CALENDAR_DATE')
    return parsed


def uuid_string(value):
    if type(value) is not str or str(UUID(value)) != value:
        raise ValueError('CALENDAR_DOCUMENT_ID')
    return value


def validate_source_url(source_key, url):
    if source_key not in SOURCE_HOSTS or type(url) is not str or not 1 <= len(url) <= 4096:
        raise ValueError('CALENDAR_SOURCE')
    if any(ord(char) < 33 for char in url) or '\\' in url:
        raise ValueError('CALENDAR_SOURCE_URL')
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname not in SOURCE_HOSTS[source_key]
            or parsed.netloc != parsed.hostname or parsed.port is not None or parsed.fragment
            or not parsed.path.startswith('/') or any(part in ('.', '..') for part in unquote(parsed.path).split('/'))):
        raise ValueError('CALENDAR_SOURCE_URL')
    return url


def validate_metadata(value, *, source_key=None, captured_on=None):
    if type(value) is not dict or set(value) != METADATA_KEYS:
        raise ValueError('CALENDAR_METADATA_KEYS')
    require_year(value['year'])
    spec = CALENDAR_SPECS.get(value['calendar_id'])
    if spec is None or spec[1] != value['timezone'] or (source_key is not None and spec[0] != source_key):
        raise ValueError('CALENDAR_MARKET_TIMEZONE')
    if value['kind'] not in ('ANNUAL', 'NOTICE') or type(value['complete']) is not bool:
        raise ValueError('CALENDAR_DOCUMENT_KIND')
    published = value['published_on']
    if published is not None:
        published = iso_date(published)
        if captured_on is not None and published > captured_on:
            raise ValueError('CALENDAR_FUTURE_PUBLICATION')
    elif value['kind'] != 'ANNUAL':
        raise ValueError('CALENDAR_NOTICE_PUBLICATION_REQUIRED')
    if value['kind'] == 'ANNUAL':
        if (value['complete'] is not True or value['coverage_start'] != f"{value['year']}-01-01"
                or value['coverage_end'] != f"{value['year']}-12-31"):
            raise ValueError('CALENDAR_ANNUAL_INCOMPLETE')
    elif value['complete'] is not False or value['coverage_start'] is not None or value['coverage_end'] is not None:
        raise ValueError('CALENDAR_NOTICE_COVERAGE')
    for name in ('closed_dates', 'open_dates'):
        values = value[name]
        if type(values) is not list or values != sorted(set(values)):
            raise ValueError('CALENDAR_DATE_SET')
        if any(iso_date(day).year != value['year'] for day in values):
            raise ValueError('CALENDAR_DATE_YEAR')
    if set(value['closed_dates']) & set(value['open_dates']):
        raise ValueError('CALENDAR_CONFLICT')
    early = value['early_closes']
    if type(early) is not dict:
        raise ValueError('CALENDAR_EARLY_CLOSE')
    regular_close = time(16) if value['timezone'] == 'America/New_York' else time(15)
    for day, close in early.items():
        if (iso_date(day).year != value['year'] or day in value['closed_dates']
                or type(close) is not str or re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', close) is None
                or not time(0) < time.fromisoformat(close) < regular_close):
            raise ValueError('CALENDAR_EARLY_CLOSE')
    if value['kind'] == 'NOTICE' and not any((value['closed_dates'], value['open_dates'], early)):
        raise ValueError('CALENDAR_EMPTY_NOTICE')
    return value


def normalize_metadata(values, *, source_key, captured_on):
    if type(values) is dict:
        values = [values]
    if type(values) is not list or len(values) > 32:
        raise ValueError('CALENDAR_METADATA')
    keys = set()
    output = []
    for value in values:
        local_on = captured_on
        if isinstance(captured_on, datetime) and type(value) is dict and value.get('timezone') in ('Asia/Shanghai', 'America/New_York'):
            local_on = captured_on.astimezone(ZoneInfo(value['timezone'])).date()
        validate_metadata(value, source_key=source_key, captured_on=local_on)
        key = (value['calendar_id'], value['year'])
        if key in keys:
            raise ValueError('CALENDAR_DUPLICATE_DOCUMENT_MARKET')
        keys.add(key)
        output.append(json.loads(json.dumps(value)))
    return sorted(output, key=lambda item: (item['calendar_id'], item['year']))


def merge_metadata(calendar_id, year, values):
    """Replay an annual document followed by explicit, dated notices."""
    require_year(year)
    if calendar_id not in CALENDAR_SPECS or not values:
        raise ValueError('CALENDAR_ANNUAL_REQUIRED')
    for value in values:
        validate_metadata(value)
        if value['calendar_id'] != calendar_id or value['year'] != year:
            raise ValueError('CALENDAR_DOCUMENT_MARKET')
    annual, *notices = values
    if annual['kind'] != 'ANNUAL' or any(value['kind'] != 'NOTICE' for value in notices):
        raise ValueError('CALENDAR_ANNUAL_REQUIRED')
    closed, opened, early = set(annual['closed_dates']), set(annual['open_dates']), dict(annual['early_closes'])
    previous_date = annual['published_on']
    changes = {}
    for value in notices:
        published = value['published_on']
        if previous_date is not None and published < previous_date:
            raise ValueError('CALENDAR_DOCUMENT_ORDER')
        previous_date = published
        operations = {day: ('CLOSED', None) for day in value['closed_dates']}
        operations.update({day: ('OPEN', None) for day in value['open_dates']})
        operations.update({day: ('EARLY_CLOSE', close) for day, close in value['early_closes'].items()})
        for day, operation in operations.items():
            key = (published, day)
            if key in changes and changes[key] != operation:
                raise ValueError('CALENDAR_CONFLICTING_NOTICES')
            changes[key] = operation
        for day in value['closed_dates']:
            closed.add(day); opened.discard(day); early.pop(day, None)
        for day in value['open_dates']:
            opened.add(day); closed.discard(day); early.pop(day, None)
        for day, close in value['early_closes'].items():
            if day in closed or (iso_date(day).weekday() >= 5 and day not in opened):
                raise ValueError('CALENDAR_EARLY_CLOSE_ON_CLOSED_DAY')
            early[day] = close
    if any(day in closed or (iso_date(day).weekday() >= 5 and day not in opened) for day in early):
        raise ValueError('CALENDAR_EARLY_CLOSE_ON_CLOSED_DAY')
    return dict(schema_version=SCHEMA_VERSION, calendar_id=calendar_id, year=year,
        timezone=annual['timezone'], complete=True, coverage_start=annual['coverage_start'],
        coverage_end=annual['coverage_end'], closed_dates=sorted(closed), open_dates=sorted(opened),
        early_closes=dict(sorted(early.items())))


def validate_payload(value):
    if type(value) is not dict or set(value) != PAYLOAD_KEYS or type(value['schema_version']) is not int or value['schema_version'] != SCHEMA_VERSION:
        raise ValueError('CALENDAR_PAYLOAD_KEYS')
    validate_metadata({key: value[key] for key in METADATA_KEYS - {'kind', 'published_on'}} |
        {'kind': 'ANNUAL', 'published_on': None})
    ids = value['document_ids']
    if type(ids) is not list or not ids or len(ids) > 128 or len(ids) != len(set(ids)):
        raise ValueError('CALENDAR_DOCUMENT_IDS')
    for identity in ids:
        uuid_string(identity)
    if value['annual_document_id'] != ids[0] or type(value['evidence']) is not dict or set(value['evidence']) != set(ids):
        raise ValueError('CALENDAR_DOCUMENT_LINEAGE')
    if any(type(identity) is not str or re.fullmatch('[a-f0-9]{64}', identity) is None for identity in value['evidence'].values()):
        raise ValueError('CALENDAR_BODY_HASH')
    return value
