"""Versioned exact-share expansion; legacy26 contracts are never rewritten."""
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from importlib.resources import files
import json
import re
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET

from .contracts import NAV, canonical
from .eid_transport import _HTML, HOST, DETAIL_PATH, NAV_PATH, MAX_BYTES
from .funds import NAVContract
from .registry import SourceSpec

VERSION = 'ALL-CONFIRMED-FUND-LIVE-v2'
PARSER_VERSION = 'EXACT_FUND_LIVE_NAV_V2'
_resource = json.loads(files('pam.market').joinpath('data/fund-live-nav-v2.json').read_bytes())
RESOURCE_SHA256 = '21f16f9395dad7413ef77ed9934e50aea1828961954f15108ef60c7544ba5b7c'
_MORGAN_NAMES = {
    '017642': '摩根标普500美钞', '017643': '摩根标普500美汇',
    '019174': '摩根纳斯达克100美元A', '019175': '摩根纳斯达克100美元C',
}


def _catalog():
    from .confirmed_funds import catalog, CATALOG_SHA256
    if (sha256(canonical(_resource).encode()).hexdigest() != RESOURCE_SHA256
            or _resource['schema_version'] != 2 or _resource['catalog_sha256'] != CATALOG_SHA256):
        raise ValueError('Live NAV catalog binding differs.')
    return catalog()


def resolve_live_nav_contract(code):
    from .confirmed_funds import confirmed_nav_codes, resolve_confirmed_nav_contract
    if code in confirmed_nav_codes():
        return resolve_confirmed_nav_contract(code)
    row = _catalog()['shares'].get(code)
    if row is None:
        raise ValueError('NAV code is outside the fixed all-share scope.')
    binding = _resource['bindings'].get(code)
    route = 'MORGAN_XML' if code in _MORGAN_NAMES else 'DETAIL_HTML' if binding else 'JSON_QUERY'
    if route == 'MORGAN_XML':
        host, path = 'www.cifm.com', '/images/week/net_value_week.xml'
        mimes, interval = ('text/xml', 'application/xml'), 30
    else:
        host, path = HOST, DETAIL_PATH if route == 'DETAIL_HTML' else NAV_PATH
        mimes, interval = ('application/json', 'text/html', 'text/plain'), 5.1
    paths = (path,) if route == 'MORGAN_XML' else (DETAIL_PATH, NAV_PATH)
    spec = SourceSpec('official-live-nav-' + code, VERSION, host, paths, mimes,
        MAX_BYTES, 'UDR006_OWNER_ALL79_FUND_LIVE_20261102', interval,
        'fund-' + code + '-disclosure-unknown', 'Asia/Shanghai')
    metadata = dict(code=code, share_class=row['share_class'], currency=row['currency'],
        unit=row['currency'] + '_PER_SHARE', parent_code=row['parent_code'],
        eid_fund_id=row['fund_id'], route=route, catalog_sha256=_resource['catalog_sha256'],
        identity_basis='FROZEN_EXACT_CODE_OFFICIAL_IDENTITY', calendar_status='NOT_ADMITTED')
    return NAVContract(code, row['share_class'], row['currency'], PARSER_VERSION, spec, metadata)


def nav_targets():
    from .confirmed_funds import confirmed_nav_codes
    codes = set(_catalog()['shares']) | set(confirmed_nav_codes())
    if len(codes) != 82:
        raise ValueError('Exact82 NAV scope required.')
    return tuple(resolve_live_nav_contract(c) for c in sorted(codes))


def _validate_name_currency(name, currency):
    if not isinstance(name, str) or not name.strip():
        raise ValueError('Exact source share name is missing.')
    usd = bool(re.search(r'美元|美钞|美汇|\bUSD\b', name, re.I))
    if (currency == 'CNY' and usd) or (currency == 'USD' and (not usd or '人民币' in name)):
        raise ValueError('Source share name and exact currency conflict.')


def parse_detail_bindings(parent, body):
    data = _catalog()
    if parent not in data['parents'] or type(body) is not bytes or len(body) > MAX_BYTES:
        raise ValueError('Exact bounded parent detail required.')
    tree = _HTML(body).root
    fields = [n.text() for n in tree.walk() if n.attrs.get('id') == 'sp_fundCode']
    if fields != [parent]:
        raise ValueError('Live detail parent identity differs.')
    output = {}
    for section in tree.walk():
        if re.fullmatch(r'isShowClassification[0-9]+', section.attrs.get('id', '')) is None:
            continue
        links = [n for n in section.walk() if n.tag == 'a'
                 and 'list_net_classification.do' in n.attrs.get('href', '')]
        if not links:
            continue
        if len(links) != 1:
            raise ValueError('Ambiguous NAV section history links.')
        link = links[0]; title = link.parent.parent.text()
        codes = re.findall(r'[\(（]([0-9]{6})[\)）]', title)
        if not codes:
            continue  # Official pages include empty class slots.
        if len(codes) != 1:
            raise ValueError('Ambiguous exact share title.')
        code = codes[0]
        if code not in data['shares']:
            continue
        row = data['shares'][code]
        if row['parent_code'] != parent or code in output:
            raise ValueError('Duplicate or cross-parent share section.')
        q = parse_qs(urlsplit(link.attrs['href']).query)
        if q.get('fundCode') != [parent] or len(q.get('classification', [])) != 1:
            raise ValueError('NAV history parent/classification mismatch.')
        classification = q['classification'][0]
        if re.fullmatch(r'2030-[0-9]{4}', classification) is None:
            raise ValueError('Unrecognized parent-local NAV classification.')
        _validate_name_currency(title, row['currency'])
        output[code] = dict(parent_code=parent, share_class=row['share_class'], currency=row['currency'],
            classification=classification, section=section.attrs['id'], title=title)
    return output


