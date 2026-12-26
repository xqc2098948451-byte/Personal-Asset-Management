"""EID fee-document primitives. Callers verify their own share identities."""

from datetime import date, timedelta
from decimal import Decimal
import json
import re

from .eid_product_summaries import _document_publication, compact, document_url, summary_identities


def catalog_page(parent, body, *, checked_on, report_type='FA010080', full_history=False):
    if report_type not in ('FA010080', 'FA010070'):
        raise ValueError('EID_FEE_CATALOG_TYPE')
    if type(body) is not bytes or not 0 < len(body) <= 2 * 1024 * 1024:
        raise ValueError('EID_FEE_CATALOG_BOUND')
    payload = json.loads(body)
    total, rows = payload.get('iTotalRecords'), payload.get('aaData')
    if type(total) is not int or not 0 <= total <= 400 or type(rows) is not list or len(rows) > 20:
        raise ValueError('EID_FEE_CATALOG_SHAPE')
    seen = set()
    for row in rows:
        if (type(row) is not dict or row.get('fundCode') != parent
                or row.get('reportCode') != report_type or row.get('tableName') != 'PDF'
                or type(row.get('reportName')) is not str or '产品资料概要' not in row['reportName']
                or type(row.get('uploadInfoId')) is not int):
            raise ValueError('EID_FEE_CATALOG_IDENTITY')
        document_url(str(row['uploadInfoId']))
        published = date.fromisoformat(row['reportSendDate'])
        floor = date(1970, 1, 1) if full_history else checked_on - timedelta(days=366)
        if (published > checked_on or published < floor
                or row['uploadInfoId'] in seen):
            raise ValueError('EID_FEE_CATALOG_DATE_OR_DUPLICATE')
        seen.add(row['uploadInfoId'])
    return total, rows


def publication_date(text):
    try:
        return _document_publication(text)['document_publication_date']
    except ValueError:
        # An explicitly labelled ISO send date is distinct from compilation and cutoff dates.
        header = compact(text).split('本概要', 1)[0]
        send = re.findall(r'送出日期:?([0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])', header)
        if header.count('送出日期') == 1 and len(send) == 1:
            return date.fromisoformat(send[0]).isoformat()
        raise


# PDF table extraction can emit the second line of the name after the code.
# Only move reviewed name endings, never arbitrary text from the next field.
_NAME_TAIL = (
    r'(?P<tail>(?:数|指数)?(?:发起式?)?\(QDII(?:-LOF)?(?:-FOF)?\)'
    r'|略ETF发起式联接|动100指数发起式|100ETF联接|低波动ETF联接|ETF联接发起式'
    r'|利低波动指数|发起式联接|ETF联接|起式联接|式联接|发起式|数发起|联接|基金|指数|接)')
_NEXT_FIELD = r'(?=基金简称[A-Z]|基金管理人|基金托管人|基金合同生效日|运作方式|交易币种|下属基金|份额简称|$)'
_WRAPPED_PARENT = re.compile(
    r'(?<!下属)基金简称(?P<name>(?:(?!简称|代码).){1,150}?)基金代码(?P<code>[0-9]{6})'
    + _NAME_TAIL + _NEXT_FIELD)
_WRAPPED_T = re.compile(
    r'(?P<label>下属基金简称|份额简称|基金简称T)'
    r'(?P<name>(?:(?!简称|代码).){1,150}?)'
    r'(?P<field>下属基金(?:交易)?代码|份额代码|基金代码T)(?P<code>[0-9]{6})'
    + '(?:' + _NAME_TAIL + r'|(?<=基金代码T[0-9]{6}))T' + _NEXT_FIELD)
_WRAPPED_SIBLING = re.compile(
    r'(?P<label>下属基金|份额)简称(?P<name>(?:(?!简称|代码).){1,150}?)'
    r'(?P<field>(?P=label)(?:交易)?代码)(?P<code>[0-9]{6})'
    + _NAME_TAIL + r'(?P<kind>[ACDEFIY])' + _NEXT_FIELD)


