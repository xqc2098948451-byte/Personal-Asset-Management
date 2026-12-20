"""Exact-share CNY operating fees for the A-share dividend fund catalogue."""

from datetime import date
from decimal import Decimal
import re
import unicodedata

from .dividend_live_nav import catalog
from .eid_fee_document import advisory_fee_scope, fee_payload, publication_date, validate_fee_document
from .eid_product_summaries import compact, comprehensive_fee, summary_identities as read_summary_identities

COMPREHENSIVE_V2 = 'DIVIDEND_COMPREHENSIVE_V2'
COMPREHENSIVE_PARSER_VERSION = 'DIVIDEND_COMPREHENSIVE_V3'
WRAPPED_SHARES_VERSION = 'DIVIDEND_COMPREHENSIVE_V4'
LAYOUT_TABLE_VERSION = 'DIVIDEND_COMPREHENSIVE_V5'
PAGE_BREAK_VERSION = 'DIVIDEND_COMPREHENSIVE_V6'
COMPREHENSIVE_PARSER_VERSIONS = (COMPREHENSIVE_V2, COMPREHENSIVE_PARSER_VERSION,
                                 WRAPPED_SHARES_VERSION, LAYOUT_TABLE_VERSION, PAGE_BREAK_VERSION)
ANNUAL_LABEL = '基金运作综合费率(年化)'
AMBIGUOUS_RATE = 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'
CATEGORY_LABEL = '基金运作综合费用测算明细的类别'


def _wrapped_share_identities(text, shares, *, allow_main_code=True):
    header = re.split(r'二\s*、', unicodedata.normalize('NFKC', text), maxsplit=1)[0]
    label = '下属基金份额类'
    if label not in header:
        return None
    rows = re.findall(r'(?m)^[ \t]*下属基金份额类[ \t]+([^\n]+?)[ \t]+下属基金份额类[ \t]+'
                      r'([0-9]{6})[ \t]*\r?\n[ \t]*别[ \t]+([^\n]+?)[ \t]+别代码[ \t]*\r?$', header)
    codes = [code for _, code, _ in rows]
    parent_label = r'基金主?代码' if allow_main_code else '基金代码'
    parents = re.findall(r'(?m)(?<!下属)(' + parent_label + r')[ \t]+([0-9]{6})[ \t]*\r?$', header)
    currencies = re.findall(r'交易币种(人民币|美元|港币|欧元)', compact(header))
    if (not 1 <= len(codes) <= 8 or len(set(codes)) != len(codes)
            or header.count(label) != len(rows) * 2 or len(parents) != 1 or currencies != ['人民币']
            or any(code not in shares or shares[code]['parent_code'] != parents[0][1]
                   or compact(start + end) != compact(shares[code]['share_name']) for start, code, end in rows)):
        raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
    version = LAYOUT_TABLE_VERSION if parents[0][0] == '基金主代码' else WRAPPED_SHARES_VERSION
    return [(code, 'CNY') for code in codes], version


def summary_identities(text, *, allow_wrapped=True):
    shares = catalog()['shares']
    try:
        return read_summary_identities(text, shares=shares)
    except ValueError as exc:
        if str(exc) != 'EID_SUMMARY_EXACT_SHARE_MISSING':
            raise
        if allow_wrapped:
            wrapped = _wrapped_share_identities(text, shares)
            if wrapped is not None:
                return wrapped[0]
        header = re.split(r'二\s*、', unicodedata.normalize('NFKC', text), maxsplit=1)[0]
        compact_header = compact(header)
        labels = r'(?:下属基金交易代码|下属基金代码|份额代码)'
        explicit = re.findall(labels + r'[^\S\n]*([0-9]{6})(?![0-9])', header)
        if explicit:
            codes = explicit
        else:
            classes = set(re.findall(r'\(([A-Z])类份额\)', compact_header.split('一、', 1)[0]))
            if len(classes) != 1 or re.search(labels, header):
                raise
            share_class = classes.pop()
            suffixed = re.findall(r'基金代码\s*([A-Z])[^\S\n]*([0-9]{6})(?![0-9])', header)
            codes = [code for letter, code in suffixed if letter == share_class]
            if not suffixed:
                codes = re.findall(r'(?<!下属)基金代码[^\S\n]*([0-9]{6})(?![0-9])', header)
            if len(codes) != 1 or codes[0] not in shares or shares[codes[0]]['share_class'] != share_class:
                raise
        if (re.search(labels + r'[0-9]{12}', compact_header)
                or not 1 <= len(codes) <= 8 or len(set(codes)) != len(codes)
                or any(code not in shares for code in codes)
                or len({shares[code]['parent_code'] for code in codes}) != 1
                or re.findall(r'交易币种(人民币|美元|港币|欧元)', compact_header) != ['人民币']):
            raise
        return [(code, 'CNY') for code in codes]


