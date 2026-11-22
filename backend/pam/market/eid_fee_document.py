"""EID fee-document primitives. Callers verify their own share identities."""

from datetime import date, timedelta
from decimal import Decimal
import json
import re

from .eid_product_summaries import _document_publication, compact, document_url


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
