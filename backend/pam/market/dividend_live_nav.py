"""Exact OTC dividend share identities and bounded official EID detail NAVs."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
from urllib.parse import parse_qs, urlencode, urlsplit
import re

from .contracts import NAV
from .dividend_catalog import identity_scope
from .eid_transport import _HTML, detail_signature, HOST, DETAIL_PATH, MAX_BYTES, FC_PATH
from .funds import NAVContract
from .registry import SourceSpec

VERSION = 'DIVIDEND_OTC_EID_NAV_V1'
PARSER = 'DIVIDEND_EID_DETAIL_NAV_V1'
OVERLAP = frozenset(('020602', '021707'))
FEE_HISTORY_START = date(1970, 1, 1)


@lru_cache(maxsize=1)
def catalog():
    value = identity_scope()
    return {key: value[key] for key in ('parents', 'shares', 'scope_sha256')}


def new_codes():
    return tuple(sorted(catalog()['shares'].keys() - OVERLAP))


def resolve_contract(code):
    data = catalog()
    if code not in new_codes():
        raise ValueError('DIVIDEND_NEW_SHARE_REQUIRED')
    row = data['shares'][code]
    parent = row['parent_code']
    spec = SourceSpec('official-dividend-nav-' + code, VERSION, HOST, (DETAIL_PATH,),
                      ('text/html', 'text/plain'), MAX_BYTES, 'EID_PUBLIC_DIVIDEND_20261106',
                      5.1, 'fund-' + parent + '-disclosure-unknown', 'Asia/Shanghai')
    return NAVContract(code, row['share_class'], 'CNY', PARSER, spec,
                       dict(parent_code=parent, eid_fund_id=data['parents'][parent]['eid_fund_id'],
                            classification=row['classification'], share_name=row['share_name'],
                            index_code=row['index_code'], scope_sha256=data['scope_sha256']))


@dataclass(frozen=True)
class DividendEIDRequest:
    kind: str
    code: str
    start: date | None = None
    end: date | None = None
    offset: int = 0
    report_type: str = 'FA010080'

    def __post_init__(self):
        if self.kind == 'summary':
            if (self.code not in catalog()['parents'] or type(self.end) is not date or type(self.start) is not date
                    or self.report_type not in ('FA010070', 'FA010080')
                    or self.start > self.end or self.start != FEE_HISTORY_START and (self.end-self.start).days > 366
                    or type(self.offset) is not int
                    or not 0 <= self.offset <= 380 or self.offset % 20):
                raise ValueError('DIVIDEND_SUMMARY_REQUEST_SCOPE')
            return
        if (self.kind not in ('detail', 'document') or self.code not in catalog()['parents'] or self.report_type != 'FA010080'
                or self.start is not None or self.end is not None
                or self.kind == 'detail' and self.offset != 0
                or self.kind == 'document' and (type(self.offset) is not int or not 1 <= self.offset <= 999999999)):
            raise ValueError('DIVIDEND_EID_REQUEST_SCOPE')

    @property
    def path(self):
        return FC_PATH if self.kind == 'summary' else ('/fund/disclose/instance_show_pdf_id.do' if self.kind == 'document' else DETAIL_PATH)

    @property
    def query(self):
        if self.kind == 'summary':
            from .eid_product_transport import ProductSummaryRequest
            return ProductSummaryRequest.query.fget(self)
        return (urlencode({'instanceid': self.offset}) if self.kind == 'document' else
                urlencode({'fundId': catalog()['parents'][self.code]['eid_fund_id']}))

    @property
    def url(self): return 'https://' + HOST + self.path + '?' + self.query

    @property
    def digest(self): return sha256((self.path + '?' + self.query).encode()).hexdigest()


def parse_detail(body: bytes, *, parent: str, fund_id: str, observed_on: date, nav_codes=None) -> dict:
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES or type(observed_on) is not date:
        raise ValueError('DIVIDEND_DETAIL_BODY')
    signature = detail_signature(body)
    if signature['fields'].get('sp_fundCode') != parent:
        raise ValueError('DIVIDEND_DETAIL_PARENT_MISMATCH')
    name = signature['fields'].get('sp_fundName')
    if not name or not any(word in name for word in ('红利', '股息', '分红')):
        raise ValueError('DIVIDEND_DETAIL_NAME_MISMATCH')
    rows = {}
    for section in _HTML(body).root.walk():
        if re.fullmatch(r'isShowClassification[0-9]+', section.attrs.get('id', '')) is None:
            continue
        links = [node for node in section.walk() if node.tag == 'a'
                 and 'list_net_classification.do' in node.attrs.get('href', '')]
        if len(links) != 1:
            continue
        title = links[0].parent.parent.text()
        matches = re.findall(r'[（(]([0-9]{6})[)）]', title)
        if len(matches) != 1:
            continue
        code = matches[0]
        if code in rows:
            raise ValueError('DIVIDEND_DETAIL_DUPLICATE_SHARE')
        query = parse_qs(urlsplit(links[0].attrs['href']).query)
        if query.get('fundCode') != [parent] or len(query.get('classification', [])) != 1:
            raise ValueError('DIVIDEND_DETAIL_CLASSIFICATION_MISMATCH')
        share_name = title.rsplit('(', 1)[0].rsplit('（', 1)[0].removeprefix('净值日报').strip()
        if not share_name:
            raise ValueError('DIVIDEND_DETAIL_SHARE_NAME_MISSING')
        navs, headers = {}, None
        nav_nodes = section.walk() if nav_codes is None or code in nav_codes else ()
        for node in nav_nodes:
            if node.tag != 'tr':
                continue
            cells = [child.text() for child in node.children
                     if not isinstance(child, str) and child.tag in ('td', 'th')]
            if cells and cells[0] == '估值日期':
                if cells.count('单位净值') != 1 or cells.count('累计净值') != 1:
                    raise ValueError('DIVIDEND_DETAIL_NAV_LABELS')
                headers = cells
            elif cells and re.fullmatch(r'\d{4}-\d{2}-\d{2}', cells[0]):
                if headers is None or len(headers) != len(cells):
                    raise ValueError('DIVIDEND_DETAIL_NAV_COLUMNS')
                try:
                    day = date.fromisoformat(cells[0])
                    unit = Decimal(cells[headers.index('单位净值')])
                    cumulative_text = cells[headers.index('累计净值')]
                    cumulative = Decimal(cumulative_text) if cumulative_text else None
                except (ValueError, InvalidOperation):
                    raise ValueError('DIVIDEND_DETAIL_NAV_VALUE') from None
                if (day > observed_on or not unit.is_finite() or unit <= 0
                        or cumulative is not None and (not cumulative.is_finite() or cumulative <= 0)):
                    raise ValueError('DIVIDEND_DETAIL_NAV_RANGE')
                if day in navs and navs[day] != (unit, cumulative):
                    raise ValueError('DIVIDEND_DETAIL_NAV_CONFLICT')
                navs[day] = unit, cumulative
        latest = None
        if navs:
            day = max(navs)
            unit, cumulative = navs[day]
            latest = dict(as_of_date=day.isoformat(), unit_nav=str(unit),
                          cumulative_nav=str(cumulative) if cumulative is not None else None)
        rows[code] = dict(code=code, share_name=share_name, classification=query['classification'][0],
                          nav=latest)
    return dict(parent_code=parent, eid_fund_id=fund_id, fund_name=name,
                shares=[rows[code] for code in sorted(rows)])


def verified_detail(parent, body, *, observed_on, nav_codes=None):
    data = catalog()
    if parent not in data['parents']:
        raise ValueError('DIVIDEND_PARENT_SCOPE')
    identity = data['parents'][parent]
    result = parse_detail(body, parent=parent, fund_id=identity['eid_fund_id'],
                          observed_on=observed_on, nav_codes=nav_codes)
    found = {row['code']: row for row in result['shares']}
    expected = {code: row for code, row in data['shares'].items() if row['parent_code'] == parent}
    if not set(expected) <= set(found):
        raise ValueError('DIVIDEND_SHARE_SET_CHANGED')
    for code, row in expected.items():
        actual = found[code]
        if (not actual['share_name'].endswith(row['share_class'])
                or any(token in actual['share_name'] for token in ('美元', '港币', 'USD', 'HKD'))
                or re.fullmatch(r'2030-[0-9]{4}', actual['classification']) is None):
            raise ValueError('DIVIDEND_SHARE_IDENTITY_CHANGED')
    return result


def exact_navs(parent, body, *, observed_on, nav_codes=None):
    detail = verified_detail(parent, body, observed_on=observed_on, nav_codes=nav_codes)
    shares = catalog()['shares']
    output = {}
    for actual in detail['shares']:
        code, raw = actual['code'], actual['nav']
        row = shares.get(code)
        if row is None or row['parent_code'] != parent or raw is None:
            continue
        nav = NAV(code, row['share_class'], 'CNY', date.fromisoformat(raw['as_of_date']),
                  Decimal(raw['unit_nav']), Decimal(raw['cumulative_nav']) if raw['cumulative_nav'] else None)
        nav.validate(observed_on)
        output[code] = nav
    return output
