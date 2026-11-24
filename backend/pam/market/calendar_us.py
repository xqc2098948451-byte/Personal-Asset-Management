"""Bounded official US calendar adapters, with no network or activation effects.

An annual schedule is complete only for an explicitly published year and its
recognised holiday table. Notices change explicit local date labels only. The
NYSE and Nasdaq sources never substitute for one another. Missing publication
dates on live annual pages remain None rather than borrowing the capture date.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from .calendar_contracts import NASDAQ_HEADLINES_RPC, NASDAQ_HEADLINES_REQUEST


MAX_BODY = 2 * 1024 * 1024
MAX_CANDIDATES = 64
NASDAQ_HEADLINE_BODY_REVIEW_DAYS = 14
_ZONE = ZoneInfo('America/New_York')
_WEEKDAYS = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
_MONTHS = ('January February March April May June July August September October '
           'November December').split()
_MONTH_PATTERN = '|'.join(_MONTHS)
_WEEK_PATTERN = '|'.join(_WEEKDAYS)
_FULL_DATE = re.compile(
    rf'(?:(?P<weekday>{_WEEK_PATTERN}),\s*)?(?P<month>{_MONTH_PATTERN})\s+'
    r'(?P<day>[0-9]{1,2})(?:st|nd|rd|th)?,\s*(?P<year>20[0-9]{2})(?![0-9])', re.I)
_SHORT_DATE = re.compile(
    rf'(?P<weekday>{_WEEK_PATTERN}),\s*(?P<month>{_MONTH_PATTERN})\s+(?P<day>[0-9]{{1,2}})', re.I)
_CLOCK = re.compile(r'\b([0-9]{1,2})(?::([0-9]{2}))?\s*([ap])\.?m\.?', re.I)
_NOTICE_DATE = rf'(?:(?:{_WEEK_PATTERN}),\s*)?(?:{_MONTH_PATTERN})\s+[0-9]{{1,2}},\s*20[0-9]{{2}}'
_NYSE_VENUE = r'NYSE (?:American Equities|Arca Equities|National|Texas|Arca Options|American Options|Bonds)'
_NYSE_HOLIDAY_SCHEDULE = re.compile(
    r'^In observance of [^,]+, the New York Stock Exchange'
    rf'(?:,\s*(?:and\s+)?{_NYSE_VENUE})* markets will be closed on '
    rf'(?P<closed>{_NOTICE_DATE}),\s*and will operate on a shortened trading schedule on '
    rf'(?P<shortened>{_NOTICE_DATE})\.$', re.I)
_NYSE_REGULAR_CLOSE = re.compile(
    rf'^On (?P<day>{_NOTICE_DATE}),\s*regular trading sessions will close for all markets at '
    r'(?P<clock>[0-9]{1,2}:[0-9]{2}\s*[ap]\.m\.)'
    r'(?: \([0-9]{1,2}:[0-9]{2}\s*[ap]\.m\. for eligible options\))? '
    r'(?:Eastern Time(?: \(ET\))?|ET)(?:\.(?:\s|$)|$)', re.I)
_RELATED = re.compile(r'holiday|mourning|clos(?:e|ed|ure|ing)|reopen|resum|halt|suspend|suspension|trading\s+hours', re.I)
_NASDAQ_SCOPE = re.compile(r'\b(?:the nasdaq stock market|nasdaq(?: u\.s\.)? (?:cash |stock )?equit(?:y|ies)|'
                           r'u\.s\. (?:equity|equities) markets?)\b', re.I)
_POSSIBLE_SESSION_CHANGE = re.compile(
    r'\b(?:will (?:be closed|close(?: early)?|not open|reopen|stop trading|halt trading|suspend trading)|'
    r'closed (?:on|from|through)|stop trading|market-wide (?:halt|closure)|'
    r'(?:regular|core) (?:trading )?(?:hours|session)[^.!?]{0,90}(?:delay|shorten|clos)[a-z]*)\b', re.I)
_NYSE_HOLIDAYS = (
    "new year's day", 'martin luther king, jr. day', "washington's birthday",
    'good friday', 'memorial day', 'juneteenth national independence day',
    'independence day', 'labor day', 'thanksgiving day', 'christmas day')
_NASDAQ_HOLIDAYS = ('new year', 'martin luther king', 'president', 'good friday',
                    'memorial', 'juneteenth', 'independence', 'labor', 'thanksgiving', 'christmas')
_CIFM_NAMES = {
    '017641': '摩根标普500指数型发起式证券投资基金(QDII)',
    '019172': '摩根纳斯达克100指数型发起式证券投资基金(QDII)',
}
_CN_DATE = r'20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日'
_FUND_BUSINESS = r'(?:本基金(?:的)?)?申购、赎回、定期定额投资及转换转入(?:等)?业务'
# Match the reviewed text before reclassifying any archived failure.
_NASDAQ_REVIEWED_NOTICES = {
    # Additional night trading leaves the regular opening calendar in place.
    'id=eta2026-72': (
        'Equity Trader Alert #2026 - 72 The Nasdaq Stock Market: Global Trading Hours Schedule',
        date(2026, 11, 20), '8590409d787f4fe0ce49d7f16523a2adc6322b96a48c834db0ade2c27dd2d7a4'),
    # Exchange fees and liquidity codes, with no change to regular sessions.
    'id=eta2026-73': (
        'Equity Trader Alert #2026 - 73 Nasdaq Pricing Updates Operative December 6, 2026',
        date(2026, 11, 23), '6772aab840d5fbdd4a0179ffacd561ab4b6e06b745d05fe42a2cb48ed287e162'),
}


class _Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def all(self, tag=None):
        todo = [self]
        while todo:
            item = todo.pop()
            if item.tag in ('script', 'style'):
                continue
            if tag is None or item.tag == tag:
                yield item
            todo.extend(reversed([child for child in item.children if isinstance(child, _Node)]))

    def text(self, *, exclude_tags=()):
        parts, todo = [], [self]
        while todo:
            item = todo.pop()
            if isinstance(item, str):
                parts.append(item)
            elif item.tag not in ('script', 'style') and item.tag not in exclude_tags:
                todo.extend(reversed(item.children))
        return ' '.join(' '.join(parts).split())


class _HTML(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root, self.count = _Node(), 0
        self.stack = [self.root]
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.count += 1
        if self.count > 30000 or len(self.stack) > 100:
            raise ValueError('HTML structure exceeds the calendar input bound.')
        node = _Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
                       'link', 'meta', 'param', 'source', 'track', 'wbr'):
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


def _fold(text):
    return unicodedata.normalize('NFKC', text).replace('\u2019', "'").lower().strip()


def _capture_day(at, timezone='America/New_York'):
    if isinstance(at, datetime) and at.tzinfo is not None:
        return at.astimezone(ZoneInfo(timezone)).date()
    if type(at) is date:
        return at
    raise ValueError('An explicit capture date or aware datetime is required.')


def _input(source_key, url, body, at):
    if type(body) is not bytes or not 0 < len(body) <= MAX_BODY or type(url) is not str:
        raise ValueError('Bounded bytes and an exact official URL are required.')
    parts = urlsplit(url)
    hosts = {'nyse': ('nyse.com', 'www.nyse.com'),
             'nasdaq': ('nasdaqtrader.com', 'www.nasdaqtrader.com'),
             'cifm': ('cifm.com', 'www.cifm.com')}
    if (source_key not in hosts or parts.hostname not in hosts[source_key]
            or parts.scheme != 'https' or parts.username or parts.password
            or parts.port not in (None, 443) or parts.fragment):
        raise ValueError('Source identity does not match the official calendar host.')
    return parts, _capture_day(at, 'Asia/Shanghai' if source_key == 'cifm' else 'America/New_York')


def _days(text):
    result = []
    for match in _FULL_DATE.finditer(text):
        day = date(int(match['year']), _MONTHS.index(match['month'].capitalize()) + 1, int(match['day']))
        if match['weekday'] and day.strftime('%A').lower() != match['weekday'].lower():
            raise ValueError('Published weekday and date disagree.')
        result.append(day)
    return result


def _time(text):
    match = _CLOCK.search(text)
    if not match:
        raise ValueError('Explicit close time is required.')
    hour, minute = int(match[1]), int(match[2] or 0)
    if not 1 <= hour <= 12 or not 0 <= minute < 60:
        raise ValueError('Invalid close time.')
    hour = hour % 12 + (12 if match[3].lower() == 'p' else 0)
    if not 9 * 60 + 30 < hour * 60 + minute < 16 * 60:
        raise ValueError('Early close must be within the regular equity session.')
    return f'{hour:02}:{minute:02}'


def _metadata(identifier, year, *, closed=(), opened=(), early=None, published=None, annual=False):
    return dict(calendar_id=identifier, year=year, timezone='America/New_York',
        kind='ANNUAL' if annual else 'NOTICE', published_on=published,
        complete=annual, coverage_start=f'{year}-01-01' if annual else None,
        coverage_end=f'{year}-12-31' if annual else None,
        closed_dates=sorted({day.isoformat() for day in closed}),
        open_dates=sorted({day.isoformat() for day in opened}),
        early_closes=dict(sorted((day.isoformat(), clock) for day, clock in (early or {}).items())))


def _cells(row):
    return [child for child in row.children if isinstance(child, _Node) and child.tag in ('th', 'td')]


def _nyse_annual(doc):
    if not any('All NYSE markets observe U.S. holidays as listed below' in node.text()
               for node in doc.all() if node.tag in ('h3', 'h4', 'h5', 'h6')):
        return []
    notes, omitted_years = {}, {}
    for paragraph in doc.all('p'):
        text = paragraph.text()
        marker = re.match(r'^(\*{1,8})\s+', text)
        if not marker:
            continue
        if 'Each market will close early at' in text and 'Eastern Time' in text:
            clock = _time(text.partition('Each market will close early at')[2])
            days = _days(text)
            if not days:
                raise ValueError('Early-close footnote has no explicit dates.')
            notes[marker[1]] = (days, clock)
        elif re.search(r"no New Year[\u2019']s Day holiday is observed", text):
            omitted = _days(text)
            if len(omitted) == 1 and (omitted[0].month, omitted[0].day) == (1, 1):
                notes[marker[1]] = ([], None)
                omitted_years[marker[1]] = omitted[0].year
    result = []
    for table in doc.all('table'):
        rows = list(table.all('tr'))
        if not rows:
            continue
        header = [node.text() for node in _cells(rows[0])]
        if not header or header[0] != 'Holiday' or not 2 <= len(header) <= 5:
            continue
        if any(not re.fullmatch(r'20[0-9]{2}', item) for item in header[1:]):
            continue
        if len(set(header[1:])) != len(header[1:]):
            continue
        cells = [_cells(row) for row in rows[1:]]
        if (len(cells) != len(_NYSE_HOLIDAYS)
                or any(len(row) != len(header) for row in cells)
                or tuple(_fold(row[0].text()) for row in cells) != _NYSE_HOLIDAYS):
            continue
        for column, year in enumerate(map(int, header[1:]), 1):
            try:
                closed, early = [], {}
                for row in cells:
                    value = row[column].text()
                    markers = re.search(r'(\*+)', value)
                    if markers and markers[1] not in notes:
                        raise ValueError('Missing or unsupported annual footnote.')
                    if value.startswith(('\u2014', '\u2013', '-')):
                        if (_fold(row[0].text()) != "new year's day" or not markers
                                or omitted_years.get(markers[1]) != year):
                            raise ValueError('Unsupported omitted holiday.')
                    else:
                        match = _SHORT_DATE.match(value)
                        if not match:
                            raise ValueError('Explicit annual holiday date is required.')
                        day = date(year, _MONTHS.index(match['month'].capitalize()) + 1, int(match['day']))
                        if day.strftime('%A').lower() != match['weekday'].lower():
                            raise ValueError('Published weekday and date disagree.')
                        closed.append(day)
                    if markers:
                        days, clock = notes[markers[1]]
                        early.update((day, clock) for day in days if day.year == year)
                if len(set(closed)) != len(closed) or set(closed) & early.keys() or not early:
                    raise ValueError('Incomplete or conflicting holiday table.')
                result.append(_metadata('us_nyse', year, closed=closed, early=early, annual=True))
            except ValueError:
                continue
    return result


def _nasdaq_annual(doc):
    if not any(re.fullmatch(r'U\.S\. Equity and Options Markets Holiday Schedule 20[0-9]{2}', node.text())
               for node in doc.all() if node.tag in ('h1', 'h2')):
        return []
    result = []
    for table in doc.all('table'):
        rows = list(table.all('tr'))
        header = [node.text() for node in _cells(rows[0])] if rows else []
        if len(header) != 3 or not re.fullmatch(r'20[0-9]{2}', header[0]) or header[1:] != ['Holiday', 'Status']:
            continue
        year, closed, early, labels = int(header[0]), [], {}, []
        try:
            for row in rows[1:]:
                cells = _cells(row)
                if len(cells) != 3:
                    raise ValueError('Incomplete Nasdaq holiday row.')
                dates = _days(cells[0].text())
                if len(dates) != 1 or dates[0].year != year:
                    raise ValueError('Date is not in the explicitly published year.')
                label, status, day = _fold(cells[1].text()), _fold(cells[2].text()), dates[0]
                if status == 'closed':
                    matches = [key for key in _NASDAQ_HOLIDAYS if key in label]
                    if len(matches) != 1:
                        raise ValueError('Unrecognised Nasdaq holiday row.')
                    labels.extend(matches)
                    closed.append(day)
                elif label.startswith('early close'):
                    if day in early:
                        raise ValueError('Duplicate early-close row.')
                    early[day] = _time(status)
                else:
                    raise ValueError('Unrecognised Nasdaq market status.')
            if (len(labels) != 10 or set(labels) != set(_NASDAQ_HOLIDAYS)
                    or len(set(closed)) != 10 or not early or set(closed) & early.keys()):
                raise ValueError('Incomplete or conflicting Nasdaq year.')
            result.append(_metadata('us_nasdaq', year, closed=closed, early=early, annual=True))
        except ValueError:
            continue
    return result


def _market_action(source, text):
    # These modifiers describe a symbol, venue subset, physical floor, routing
    # status or contingency rather than a complete equity-market session.
    if re.search(r'\bsymbols?\b|\bsecurities\b|underlying|matching engine|routing|self.help|'
                 r'trading floor|\b(?:if|may|might|could|would|expected|testing|test|not)\b', text, re.I):
        return None
    subject = (r'\b(?:The New York Stock Exchange|NYSE)\b'
        r'(?!\s+(?:Arca|American|National|Texas|Chicago|Bonds|Options|TRF)\b)' if source == 'nyse' else
        r'\b(?:Nasdaq U\.S\. (?:equities|equity)(?: and options)? markets|'
        r'The Nasdaq Stock Market|Nasdaq (?:equity|equities) markets)\b')
    actions = list(re.finditer(r'\bwill (?:(?:be|remain) closed|close early at|close|reopen|'
                              r'resume (?:normal )?trading)\b', text, re.I))
    permitted = set('and nyse american arca chicago national texas equities equity options group markets market all u s'.split())
    supported = {}
    for market in re.finditer(subject, text, re.I):
        for action in actions:
            if not 0 <= action.start() - market.end() <= 350:
                continue
            between = re.sub(r'[,\.\s]+', ' ', text[market.end():action.start()]).strip().lower()
            if set(between.split()) <= permitted:
                supported[action.start()] = action
    return next(iter(supported.values())) if len(supported) == 1 else None


def _events(source, text):
    doc = _HTML(text).root
    paragraphs = [node.text() for node in doc.all('p')]
    if not paragraphs:
        paragraphs = [doc.text()]
    if source == 'nyse':
        schedules = [match for statement in paragraphs if (match := _NYSE_HOLIDAY_SCHEDULE.fullmatch(statement))]
        if schedules:
            closes = [match for statement in paragraphs if (match := _NYSE_REGULAR_CLOSE.match(statement))]
            if len(schedules) != 1 or len(closes) != 1:
                return []
            schedule, close = schedules[0], closes[0]
            closed = _days(schedule['closed'])[0]
            shortened = _days(schedule['shortened'])[0]
            if not (closed.year == shortened.year and closed < shortened == _days(close['day'])[0]):
                return []
            return [(closed, 'closed', None), (shortened, 'early', _time(close['clock']))]
    events = []
    for statement in paragraphs:
        action = _market_action(source, statement)
        if action is None:
            continue
        days = _days(statement)
        # Multiple dates commonly describe settlement rules, not multiple
        # closure dates. Such prose requires a more specific adapter.
        if len(days) != 1:
            continue
        phrase = action[0].lower()
        if phrase == 'will close early at':
            if not re.search(r'\bET\b|Eastern Time', statement, re.I):
                continue
            events.append((days[0], 'early', _time(statement[action.end():])))
        elif 'reopen' in phrase or 'resume' in phrase:
            events.append((days[0], 'open', None))
        else:
            if phrase == 'will close' and (re.search(r'\bearly\b', statement, re.I)
                    or _CLOCK.search(statement[action.end():])):
                # A different shortened-session grammar is not a full closure.
                continue
            events.append((days[0], 'closed', None))
    return events


def _notice_rows(identifier, published, events):
    result = []
    for year in sorted({day.year for day, _, _ in events}):
        changes = {day: (action, clock) for day, action, clock in events if day.year == year}
        result.append(_metadata(identifier, year, published=published,
            closed=[day for day, (action, _) in changes.items() if action == 'closed'],
            opened=[day for day, (action, _) in changes.items() if action == 'open'],
            early={day: clock for day, (action, clock) in changes.items() if action == 'early'}))
    return result


def _relevant_market_notice(source, title, preview='', markets=None):
    """Separate explicit non-target scope from an unparsed target-market change.

    Scope exclusion is based on official market labels and narrow, positive
    evidence of a symbol, other venue or testing/data-file announcement. A new
    full-market wording still reaches parsing and therefore remains pending if
    it cannot be interpreted safely.
    """
    if type(title) is not str:
        return False
    text = re.sub(r'^[A-Za-z]+20[0-9]{2}-[0-9]+\s*-\s*', '', title).strip()
    if source == 'nyse':
        if isinstance(markets, list) and markets and 'NYSE' not in [
                value.strip().upper() for value in markets if type(value) is str]:
            return False
        if re.match(r'NYSE\s+(?:Arca|American|Bonds|National|Texas|Chicago|Options|TRF)\b', text, re.I):
            return False
    elif source == 'nasdaq':
        if type(markets) is str and markets.strip() and 'the nasdaq stock market' not in [
                value.strip().lower() for value in markets.split(',')]:
            return False
        if re.match(r'Nasdaq\s+(?:BX|PSX|Texas|Options|ISE|GEMX|MRX|PHLX|Futures)\b', text, re.I):
            return False
    try:
        preview_text = _HTML(preview).root.text() if type(preview) is str else ''
    except ValueError:
        preview_text = ''
    reference = (r'(?:The New York Stock Exchange|NYSE(?: Group)?(?: equity| equities)? markets?)'
        if source == 'nyse' else r'(?:Nasdaq U\.S\. (?:equity|equities)(?: and options)? markets|The Nasdaq Stock Market)')
    body_change = (_market_action(source, preview_text) is not None or re.search(reference
        + r'[^.!?]{0,150}\b(?:closed|close early|closure|halt|suspend|suspension|resumption|reopen|holiday)\b', preview_text, re.I))
    if not _RELATED.search(text) and not body_change:
        return False
    # A production calendar closure can accompany operational details. Do not
    # ignore that closure merely because the title also mentions files/tests.
    explicit_change = re.search(r'holiday|mourning|clos(?:e|ed|ure|ing)|reopen|resum|halt|suspend|suspension', text, re.I)
    if not explicit_change and not body_change and re.search(r'pre[- ]production|\bfiles?\b|certification|testing|test opportunity', text, re.I):
        return False
    if re.search(r'(?i:trading (?:halt|resumption|suspension) in)\s+'
                 r'(?!(?:NYSE|NASDAQ|ALL)\b)[A-Z][A-Z0-9.-]{0,14}\b', text):
        return False
    if re.search(r'\b(?:in|for) (?:security|symbol|ticker)\b|\b(?:CUSIP|ISIN)\b|'
                 r'\b(?:certain|selected|individual|specific) (?:symbols|securities)\b|'
                 r'\ba subset of\b', text + ' ' + preview_text, re.I):
        return False
    return True


def _nyse_notice(payload, capture):
    if not isinstance(payload, dict) or 'data' in payload or type(payload.get('id')) is not int:
        return []
    if 'NYSE' not in [label.strip() for label in payload.get('marketLinks', []) if type(label) is str]:
        return []
    versions = [payload] + payload.get('childNotifications', [])
    changes = {}
    for version in sorted(versions, key=lambda item: item.get('publishedDate', 0)):
        published = version.get('publishedDate')
        if type(published) is not int or not 0 < published < 10**14 or type(version.get('body')) is not str:
            continue
        day = datetime.fromtimestamp(published / 1000, _ZONE).date()
        if day > capture:
            continue
        if not _relevant_market_notice('nyse', version.get('subject', ''), version['body'], payload.get('marketLinks')):
            continue
        events = _events('nyse', version['body'])
        if not events:
            # An unknown later full-market update must not leave an earlier
            # parent's interpreted status looking current and authoritative.
            return []
        for effective, action, clock in events:
            changes[effective] = (action, clock, day.isoformat())
    result = []
    for year in sorted({day.year for day in changes}):
        values = [(day, action, clock, publication) for day, (action, clock, publication) in changes.items() if day.year == year]
        published = max(value[3] for value in values)
        result.extend(_notice_rows('us_nyse', published,
            [(day, action, clock) for day, action, clock, _ in values]))
    return result


def _cn_day(value):
    return date(*map(int, re.findall(r'[0-9]+', value)))


def _cifm_url(url, code):
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname not in ('www.cifm.com', 'cifm.com')
            or parts.username or parts.password or parts.port not in (None, 443)
            or parts.query or parts.fragment
            or not re.fullmatch(rf'/fund/{code}/announce/20[0-9]{{4}}/'
                r'(?:P[0-9]{15,30}\.pdf|t20[0-9]{6}_[0-9]{1,10}\.html)', parts.path)):
        return None
    return urlunsplit(('https', 'www.cifm.com', parts.path, '', ''))


def _cifm_document(code, text, capture):
    if len(text) > 200000:
        return []
    text = re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))
    name = _CIFM_NAMES[code]
    if (not text.startswith(name) or not re.search(rf'人民币A:{code}(?![0-9])', text)
            or re.search(r'大额|限制金额|限购|限额|部分销售|部分渠道', text)):
        return []
    publication = re.findall(rf'公告送出日期:?({_CN_DATE})', text)
    publication += re.findall(rf'特此公告[。.]?摩根基金管理\(中国\)有限公司({_CN_DATE})', text)
    published = {_cn_day(item) for item in publication}
    if len(published) != 1 or next(iter(published)) > capture:
        return []
    published_on = next(iter(published)).isoformat()
    identifier = f'fund_{code}_extra_closures'
    annual = re.match(re.escape(name) + r'(20[0-9]{2})年境外主要市场节假日暂停申购、赎回、定期定额投资及转换转入业务的公告', text)
    if annual:
        year = int(annual[1])
        table = re.search(r'境外主要市场日期(.+?)注:', text)
        if (not table or '同时开放交易的工作日' not in text
                or '上海证券交易所' not in text or '深圳证券交易所' not in text
                or '下一开放日恢复本基金的上述业务' not in text):
            return []
        dates = [_cn_day(value) for value in re.findall(_CN_DATE, table[1])]
        rest = re.sub(_CN_DATE, '', table[1]).replace('美国', '')
        if (rest or '美国' not in table[1] or not 3 <= len(dates) <= 40
                or any(day.year != year for day in dates) or len(set(dates)) != len(dates)
                or max(dates).month != 12):
            return []
        rows = [_metadata(identifier, year, closed=dates, published=published_on, annual=True)]
    else:
        # Only finite explicit shutdowns and complete resumption clauses are
        # represented. An indefinite suspension cannot safely become one day.
        events = []
        opened = [_cn_day(match[1]) for match in re.finditer(
            rf'(?:自|于)({_CN_DATE})(?:起)?恢复{_FUND_BUSINESS}', text)]
        events.extend((day, 'open', None) for day in opened)
        for match in re.finditer(rf'自({_CN_DATE})(?:起)?至({_CN_DATE})(?:止|期间)?暂停{_FUND_BUSINESS}', text):
            start, end = _cn_day(match[1]), _cn_day(match[2])
            if not 0 <= (end - start).days <= 31:
                return []
            events.extend((start + timedelta(days=offset), 'closed', None)
                          for offset in range((end - start).days + 1))
        for match in re.finditer(rf'(?:于|在)({_CN_DATE})(当日)?暂停{_FUND_BUSINESS}(一天|一日)?', text):
            day = _cn_day(match[1])
            resumes = [value for value in opened if day < value <= day + timedelta(days=31)]
            if resumes:
                events.extend((day + timedelta(days=offset), 'closed', None)
                              for offset in range((min(resumes) - day).days))
            elif match[2] or match[3] or '下一开放日恢复本基金的上述业务' in text:
                events.append((day, 'closed', None))
        rows = _notice_rows(identifier, published_on, events)
    for row in rows:
        row['timezone'] = 'Asia/Shanghai'
    return rows


def _recent_day(published, capture):
    return type(published) is date and 0 <= (capture - published).days <= 400


def _current_title(title, capture):
    # An alert ID's year identifies the newsletter, not its effective calendar.
    text = re.sub(r'^[A-Za-z]+20[0-9]{2}-[0-9]+\s*-\s*', '', title)
    years = {int(value) for value in re.findall(r'(?<![A-Za-z0-9])(20[0-9]{2})(?![0-9])', text)}
    return not years or bool(years & {capture.year, capture.year + 1})


def _recent_nyse(version, capture):
    published = version.get('publishedDate')
    if type(published) is not int or not 0 < published < 10**14:
        return False
    try:
        return _recent_day(datetime.fromtimestamp(published / 1000, _ZONE).date(), capture)
    except (ValueError, OverflowError, OSError):
        return False


class _NasdaqHeadlineTable(_HTML):
    def handle_starttag(self, tag, attrs):
        # The official index sometimes repeats <tr> without closing it first.
        if tag == 'tr' and self.stack[-1].tag == 'tr':
            self.handle_endtag('tr')
        super().handle_starttag(tag, attrs)


def _nasdaq_notice_url(href):
    link = urlsplit(urljoin(NASDAQ_HEADLINES_RPC, href.strip()))
    ids = parse_qs(link.query, keep_blank_values=True)
    if (link.hostname not in ('nasdaqtrader.com', 'www.nasdaqtrader.com')
            or link.scheme not in ('http', 'https') or link.username or link.password
            or link.port not in (None, 80, 443) or link.fragment
            or link.path.lower() != '/tradernews.aspx' or set(ids) != {'id'}
            or len(ids['id']) != 1 or not re.fullmatch(r'[A-Za-z0-9-]{1,40}', ids['id'][0])):
        return None
    return urlunsplit(('https', 'www.nasdaqtrader.com', '/TraderNews.aspx',
                       urlencode({'id': ids['id'][0]}), ''))


def nasdaq_headline_rows(body, at=None):
    response = json.loads(body)
    if (type(response) is not dict or response.get('id') != NASDAQ_HEADLINES_REQUEST['id']
            or response.get('version') != NASDAQ_HEADLINES_REQUEST['version']
            or response.get('error') is not None or type(response.get('result')) is not str):
        raise ValueError('CALENDAR_NASDAQ_LIST_RESPONSE')
    tables = list(_NasdaqHeadlineTable(response['result']).root.all('table'))
    if len(tables) != 1 or [cell.text() for cell in tables[0].all('th')] != ['Date', 'Headline']:
        raise ValueError('CALENDAR_NASDAQ_LIST_TABLE')
    rows = []
    for row in tables[0].all('tr'):
        cells = [child for child in row.children if isinstance(child, _Node) and child.tag == 'td']
        if not cells:
            continue
        if len(cells) != 2:
            raise ValueError('CALENDAR_NASDAQ_LIST_ROW')
        date_text = cells[0].text()
        links = list(cells[1].all('a'))
        date_match = re.fullmatch(r'([A-Z][a-z]{2}) (\d{1,2}), (20\d{2})', date_text)
        if not date_match or len(links) != 1 or not links[0].text():
            raise ValueError('CALENDAR_NASDAQ_LIST_ROW')
        month, day, year = date_match.groups()
        published = date(int(year), [name[:3] for name in _MONTHS].index(month) + 1, int(day))
        url = _nasdaq_notice_url(links[0].attrs.get('href', ''))
        if url is None:
            raise ValueError('CALENDAR_NASDAQ_LIST_LINK')
        rows.append((url, links[0].text(), published))
    if not rows or len(rows) > 1000:
        raise ValueError('CALENDAR_NASDAQ_LIST_SIZE')
    if at is not None and not any(_recent_day(published, _capture_day(at)) for _, _, published in rows):
        raise ValueError('CALENDAR_NASDAQ_LIST_DATES')
    return rows


def discover_us(source_key, url, body, at):
    """Return bounded official candidate URLs; never perform network requests."""
    try:
        parts, capture = _input(source_key, url, body, at)
        candidates = []
        if source_key == 'nyse':
            match = re.fullmatch(r'/api/notifications/public/system/([12])/summaries/filter', parts.path)
            if not match:
                return []
            payload = json.loads(body)
            for item in payload.get('data', [])[:1000]:
                if not isinstance(item, dict) or type(item.get('id')) is not int or not 0 < item['id'] < 10**15:
                    continue
                versions = [item] + [child for child in item.get('childNotifications', []) if isinstance(child, dict)]
                if any(_relevant_market_notice('nyse', version.get('subject'), version.get('body', ''), item.get('marketLinks'))
                        and _current_title(version['subject'], capture) and _recent_nyse(version, capture)
                        for version in versions):
                    candidates.append(dict(url=f'https://www.nyse.com/api/notifications/public/summary/{item["id"]}?systemId={match[1]}', kind='NOTICE'))
        elif source_key == 'nasdaq' and url == NASDAQ_HEADLINES_RPC:
            supplemental = []
            for link, title, published in nasdaq_headline_rows(body, capture):
                if not _recent_day(published, capture):
                    continue
                candidate = dict(url=link, kind='NOTICE')
                if _relevant_market_notice('nasdaq', title) and _current_title(title, capture):
                    candidates.append(candidate)
                elif (capture - published).days <= NASDAQ_HEADLINE_BODY_REVIEW_DAYS:
                    # Unlike RSS, the official HTML list contains no summary.
                    # Review recent originals even when the headline is generic.
                    supplemental.append(candidate)
            candidates.extend(supplemental)
        elif source_key == 'nasdaq' and parts.path.lower() == '/rss.aspx':
            if b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
                return []
            root = ElementTree.fromstring(body)
            if root.tag != 'rss':
                return []
            for item in root.findall('./channel/item')[:1000]:
                title = item.findtext('title', '')
                markets = item.findtext('{http://www.nasdaqtrader.com/}Markets')
                preview = item.findtext('{http://www.nasdaqtrader.com/}WhatYouNeedToKnow', '') + ' ' + item.findtext('description', '')
                if not _relevant_market_notice('nasdaq', title, preview, markets) or not _current_title(title, capture):
                    continue
                try:
                    published = parsedate_to_datetime(item.findtext('pubDate', ''))
                    if published.tzinfo is None or not _recent_day(published.astimezone(_ZONE).date(), capture):
                        continue
                except (TypeError, ValueError, OverflowError):
                    continue
                href = item.findtext('link', '').strip()
                link = _nasdaq_notice_url(href) if urlsplit(href).netloc else None
                if link is not None:
                    candidates.append(dict(url=link, kind='NOTICE'))
        elif source_key == 'cifm':
            match = re.fullmatch(r'/fund/(017641|019172)/announce/data_2723(?:_[1-9][0-9]?)?\.xml', parts.path)
            if not match or parts.query or b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
                return []
            root = ElementTree.fromstring(body)
            if root.tag != 'comment':
                return []
            for item in root.findall('./items/item')[:1000]:
                title = re.sub(r'\s+', '', item.get('title', ''))
                if re.search(r'大额|限制金额|限购|限额|部分销售|部分渠道', title):
                    continue
                annual = bool(re.search(r'20[0-9]{2}年境外主要市场节假日', title))
                if not annual and not (re.search(r'暂停|恢复', title) and '申购' in title and '赎回' in title):
                    continue
                if not re.fullmatch(r'20[0-9]{2}\.[0-9]{2}\.[0-9]{2}', item.get('time', '')):
                    continue
                if (not _recent_day(date.fromisoformat(item.get('time').replace('.', '-')), capture)
                        or not _current_title(title, capture)):
                    continue
                target = _cifm_url(urljoin(url, item.get('url', '')), match[1])
                if target:
                    candidates.append(dict(url=target, kind='ANNUAL' if annual else 'NOTICE'))
        unique = {row['url']: row for row in candidates}
        return list(unique.values())[:MAX_CANDIDATES]
    except (ValueError, TypeError, KeyError, AttributeError, ElementTree.ParseError, OverflowError):
        return []


def parse_us(source_key, url, body, at):
    """Parse supported annual tables or narrowly scoped, explicitly dated notices.

    Unsupported documents return no records and must remain visible as gaps in
    the collector. CIFM publication is read from its document, never its upload
    filename, and its exact fund code remains part of the calendar identity.
    """
    try:
        parts, capture = _input(source_key, url, body, at)
        if source_key == 'nyse':
            if parts.path in ('/trade/hours-calendars', '/markets/hours-calendars'):
                return _nyse_annual(_HTML(body.decode('utf-8-sig')).root)
            if re.fullmatch(r'/api/notifications/public/summary/[1-9][0-9]{0,14}', parts.path):
                query = parse_qs(parts.query)
                if query.get('systemId') not in (['1'], ['2']):
                    return []
                payload = json.loads(body)
                if str(payload.get('id')) != parts.path.rsplit('/', 1)[1]:
                    return []
                return _nyse_notice(payload, capture)
        elif source_key == 'nasdaq':
            doc = _HTML(body.decode('utf-8-sig')).root
            if parts.path.lower() == '/trader.aspx' and parse_qs(parts.query).get('id') == ['Calendar']:
                return _nasdaq_annual(doc)
            if parts.path.lower() == '/tradernews.aspx':
                notice_url = _nasdaq_notice_url(url)
                if not notice_url:
                    return []
                if urlsplit(notice_url).query.casefold() in _NASDAQ_REVIEWED_NOTICES:
                    # These originals can only clear a check via text review.
                    # A changed notice needs a fresh review before publication.
                    return []
                header = next((node for node in doc.all('div') if node.attrs.get('id') == 'NewsHeader'), None)
                content = [node for node in doc.all('div') if 'newscontentbox2' in node.attrs.get('class', '').split()]
                published = _days(header.text(exclude_tags=('h2',))) if header else []
                if len(published) != 1 or published[0] > capture or not content:
                    return []
                # Only the actual article content, never navigation, related
                # headlines or the publication-date heading, supplies changes.
                paragraphs = [node.text() for node in content[0].all('p')]
                text = ''.join(f'<p>{paragraph}</p>' for paragraph in paragraphs)
                return _notice_rows('us_nasdaq', published[0].isoformat(), _events('nasdaq', text))
        elif source_key == 'cifm':
            match = re.match(r'/fund/(017641|019172)/', parts.path)
            if not match or not _cifm_url(url, match[1]):
                return []
            if parts.path.endswith('.pdf'):
                if not body.startswith(b'%PDF-'):
                    return []
                from .fund_announcements import extract_pdf
                text = extract_pdf(body)
            else:
                doc = _HTML(body.decode('utf-8-sig')).root
                content = next((node for node in doc.all() if 'TRS_Editor' in node.attrs.get('class', '').split()), None)
                text = content.text() if content else doc.text()
            return _cifm_document(match[1], text, capture)
        return []
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError):
        return []


def _nasdaq_article(body, capture):
    doc = _HTML(body.decode('utf-8-sig')).root
    sections = [node for node in doc.all('div') if node.attrs.get('id') == 'HTA2']
    if len(sections) != 1:
        raise ValueError('CALENDAR_NASDAQ_NOTICE_LAYOUT')
    headers = [node for node in sections[0].all('div') if node.attrs.get('id') == 'NewsHeader']
    bodies = [node for node in sections[0].all('div') if node.attrs.get('id') == 'MainContainer']
    if len(headers) != 1 or len(bodies) != 1:
        raise ValueError('CALENDAR_NASDAQ_NOTICE_LAYOUT')
    titles = [node.text() for node in headers[0].all('h2')]
    published = _days(headers[0].text(exclude_tags=('h2',)))
    article = bodies[0].text()
    if len(titles) != 1 or len(published) != 1 or published[0] > capture or not article:
        raise ValueError('CALENDAR_NASDAQ_NOTICE_CONTENT')
    return titles[0], published[0], article


def _matches_reviewed_nasdaq_notice(query, title, published, article):
    return _NASDAQ_REVIEWED_NOTICES.get(query.casefold()) == (title, published, sha256(article.encode()).hexdigest())


def is_reviewed_nasdaq_notice(url, body, at):
    """Admit an archive replay only for a previously reviewed, unchanged original."""
    try:
        _, capture = _input('nasdaq', url, body, at)
        notice_url = _nasdaq_notice_url(url)
        if not notice_url:
            return False
        query = urlsplit(notice_url).query
        return query.casefold() in _NASDAQ_REVIEWED_NOTICES and _matches_reviewed_nasdaq_notice(
            query, *_nasdaq_article(body, capture))
    except (ValueError, TypeError, UnicodeError, AttributeError, OverflowError):
        return False


def is_nasdaq_irrelevant_notice(url, body, at):
    """Review supplemental headline candidates against the official original."""
    try:
        _, capture = _input('nasdaq', url, body, at)
        notice_url = _nasdaq_notice_url(url)
        if not notice_url:
            return False
        query = urlsplit(notice_url).query
        title, published, article = _nasdaq_article(body, capture)
        if query.casefold() in _NASDAQ_REVIEWED_NOTICES:
            return _matches_reviewed_nasdaq_notice(query, title, published, article)
        number = re.fullmatch(r'id=[A-Z]+(20[0-9]{2})-([0-9]+)', query, re.I)
        heading_number = re.search(r'#(20[0-9]{2})\s*-\s*([0-9]+)\b', title)
        if not number or not heading_number or tuple(map(int, number.groups())) != tuple(map(int, heading_number.groups())):
            return False
        # A symbol-specific paragraph must not mask a separate market-wide change.
        if _NASDAQ_SCOPE.search(article) and _POSSIBLE_SESSION_CHANGE.search(article):
            return False
        return not _relevant_market_notice('nasdaq', title, escape(article))
    except (ValueError, TypeError, UnicodeError, AttributeError, OverflowError):
        return False
