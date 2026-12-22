"""Bounded parsers for public report performance, official NAVs and FX endpoints."""
from datetime import date
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
import json
import re
from collections import Counter
import subprocess
import sys
import unicodedata
from urllib.parse import parse_qs, urljoin, urlsplit

from .fund_return_contracts import decimal, number_text, period_bounds, share_scope, INDEX_TICKERS

MAX_BYTES = 16 * 1024 * 1024
MAX_TEXT = 600_000
EID_PREFIX = 'http://eid.csrc.gov.cn/fund/disclose/'
MONTHS = ('January','February','March','April','May','June','July','August','September','October','November','December')
REPORT_TITLE = re.compile(r'(20[0-9]{2})年?(?:第?([一二三四1-4])季度|年度)报告(?:[（(](?:修订|更正)版[）)])?$')
REPORT_DATE = re.compile(r'(?<![0-9])20[0-9]{2}-[0-9]{2}-[0-9]{2}(?![0-9])')
EMPTY_REPORTS = ('暂无相关数据', '暂无数据', '暂无相关记录')


def compact(text):
    if type(text) not in (str, _ReportText) or len(text) > MAX_TEXT:
        raise ValueError('FUND_RETURN_TEXT_LIMIT')
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text)).replace('−','-').replace('－','-')


def normalize_report_title_years(text):
    """Read Chinese and mixed decimal digits only in printed report years."""
    digits = str.maketrans('〇零○一二三四五六七八九', '000123456789')
    return re.sub(r'((?:[0-9〇零○一二三四五六七八九][ \t]*){4})(?=年\s*(?:年度报告|第?\s*[一二三四1-4]\s*季度报告))',
                  lambda match: compact(match[1]).translate(digits), text)


def report_document_id(href):
    url = urlsplit(urljoin(EID_PREFIX, href))
    match = re.fullmatch(r'instanceid=([1-9][0-9]{0,8})', url.query)
    if (url.scheme in ('http', 'https') and url.netloc == 'eid.csrc.gov.cn' and not url.fragment
            and url.path == '/fund/disclose/instance_show_pdf_id.do' and match):
        return match[1]
    return None


def report_catalogue_row(parent, identity, title, published, observed_on):
    normalized = compact(title)
    match = REPORT_TITLE.search(normalized)
    if not match or any(token in normalized for token in ('提示性', '摘要')):
        return None
    quarter = match[2]
    if quarter is not None:
        quarter = str({'一': 1, '二': 2, '三': 3, '四': 4}.get(quarter, quarter))
    period = match[1] + ('Q' + quarter if quarter else 'Y')
    if not date.fromisoformat(period_bounds(period)['end']) <= date.fromisoformat(published) <= observed_on:
        return None
    return dict(parent_code=parent, period=period, publication_date=published, instance_id=identity,
                title=title, source_url=EID_PREFIX + 'instance_show_pdf_id.do?instanceid=' + identity)


def report_sections(parent, body, *, error_prefix):
    from .eid_transport import _HTML

    sections = {}
    for node in _HTML(body).root.walk():
        if node.tag != 'a':
            continue
        url = urlsplit(urljoin(EID_PREFIX, node.attrs.get('href', '')))
        if url.path != '/fund/disclose/advanced_search.html':
            continue
        query = parse_qs(url.query)
        kind = query.get('reportType', [None])[0]
        if kind not in ('FB030', 'FB010'):
            continue
        if (url.scheme not in ('http', 'https') or url.netloc != 'eid.csrc.gov.cn' or url.fragment
                or query != dict(queryType=['1'], reportType=[kind], fundCode=[parent]) or kind in sections):
            raise ValueError(error_prefix + '_SECTION_IDENTITY')
        ancestor = node.parent
        while ancestor and not (ancestor.tag == 'table' and 'table_width' in ancestor.attrs.get('class', '').split()):
            ancestor = ancestor.parent
        label = '季度报告' if kind == 'FB030' else '中期/年度报告'
        if ancestor is None or label not in ancestor.text():
            raise ValueError(error_prefix + '_SECTION')
        tables = [n for n in ancestor.walk() if n.tag == 'table' and 'm-table3' in n.attrs.get('class', '').split()]
        if len(tables) != 1:
            raise ValueError(error_prefix + '_TABLE')
        sections[kind] = tables[0]
    return sections


