"""Exact public sales-platform fee references for the admitted CNY shares."""
from .registry import SourceSpec

VERSION = 'FUND_FEE_REFERENCE_V1'
HOST = 'fundf10.eastmoney.com'
MAX_BYTES = 2 * 1024 * 1024


def fee_codes():
    from .fund_live_nav import nav_targets
    return tuple(contract.code for contract in nav_targets())


def fee_spec(code):
    if type(code) is not str or code not in fee_codes():
        raise ValueError('FEE_CODE_NOT_ADMITTED')
    return SourceSpec(identifier='FUND_FEE_' + code, version='1', host=HOST,
        paths=(f'/jjfl_{code}.html',), mime_types=('text/html', 'text/html; charset=utf-8'),
        max_bytes=MAX_BYTES, terms_review='OWNER_PUBLIC_FUND_FEE_REFERENCE_20261105',
        min_interval_seconds=5, calendar_id='PUBLIC_DISCLOSURE_REFERENCE', timezone='Asia/Shanghai')


def fee_url(code):
    return 'https://' + HOST + fee_spec(code).paths[0]
