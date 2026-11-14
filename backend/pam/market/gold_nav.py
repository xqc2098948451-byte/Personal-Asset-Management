"""Bounded official requests and exact CNY gold NAV contracts."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from .contracts import NAV
from .eid_transport import _HTML, detail_signature, HOST, DETAIL_PATH, NAV_PATH, FC_PATH, MAX_BYTES
from .funds import NAVContract, NAV_CONTRACTS
from .gold_catalog import catalog
from .registry import SourceSpec

VERSION = 'GOLD_OTC_EID_NAV_V1'
PARSER = 'GOLD_EID_DETAIL_NAV_V1'


def new_codes():
    return tuple(sorted(set(catalog()['shares']) - {'000307'}))


def held_contracts(owner_id):
    """Only genuine gold holdings enter new captures; original 000307 stays upstream."""
    from pam.accounts.models import Holding
    held=set(Holding.objects.filter(owner_id=owner_id,module='gold',archived_at=None)
             .values_list('fund__fund_code',flat=True))
    return tuple(resolve_contract(code) for code in sorted(held & set(new_codes())))


def resolve_contract(code):
    if code == '000307':
        return NAV_CONTRACTS[code]
    scope = catalog()
    if code not in scope['shares']:
        raise ValueError('GOLD_NAV_SHARE_SCOPE')
    row = scope['shares'][code]
    parent = row['parent_code']
    spec = SourceSpec('official-gold-nav-' + code, VERSION, HOST, (DETAIL_PATH,),
        ('text/html', 'text/plain'), MAX_BYTES, 'EID_PUBLIC_GOLD_20261107', 5.1,
        'fund-' + parent + '-disclosure-unknown', 'Asia/Shanghai')
    return NAVContract(code, row['share_class'], 'CNY', PARSER, spec,
        dict(parent_code=parent, eid_fund_id=scope['parents'][parent]['eid_fund_id'],
             classification=row['classification'], route=row['route'], scope_sha256=scope['scope_sha256']))


@dataclass(frozen=True)
class GoldEIDRequest:
    kind: str
    code: str
    start: date | None = None
    end: date | None = None
    offset: int = 0

    def __post_init__(self):
        scope = catalog()
        if self.kind not in ('detail', 'nav', 'summary', 'report', 'document') or self.code not in (
                scope['shares'] if self.kind == 'nav' else scope['parents']):
            raise ValueError('GOLD_EID_REQUEST_SCOPE')
        if self.kind in ('detail', 'report', 'document'):
            if (self.start is not None or self.end is not None or type(self.offset) is not int
                    or self.kind in ('detail', 'report') and self.offset != 0
                    or self.kind == 'document' and not 1 <= self.offset <= 999999999):
                raise ValueError('GOLD_EID_REQUEST_PARAMETERS')
        elif (type(self.start) is not date or type(self.end) is not date
                or not 0 <= (self.end - self.start).days <= (31 if self.kind == 'nav' else 366)
                or type(self.offset) is not int or not 0 <= self.offset <= 380 or self.offset % 20):
            raise ValueError('GOLD_EID_REQUEST_BOUND')

    @property
    def path(self):
        return {'detail': DETAIL_PATH, 'document': '/fund/disclose/instance_show_pdf_id.do',
                'nav': NAV_PATH, 'summary': FC_PATH, 'report': DETAIL_PATH}[self.kind]

    @property
    def query(self):
        if self.kind in ('detail', 'report'):
            return urlencode({'fundId': catalog()['parents'][self.code]['eid_fund_id']})
        if self.kind == 'document':
            return urlencode({'instanceid': self.offset})
        if self.kind == 'summary':
            from .eid_product_transport import ProductSummaryRequest
            return ProductSummaryRequest.query.fget(self)
        columns = ('fund', 'fund', 'fund', 'fund', 'valuationDate')
        values = [('sEcho', 1), ('iColumns', 5), ('sColumns', ''), ('iDisplayStart', self.offset), ('iDisplayLength', 20)]
        values += [('mDataProp_' + str(i), v) for i, v in enumerate(columns)]
        row = catalog()['shares'][self.code]
        values += [('fundType', 'all'), ('fundCompanyShortName', ''), ('fundCode', self.code), ('fundName', ''),
                   ('startDate', self.start.isoformat()), ('endDate', self.end.isoformat())]
        if row['classification'] is not None:
            values.append(('classification', row['classification']))
        return urlencode({'aoData': json.dumps([{'name': k, 'value': v} for k, v in values], ensure_ascii=False, separators=(',', ':'))})

    @property
    def url(self):
        return 'https://' + HOST + self.path + '?' + self.query

    @property
    def digest(self):
        return sha256((self.path + '?' + self.query).encode()).hexdigest()


def _section_nav(section, code, identity, observed_on):
    rows, headers = {}, None
    for node in section.walk():
        if node.tag != 'tr':
            continue
        cells = [c.text() for c in node.children if not isinstance(c, str) and c.tag in ('td', 'th')]
        if cells and cells[0] == '估值日期':
            if cells.count('单位净值') != 1 or cells.count('累计净值') != 1:
                raise ValueError('GOLD_NAV_LABELS')
            headers = cells
        elif cells and re.fullmatch(r'\d{4}-\d{2}-\d{2}', cells[0]):
            if headers is None or len(cells) != len(headers):
                raise ValueError('GOLD_NAV_COLUMNS')
            try:
                day = date.fromisoformat(cells[0])
                raw = cells[headers.index('单位净值')]
                cumulative = cells[headers.index('累计净值')]
                if not raw:
                    continue
                if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', raw):
                    raise ValueError('GOLD_NAV_NUMBER')
                nav = NAV(code, identity['share_class'], 'CNY', day, Decimal(raw), Decimal(cumulative) if cumulative else None)
                nav.validate(observed_on)
                if day < observed_on - timedelta(days=366):
                    raise ValueError('GOLD_NAV_STALE')
            except (InvalidOperation, ArithmeticError):
                raise ValueError('GOLD_NAV_NUMBER') from None
            if day in rows and rows[day] != nav:
                raise ValueError('GOLD_NAV_SAME_DAY_CONFLICT')
            rows[day] = nav
    return rows[max(rows)] if rows else None


def parse_detail(parent, body, *, observed_on, legacy_manager=False, nav_codes=None):
    scope = catalog()
    if parent not in scope['parents'] or type(body) is not bytes or not 0 < len(body) <= MAX_BYTES or type(observed_on) is not date:
        raise ValueError('GOLD_DETAIL_SCOPE')
    fields = detail_signature(body)['fields']
    if fields.get('sp_fundCode') != parent or not fields.get('sp_fundName') or not any(v in fields['sp_fundName'] for v in ('黄金', '上海金')):
        raise ValueError('GOLD_DETAIL_IDENTITY')
    expected = {code: row for code, row in scope['shares'].items() if row['parent_code'] == parent}
    found = {}
    for section in _HTML(body).root.walk():
        sid = section.attrs.get('id', '')
        if not re.fullmatch(r'isShowClassification[0-9]*', sid):
            continue
        links = [n for n in section.walk() if n.tag == 'a' and ('list_net_classification.do' in n.attrs.get('href', '') or 'list_net_daily.do' in n.attrs.get('href', ''))]
        if len(links) != 1:
            continue
        link = links[0]
        title = link.parent.parent.text()
        codes = re.findall(r'[（(]([0-9]{6})[)）]', title)
        if sid == 'isShowClassification' and parent == '160719':
            code, name = parent, fields['sp_fundName']
        elif len(codes) == 1:
            code = codes[0]
            name = title.split('(' + code + ')')[0].split('（' + code + '）')[0].removeprefix('净值日报').strip()
        else:
            continue  # Empty EID placeholder columns have no exact share code.
        if code not in expected:
            continue
        identity = expected[code]
        query = parse_qs(urlsplit(link.attrs['href']).query)
        wanted = {'reportType': ['FB040'], 'fundCode': [parent]}
        if identity['classification']:
            wanted['classification'] = [identity['classification']]
        if (query != wanted or code in found or identity['share_class'] != 'BASE' and not name.endswith(identity['share_class'])
                or any(v in name for v in ('美元', '港币', 'USD', 'HKD', '美钞', '美汇'))):
            raise ValueError('GOLD_SHARE_IDENTITY_CHANGED')
        nav = (_section_nav(section, code, identity, observed_on)
               if nav_codes is None or code in nav_codes else None)
        found[code] = dict(code=code, share_name=name, classification=identity['classification'], nav=nav)
    if set(found) != set(expected):
        raise ValueError('GOLD_SHARE_SET_CHANGED')
    from .fund_metadata_fields import manager_name
    return dict(parent_code=parent, eid_fund_id=scope['parents'][parent]['eid_fund_id'],
                fund_name=fields['sp_fundName'], manager_name=manager_name(body, legacy=legacy_manager), shares=list(found.values()))


def exact_navs(parent, body, *, observed_on, nav_codes=None):
    detail = parse_detail(parent, body, observed_on=observed_on, nav_codes=nav_codes)
    return {share['code']: share['nav'] for share in detail['shares'] if share['nav'] is not None}


def parse_nav(contract, body, *, observed_on):
    from .adapters.fund_nav import ParsedNAV
    if contract.code not in new_codes() or contract.digest != resolve_contract(contract.code).digest:
        raise ValueError('GOLD_NAV_CONTRACT')
    nav = exact_navs(contract.metadata['parent_code'], body, observed_on=observed_on,
                     nav_codes=(contract.code,)).get(contract.code)
    if nav is None:
        raise ValueError('GOLD_NAV_MISSING')
    return ParsedNAV(nav, 'EID exact CNY gold share NAV')