def parse_report_catalogue(parent, body, observed_on, *, allowed_parents=None):
    permitted = ({r['parent_code'] for r in share_scope().values()} if allowed_parents is None
                 else set(allowed_parents))
    if parent not in permitted or type(observed_on) is not date:
        raise ValueError('FUND_RETURN_PARENT')
    if type(body) is not bytes or len(body) > 2*1024*1024:
        raise ValueError('FUND_RETURN_CATALOG_LIMIT')
    text = body.decode('utf-8')
    lower = text.lower()
    found = {}
    anchored = False
    for m in re.finditer(r'<a\b[^>]*href=[\'"]([^\'"]+)[\'"][^>]*>(.*?)</a>', text, re.S | re.I):
        identity = report_document_id(unescape(m[1]))
        if identity is None:
            continue
        title = unescape(re.sub('<[^>]+>', '', m[2])).strip()
        begin, end = lower.rfind('<tr', 0, m.start()), lower.find('</tr>', m.end())
        dates = set(REPORT_DATE.findall(text[begin:end])) if begin >= 0 and end >= 0 else set()
        if not title or len(dates) != 1:
            continue
        published = dates.pop()
        row = report_catalogue_row(parent, identity, title, published, observed_on)
        if row is not None:
            found[identity] = row
        anchored |= date.fromisoformat(published) <= observed_on
    if not anchored:
        sections = report_sections(parent, body, error_prefix='FUND_RETURN_CATALOG')
        if set(sections) != {'FB030', 'FB010'} or any(compact(section.text()) not in EMPTY_REPORTS
                                                    for section in sections.values()):
            raise ValueError('FUND_RETURN_CATALOG_STRUCTURE')
    return sorted(found.values(),key=lambda r:(r['period'],r['publication_date'],r['instance_id']))


_CHINESE_DATE = r'(20[0-9]{2})年([0-9]{1,2})月([0-9]{1,2})日'


def _date_parts(parts):
    try:
        return date(*map(int, parts))
    except ValueError:
        return None


def _annual_coverage_exclusions(parent, text, body_codes, expected, bounds):
    """Accept affirmative evidence of a shorter period independently of the numeric table."""
    first, last = date.fromisoformat(bounds['start']), date.fromisoformat(bounds['end'])
    codes = {code for code, _ in expected.values()}
    declared = set()
    for m in re.finditer(r'本报告期(?:自|为|从)' + _CHINESE_DATE
                         + r'(?:\(基金合同生效日\))?起至(?:(20[0-9]{2})年)?([0-9]{1,2})月([0-9]{1,2})日止', text[:2500]):
        start = _date_parts(m.groups()[:3])
        end = _date_parts((m[4] or m[1], m[5], m[6]))
        declared.add((start, end))
    if len(declared) == 1:
        start, end = next(iter(declared))
        if start is not None and first < start <= last and end == last:
            return codes & body_codes

    if all('3.2基金净值表现(转型'+side+')' in text for side in ('前', '后')):
        transitions = {_date_parts(m.groups()) for m in re.finditer(r'本基金转型日期为' + _CHINESE_DATE, text)}
        if len(transitions) == 1:
            transition = next(iter(transitions))
            if transition is not None and first < transition <= last:
                return codes & body_codes

    excluded = set()
    for m in re.finditer(r'本基金自'+_CHINESE_DATE+r'(?:新增|增加)([ACDEFIY])类基金份额(?:类别)?', text):
        started = _date_parts(m.groups()[:3])
        if started is not None and first < started <= last and m[4] in expected:
            code = expected[m[4]][0]
            if code in body_codes:
                excluded.add(code)

    rosters = {m[1] for m in re.finditer(r'下属分级基金的交易代码((?:[0-9]{6}){1,12})'
                                        r'报告期末下属分级基金的份额总额', text)}
    if len(rosters) == 1:
        roster = set(re.findall(r'[0-9]{6}', next(iter(rosters))))
        if parent in roster and roster <= body_codes:
            excluded.update(codes - body_codes - roster)
    return excluded


