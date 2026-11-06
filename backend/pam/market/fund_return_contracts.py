"""Natural periods and Decimal NAV-return comparison; no price or fee substitution."""
from datetime import date, timedelta
from decimal import Decimal, localcontext
from importlib.resources import files
import hashlib
import json
import re

VERSION = 'FUND_RETURN_COMPARISON_V1'
SCHEMA = 'fund-return-comparison-v1'
INDEX_TICKERS = {'SP500': 'VOO', 'NASDAQ100': 'QQQM'}


def decimal(value, *, lower=None, upper=None):
    if (type(value) is not str or len(value) > 64
            or re.fullmatch(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]{1,40})?', value) is None):
        raise ValueError('FUND_RETURN_DECIMAL')
    number = Decimal(value)
    if not number.is_finite() or lower is not None and number < lower or upper is not None and number > upper:
        raise ValueError('FUND_RETURN_DECIMAL_RANGE')
    return number


def number_text(value):
    text = format(value, 'f')
    return (text.rstrip('0').rstrip('.') if '.' in text else text) if value else '0'


def period_bounds(period):
    if type(period) is not str or re.fullmatch(r'20[0-9]{2}(?:Q[1-4]|Y)', period) is None:
        raise ValueError('FUND_RETURN_PERIOD')
    year = int(period[:4])
    if period.endswith('Y'):
        start, following, kind = date(year, 1, 1), date(year + 1, 1, 1), 'ANNUAL'
    else:
        quarter = int(period[-1]); month = (quarter - 1) * 3 + 1
        start = date(year, month, 1)
        following = date(year + 1, 1, 1) if quarter == 4 else date(year, month + 3, 1)
        kind = 'QUARTERLY'
    return dict(kind=kind, start=start.isoformat(), end=(following-timedelta(days=1)).isoformat(),
                base=(start-timedelta(days=1)).isoformat())


def calculate_comparison(domestic_pct, benchmark_usd_pct, fx_start, fx_end):
    domestic = decimal(domestic_pct, lower=Decimal(-100), upper=Decimal(10000))
    benchmark = decimal(benchmark_usd_pct, lower=Decimal(-100), upper=Decimal(10000))
    first = decimal(fx_start, lower=Decimal('0.000001'), upper=Decimal(1000))
    last = decimal(fx_end, lower=Decimal('0.000001'), upper=Decimal(1000))
    with localcontext() as context:
        context.prec = 40
        converted = ((1 + benchmark/100) * last/first - 1) * 100
        return dict(benchmark_cny_return_pct=number_text(converted), deviation_pp=number_text(domestic-converted))


def catalog_data():
    data = json.loads(files('pam.market').joinpath('data/all-confirmed-funds-v1.json').read_bytes())
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != '31e628a7b8f4c2b5c71576736b2dae84db210757e9b8c9b51cdf5093c1159459':
        raise ValueError('FUND_RETURN_CATALOG_HASH')
    return data


def share_scope(index=None):
    if index is not None and index not in INDEX_TICKERS:
        raise ValueError('FUND_RETURN_INDEX')
    return {code: row for code, row in catalog_data()['shares'].items()
            if row['currency'] == 'CNY' and row['target_index'] in INDEX_TICKERS
            and (index is None or row['target_index'] == index)}
