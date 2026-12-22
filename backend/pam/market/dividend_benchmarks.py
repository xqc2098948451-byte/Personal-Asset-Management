"""Reviewed domestic CNY gross-total-return identities and bounded history parsing."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
from importlib.resources import files
import json
import re
from urllib.parse import urlencode

from .fund_return_contracts import period_bounds, number_text


MODES = ('TRACKED_TOTAL_RETURN', 'COMMON_TOTAL_RETURN')
ENDPOINT = 'https://www.csindex.com.cn/csindex-home/perf/index-perf'
HUAZHENG_CODE = 'T95082'
HUAZHENG_ENDPOINT = 'https://idmt.chindices.com/idmt-backend/api/index/detail/indexMovement'
HUAZHENG_PREFIX = HUAZHENG_ENDPOINT + '?indexCode=995082&startTime='
HUAZHENG_ARCHIVE = HUAZHENG_PREFIX + '&endTime=&displayReturnIndex=true'
HUAZHENG_BASE = date(2010, 12, 31)
MAX_BYTES = 4 * 1024 * 1024
METADATA_SHA256 = '9d5682d6a4aabff80b97d488a97f6761f53db8148b2d2359438631c6baa15ede'


def mappings():
    """Read reviewed identity metadata; this resource has no prices or return values."""
    body = files('pam.market').joinpath('data/dividend-benchmarks-v1.json').read_bytes()
    value = json.loads(body)
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if sha256(encoded).hexdigest() != METADATA_SHA256:
        raise ValueError('DIVIDEND_BENCHMARK_METADATA_HASH')
    if value['schema_version'] != 1 or value['history_endpoint'] != ENDPOINT:
        raise ValueError('DIVIDEND_BENCHMARK_METADATA')
    return value['mappings']


def benchmark_for(index_code, mode):
    if mode not in MODES:
        raise ValueError('DIVIDEND_BENCHMARK_MODE')
    rows = mappings()
    if type(index_code) is not str or index_code not in rows:
        return None
    return rows['000922' if mode == 'COMMON_TOTAL_RETURN' else index_code]


def _ready(code):
    matches = [r for r in mappings().values() if r['code'] == code]
    if (type(code) is not str or len(matches) != 1
            or not matches[0]['collector_ready'] or matches[0]['currency'] != 'CNY'
            or matches[0]['return_type'] != 'GROSS_TOTAL_RETURN'
            or matches[0]['identity_status'] != 'VERIFIED_OFFICIAL'
            or matches[0]['currency_status'] not in ('VERIFIED_OFFICIAL_FACTSHEET', 'VERIFIED_OFFICIAL')):
        raise ValueError('DIVIDEND_BENCHMARK_NOT_READY')
    return matches[0]


def approved_codes():
    return tuple(sorted(r['code'] for r in mappings().values() if r['collector_ready']))


def history_url(code, period):
    _ready(code)
    bounds = period_bounds(period)
    start = date.fromisoformat(bounds['base']) - timedelta(days=14)
    if code == HUAZHENG_CODE:
        # A later chart start rescales every close. Keep the official base date.
        return f"{HUAZHENG_PREFIX}{HUAZHENG_BASE:%Y%m%d}&endTime={bounds['end'].replace('-', '')}&displayReturnIndex=true"
    return ENDPOINT + '?' + urlencode(dict(indexCode=code,
        startDate=start.strftime('%Y%m%d'),
        endDate=date.fromisoformat(bounds['end']).strftime('%Y%m%d')))


def history_request_start(url, code, period):
    """Verify an original request covers the period without changing its URL."""
    _ready(code)
    bounds = period_bounds(period)
    base, end = date.fromisoformat(bounds['base']), date.fromisoformat(bounds['end'])
    if code == HUAZHENG_CODE:
        if url == HUAZHENG_ARCHIVE:
            return date.min
        interval = huazheng_interval(url)
        if interval is None or interval[1] != end:
            raise ValueError('DIVIDEND_BENCHMARK_REQUEST_PERIOD')
        start = interval[0]
    else:
        prefix = f'{ENDPOINT}?indexCode={code}&startDate='
        match = re.fullmatch(re.escape(prefix) + r'([0-9]{8})&endDate=' + end.strftime('%Y%m%d'), url)
        if match is None:
            raise ValueError('DIVIDEND_BENCHMARK_REQUEST_PERIOD')
        start = date.fromisoformat(match[1])
    if start > base or (end - start).days > 380 and not (code == HUAZHENG_CODE and start == HUAZHENG_BASE):
        raise ValueError('DIVIDEND_BENCHMARK_REQUEST_PERIOD')
    return start


def huazheng_interval(url):
    match = re.fullmatch(re.escape(HUAZHENG_PREFIX) + r'([0-9]{8})&endTime=([0-9]{8})&displayReturnIndex=true', url)
    if match is not None:
        start, end = map(date.fromisoformat, match.groups())
        if start <= end and (start == HUAZHENG_BASE or (end - start).days <= 380):
            return start, end
    return None


def huazheng_official_urls(period):
    """Short-range captures remain replayable, but their levels are not official closes."""
    return (history_url(HUAZHENG_CODE, period), HUAZHENG_ARCHIVE)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('DIVIDEND_BENCHMARK_DUPLICATE_JSON_KEY')
        result[key] = value
    return result


def _constant(value):
    raise ValueError('DIVIDEND_BENCHMARK_NONFINITE_JSON')


def _level(value):
    if type(value) not in (str, int, Decimal):
        raise ValueError('DIVIDEND_BENCHMARK_LEVEL')
    text = str(value)
    if len(text) > 64 or re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]{1,40})?', text) is None:
        raise ValueError('DIVIDEND_BENCHMARK_LEVEL')
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError('DIVIDEND_BENCHMARK_LEVEL') from exc
    if not value.is_finite() or value <= 0:
        raise ValueError('DIVIDEND_BENCHMARK_LEVEL')
    return value


def _total_return_name(row, spec):
    full = [row.get(key) for key in ('indexNameEnAll', 'indexNameCnAll') if row.get(key)]
    names = full or [row.get(key) for key in ('indexNameEn', 'indexNameCn') if row.get(key)]
    if not names or any(type(n) is not str or len(n) > 256 for n in names):
        return False
    if any('net total return' in n.lower() or '净收益' in n for n in names):
        return False
    return all('total return' in n.lower() or '全收益' in n
               or n in spec['verified_name_aliases'] for n in names)


def _trade_date(value):
    if type(value) is not str or re.fullmatch(r'[0-9]{8}', value) is None:
        raise ValueError('DIVIDEND_BENCHMARK_DATE')
    return date.fromisoformat(value)


def _huazheng_levels(response, *, start, end, lower, observed_on):
    chart = response.get('data') if type(response) is dict and response.get('code') == 200 else None
    if type(chart) is not dict or chart.get('hasReturnIndex') is not True:
        raise ValueError('DIVIDEND_BENCHMARK_ENVELOPE')
    legend, axis, series = chart.get('legend'), chart.get('xaxis'), chart.get('seriesLine')
    archive = start == date.min
    original_base = archive or start == HUAZHENG_BASE
    if (type(legend) is not list or type(series) is not list or len(legend) != len(series)
            or not 0 < len(legend) <= 8 or type(axis) is not list
            or not 0 < len(axis) <= (8000 if original_base else 400)):
        raise ValueError('DIVIDEND_BENCHMARK_ENVELOPE')
    matches = [i for i, label in enumerate(legend)
               if type(label) is str and label.partition(' ')[0] == HUAZHENG_CODE]
    if len(matches) != 1 or legend[matches[0]] != 'T95082 龙头红利50全收益':
        raise ValueError('DIVIDEND_BENCHMARK_IDENTITY')
    points = series[matches[0]]
    if type(points) is not list or len(points) != len(axis):
        raise ValueError('DIVIDEND_BENCHMARK_ENVELOPE')
    if original_base and _trade_date(axis[0]) != HUAZHENG_BASE:
        raise ValueError('DIVIDEND_BENCHMARK_ORIGINAL_BASE')
    values = {}
    previous = None
    for raw_day, point in zip(axis, points, strict=True):
        day = _trade_date(raw_day)
        if (previous is not None and previous >= day
                or not start <= day <= (observed_on if archive else end)):
            raise ValueError('DIVIDEND_BENCHMARK_RESPONSE_BOUNDS')
        previous = day
        if lower <= day <= end:
            values[day] = _level(point)
    return values


def _csi_levels(response, *, code, spec, request_start, end):
    if (type(response) is not dict or str(response.get('code')) != '200'
            or response.get('success') is not True or type(response.get('data')) is not list
            or not 0 < len(response['data']) <= 400):
        raise ValueError('DIVIDEND_BENCHMARK_ENVELOPE')
    values = {}
    for row in response['data']:
        if type(row) is not dict or row.get('indexCode') != code or not _total_return_name(row, spec):
            raise ValueError('DIVIDEND_BENCHMARK_IDENTITY')
        day = _trade_date(row.get('tradeDate'))
        if not request_start <= day <= end:
            raise ValueError('DIVIDEND_BENCHMARK_RESPONSE_BOUNDS')
        value = _level(row.get('close'))
        if day in values and values[day] != value:
            raise ValueError('DIVIDEND_BENCHMARK_CONFLICTING_DATE')
        values[day] = value
    return values


def business_endpoint(limit, market):
    """Use frozen domestic sessions and the pinned historical SSE holiday calendar."""
    from .trading_calendars import CALENDARS, evaluate_calendar

    calendar = CALENDARS[market]
    for offset in range(15):
        day = limit - timedelta(days=offset)
        status = evaluate_calendar(calendar, day).status
        if status == 'OPEN':
            return day
        if status == 'UNKNOWN':
            import QuantLib as ql
            return ql.China(ql.China.SSE).adjust(ql.Date.from_date(day), ql.Preceding).to_date()
    raise ValueError('NO_BUSINESS_ENDPOINT')


def parse_history(body, *, code, period, observed_on, request_url=None):
    """Calculate complete natural-quarter/year returns from exact official TR levels."""
    spec = _ready(code)
    bounds = period_bounds(period)
    base, end = date.fromisoformat(bounds['base']), date.fromisoformat(bounds['end'])
    lower = base - timedelta(days=14)
    default_start = HUAZHENG_BASE if code == HUAZHENG_CODE else lower
    request_start = default_start if request_url is None else history_request_start(request_url, code, period)
    if type(observed_on) is not date or end >= observed_on:
        raise ValueError('DIVIDEND_BENCHMARK_PERIOD_INCOMPLETE')
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES:
        raise ValueError('DIVIDEND_BENCHMARK_BODY_LIMIT')
    try:
        response = json.loads(body.decode('utf-8', errors='strict'), parse_float=Decimal,
            parse_constant=_constant, object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('DIVIDEND_BENCHMARK_JSON') from exc
    values = (_huazheng_levels(response, start=request_start, end=end, lower=lower, observed_on=observed_on)
              if code == HUAZHENG_CODE else _csi_levels(response, code=code, spec=spec,
                                                       request_start=request_start, end=end))
    prior = [day for day in values if lower <= day <= base]
    if not prior:
        raise ValueError('DIVIDEND_BENCHMARK_BASE_MISSING')
    first, last = max(prior), max(values)
    if first != business_endpoint(base, 'cn_sse') or last != business_endpoint(end, 'cn_sse') or last <= base:
        raise ValueError('DIVIDEND_BENCHMARK_ENDPOINT_MISSING')
    with localcontext() as context:
        context.prec = 40
        result = (values[last] / values[first] - 1) * 100
    return dict(code=code, name=spec['name'], currency='CNY', return_type='GROSS_TOTAL_RETURN',
        period=period, base_date=first.isoformat(), end_date=last.isoformat(),
        base_value=number_text(values[first]), end_value=number_text(values[last]),
        return_pct=number_text(result))


def reparse(payload, body, observed_on, *, request_url=None):
    result = parse_history(body, code=payload['code'], period=payload['period'],
                           observed_on=observed_on, request_url=request_url)
    if result != payload:
        raise ValueError('DIVIDEND_BENCHMARK_REPLAY_MISMATCH')
    return result
