"""Same-report column 1 minus 3, and separate official Au99.99 endpoints."""
from datetime import date, timedelta
from decimal import Decimal, localcontext
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from .fund_return_contracts import decimal, number_text, period_bounds
from .fund_return_parsers import compact, parse_domestic_report
from .fund_return_store import digest
from .gold_catalog import catalog

BENCHMARK_PATH = '/sjzx/quotation_daily_new'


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


def parse_report(parent, period, text, *, publication_date):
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
    rows = parse_domestic_report(parent, period, text, shares=scope, include_benchmark=True)
    return [make_return_payload(row, publication_date, metadata) for row in rows]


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