class _ReportText(str):
    """Keep the original text for identity, coverage and non-performance readers."""
    pages: list


def _decode_pdf(output):
    if len(output) > MAX_TEXT * 4 + 11:
        raise ValueError('FUND_RETURN_PDF_UNAVAILABLE')
    if output.startswith(b'PAM-PDF/1\n'):
        try:
            payload = json.loads(output.split(b'\n', 1)[1])
        except (ValueError, RecursionError) as exc:
            raise ValueError('FUND_RETURN_PDF_UNAVAILABLE') from exc
        if type(payload) is not dict:
            raise ValueError('FUND_RETURN_PDF_UNAVAILABLE')
        text = payload.get('text')
        pages = payload.get('pages')
        if type(payload.get('version')) is not int or payload['version'] != 1:
            pages = None
    else:
        text = output.removeprefix(b'PAM-TEXT/1\n').decode('utf-8')
        pages = None
    if type(text) is not str or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError('FUND_RETURN_PDF_TEXT_LIMIT')
    if type(pages) is not list or not 1 <= len(pages) <= 24:
        return text
    originals = text.split('\n\f\n')
    if len(originals) != len(pages) + 1 or originals[-1]:
        return text
    for page, original in zip(pages, originals):
        if type(page) is not list or len(page) > 5000:
            return text
        runs = []
        for row in page:
            if (type(row) is not list or not 1 <= len(row) <= 128
                    or any(type(cell) is not str or not 1 <= len(cell) <= 2048 for cell in row)):
                return text
            runs.extend(row)
            if len(runs) > 5000:
                return text
        if sum(map(len, runs)) > 100_000 or Counter(compact(''.join(runs))) != Counter(compact(original)):
            return text
    if not re.search(r'[23]\.2\.1', compact(text)):
        return text
    result = _ReportText(text)
    result.pages = pages
    return result


_FOREIGN = re.compile(
    r'美元|美钞|美汇|美金|港币|港元|欧元|英镑|日元|日币|澳元|澳币|加元|加币|新加坡元|新币|瑞士法郎|'
    r'韩元|新西兰元|离岸人民币|USD|HKD|EUR|GBP|JPY|AUD|CAD|SGD|CHF|NZD|KRW|CNH', re.I)


def _heading_class(heading, expected):
    letters = set(re.findall(r'(?<![A-Za-z])([A-Z])(?![A-Za-z])', heading))
    codes = set(re.findall(r'(?<!\d)\d{6}(?!\d)', heading))
    if codes:
        matches = [key for key, (code, _) in expected.items() if codes == {code}]
        if len(matches) != 1 or letters and matches[0] not in letters:
            return None
        return matches[0]
    if letters:
        return next(iter(letters)) if len(letters) == 1 else None
    return next(iter(expected)) if len(expected) == 1 else None


