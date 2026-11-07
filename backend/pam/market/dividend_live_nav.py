"""Exact OTC dividend share identities and bounded official EID detail NAVs."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
from urllib.parse import parse_qs, urlencode, urlsplit
import re

from .contracts import NAV
from .dividend_research import research_snapshot
from .eid_transport import _HTML, detail_signature, HOST, DETAIL_PATH, MAX_BYTES
from .funds import NAVContract
from .registry import SourceSpec

VERSION = 'DIVIDEND_OTC_EID_NAV_V1'
PARSER = 'DIVIDEND_EID_DETAIL_NAV_V1'
OVERLAP = frozenset(('020602', '021707'))


@lru_cache(maxsize=1)
def catalog():
    snapshot = research_snapshot()
    parents, shares = {}, {}
    for record in snapshot['records']:
        if not record['shares']:
            continue
        parent = record['parent_code']
        parents[parent] = dict(eid_fund_id=record['eid_fund_id'], fund_name=record['fund_name'],
                               index_code=record['index_code'])
        for share in record['shares']:
            code = share['code']
            match = re.search(r'([A-Z])$', share['share_name'])
            if match is None or code in shares or not re.fullmatch(r'2030-[0-9]{4}', share['classification']):
                raise ValueError('DIVIDEND_SHARE_SCOPE')
            shares[code] = dict(parent_code=parent, index_code=record['index_code'],
                                share_name=share['share_name'], share_class=match[1],
                                classification=share['classification'])
    if len(parents) != 67 or len(shares) != 149 or not OVERLAP <= shares.keys():
        raise ValueError('DIVIDEND_SCOPE_COUNT')
    return dict(parents=parents, shares=shares, scope_sha256=snapshot['scope_sha256'])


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

    def __post_init__(self):
        if (self.kind not in ('detail', 'document') or self.code not in catalog()['parents']
                or self.start is not None or self.end is not None
                or self.kind == 'detail' and self.offset != 0
                or self.kind == 'document' and (type(self.offset) is not int or not 1 <= self.offset <= 999999999)):
            raise ValueError('DIVIDEND_EID_REQUEST_SCOPE')

    @property
    def path(self): return ('/fund/disclose/instance_show_pdf_id.do' if self.kind == 'document' else DETAIL_PATH)

    @property
    def query(self):
        return (urlencode({'instanceid': self.offset}) if self.kind == 'document' else
                urlencode({'fundId': catalog()['parents'][self.code]['eid_fund_id']}))

    @property
    def url(self): return 'https://' + HOST + self.path + '?' + self.query

    @property
    def digest(self): return sha256((self.path + '?' + self.query).encode()).hexdigest()


def parse_detail(body: bytes, *, parent: str, fund_id: str, observed_on: date) -> dict:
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
        navs, headers = [], None
        for node in section.walk():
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
                if day > observed_on or unit <= 0 or cumulative is not None and cumulative <= 0:
                    raise ValueError('DIVIDEND_DETAIL_NAV_RANGE')
                navs.append(dict(as_of_date=day.isoformat(), unit_nav=str(unit),
                                 cumulative_nav=str(cumulative) if cumulative is not None else None))
        rows[code] = dict(code=code, share_name=share_name, classification=query['classification'][0],
                          nav=max(navs, key=lambda value: value['as_of_date']) if navs else None)
    return dict(parent_code=parent, eid_fund_id=fund_id, fund_name=name,
                shares=[rows[code] for code in sorted(rows)])


def exact_navs(parent, body, *, observed_on):
    data = catalog()
    if parent not in data['parents']:
        raise ValueError('DIVIDEND_PARENT_SCOPE')
    identity = data['parents'][parent]
    result = parse_detail(body, parent=parent, fund_id=identity['eid_fund_id'], observed_on=observed_on)
    if result['fund_name'] != identity['fund_name']:
        raise ValueError('DIVIDEND_FUND_NAME_CHANGED')
    found = {row['code']: row for row in result['shares']}
    expected = {code: row for code, row in data['shares'].items() if row['parent_code'] == parent}
    if set(found) != set(expected):
        raise ValueError('DIVIDEND_SHARE_SET_CHANGED')
    output = {}
    for code, row in expected.items():
        actual = found[code]
        if (actual['share_name'], actual['classification']) != (row['share_name'], row['classification']):
            raise ValueError('DIVIDEND_SHARE_IDENTITY_CHANGED')
        if actual['nav'] is None:
            continue
        raw = actual['nav']
        nav = NAV(code, row['share_class'], 'CNY', date.fromisoformat(raw['as_of_date']),
                  Decimal(raw['unit_nav']), Decimal(raw['cumulative_nav']) if raw['cumulative_nav'] else None)
        nav.validate(observed_on)
        output[code] = nav
    return output
