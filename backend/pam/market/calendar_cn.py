"""Pure, bounded parsers for official mainland market calendar notices.

No network, registry admission, weekend extrapolation, or fund permission lives
here. Unknown prose is rejected rather than converted into a complete calendar.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo


MAX_BODY = 2_000_000
MAX_CANDIDATES = 100
_HOSTS = {
    'chinamoney': {'www.chinamoney.com.cn', 'chinamoney.com.cn'},
    'sse': {'www.sse.com.cn', 'sse.com.cn'},
    'sge': {'www.sge.com.cn', 'sge.com.cn'},
}
_DETAIL_PATHS = {
    'chinamoney': r'/chinese/(?:rdgz|bbjjr|scggbbscggscggtz)/\d{8}/\d+\.html',
    'sse': r'/disclosure/announcement/general/c/c_\d{8}_\d+\.shtml',
    'sge': r'/jjsnotice/\d+',
}
_ANNUAL = {
    'chinamoney': r'关于(\d{4})年全国银行间债券市场节假日休市安排的通知',
    'sse': r'关于上海证券交易所(\d{4})年(?:部分节假日|全年)休市安排的通知',
    'sge': r'关于(\d{4})年度?部分节假日休市安排的公告',
}
_DATE = re.compile(r'(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日')
_OPEN = re.compile(r'照常开市|正常开市|恢复交易(?!后)|正常交易|正常进行|正常办理业务')
_HOLIDAYS = ('元旦', '春节', '清明节', '劳动节', '端午节', '中秋节', '国庆节')


class _Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self):
        return ''.join(child.text() if isinstance(child, _Node) else child for child in self.children)

    def all(self, *, tag=None, cls=None):
        for child in self.children:
            if isinstance(child, _Node):
                if ((tag is None or child.tag == tag)
                        and (cls is None or cls in child.attrs.get('class', '').split())):
                    yield child
                yield from child.all(tag=tag, cls=cls)

    def one(self, *, tag=None, cls=None):
        found = list(self.all(tag=tag, cls=cls))
        if len(found) != 1:
            raise ValueError('Official calendar HTML structure is missing or ambiguous.')
        return found[0]


class _HTML(HTMLParser):
    def __init__(self, body):
        super().__init__(convert_charrefs=True)
        self.root = _Node()
        self.stack = [self.root]
        self.count = 0
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.count += 1
        if self.count > 50_000 or len(self.stack) > 100:
            raise ValueError('Official calendar HTML exceeds structural bounds.')
        node = _Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, text):
        self.stack[-1].children.append(text)


def _text(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value))


def _body(body):
    if isinstance(body, bytes):
        if len(body) > MAX_BODY:
            raise ValueError('Official calendar body exceeds size bound.')
        body = body.decode('utf-8-sig')
    if not isinstance(body, str) or len(body.encode('utf-8')) > MAX_BODY:
        raise ValueError('A bounded UTF-8 official calendar body is required.')
    return body


def _today(at):
    if isinstance(at, datetime):
        if at.tzinfo is None:
            raise ValueError('Calendar retrieval time must have an explicit timezone.')
        return at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    if type(at) is date:
        return at
    raise ValueError('An explicit calendar retrieval date is required.')


def _url(source, url, *, detail=False):
    if source not in _HOSTS or not isinstance(url, str):
        raise ValueError('Unknown official CN calendar source.')
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname not in _HOSTS[source]
            or parts.username or parts.password or parts.port not in (None, 443)
            or '%' in parts.path or '\\' in parts.path or '..' in parts.path):
        raise ValueError('Calendar URL is outside the official source boundary.')
    if detail and (parts.query or not re.fullmatch(_DETAIL_PATHS[source], parts.path)):
        raise ValueError('Calendar detail URL is outside the admitted path.')
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ''))


def _lending_only(title, paragraphs=()):
    return ('全国银行间拆借市场' in title
            and not re.search(r'本币|本外币|柜台|债券', title + ''.join(paragraphs)))


def _candidate_kind(source, title):
    if source == 'chinamoney' and _lending_only(title):
        return None
    if '预设' in title or '基金' in title:
        return None
    if re.fullmatch(_ANNUAL[source], title):
        return 'ANNUAL'
    if source == 'chinamoney' and not re.search(r'银行间|本币|本外币|债券市场', title):
        return None
    if source == 'chinamoney' and '外汇' in title and not re.search(r'本币|本外币|债券', title):
        return None
    if re.search(r'休市|停市|暂停交易|恢复交易|恢复开市|假期调整|市场风险控制', title):
        return 'NOTICE'
    return None


def discover_cn(source_key, url, body, at):
    """Return at most 100 official detail links, never follow links or paginate."""
    url = _url(source_key, url)
    today = _today(at)
    body = _body(body)
    if body.lstrip().startswith('{'):
        if source_key != 'chinamoney':
            raise ValueError('Unexpected JSON calendar listing.')
        payload = json.loads(body)
        if (not isinstance(payload, dict) or not isinstance(payload.get('head'), dict)
                or payload['head'].get('rep_code') != '200' or not isinstance(payload.get('records'), list)
                or any(not isinstance(row, dict) for row in payload['records'])):
            raise ValueError('Official CFETS listing response is invalid.')
        if len(payload['records']) > 1000:
            raise ValueError('Official CFETS listing exceeds record bound.')
        links = [(row.get('url') or row.get('draftPath'), row.get('title', '')) for row in payload['records']]
    else:
        root = _HTML(body).root
        links = []
        for node in root.all(tag='a'):
            labels = list(node.all(cls='txt')) if source_key == 'sge' else []
            label = labels[0].text() if len(labels) == 1 else node.text()
            links.append((node.attrs.get('href'), node.attrs.get('title') or label))
    found = {}
    for href, raw_title in links:
        if not isinstance(href, str) or not isinstance(raw_title, str):
            continue
        title = _text(raw_title)
        kind = _candidate_kind(source_key, title)
        years = set(map(int, re.findall(r'(20\d{2})年', title)))
        if kind is None or (years and not years.intersection({today.year, today.year + 1})):
            continue
        try:
            target = _url(source_key, urljoin(url, href), detail=True)
        except ValueError:
            continue
        found[target] = {'url': target, 'kind': kind}
        if len(found) > MAX_CANDIDATES:
            raise ValueError('Official CN listing exceeds candidate bound.')
    return list(found.values())


def _article(source, body):
    root = _HTML(body).root
    if source == 'chinamoney':
        title = root.one(cls='title-heading').text()
        stamp = root.one(cls='article-a-toolbar').text()
        content = root.one(cls='article-a-content')
    elif source == 'sse':
        article = root.one(cls='article-infor')
        title = article.one(tag='h2').text()
        stamp = article.one(cls='article_opt').text()
        content = article.one(cls='allZoom')
    else:
        article = root.one(cls='jzk_newsCenter_meeting')
        title = article.one(tag='h1').text()
        heading = next((node for node in article.children if isinstance(node, _Node) and 'title' in node.attrs.get('class', '').split()), None)
        if heading is None:
            raise ValueError('Official SGE publication heading is missing.')
        stamp = heading.text()
        # Related announcements have their own content/date blocks: never parse them.
        content = next((node for node in article.children if isinstance(node, _Node) and 'content' in node.attrs.get('class', '').split()), None)
        if content is None:
            raise ValueError('Official SGE article content is missing.')
    dates = set(re.findall(r'(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)', stamp))
    if len(dates) != 1:
        raise ValueError('Official publication date is missing or ambiguous.')
    published = date.fromisoformat(dates.pop())
    paragraphs = [_text(node.text()) for node in content.all(tag='p') if _text(node.text())]
    if not paragraphs:
        raise ValueError('Official calendar paragraphs are missing.')
    return _text(title), paragraphs, published


def _date_tokens(text, year):
    tokens = []
    for match in _DATE.finditer(text):
        if match[1]:
            year = int(match[1])
        day = date(year, int(match[2]), int(match[3]))
        tokens.append((match.start(), match.end(), day))
    return tokens


def _explicit_dates(text, year):
    """Expand only a written inclusive range, bounded to 40 calendar dates."""
    tokens = _date_tokens(text, year)
    days = set()
    index = 0
    while index < len(tokens):
        start, end, first = tokens[index]
        bridge=text[end:tokens[index+1][0]]if index+1<len(tokens)else''
        if index + 1 < len(tokens) and bridge in ('至', '到', '-', '~','起至','起到','—'):
            last = tokens[index + 1][2]
            length = (last - first).days
            if not 0 <= length < 40:
                raise ValueError('Official calendar range is reversed or exceeds bound.')
            days.update(first + timedelta(days=offset) for offset in range(length + 1))
            index += 2
        else:
            if re.search(r'至|到|起止|[-~—]',bridge):
                raise ValueError('Official calendar range wording was not fully interpreted.')
            days.add(first)
            index += 1
    return days


def _events(paragraphs, year, *, annual=False):
    closed, opened = set(), set()
    for paragraph in paragraphs:
        clean = re.sub(r'\([^()]*\)', '', paragraph)
        clean = re.sub(r'^[一二三四五六七八九十]+、休市安排[:：]', '', clean)
        if not annual and re.search(r'不(?:休市|停市|暂停交易)',clean):
            raise ValueError('A negated closure needs explicit interpretation.')
        clean=re.sub(r'暂停交易|停市','休市',clean)
        for sentence in re.split(r'[。；;]', clean):
            # Night-session cancellation does not close the local business date.
            # Commas separate it from a preceding all-day closure.
            sentence = '，'.join(clause for clause in re.split(r'[，,]', sentence)
                                if not re.search(r'晚上|夜市|夜盘', clause))
            if not annual and re.search(r'(?:连续|为期)\d+(?:天|日)',sentence):
                raise ValueError('A duration-only closure needs explicit bounded dates.')
            if (not annual and re.search(r'延长|延期|延后',sentence)and '休市'in sentence
                    and _DATE.search(sentence)and not re.search(r'日至\d',sentence)):
                raise ValueError('An extended closure has no explicit starting date.')
            if '休市' in sentence:
                before = sentence.split('休市', 1)[0]
                tokens = _date_tokens(before, year)
                if tokens:
                    if not annual and re.search(r'基金|合约|品种|个别|部分产品|部分交易', before):
                        raise ValueError('A product-specific closure cannot close the whole market.')
                    if '延长' in before and not re.search(r'日至\d', before):
                        raise ValueError('An extended closure has no explicit starting date.')
                    closed.update(_explicit_dates(before, year))
                elif not annual and _DATE.search(sentence):
                    raise ValueError('A dated closure was not fully interpreted.')
                # A single sentence can repeat an explicit day then a full range.
                for suffix in sentence.split('休市')[1:-1]:
                    closed.update(_explicit_dates(suffix, year))
            if _OPEN.search(sentence):
                for clause in re.split(r'[，,]', sentence):
                    if _OPEN.search(clause):
                        if not annual and re.search(r'基金|合约|品种|个别|部分产品|部分交易', clause):
                            raise ValueError('A product-specific opening cannot open the whole market.')
                        opened.update(_explicit_dates(clause, year))
            if (not annual and re.search(r'延长|延期|延后', sentence) and '休市' in sentence
                    and _DATE.search(sentence) and not re.search(r'日至\d', sentence)):
                raise ValueError('An extended closure has no explicit starting date.')
    if closed & opened:
        raise ValueError('Official CN calendar has contradictory open and closed dates.')
    return closed, opened


def _metadata(identifier, year, kind, published, closed, opened):
    complete = kind == 'ANNUAL'
    return dict(calendar_id=identifier, year=year, timezone='Asia/Shanghai', kind=kind,
                published_on=published.isoformat(), complete=complete,
                coverage_start=f'{year}-01-01' if complete else None,
                coverage_end=f'{year}-12-31' if complete else None,
                closed_dates=sorted(day.isoformat() for day in closed if day.year == year),
                open_dates=sorted(day.isoformat() for day in opened if day.year == year), early_closes={})


def _check_annual_sections(paragraphs, year):
    sections, current = [], None
    for paragraph in paragraphs:
        marker = re.match(r'^(?:[一二三四五六七八九十]+、|\([一二三四五六七八九十]+\))', paragraph)
        if marker:
            label = paragraph[marker.end():].replace('“', '').replace('”', '')
            if any(label.startswith(name) for name in _HOLIDAYS):
                heading = re.split(r'[:：]|(?=\d)', label, maxsplit=1)[0]
                names = [name for name in _HOLIDAYS for _ in range(heading.count(name))]
                current = (names, [paragraph])
                sections.append(current)
                continue
            current = None
        if current is not None:
            current[1].append(paragraph)
    names = [name for section, _ in sections for name in section]
    if any(names.count(name) != 1 for name in _HOLIDAYS):
        raise ValueError('Official annual calendar holiday sections are incomplete.')
    for _, section in sections:
        closed, _ = _events(section, year, annual=True)
        if not closed:
            raise ValueError('Official annual calendar has an undated holiday section.')


def _notice_rows(identifier, published, closed, opened, today):
    years = sorted({day.year for day in closed | opened})
    if (not years or any(year not in(today.year-1,today.year,today.year+1)for year in years)
            or not set(years)&{today.year,today.year+1}):
        raise ValueError('Notice dates are outside current and next calendar year.')
    return [_metadata(identifier, year, 'NOTICE', published, closed, opened) for year in years]


def _local_bond_paragraphs(paragraphs):
    local, foreign = [], False
    for paragraph in paragraphs:
        if re.match(r'^[一二三四五六七八九十]+、银行间外汇市场', paragraph):
            foreign = True
        elif re.match(r'^[一二三四五六七八九十]+、银行间本币市场', paragraph):
            foreign = False
        if not foreign:
            local.append(paragraph)
    return local


def is_irrelevant_cn_notice(source_key, url, body, at):
    """Only an explicit lending-only scope is outside both managed bond markets."""
    if source_key != 'chinamoney':
        return False
    _url(source_key, url, detail=True)
    title, paragraphs, published = _article(source_key, _body(body))
    return (published <= _today(at) and '预设' not in title + ''.join(paragraphs)
            and _lending_only(title, paragraphs))


def parse_cn(source_key, url, body, at):
    """Normalize one annual or dated all-market notice; reject partial readings."""
    _url(source_key, url, detail=True)
    today = _today(at)
    title, paragraphs, published = _article(source_key, _body(body))
    if published > today or '预设' in title or '预设' in ''.join(paragraphs):
        raise ValueError('Calendar publication is provisional or future dated.')
    if source_key == 'chinamoney' and '全国银行间拆借市场' in title:
        if _lending_only(title, paragraphs):
            return []
        raise ValueError('A mixed lending and bond scope needs explicit interpretation.')
    match = re.fullmatch(_ANNUAL[source_key], title)
    kind = 'ANNUAL' if match else 'NOTICE'
    years = set(map(int, re.findall(r'(20\d{2})年', title)))
    year = int(match[1]) if match else (years.pop() if len(years) == 1 else published.year)
    if kind=='ANNUAL'and year not in (today.year, today.year + 1):
        raise ValueError('Official calendar year is outside current and next year.')
    if kind == 'NOTICE' and (not _candidate_kind(source_key, title)
                             or '基金' in title or '合约' in title):
        raise ValueError('Notice does not unambiguously concern the whole market.')
    if kind == 'ANNUAL':
        # Only explicit annual titles plus exactly one section per named holiday
        # can assert full-year coverage. Combined National/Mid-Autumn is allowed.
        _check_annual_sections(paragraphs, year)
    if source_key == 'chinamoney':
        if kind == 'NOTICE':
            paragraphs = _local_bond_paragraphs(paragraphs)
        extra = [p for p in paragraphs if '柜台业务' in p and '增加安排' in p]
        if kind == 'ANNUAL' and len(extra) != 1:
            raise ValueError('Annual counter-market exceptions are missing or ambiguous.')
        common = [p for p in paragraphs if p not in extra]
        closed, opened = _events(common, year, annual=kind == 'ANNUAL')
        counter_extra = _explicit_dates(extra[0], year) if extra else set()
        if not closed and not opened:
            raise ValueError('No explicit full-market calendar event was parsed.')
        if kind == 'NOTICE':
            identifiers = (['abc_counter_bond'] if '柜台业务' in title and not re.search(r'含|及|与', title)
                           else ['cn_interbank_bond', 'abc_counter_bond'])
            return [row for identifier in identifiers for row in _notice_rows(
                identifier, published, closed | (counter_extra if identifier == 'abc_counter_bond' else set()),
                opened - (counter_extra if identifier == 'abc_counter_bond' else set()), today)]
        if any(day.year != year for day in closed | opened):
            raise ValueError('Annual local-market dates exceed the stated year.')
        rows = [_metadata('cn_interbank_bond', year, kind, published, closed, opened),
                _metadata('abc_counter_bond', year, kind, published, closed | counter_extra, opened - counter_extra)]
        other = {day for day in counter_extra if day.year != year and day.year in (today.year, today.year + 1)}
        if other:
            rows.extend(_notice_rows('abc_counter_bond', published, other, set(), today))
        return rows
    closed, opened = _events(paragraphs, year, annual=kind == 'ANNUAL')
    if not closed and not opened:
        if (kind == 'NOTICE' and source_key == 'sge' and '风险控制' in title
                and not re.search(r'休市|开市|恢复交易(?!后)', ''.join(paragraphs))):
            return []
        raise ValueError('No explicit full-market calendar event was parsed.')
    identifier = {'sse': 'cn_sse', 'sge': 'cn_sge'}[source_key]
    if kind == 'NOTICE':
        return _notice_rows(identifier, published, closed, opened, today)
    if any(day.year != year for day in closed | opened):
        raise ValueError('Annual exchange dates exceed the stated year.')
    return [_metadata(identifier, year, kind, published, closed, opened)]