def _performance_layout(pages, year):
    """Admit one complete section with six distinct left-to-right percentage cells."""
    start = re.compile(r'([23]\.2)\.1(?:本报告期)?(?:基金)?份额净值增长率')
    number = re.compile(r'[+\-]?[0-9]+(?:\.[0-9]+)?%')
    stage = re.compile(r'过去(?:三个月|六个月|一年|三年|五年|十年)|自基金合同生效起至今')
    rows = []
    end = None
    closed = False
    heading = ''
    has_header = False
    split = False
    label = ''
    for page in pages:
        for cells in page:
            parts = [compact(cell) for cell in cells]
            line = ''.join(parts)
            match = start.match(line)
            if match:
                if end:
                    return None
                end = match[1] + '.2'
                rows.append(match[0])
                heading = line[match.end():]
                if '%' in heading or '阶段' in heading:
                    return None
                continue
            if not end or closed:
                continue
            if line.startswith(end):
                closed = True
                continue
            if (not line or re.fullmatch(r'第?\d{1,3}页(?:共\d{1,3}页)?', line)
                    or re.fullmatch(r'[^%]{0,120}' + year + r'年?(?:年度|第?[一二三四1-4]季度)报告\d{0,3}', line)):
                continue
            if '%' in line:
                if len(parts) < 6 or not all(number.fullmatch(v) for v in parts[-6:]):
                    return None
                name = label + ''.join(parts[:-6])
                if (not stage.fullmatch(name) or split or not has_header
                        or _FOREIGN.search(heading) or re.search(r'人民币|CNY|(?<![A-Za-z])[A-Z](?![A-Za-z])', heading)):
                    return None
                rows.append(name + ''.join(parts[-6:]))
                label = heading = ''
                continue
            if line.startswith(('过去', '自基金合同')) or label:
                label += line
                if len(label) > 16:
                    return None
                continue
            if parts[0] == '阶':
                split = True
                continue
            if '阶段' in line or (split and parts[0] == '段'):
                heading += line.partition('阶段')[0] if not split else ''
                split = False
                # Keep complete headings, including foreign tables. The shared
                # row parser resolves their class and currency independently.
                if heading or not has_header:
                    rows.extend([heading, '阶段'])
                has_header = True
                heading = ''
                continue
            heading += line
            if len(heading) > 180:
                return None
    if closed and not label and not split and any('%' in row for row in rows):
        return ''.join(rows) + end
    return None


