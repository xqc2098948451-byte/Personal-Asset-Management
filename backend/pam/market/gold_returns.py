"""Same-report column 1 minus 3, and separate official Au99.99 endpoints."""
from datetime import date, timedelta
from decimal import Decimal, localcontext
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from .fund_return_contracts import decimal, number_text, period_bounds
from .fund_return_parsers import compact, normalize_report_title_years, parse_domestic_report
from .fund_return_store import digest
from .gold_catalog import catalog

BENCHMARK_PATH = '/sjzx/quotation_daily_new'


def parse_report_catalogue(parent, body, observed_on, *, allowed_parents):
    """Gold-only identity/structure gate before interpreting absence as disclosure."""
    from html import escape
    from urllib.parse import urljoin
    from .eid_transport import _HTML, detail_signature
    from .fund_return_parsers import parse_report_catalogue as parse, EID_PREFIX
    if (parent not in allowed_parents or parent not in catalog()['parents']
            or type(body) is not bytes or not 0 < len(body) <= 2 * 1024 * 1024
            or type(observed_on) is not date):
        raise ValueError('GOLD_REPORT_CATALOG_BODY')
    fields = detail_signature(body)['fields']
    if (fields.get('sp_fundCode') != parent or not fields.get('sp_fundName')
            or not any(word in fields['sp_fundName'] for word in ('黄金', '上海金'))):
        raise ValueError('GOLD_REPORT_CATALOG_IDENTITY')
    root = _HTML(body).root
    sections = {}
    for node in root.walk():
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
            raise ValueError('GOLD_REPORT_CATALOG_SECTION_IDENTITY')
        ancestor = node.parent
        while ancestor and not (ancestor.tag == 'table' and 'table_width' in ancestor.attrs.get('class', '').split()):
            ancestor = ancestor.parent
        label = '季度报告' if kind == 'FB030' else '中期/年度报告'
        if ancestor is None or label not in ancestor.text():
            raise ValueError('GOLD_REPORT_CATALOG_SECTION')
        tables = [n for n in ancestor.walk() if n.tag == 'table' and 'm-table3' in n.attrs.get('class', '').split()]
        if len(tables) != 1:
            raise ValueError('GOLD_REPORT_CATALOG_TABLE')
        sections[kind] = tables[0]
    if set(sections) != {'FB030', 'FB010'}:
        raise ValueError('GOLD_REPORT_CATALOG_SECTIONS')
    found = {}
    for kind, table in sections.items():
        links = [n for n in table.walk() if n.tag == 'a']
        if not links:
            if compact(table.text()) not in ('暂无相关数据', '暂无数据', '暂无相关记录'):
                raise ValueError('GOLD_REPORT_CATALOG_EMPTY_UNVERIFIED')
            continue
        for link in links:
            title = compact(link.text())
            url = urlsplit(urljoin(EID_PREFIX, link.attrs.get('href', '')))
            if (url.scheme not in ('http', 'https') or url.netloc != 'eid.csrc.gov.cn' or url.fragment
                    or url.path != '/fund/disclose/instance_show_pdf_id.do'
                    or re.fullmatch(r'instanceid=[1-9][0-9]{0,8}', url.query) is None):
                raise ValueError('GOLD_REPORT_CATALOG_DOCUMENT')
            tr = link.parent
            while tr and tr is not table and tr.tag != 'tr':
                tr = tr.parent
            dates = set(re.findall(r'(?<![0-9])20[0-9]{2}-[0-9]{2}-[0-9]{2}(?![0-9])', tr.text() if tr else ''))
            if len(dates) != 1 or date.fromisoformat(next(iter(dates))) > observed_on:
                raise ValueError('GOLD_REPORT_CATALOG_DATE')
            published = next(iter(dates))
            full = re.search(r'20[0-9]{2}年?(?:第?[一二三四1-4]季度|年度)报告(?:[（(](?:修订|更正)版[）)])?$', title)
            if full and not any(token in title for token in ('提示性', '摘要')):
                row = ('<table><tr><td><a href="' + escape(link.attrs['href'], quote=True) + '">'
                       + escape(link.text()) + '</a></td><td>' + published + '</td></tr></table>').encode()
                parsed = parse(parent, row, observed_on, allowed_parents=allowed_parents)
                if len(parsed) != 1 or (parsed[0]['period'].endswith('Y')) != (kind == 'FB010'):
                    raise ValueError('GOLD_REPORT_CATALOG_ROW')
                item = parsed[0]
                if item['instance_id'] in found:
                    raise ValueError('GOLD_REPORT_CATALOG_DUPLICATE')
                found[item['instance_id']] = item
            elif not ((kind == 'FB010' and re.search(r'20[0-9]{2}年?(?:中期|半年度)报告(?:[（(](?:修订|更正)版[）)])?$', title))
                      or re.search(r'20[0-9]{2}年?(?:第?[一二三四1-4]季度|中期|半年度|年度)报告(?:摘要|的?提示性公告)$', title)):
                raise ValueError('GOLD_REPORT_CATALOG_TITLE')
    return sorted(found.values(), key=lambda r: (r['period'], r['publication_date'], r['instance_id']))