def title_share_code(title, parent, shares):
    """Only isolate a failed document when its official title names one share."""
    title = compact(title)
    explicit = set(re.findall(r'\(([A-Z])类份额\)基金产品资料概要', title))
    matched = {code for code, share in shares.items() if share['parent_code'] == parent
               and (share['share_class'] in explicit or '(' + compact(share['share_name']) + ')基金产品资料概要' in title)}
    return next(iter(matched)) if len(matched) == 1 else None


def _combined_fee_v2(code, text, identities, shares, *, wrapped=False):
    label = ANNUAL_LABEL
    section = compact(text).partition('基金运作综合费用测算')[2]
    section = re.split(r'四[、.]', section, maxsplit=1)[0]
    if label not in section:
        return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_DISCLOSED')
    names = {compact(shares[member]['share_name']): member for member, _ in identities}
    heading = re.compile(r'(' + '|'.join(map(re.escape, names)) + r'):?' + re.escape(label))
    matches = list(heading.finditer(section))
    unresolved = dict(comprehensive_rate=None, comprehensive_rate_reason=AMBIGUOUS_RATE)
    if len(matches) != len(names) or len(matches) != section.count(label) or len({m[1] for m in matches}) != len(names):
        return unresolved
    for match, end in zip(matches, [m.start() for m in matches[1:]] + [len(section)], strict=True):
        if names[match[1]] != code:
            continue
        block = section[match.end():end]
        if re.search(r'暂无[^。]{0,30}综合费率测算|暂未[^。]{0,40}综合费率测算', block):
            return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_MEASURED')
        cell = block.split('注', 1)[0]
        if wrapped and re.fullmatch(r'(?:持有期间)?[-−–—]', cell):
            return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_DISCLOSED')
        rates = re.findall(r'([-−]?[0-9]+(?:\.[0-9]+)?)%', cell)
        if len(rates) == 1 and not rates[0].startswith(('-', '−')) and Decimal(rates[0]) <= 100:
            return dict(comprehensive_rate=rates[0], comprehensive_rate_reason=None)
        return unresolved
    return unresolved


def _spaced(text):
    return r'\s*'.join(map(re.escape, text))


def _exact_share_rate(code, text, shares):
    """Recover a labelled table independently when its neighbours are ambiguous."""
    normalized = unicodedata.normalize('NFKC', text)
    section = re.split(_spaced('基金运作综合费用测算'), normalized, maxsplit=1)[-1]
    section = re.split(r'(?m)^\s*四\s*[、.]', section, maxsplit=1)[0]
    label = _spaced(ANNUAL_LABEL)
    name = _spaced(compact(shares[code]['share_name']))
    headings = list(re.finditer(r'(?m)^[^\S\n]*' + name + r'\s*:?\s*' + label, section))
    if len(headings) != 1:
        return None
    block = re.split(label, section[headings[0].end():], maxsplit=1)[0]
    if not block or re.search(r'暂无[^。]{0,30}综合费率测算|暂未[^。]{0,40}综合费率测算', compact(block)):
        return None
    table = re.split(r'(?m)^[^\S\n]*注\s*:', block, maxsplit=1)[0]
    rate = re.match(
        r'\s*(?:持\s*有\s*期\s*间[^\S\n]*)?'
        r'([0-9]+(?:\.[0-9]+)?)[^\S\n]*%[^\S\n]*(?:\n|$)',
        table,
    )
    if rate and table.count('%') == 1 and Decimal(rate[1]) <= 100:
        return rate[1]
    return None