def parse_domestic_report(parent, period, text, *, shares=None, include_benchmark=False,
                          verify_annual_coverage=False):
    pages = text.pages if isinstance(text, _ReportText) else None
    if pages is not None:
        text = str(text)
    bounds = period_bounds(period); normalized = normalize_report_title_years(compact(text))
    body_codes = set(re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', unicodedata.normalize('NFKC',text)))
    scope = share_scope() if shares is None else shares
    expected = {row['share_class']: (code,row) for code,row in scope.items() if row['parent_code']==parent}
    if len(expected) != sum(row['parent_code']==parent for row in scope.values()):
        raise ValueError('FUND_RETURN_DUPLICATE_SHARE_CLASS')
    if not expected or parent not in body_codes:
        raise ValueError('FUND_RETURN_BODY_PARENT')
    year = period[:4]
    if bounds['kind'] == 'ANNUAL':
        identified = re.search(year+r'年?年度报告',normalized[:2500])
        stage = '过去一年'
    else:
        q = period[-1]; cn = '一二三四'[int(q)-1]
        identified = re.search(year+r'年?第?['+q+cn+r']季度报告',normalized[:2500])
        stage = '过去三个月'
    if not identified: raise ValueError('FUND_RETURN_BODY_PERIOD')
    exclusions = (_annual_coverage_exclusions(parent, normalized, body_codes, expected, bounds)
                  if bounds['kind'] == 'ANNUAL' and verify_annual_coverage else set())
    percent = r'([+\-]?[0-9]+(?:\.[0-9]+)?%)'
    row_re = re.compile(r'(过去(?:三个(?:月)?|六个月|一年|三年|五年|十年)|自基金合同生效起至今)'+percent*6)
    if pages:
        layout = _performance_layout(pages, year)
        if layout:
            normalized = layout
    spans = []
    for start in re.finditer(r'(?<![0-9.])([23]\.2)\.1(?:本报告期)?(?:基金)?份额净值增长率',normalized):
        end = normalized.find(start[1]+'.2',start.end())
        if end >= 0 and row_re.search(normalized[start.start():end]):
            spans.append(normalized[start.start():end])
    if len(spans) != 1 and not {code for code, _ in expected.values()} <= exclusions:
        raise ValueError('FUND_RETURN_SECTION_NOT_UNIQUE')
    section = spans[0] if len(spans) == 1 else ''
    if bounds['kind'] == 'QUARTERLY':
        # PDF page headers can split the stage label itself ("过去三个" / "月").
        # Remove only a bounded, same-period report header between those parts.
        header = year + r'年第?[' + q + cn + r']季度报告[0-9]{1,3}'
        section = re.sub(r'过去三个[^%]{0,160}?' + header + r'月', '过去三个月', section)
    previous=0; current_class=None; currency=None; matches={}; identified=set();inception=set();unparsed=set()
    for m in row_re.finditer(section):
        between = section[previous:m.start()]
        if '阶段' in between:
            heading = between[:between.rfind('阶段')].rsplit('%', 1)[-1][-180:]
            current_class = _heading_class(heading, expected)
            currency = None if _FOREIGN.search(heading) else 'CNY'
        previous=m.end()
        if currency == 'CNY' and current_class in expected and expected[current_class][0] in body_codes:
            current_code=expected[current_class][0];identified.add(current_code)
            if m[1]=='自基金合同生效起至今':inception.add(current_code)
            if '过去' in between or '自基金合同生效起至今' in between:unparsed.add(current_code)
        if (m[1] != stage and not (stage == '过去三个月' and m[1] == '过去三个')
                or currency != 'CNY' or current_class not in expected):
            continue
        code,_ = expected[current_class]
        if code not in body_codes: continue
        values=[decimal(v[:-1].lstrip('+'),lower=Decimal(-100),upper=Decimal(10000)) for v in m.groups()[1:]]
        if abs(values[0]-values[2]-values[4]) > Decimal('.011') or abs(values[1]-values[3]-values[5]) > Decimal('.011'):
            raise ValueError('FUND_RETURN_TABLE_ARITHMETIC')
        matches.setdefault(code,[]).append((format(values[0],'f'),format(values[2],'f')))
    if current_class in expected and ('过去' in section[previous:] or '自基金合同生效起至今' in section[previous:]):
        unparsed.add(expected[current_class][0])
    rows=[]
    for share_class,(code,identity) in expected.items():
        available = len(matches.get(code,[]))==1 and code not in exclusions
        if available:
            reason = None
        elif code in exclusions or (not matches.get(code) and code in identified & inception and code not in unparsed):
            reason = 'REPORT_PERIOD_NOT_COVERED'
        else:
            reason = 'AMBIGUOUS_REPORT_TABLE' if matches.get(code) else 'REPORT_TABLE_LAYOUT_UNSUPPORTED'
        row=dict(share_code=code,share_class=share_class,parent_code=parent,index=identity['target_index'],
            currency='CNY',period=period,status='AVAILABLE' if available else 'PENDING',
            nav_return_pct=matches[code][0][0] if available else None,
            reason=reason)
        if include_benchmark:
            row['benchmark_return_pct']=matches[code][0][1] if available else None
        rows.append(row)
    return sorted(rows,key=lambda r:r['share_code'])


def extract_report_pdf(body):
    if type(body) is not bytes or not body.startswith(b'%PDF-') or len(body) > MAX_BYTES:
        raise ValueError('FUND_RETURN_PDF_LIMIT')
    from pam.jobs.collection_pdf_admission import pdf_admission
    with pdf_admission(25) as limits:
        try:
            result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('fund_return_pdf_worker.py')), '--layout'],
                input=body,capture_output=True,check=False,**limits)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('FUND_RETURN_PDF_TIMEOUT') from exc
        if result.returncode:
            from .fund_pdf_worker import PDF_ERRORS
            raise ValueError('FUND_RETURN_PDF_' + PDF_ERRORS.get(result.returncode, 'UNAVAILABLE'))
        return _decode_pdf(result.stdout)