def _unwrap_sibling(match, shares):
    if shares.get(match['code'], {}).get('share_class') != match['kind']:
        raise ValueError('EID_FEE_ADVISORY_IDENTITY')
    return match.expand(r'\g<label>简称\g<name>\g<tail>\g<kind>\g<field>\g<code>')


def _standalone_advisory(header, row, shares):
    title = header.split('编制日期', 1)[0]
    marker = r'\(T(?:类?份额)?\)|T类?份额'
    family = re.match(rf'(.{{1,200}}?)(?:{marker})基金产品资料概要', title)
    if not family or re.search(r'下属基金(?:交易)?代码|份额代码|基金代码[A-Z]', header):
        return None
    parent = row['fundCode']
    codes = re.findall(r'[0-9]{6,}', header)
    if (len(codes) != 1 or len(codes[0]) != 6 or header.count('基金代码') != 1
            or not row.get('reportName')
            or not re.match(re.escape(family[1]) + rf'(?:{marker})基金产品资料概要', compact(row['reportName']))):
        raise ValueError('EID_FEE_ADVISORY_IDENTITY')
    # The first line can also precede 基金简称. Reassemble only this table row.
    code = codes[0]
    cell = re.search(r'一、产品概况([^:()]{0,60}?)基金简称([^:()]{1,60}?)基金代码'
                     + code + r'([\u4e00-\u9fff]{1,12}?)T(?![A-Za-z])', header)
    if cell:
        stem = ''.join(cell.groups())
        if any(share.get('parent_code') == parent and share.get('share_class')
               and share.get('share_name') == stem + share['share_class'] for share in shares.values()):
            return code, stem + 'T'
    raise ValueError('EID_FEE_ADVISORY_IDENTITY')


def advisory_fee_scope(text, *, row, shares):
    """Return admitted identities and printed T-share names for a recognized advisory PDF."""
    header = compact(text).split('二、', 1)[0]
    header, wrapped = _WRAPPED_T.subn(r'\g<label>\g<name>\g<tail>T\g<field>\g<code>', header)
    if wrapped:
        header = _WRAPPED_SIBLING.sub(lambda m: _unwrap_sibling(m, shares), header)
        # The parent row can wrap independently, including a numeric index suffix.
        header = _WRAPPED_PARENT.sub(r'基金简称\g<name>\g<tail>基金代码\g<code>', header)
        for title in (header.split('基金产品资料概要', 1)[0], row.get('reportName', '')):
            if title and re.search(r'\([ACDEFIY](?:类?份额)?\)', compact(title)):
                raise ValueError('EID_FEE_ADVISORY_IDENTITY')
    standalone = _standalone_advisory(header, row, shares)
    explicit = re.findall(
        r'(下属基金|份额)简称'
        r'((?:(?!(?:下属基金|份额)简称|(?:下属基金(?:交易)?|份额)代码).){1,150}?(?<![A-Za-z])T(?:人民币)?)'
        r'\1(?:交易)?代码([0-9]{6})(?![0-9])', header)
    suffixed = re.findall(r'基金简称T(.{1,150}?(?<![A-Za-z])T)基金代码T([0-9]{6})(?![0-9])', header)
    advisory = [(code, name) for _, name, code in explicit] + [(code, name) for name, code in suffixed]
    if standalone:
        advisory.append(standalone)
    if not advisory:
        if wrapped:
            raise ValueError('EID_FEE_ADVISORY_IDENTITY')
        return None

    parent = row['fundCode']
    code, name = advisory[0]
    if (len(advisory) != 1 or code in shares or code == parent or '基金产品资料概要' not in header
            or re.findall(r'(?<!下属)基金代码([0-9]{6})(?![0-9])', header) != [code if standalone else parent]
            or header.count('交易币种') != 1
            or re.findall(r'交易币种(人民币|美元|港币|欧元)', header) != ['人民币']
            or publication_date(text) != row['reportSendDate']):
        raise ValueError('EID_FEE_ADVISORY_IDENTITY')
    if wrapped:
        fields = re.findall(r'下属基金(?:交易)?代码|份额代码|基金代码T', header)
        non_dates = re.sub(r'[0-9]{4}[-/.][0-9]{2}[-/.][0-9]{2}', ' ', header)
        if len(re.findall(r'[0-9]{6,}', non_dates)) != 1 + len(fields):
            raise ValueError('EID_FEE_ADVISORY_IDENTITY')
    if standalone:
        return [], {code: name}
    if suffixed:
        if (re.search(r'下属基金(?:交易)?代码|份额代码', header)
                or re.findall(r'基金代码[A-Z]([0-9]{6})(?![0-9])', header) != [code]):
            raise ValueError('EID_FEE_ADVISORY_IDENTITY')
        return [], {code: name}

    identities = summary_identities(header)
    admitted = [(member, currency) for member, currency in identities if member != code]
    if ((code, 'CNY') not in identities
            or re.search(r'基金代码[A-Z]', header)
            or len(re.findall(r'下属基金(?:交易)?代码|份额代码', header)) != len(identities)
            or any(shares.get(member, {}).get('parent_code') != parent for member, _ in admitted)):
        raise ValueError('EID_FEE_ADVISORY_IDENTITY')
    return admitted, {code: name}