def _detail_values(contract, body, observed_on):
    parent = contract.metadata['parent_code']
    binding = parse_detail_bindings(parent, body).get(contract.code)
    if binding is None:
        raise ValueError('Exact-share labelled NAV section missing.')
    section = next(n for n in _HTML(body).root.walk() if n.attrs.get('id') == binding['section'])
    headers, result = None, []
    for node in section.walk():
        if node.tag != 'tr': continue
        cells = [c.text() for c in node.children if not isinstance(c, str) and c.tag in ('td', 'th')]
        if cells and cells[0] == '估值日期':
            if cells.count('单位净值') != 1 or cells.count('累计净值') != 1:
                raise ValueError('Official NAV table labels differ.')
            headers = cells
        elif cells and re.fullmatch(r'\d{4}-\d{2}-\d{2}', cells[0]):
            if headers is None or len(cells) != len(headers):
                raise ValueError('NAV date row lacks exact column labels.')
            result.append((cells[0], cells[headers.index('单位净值')], cells[headers.index('累计净值')]))
    return result


def parse_live_nav(contract, body, *, observed_on):
    from .adapters.fund_nav import ParsedNAV
    from .confirmed_funds import confirmed_nav_codes, parse_confirmed_nav
    expected = resolve_live_nav_contract(contract.code)
    if contract.digest != expected.digest or type(body) is not bytes or not body or len(body) > MAX_BYTES:
        raise ValueError('Exact immutable live NAV contract/body required.')
    if contract.code in confirmed_nav_codes():
        return parse_confirmed_nav(contract, body, observed_on=observed_on)
    rows = []
    try:
        route = contract.metadata['route']
        if route == 'MORGAN_XML':
            if b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
                raise ValueError('XML entities rejected.')
            for node in ET.fromstring(body).iter('Fund'):
                if node.get('FundCode') != contract.code: continue
                if (node.get('FundName'), node.get('FundType')) != (_MORGAN_NAMES[contract.code], 'QDII'):
                    raise ValueError('Exact manager share identity differs.')
                rows.append((node.attrib['FundDate'], node.attrib['NetValue'], node.attrib['TotalNetValue']))
        elif route == 'DETAIL_HTML' and not body.lstrip().startswith(b'{'):
            rows = _detail_values(contract, body, observed_on)
        else:
            data = json.loads(body)
            if type(data) is not dict or type(data.get('aaData')) is not list or len(data['aaData']) > 20:
                raise ValueError('Bounded exact-share NAV response required.')
            for row in data['aaData']:
                if type(row) is not dict or row.get('code') != contract.code:
                    raise ValueError('Exact requested NAV code differs.')
                if row.get('shareNetValue') in ('', None): continue
                if str(row.get('fund', {}).get('idStr')) != contract.metadata['eid_fund_id']:
                    raise ValueError('Exact NAV parent fund differs.')
                _validate_name_currency(row.get('shortName'), contract.currency)
                if re.fullmatch(r'2030-[0-9]{4}', str(row.get('classification', {}).get('code'))) is None:
                    raise ValueError('Explicit parent-local classification required.')
                rows.append((row['valuationDate'], row['shareNetValue'], row.get('totalNetValue')))
        by_day = {}
        for day, unit, cumulative in rows:
            if type(day) is not str or type(unit) is not str or cumulative is not None and type(cumulative) is not str:
                raise ValueError('Exact source decimal/date strings required.')
            nav = NAV(contract.code, contract.share_class, contract.currency, date.fromisoformat(day),
                Decimal(unit), Decimal(cumulative) if cumulative else None)
            nav.validate(observed_on)
            if nav.as_of_date < observed_on - timedelta(days=366):
                raise ValueError('NAV outside bounded one-year source history.')
            if nav.as_of_date in by_day and by_day[nav.as_of_date].payload() != nav.payload():
                raise ValueError('Conflicting same-date exact NAV.')
            by_day[nav.as_of_date] = nav
        if not by_day:
            raise ValueError('Exact share has no disclosed NAV.')
        return ParsedNAV(by_day[max(by_day)], route + ' exact code/date/unit/cumulative NAV')
    except (KeyError, TypeError, InvalidOperation, ET.ParseError) as exc:
        raise ValueError('Malformed exact live NAV response.') from exc