def parse_us_factsheet(ticker, period, text):
    if ticker not in INDEX_TICKERS.values():raise ValueError('FUND_RETURN_BENCHMARK')
    bounds=period_bounds(period); s=compact(text)
    if ticker not in s:raise ValueError('FUND_RETURN_BENCHMARK_IDENTITY')
    value=None
    if ticker=='VOO' and bounds['kind']=='QUARTERLY':
        end=date.fromisoformat(bounds['end']); exact=f'{MONTHS[end.month-1]}{end.day},{end.year}'
        if exact not in s or not re.search(r'QuarterYeartodate',s):
            raise ValueError('FUND_RETURN_BENCHMARK_PERIOD')
        m=re.search(r'Netassetvalue\(NAV\)return(?:3)?([+\-]?[0-9]+(?:\.[0-9]+)?)%',s)
        if m:value=m[1]
    elif ticker=='VOO' and bounds['kind']=='ANNUAL':
        end=f'December31,{period[:4]}'
        marker=s.find('AverageAnnualTotalReturnsforPeriodsEnded'+end)
        if marker>=0:
            m=re.search(r'BasedonNAVReturnBeforeTaxes([+\-]?[0-9]+(?:\.[0-9]+)?)%',s[marker:marker+1000])
            if m:value=m[1]
    elif ticker=='QQQM' and bounds['kind']=='ANNUAL':
        m=re.search(r'Calendaryearperformance\(%\)((?:20[0-9]{2})+)ETF-NAV(.+?)Underlyingindex',s)
        if m:
            years=re.findall(r'20[0-9]{2}',m[1]); values=re.findall(r'-?[0-9]+\.[0-9]{2}|-',m[2])
            if len(years)==len(values) and len(set(years))==len(years) and period[:4] in years:
                candidate=values[years.index(period[:4])]
                if candidate!='-':value=candidate
    if value is None:
        return dict(ticker=ticker,period=period,status='PENDING',nav_return_pct=None,reason='BENCHMARK_PERIOD_RETURN_MISSING')
    decimal(value,lower=Decimal(-100),upper=Decimal(10000))
    return dict(ticker=ticker,period=period,status='AVAILABLE',nav_return_pct=value,reason=None)


def parse_qqqm_growth(period,value,*,observed_on=None):
    try:return _parse_qqqm_growth(period,value,observed_on=observed_on)
    except (KeyError,TypeError,AttributeError,ArithmeticError,IndexError) as exc:
        raise ValueError('FUND_RETURN_GROWTH_SHAPE') from exc


def _parse_qqqm_growth(period,value,*,observed_on):
    """Official NAV growth-of-10K total-return series, exact calendar endpoints."""
    from decimal import localcontext
    bounds=period_bounds(period)
    if (type(value) is not dict or value.get('cusip')!='46138G649'
            or value.get('currency')!='USD' or value.get('performanceName')!='growthOf10K'
            or value.get('baseline')!=10000 or value.get('timePeriod')!='10Y'
            or value.get('inceptionDate')!='2020-10-13'):
        raise ValueError('FUND_RETURN_GROWTH_IDENTITY')
    end=date.fromisoformat(value['effectiveDate'])
    if observed_on is not None and end>observed_on:raise ValueError('FUND_RETURN_GROWTH_ENDPOINT')
    if end<date.fromisoformat(bounds['end']):raise ValueError('FUND_RETURN_GROWTH_ENDPOINT')
    series=value.get('lineChartData')
    if type(series) is not list or not 1<=len(series)<=8:raise ValueError('FUND_RETURN_GROWTH_SHAPE')
    nav=[r for r in series if r.get('type')=='Shareclass' and r.get('label')=='Invesco NASDAQ 100 ETF']
    if len(nav)!=1 or type(nav[0].get('data')) is not list or not 1<=len(nav[0]['data'])<=2048:
        raise ValueError('FUND_RETURN_GROWTH_SHAPE')
    points={}
    for row in nav[0]['data']:
        day=date.fromisoformat(row['date'])
        if day>end or row['date'] in points:raise ValueError('FUND_RETURN_GROWTH_ENDPOINT')
        n=decimal(str(row['value']),lower=Decimal('.000001'),upper=Decimal(1_000_000_000))
        r=decimal(str(row['returnPercent']),lower=Decimal(-100),upper=Decimal(10_000_000))
        if abs((n/10000-1)*100-r)>Decimal('.00001'):raise ValueError('FUND_RETURN_GROWTH_ARITHMETIC')
        points[row['date']]=n
    if not {bounds['base'],bounds['end']}<=points.keys():raise ValueError('FUND_RETURN_GROWTH_ENDPOINT')
    with localcontext() as context:
        context.prec=34
        result=((points[bounds['end']]/points[bounds['base']]-1)*100).quantize(Decimal('.000000000001'))
    return dict(ticker='QQQM',period=period,status='AVAILABLE',nav_return_pct=format(result.normalize(),'f'),reason=None)