def _layout_table_lines(text, *, single_share, page_breaks=False):
    normalized = unicodedata.normalize('NFKC', text).strip()
    measure = re.search(r'(?m)^[ \t]*(?:\(\s*三\s*\)\s*)?' + _spaced('基金运作综合费用测算')
                        + r'[ \t]*\r?$', normalized)
    if not measure:
        return None
    section = re.split(r'(?m)^[ \t]*四\s*[、.]', normalized[measure.end():], maxsplit=1)[0]
    labels = compact(section) if section.strip() else ''
    if labels in ('无', '无。'):
        return ['无']
    if ANNUAL_LABEL not in labels or (not single_share and '\f' not in section and CATEGORY_LABEL not in labels):
        return None

    pages = [[line.strip() for line in page.splitlines() if line.strip()] for page in section.split('\f')]
    title = compact(normalized.splitlines()[0])
    first_page = normalized[:measure.end()].count('\f') + 1
    page_count = normalized.count('\f') + 1
    for offset, following in enumerate(pages[1:]):
        previous = pages[offset]
        if following and '基金产品资料概要' in title and compact(following[0]) == title:
            following.pop(0)
            page_number = first_page + offset
            footers = {f'第{page_number}页,共{page_count}页'}
            if page_breaks:
                footers.add(f'第{page_number}页共{page_count}页')
            if previous and compact(previous[-1]) in footers | {str(page_number)}:
                last = compact(previous.pop())
                if page_breaks and previous:
                    other = footers if last == str(page_number) else {str(page_number)}
                    if compact(previous[-1]) in other:
                        previous.pop()

    return [line for page in pages for line in page]


def _layout_table_fee(code, text, identities, shares, *, page_breaks=False):
    """Bind annual fees and explicit non-disclosures to their printed table."""
    single_share = len(identities) == 1
    lines = _layout_table_lines(text, single_share=single_share, page_breaks=page_breaks)
    if lines is None:
        return None
    if lines == ['无']:
        return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_MEASURED')
    if single_share:
        labels = [i for i, line in enumerate(lines) if compact(line) == ANNUAL_LABEL]
        if len(labels) == 1:
            rows = lines[labels[0]+1:]
            if (rows and re.fullmatch(r'[-−–—](?:(?: {2,}|\t+)[-−–—])?', rows[0])
                    and (len(rows) == 1 or compact(rows[1]).startswith('注:'))):
                return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_DISCLOSED')
        return None
    names = {compact(shares[member]['share_name']): member for member, _ in identities}
    headings = [(i, names[name]) for i, line in enumerate(lines)
                if (name := compact(line).removesuffix(':')) in names]
    positions = [i for i, member in headings if member == code]
    unresolved = dict(comprehensive_rate=None, comprehensive_rate_reason=AMBIGUOUS_RATE)
    if len(positions) != 1:
        return unresolved
    start = positions[0] + 1
    end = next((i for i, _ in headings if i >= start), len(lines))
    block = lines[start:end]
    headers = {ANNUAL_LABEL, CATEGORY_LABEL + ANNUAL_LABEL}
    if len(block) < 2 or any(compact(line) in headers for line in block[1:]):
        return unresolved
    if re.search(r'暂无[^。]{0,30}综合费率测算|暂未[^。]{0,40}综合费率测算', compact(''.join(block))):
        return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_MEASURED')
    # A second data row is ambiguous. Reviewed notes begin immediately after the table.
    if len(block) > 2 and not compact(block[2]).startswith(('注:', '基金管理费率')):
        return unresolved
    if compact(block[0]) == ANNUAL_LABEL:
        cell = re.sub(r'^' + _spaced('持有期间') + r'\s*', '', block[1])
    else:
        columns = re.split(r' {2,}|\t+', block[0])
        data = re.split(r' {2,}|\t+', block[1])
        if ([compact(col) for col in columns if col.strip()] != [CATEGORY_LABEL, ANNUAL_LABEL]
                or len(data) != 2 or data[0] not in ('-', '−', '–', '—')):
            return unresolved
        cell = data[1]
    if re.fullmatch(r'[-−–—]', cell):
        return dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_DISCLOSED')
    rate = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)[ \t]*%', cell)
    if rate and Decimal(rate[1]) <= 100:
        return dict(comprehensive_rate=rate[1], comprehensive_rate_reason=None)
    return unresolved