def history_url(start, end):
    if type(start) is not date or type(end) is not date or not 0 <= (end - start).days <= 14:
        raise ValueError('GOLD_HISTORY_RANGE')
    return 'https://www.sge.com.cn' + BENCHMARK_PATH + '?' + urlencode(
        {'start_date': start.isoformat(), 'end_date': end.isoformat()})


def is_history_url(url):
    u = urlsplit(url)
    if u.scheme != 'https' or u.netloc != 'www.sge.com.cn' or u.path != BENCHMARK_PATH or u.fragment:
        return False
    try:
        q = parse_qs(u.query, strict_parsing=True)
        if set(q) != {'start_date', 'end_date'} or any(len(v) != 1 for v in q.values()):
            return False
        return url == history_url(date.fromisoformat(q['start_date'][0]), date.fromisoformat(q['end_date'][0]))
    except (ValueError, TypeError):
        return False


def benchmark_metadata(text, period=None):
    value = compact(text)
    # A report's own definition only; never substitute a current summary definition.
    heading = re.search(r'(?m)^[ \t]*业绩比较基准(?:[ \t:：]|$)', text)
    explicit = re.findall(r'(?:业绩比较基准|业绩评价基准)[:：]([^\n]{1,1200})', text)
    name = '报告所列基准，名称待核验'
    if heading:
        tail = text[heading.end():heading.end() + 3000]
        end = re.search(r'风险收益特征|基金管理人', tail)
        if end:
            lines = [line for line in tail[:end.start()].splitlines()
                     if not re.search(r'(?:季度|年度)报告', line) and not re.fullmatch(r'\s*(?:第\s*)?[0-9]+\s*(?:页共.*)?', line)]
            candidate = compact(''.join(lines))
            if 0 < len(candidate) <= 1200:
                name = candidate
    elif explicit:
        name = compact(explicit[0])[:1200]
    changes = re.findall(r'自(20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日.{0,200}?业绩比较基准由.{1,1000}?(?:调整为|变更为).{1,500}?[。”])', value)
    note = '；'.join(changes)[:1200] if changes else None
    changed = '本期发生基准变更' in value or '本报告期变更业绩比较基准' in value
    if period and changes:
        bounds = period_bounds(period)
        for change in changes:
            m = re.match(r'(20[0-9]{2})年([0-9]{1,2})月([0-9]{1,2})日', change)
            actual = date(*map(int, m.groups())).isoformat()
            changed = changed or bounds['start'] <= actual <= bounds['end']
    return dict(benchmark_name=name, benchmark_version=digest(dict(name=name, changed=changed, change_note=note)),
                benchmark_changed=changed, benchmark_change_note=note)


