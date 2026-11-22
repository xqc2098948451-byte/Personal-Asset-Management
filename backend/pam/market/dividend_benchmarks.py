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
MAX_BYTES = 4 * 1024 * 1024
METADATA_SHA256 = 'a42b702d01feff7532a9d838c472d9ea414791f50172f1322ba5f05b6f7d5b0b'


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
            or matches[0]['currency_status'] != 'VERIFIED_OFFICIAL_FACTSHEET'):
        raise ValueError('DIVIDEND_BENCHMARK_NOT_READY')
    return matches[0]


def approved_codes():
    return tuple(sorted(r['code'] for r in mappings().values() if r['collector_ready']))


def history_url(code, period):
    _ready(code)
    bounds = period_bounds(period)
    start = date.fromisoformat(bounds['base']) - timedelta(days=14)
    return ENDPOINT + '?' + urlencode(dict(indexCode=code,
        startDate=start.strftime('%Y%m%d'),
        endDate=date.fromisoformat(bounds['end']).strftime('%Y%m%d')))


def history_request_start(url, code, period):
    """Verify an original request covers the period without changing its URL."""
    _ready(code)
    bounds = period_bounds(period)
    base, end = date.fromisoformat(bounds['base']), date.fromisoformat(bounds['end'])
    prefix = f'{ENDPOINT}?indexCode={code}&startDate='
    match = re.fullmatch(re.escape(prefix) + r'([0-9]{8})&endDate=' + end.strftime('%Y%m%d'), url)
    if match is None:
        raise ValueError('DIVIDEND_BENCHMARK_REQUEST_PERIOD')
    start = date.fromisoformat(match[1])
    if start > base or (end - start).days > 380:
        raise ValueError('DIVIDEND_BENCHMARK_REQUEST_PERIOD')
    return start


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


def parse_history(body, *, code, period, observed_on, request_url=None):
    """Calculate complete natural-quarter/year returns from exact official TR levels."""
    spec = _ready(code)
    bounds = period_bounds(period)
    base, end = date.fromisoformat(bounds['base']), date.fromisoformat(bounds['end'])
    lower = base - timedelta(days=14)
    request_start = lower if request_url is None else history_request_start(request_url, code, period)
    if type(observed_on) is not date or end >= observed_on:
        raise ValueError('DIVIDEND_BENCHMARK_PERIOD_INCOMPLETE')
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES:
        raise ValueError('DIVIDEND_BENCHMARK_BODY_LIMIT')
    try:
        response = json.loads(body.decode('utf-8', errors='strict'), parse_float=Decimal,
            parse_constant=_constant, object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('DIVIDEND_BENCHMARK_JSON') from exc
    if (type(response) is not dict or str(response.get('code')) != '200'
            or response.get('success') is not True or type(response.get('data')) is not list
            or not 0 < len(response['data']) <= 400):
        raise ValueError('DIVIDEND_BENCHMARK_ENVELOPE')
    values = {}
    for row in response['data']:
        if type(row) is not dict or row.get('indexCode') != code or not _total_return_name(row, spec):
            raise ValueError('DIVIDEND_BENCHMARK_IDENTITY')
        day = row.get('tradeDate')
        if type(day) is not str or re.fullmatch(r'[0-9]{8}', day) is None:
            raise ValueError('DIVIDEND_BENCHMARK_DATE')
        try:
            day = date(int(day[:4]), int(day[4:6]), int(day[6:]))
        except ValueError as exc:
            raise ValueError('DIVIDEND_BENCHMARK_DATE') from exc
        if not request_start <= day <= end:
            raise ValueError('DIVIDEND_BENCHMARK_RESPONSE_BOUNDS')
        value = _level(row.get('close'))
        if day in values and values[day] != value:
            raise ValueError('DIVIDEND_BENCHMARK_CONFLICTING_DATE')
        values[day] = value
    prior = [day for day in values if lower <= day <= base]
    if not prior:
        raise ValueError('DIVIDEND_BENCHMARK_BASE_MISSING')
    first, last = max(prior), max(values)
    if (base-first).days > 14 or (end-last).days > 14 or last <= base:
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
