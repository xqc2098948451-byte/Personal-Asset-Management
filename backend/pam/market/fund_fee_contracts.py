"""Exact public sales-platform fee references for the admitted CNY shares."""
from .registry import SourceSpec

VERSION = 'FUND_FEE_REFERENCE_V1'
HOST = 'fundf10.eastmoney.com'
MAX_BYTES = 2 * 1024 * 1024


CNY_FEE_CODES = ('000307', '000834', '006075', '006479', '007721', '007722', '008971', '012752', '012860', '012870', '014978', '015299', '015300', '016055', '016057', '016452', '016453', '016532', '016533', '017028', '017030', '017641', '018043', '018044', '018064', '018065', '018738', '018966', '018967', '019172', '019173', '019305', '019441', '019442', '019524', '019525', '019547', '019548', '019736', '019737', '020602', '021000', '021707', '021773', '021778', '021838', '022523', '022525', '022664', '023422', '024237', '040046', '050025', '160213', '161125', '161130', '270042', '539001')


def fee_codes():
    return CNY_FEE_CODES


def fee_spec(code):
    if type(code) is not str or code not in fee_codes():
        raise ValueError('FEE_CODE_NOT_ADMITTED')
    return SourceSpec(identifier='FUND_FEE_' + code, version='1', host=HOST,
        paths=(f'/jjfl_{code}.html',), mime_types=('text/html', 'text/html; charset=utf-8'),
        max_bytes=MAX_BYTES, terms_review='OWNER_PUBLIC_FUND_FEE_REFERENCE_20261105',
        min_interval_seconds=5, calendar_id='PUBLIC_DISCLOSURE_REFERENCE', timezone='Asia/Shanghai')


def fee_url(code):
    return 'https://' + HOST + fee_spec(code).paths[0]