def parse_fee(code, text, *, row, body_sha256, legacy=False, parser_version=None):
    """Bind the fee to the exact dividend share and its official PDF."""
    if parser_version is not None and (legacy or parser_version not in COMPREHENSIVE_PARSER_VERSIONS):
        raise ValueError('DIVIDEND_FEE_PARSER_VERSION')
    shares = catalog()['shares']
    source = validate_fee_document(code, row, body_sha256, shares=shares, prefix='DIVIDEND_FEE')
    version = None
    try:
        identities = read_summary_identities(text, shares=shares)
    except ValueError as exc:
        if legacy:
            raise
        wrapped = (_wrapped_share_identities(text, shares, allow_main_code=parser_version != WRAPPED_SHARES_VERSION)
                   if str(exc) == 'EID_SUMMARY_EXACT_SHARE_MISSING'
                   and parser_version in (None, WRAPPED_SHARES_VERSION, LAYOUT_TABLE_VERSION, PAGE_BREAK_VERSION)
                   else None)
        if wrapped is not None:
            identities, version = wrapped
        else:
            identities, version = summary_identities(text, allow_wrapped=False), COMPREHENSIVE_V2
    if (code, 'CNY') not in identities:
        raise ValueError('DIVIDEND_FEE_SHARE_CURRENCY')
    publication = publication_date(text)
    if date.fromisoformat(row['reportSendDate']).isoformat() != publication:
        raise ValueError('DIVIDEND_FEE_PUBLICATION_DATE')
    if legacy:
        comprehensive = comprehensive_fee(text, code=code, shares=shares)
    elif len(identities) == 1:
        comprehensive = comprehensive_fee(text)
    else:
        if any(member not in shares for member, _ in identities):
            advisory = advisory_fee_scope(text, row=row, shares=shares)
            if advisory is None:
                raise ValueError('DIVIDEND_FEE_DOCUMENT_IDENTITY')
            # The advisory name delimits its printed table. Its code remains
            # outside the catalogue and can never be published as a fee.
            shares = shares | {member: {'share_name': name} for member, name in advisory[1].items()}
        wrapped = version in (WRAPPED_SHARES_VERSION, LAYOUT_TABLE_VERSION)
        comprehensive = _combined_fee_v2(code, text, identities, shares, wrapped=wrapped)
        reason = comprehensive['comprehensive_rate_reason']
        if reason != 'EID_COMPREHENSIVE_NOT_DISCLOSED' and not wrapped:
            version = COMPREHENSIVE_V2
        if reason == AMBIGUOUS_RATE and parser_version != COMPREHENSIVE_V2:
            rate = _exact_share_rate(code, text, shares)
            if rate is not None:
                comprehensive = dict(comprehensive_rate=rate, comprehensive_rate_reason=None)
                if not wrapped:
                    version = COMPREHENSIVE_PARSER_VERSION
    if not legacy and parser_version in (None, LAYOUT_TABLE_VERSION, PAGE_BREAK_VERSION):
        layout = _layout_table_fee(code, text, identities, shares)
        if layout is not None and (layout['comprehensive_rate'], layout['comprehensive_rate_reason']) != (
                comprehensive['comprehensive_rate'], comprehensive['comprehensive_rate_reason']):
            comprehensive = layout
            version = LAYOUT_TABLE_VERSION
        if parser_version in (None, PAGE_BREAK_VERSION) and comprehensive['comprehensive_rate_reason'] == AMBIGUOUS_RATE:
            repaired = _layout_table_fee(code, text, identities, shares, page_breaks=True)
            if repaired is not None and repaired != layout:
                comprehensive = repaired
                version = PAGE_BREAK_VERSION
    payload = fee_payload(text, identities=identities, row=row, source=source, body_sha256=body_sha256,
                          publication=publication, comprehensive=comprehensive)
    if version is not None:
        payload['comprehensive_parser_version'] = version
    return payload