def make_return_payload(row, publication_date, metadata):
    scope = catalog()['shares']
    code = row['share_code']
    identity = scope.get(code)
    if identity is None or (row['parent_code'], row['share_class'], row['currency']) != (
            identity['parent_code'], identity['share_class'], 'CNY'):
        raise ValueError('GOLD_RETURN_IDENTITY')
    bounds = period_bounds(row['period'])
    if date.fromisoformat(publication_date) < date.fromisoformat(bounds['end']):
        raise ValueError('GOLD_RETURN_PUBLICATION')
    value, benchmark = row['nav_return_pct'], row['benchmark_return_pct']
    if row['status'] == 'AVAILABLE':
        value_decimal = decimal(value, lower=Decimal(-100), upper=Decimal(10000))
        benchmark_decimal = decimal(benchmark, lower=Decimal(-100), upper=Decimal(10000))
        if row['reason'] is not None:
            raise ValueError('GOLD_RETURN_AVAILABLE')
        deviation = number_text(value_decimal - benchmark_decimal)
    elif row['status'] == 'PENDING' and value is None and benchmark is None and row['reason'] in (
            'FULL_PERIOD_RETURN_MISSING', 'AMBIGUOUS_REPORT_TABLE'):
        deviation = None
    else:
        raise ValueError('GOLD_RETURN_STATUS')
    if (type(metadata['benchmark_name']) is not str or not 0 < len(metadata['benchmark_name']) <= 1200
            or type(metadata['benchmark_changed']) is not bool
            or metadata['benchmark_change_note'] is not None and (type(metadata['benchmark_change_note']) is not str or len(metadata['benchmark_change_note']) > 1200)
            or metadata['benchmark_version'] != digest(dict(name=metadata['benchmark_name'], changed=metadata['benchmark_changed'], change_note=metadata['benchmark_change_note']))):
        raise ValueError('GOLD_RETURN_BENCHMARK_VERSION')
    return dict(share_code=code, parent_code=identity['parent_code'], share_class=identity['share_class'],
        currency='CNY', period=row['period'], status=row['status'], nav_return_pct=value,
        benchmark_return_pct=benchmark, deviation_pp=deviation, reason=row['reason'],
        publication_date=publication_date, **metadata)


def normalize_report_layout(text):
    """Preserve printed section boundaries and normalize years in report titles."""
    text = normalize_report_title_years(text)
    # A page number on its own line can otherwise become part of the section number.
    return re.sub(r'(?m)(^[ \t]*[0-9]{1,3}[ \t]*\r?\n)(?=[ \t]*[23]\.2\.1[ \t]*(?:本报告期)?(?:基金)?份额净值增长率)',
                  r'\1§', text)


def unclassified_annual_report(parent, period, normalized):
    """Match the archived annual layout with one RMB share and one performance table."""
    if parent not in ('160719', '320013') or period != '2025Y':
        return False
    start = re.search(r'3\.2\.1(?:本报告期)?(?:基金)?份额净值增长率'
                      r'(?:及其与同期业绩比较基准收益率的比较)?阶段', normalized)
    if start is None:
        return False
    end = normalized.find('3.2.2', start.end())
    if end < 0 or '阶段' in normalized[start.end():end]:
        return False
    header = normalized[:start.start()]
    return (re.findall(r'基金主代码:?([0-9]{6})(?![0-9])', header) == [parent]
            and re.findall(r'基金交易代码:?([0-9]{6})(?![0-9])', header) in ([], [parent])
            and not re.search(r'下属(?:分级|子)?基金|下属(?:各类)?份额', header)
            and not re.search(r'(?:美元|港币|USD|HKD)计价', header, re.I)
            and bool(re.search(r'本基金(?:份额以人民币计价|的?记账本位币为人民币)', normalized))
            and (parent != '320013' or '027784' not in header))


def is_historical_report_exclusion(payload, text):
    # The official Noan C summary and 2026 Q3 report date the A/C split to 2026-05-29.
    return (payload['share_code'] == '027784' and payload['period'] == '2025Y'
            and payload['parent_code'] == '320013' and payload['status'] == 'PENDING'
            and payload['reason'] == 'FULL_PERIOD_RETURN_MISSING'
            and unclassified_annual_report('320013', payload['period'], compact(normalize_report_layout(text))))