class _FXTables(HTMLParser):
    """Keep layout tables separate from their nested quote tables."""
    def __init__(self):
        super().__init__()
        self.stack = []
        self.tables = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.cell = None
            self.stack.append([])
        elif self.stack and tag == 'tr':
            self.cell = None
            self.stack[-1].append([])
        elif self.stack and self.stack[-1] and tag in ('td', 'th'):
            merged = any(k in ('colspan', 'rowspan') and v != '1' for k, v in attrs)
            self.cell = []
            self.stack[-1][-1].append((tag, merged, self.cell))

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th', 'tr', 'table'):
            self.cell = None
        if tag == 'table' and self.stack:
            self.tables.append(self.stack.pop())


def _fx_rows(body):
    parser = _FXTables()
    parser.feed(body.decode('utf-8'))
    parser.close()
    if parser.stack:
        raise ValueError('FUND_RETURN_FX_TABLE_INVALID')
    candidates = []
    for table in parser.tables:
        for index, row in enumerate(table):
            headers = [re.sub(r'\s+', '', unicodedata.normalize('NFKC', ''.join(parts))).upper()
                       for _, _, parts in row]
            dates = [i for i, h in enumerate(headers) if h in ('DATE', '日期', '交易日期', '时间')]
            if dates:
                candidates.append((table, index, headers, dates))
    if not candidates:
        raise ValueError('FUND_RETURN_FX_HEADER_MISSING')
    if len(candidates) != 1:
        raise ValueError('FUND_RETURN_FX_ENDPOINT_AMBIGUOUS')
    table, index, headers, dates = candidates[0]
    dollars = [i for i, h in enumerate(headers) if 'USD' in h or '美元' in h]
    if not dollars:
        raise ValueError('FUND_RETURN_FX_CURRENCY')
    if len(dates) != 1 or len(dollars) != 1:
        raise ValueError('FUND_RETURN_FX_HEADER_AMBIGUOUS')
    day, usd = dates[0], dollars[0]
    if (day, usd) != (0, 1):
        raise ValueError('FUND_RETURN_FX_HEADER_ORDER')
    # SAFE's unqualified USD heading uses the same 100-unit basis as 100美元.
    if headers[usd] not in {'USD', '美元', '100美元', '100USD', '美元(100美元)', 'USD(100USD)',
                            '美元(人民币元/100美元)', '人民币元/100美元', 'CNY/100USD'}:
        raise ValueError('FUND_RETURN_FX_UNIT')
    if any(merged for _, merged, _ in table[index]):
        raise ValueError('FUND_RETURN_FX_TABLE_INVALID')
    for row in table[index+1:]:
        if not row:
            continue
        if len(row) != len(headers) or any(merged or tag != 'td' for tag, merged, _ in row):
            raise ValueError('FUND_RETURN_FX_TABLE_INVALID')
        yield ''.join(row[day][2]).strip(), ''.join(row[usd][2]).strip()


def parse_fx_endpoint(body, endpoint):
    target = date.fromisoformat(endpoint)
    if type(body) is not bytes or len(body) > 2*1024*1024:
        raise ValueError('FUND_RETURN_FX_LIMIT')
    found = []
    for label, value in _fx_rows(body):
        if re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', label):
            actual = date.fromisoformat(label)
            if actual <= target and (target-actual).days <= 14:
                found.append((actual, value))
    if not found:
        raise ValueError('FUND_RETURN_FX_ENDPOINT_MISSING')
    actual = max(r[0] for r in found)
    selected = [r for r in found if r[0] == actual]
    if len(selected) != 1:
        raise ValueError('FUND_RETURN_FX_ENDPOINT_AMBIGUOUS')
    quote = decimal(selected[0][1], lower=Decimal('.0001'), upper=Decimal(100000))
    if quote < 100:
        raise ValueError('FUND_RETURN_FX_UNIT')
    return dict(date=actual.isoformat(), cny_per_usd=number_text(quote/100))
