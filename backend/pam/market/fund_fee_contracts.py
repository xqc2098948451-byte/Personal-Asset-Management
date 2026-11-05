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


_SHARE_CLASSES = {'000307': 'A', '000834': 'A', '006075': 'C', '006479': 'C', '007721': 'A', '007722': 'C', '008971': 'C', '012752': 'C', '012860': 'C', '012870': 'C', '014978': 'C', '015299': 'A', '015300': 'C', '016055': 'A', '016057': 'C', '016452': 'A', '016453': 'C', '016532': 'A', '016533': 'C', '017028': 'A', '017030': 'C', '017641': 'A', '018043': 'A', '018044': 'C', '018064': 'A', '018065': 'C', '018738': 'E', '018966': 'A', '018967': 'C', '019172': 'A', '019173': 'C', '019305': 'C', '019441': 'A', '019442': 'C', '019524': 'A', '019525': 'C', '019547': 'A', '019548': 'C', '019736': 'A', '019737': 'C', '020602': 'A', '021000': 'I', '021707': 'A', '021773': 'E', '021778': 'F', '021838': 'I', '022523': 'D', '022525': 'D', '022664': 'I', '023422': 'D', '024237': 'I', '040046': 'A', '050025': 'A', '160213': 'UNLETTERED_SINGLE_CLASS', '161125': 'A', '161130': 'A', '270042': 'A', '539001': 'A'}


def fee_identity(code):
    if code not in _SHARE_CLASSES:raise ValueError("FEE_CODE_NOT_ADMITTED")
    return dict(share_class=_SHARE_CLASSES[code],currency="CNY")