def parse_report(parent, period, text, *, publication_date, _legacy_missing_reason=False):
    value = compact(text)
    if any(token in value[:2500] for token in ('报告摘要', '提示性公告')):
        raise ValueError('GOLD_FULL_REPORT_REQUIRED')
    bounds = period_bounds(period)
    # The explicit report period must cover the entire natural quarter/year.
    period_match = re.search(r'本报告期(?:自|为)?(20[0-9]{2})年([0-9]{1,2})月([0-9]{1,2})日(?:起)?(?:至|到|[-—－])(?:(20[0-9]{2})年)?([0-9]{1,2})月([0-9]{1,2})日', value)
    if period_match is None:
        raise ValueError('GOLD_REPORT_PERIOD_NOT_VERIFIED')
    y, m, d, y2, m2, d2 = period_match.groups()
    if (date(int(y), int(m), int(d)).isoformat() != bounds['start']
            or date(int(y2 or y), int(m2), int(d2)).isoformat() != bounds['end']):
        raise ValueError('GOLD_REPORT_FULL_PERIOD')
    scope = {code: dict(row, target_index='GOLD') for code, row in catalog()['shares'].items()}
    metadata = benchmark_metadata(text, period)
    layout = normalize_report_layout(text)
    historical_noan = parent == '320013' and unclassified_annual_report(parent, period, compact(layout))
    if historical_noan:
        del scope['027784']
    rows = parse_domestic_report(parent, period, layout, shares=scope, include_benchmark=True)
    if historical_noan:
        rows.append(dict(share_code='027784', parent_code=parent, share_class='C', currency='CNY', period=period,
                         status='PENDING', reason='FULL_PERIOD_RETURN_MISSING',
                         nav_return_pct=None, benchmark_return_pct=None))
    # Translate shared parser diagnostics to the existing gold API contract.
    # An unrecognized table is not evidence of a short reporting period.
    reasons = {'REPORT_PERIOD_NOT_COVERED': 'FULL_PERIOD_RETURN_MISSING',
               'REPORT_TABLE_LAYOUT_UNSUPPORTED': ('FULL_PERIOD_RETURN_MISSING'
                   if _legacy_missing_reason else 'AMBIGUOUS_REPORT_TABLE')}
    for row in rows:
        row['reason'] = reasons.get(row['reason'], row['reason'])
    return [make_return_payload(row, publication_date, metadata) for row in sorted(rows, key=lambda r: r['share_code'])]


def benchmark_payload(period, *, base_date, base_value, end_date, end_value):
    bounds = period_bounds(period)
    start, end = date.fromisoformat(bounds['start']), date.fromisoformat(bounds['end'])
    first, last = date.fromisoformat(base_date), date.fromisoformat(end_date)
    if not 1 <= (start - first).days <= 14 or not 0 <= (end - last).days <= 14:
        raise ValueError('GOLD_BENCHMARK_ENDPOINT')
    a = decimal(base_value, lower=Decimal('.000000001'), upper=Decimal('10000000'))
    b = decimal(end_value, lower=Decimal('.000000001'), upper=Decimal('10000000'))
    with localcontext() as ctx:
        ctx.prec = 40
        result = (b / a - 1) * 100
    return dict(code='Au99.99', period=period, currency='CNY', unit='CNY/gram',
                base_date=base_date, base_value=base_value, end_date=end_date, end_value=end_value,
                return_pct=number_text(result))


def parse_history_endpoint(body, *, target, before=False, captured_at):
    """Require the whole reviewed 14-day table, including a verifiable latest day."""
    from .eid_transport import _HTML
    from pam.core.values import require_utc
    require_utc(captured_at)
    if type(body) is not bytes or not 0 < len(body) <= 2 * 1024 * 1024 or type(target) is not date:
        raise ValueError('GOLD_HISTORY_BODY')
    values = {}
    root = _HTML(body).root
    valid_table = False
    for table in (n for n in root.walk() if n.tag == 'table'):
        headers = None
        for tr in (n for n in table.walk() if n.tag == 'tr'):
            cells = [n.text() for n in tr.children if not isinstance(n, str) and n.tag in ('th', 'td')]
            if cells[:6] == ['日期', '合约', '开盘价', '最高价', '最低价', '收盘价']:
                headers = cells
                valid_table = True
                continue
            if headers is None or len(cells) < 6 or cells[1] != 'Au99.99':
                continue
            day = date.fromisoformat(cells[0])
            value = decimal(cells[5].replace(',', ''), lower=Decimal('.000000001'), upper=Decimal('10000000'))
            if day in values:
                raise ValueError('GOLD_HISTORY_DUPLICATE')
            values[day] = value
    limit = target - timedelta(days=1) if before else target
    eligible = {d: v for d, v in values.items() if 0 <= (limit - d).days <= (13 if before else 14)}
    if not valid_table or not eligible or target > captured_at.date():
        raise ValueError('GOLD_HISTORY_ENDPOINT_MISSING')
    day = max(eligible)
    return dict(date=day.isoformat(), value=number_text(eligible[day]))
