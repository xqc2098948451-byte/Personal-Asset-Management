"""Bounded parsers for public report performance, official NAVs and FX endpoints."""
from datetime import date
from decimal import Decimal
from html import unescape
from pathlib import Path
import re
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
    if type(text) is not str or len(text) > MAX_TEXT:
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


def parse_domestic_report(parent, period, text, *, shares=None, include_benchmark=False,
                          verify_annual_coverage=False):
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
            heading = between[:between.rfind('阶段')][-180:]
            letters = re.findall(r'(?<![A-Za-z])([ACDEFIY])(?![A-Za-z])',heading)
            current_class = letters[-1] if letters else next(iter(expected)) if len(expected)==1 else None
            currency = 'USD' if any(v in heading for v in ('美元','美钞','美汇','USD')) else 'CNY'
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
            result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('fund_return_pdf_worker.py'))],
                input=body,capture_output=True,check=False,**limits)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('FUND_RETURN_PDF_TIMEOUT') from exc
        if result.returncode or len(result.stdout)>MAX_TEXT*4:
            raise ValueError('FUND_RETURN_PDF_UNAVAILABLE')
        text=result.stdout.decode('utf-8')
        if not text.strip() or len(text)>MAX_TEXT:raise ValueError('FUND_RETURN_PDF_TEXT_LIMIT')
        return text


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


def parse_fx_endpoint(body, endpoint):
    target=date.fromisoformat(endpoint)
    if type(body) is not bytes or len(body)>2*1024*1024:raise ValueError('FUND_RETURN_FX_LIMIT')
    s=body.decode('utf-8');found=[]
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',s,re.S|re.I):
        cells=[unescape(re.sub('<[^>]+>','',c)).strip() for c in re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.S|re.I)]
        if len(cells)>1 and re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',cells[0]):
            actual=date.fromisoformat(cells[0])
            if actual<=target and (target-actual).days<=14:found.append((actual,cells[1]))
    if not found:raise ValueError('FUND_RETURN_FX_ENDPOINT_MISSING')
    actual=max(r[0] for r in found);selected=[r for r in found if r[0]==actual]
    if len(selected)!=1:raise ValueError('FUND_RETURN_FX_ENDPOINT_AMBIGUOUS')
    quote=decimal(selected[0][1],lower=Decimal('.0001'),upper=Decimal(100000))
    return dict(date=actual.isoformat(),cny_per_usd=number_text(quote/100))