def validate_fee_document(code, row, body_sha256, *, shares, prefix):
    if (code not in shares or type(row) is not dict or row.get('fundCode') != shares[code]['parent_code']
            or type(body_sha256) is not str or re.fullmatch(r'[0-9a-f]{64}', body_sha256) is None
            or type(row.get('uploadInfoId')) is not int
            or type(row.get('reportName')) is not str or '产品资料概要' not in row['reportName']):
        raise ValueError(prefix + '_SOURCE_IDENTITY')
    types = ('FA010080', 'FA010070') if prefix == 'DIVIDEND_FEE' else ('FA010080',)
    if row.get('reportCode', 'FA010080') not in types or row.get('tableName', 'PDF') != 'PDF':
        raise ValueError(prefix + '_SOURCE_TYPE')
    return document_url(str(row['uploadInfoId']))


def _normalized_percent(value):
    number = Decimal(value)
    if not number.is_finite() or not 0 <= number <= 100:
        raise ValueError('EID_FEE_PERCENT')
    return format(number.normalize(), 'f') if number else '0'


def _components(text, *, identities):
    # A combined PDF needs a reviewed class-to-column mapping before attributing components.
    if len(identities) != 1:
        return {}
    value = compact(text)
    if value.count('基金运作相关费用') != 1:
        return {}
    table = value.split('基金运作相关费用', 1)[1]
    table = re.split(r'注|基金运作综合费用测算|四[、.]', table, maxsplit=1)[0]
    labels = {'管理费': 'management_fee', '托管费': 'custody_fee', '销售服务费': 'sales_service_fee'}
    result = {}
    for label, field in labels.items():
        if table.count(label) != 1:
            continue
        cell = table.split(label, 1)[1]
        cell = re.split(r'管理费|托管费|销售服务费|审计费|信息披露费|其他费用', cell, maxsplit=1)[0]
        match = re.match(r'(?:年费率|费率)?[:：]?([0-9]+(?:\.[0-9]+)?)%(?![-~～至—0-9])', cell)
        if match and len(re.findall(r'[-−]?[0-9]+(?:\.[0-9]+)?%', cell)) == 1:
            result[field] = _normalized_percent(match[1])
    return result


def fee_payload(text, *, identities, row, source, body_sha256, publication, comprehensive):
    fee_start = re.search(r'基金\s*销售\s*相关\s*费用', text)
    operating_start = re.search(r'基金\s*运作\s*相关\s*费用', text)
    start = fee_start or operating_start
    excerpt = (re.split(r'四\s*[、.]', text[start.start():], maxsplit=1)[0][:20000] if start else None)
    kept = {key: row[key] for key in ('fundCode', 'uploadInfoId', 'reportSendDate', 'reportName')}
    kept.update({key: row[key] for key in ('reportCode', 'tableName') if key in row})
    rate = comprehensive['comprehensive_rate']
    result = dict(comprehensive_rate=_normalized_percent(rate) if rate is not None else None,
                  reason=comprehensive['comprehensive_rate_reason'], publication_date=publication,
                  document_url=source, document_sha256=body_sha256, legal_fee_excerpt=excerpt, catalog_row=kept)
    result.update(_components(text, identities=identities))
    return result
