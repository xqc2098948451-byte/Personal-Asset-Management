"""Exact-share CNY operating fees from source-bound official product summaries.

Rates are display percent strings, not purchase eligibility or fee fractions.
Unreviewed tiered sales schedules remain in the legal excerpt rather than being
flattened into an invented executable rate.
"""
from datetime import date
from decimal import Decimal
import re

from .dividend_live_nav import catalog
from .eid_product_summaries import (compact, comprehensive_fee, document_url,
                                    summary_identities, _document_publication)


def normalized_percent(value):
    number = Decimal(value)
    if not number.is_finite() or not 0 <= number <= 100:
        raise ValueError('DIVIDEND_FEE_PERCENT')
    return format(number.normalize(), 'f') if number else '0'


def _publication(text):
    try:
        return _document_publication(text)['document_publication_date']
    except ValueError:
        # Reviewed Yinhua combined summary prints the explicit send field in
        # ISO format. Compilation dates and information cutoffs are not sends.
        header = compact(text).split('本概要', 1)[0]
        send = re.findall(r'送出日期:?([0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])', header)
        if header.count('送出日期') == 1 and len(send) == 1:
            return date.fromisoformat(send[0]).isoformat()
        raise


def _components(text, *, identities):
    # A combined PDF can have one operating column per class. Without a reviewed
    # class/column association no one value is safe to attribute to this share.
    if len(identities) != 1:
        return {}
    value = compact(text)
    if value.count('基金运作相关费用') != 1:
        return {}
    table = value.split('基金运作相关费用', 1)[1]
    table = re.split(r'注|基金运作综合费用测算|四[、.]', table, maxsplit=1)[0]
    labels = {'管理费': 'management_fee', '托管费': 'custody_fee',
              '销售服务费': 'sales_service_fee'}
    result = {}
    # Match an explicit, single numeric percentage immediately following a fee
    # label and the printed rate basis; notes, ranges and another class fail shut.
    for label, field in labels.items():
        if table.count(label) != 1:
            continue
        cell = table.split(label, 1)[1]
        cell = re.split(r'管理费|托管费|销售服务费|审计费|信息披露费|其他费用', cell, maxsplit=1)[0]
        match = re.match(r'(?:年费率|费率)?[:：]?([0-9]+(?:\.[0-9]+)?)%(?![-~～至—0-9])', cell)
        if match and len(re.findall(r'[-−]?[0-9]+(?:\.[0-9]+)?%', cell)) == 1:
            result[field] = normalized_percent(match[1])
    return result


def parse_fee(code, text, *, row, body_sha256, shares=None):
    """Bind one admitted exact-share fee payload to its PDF and catalogue row."""
    identity_scope = shares
    shares = catalog()['shares'] if shares is None else shares
    if (code not in shares or type(row) is not dict or row.get('fundCode') != shares[code]['parent_code']
            or type(body_sha256) is not str or re.fullmatch(r'[0-9a-f]{64}', body_sha256) is None
            or type(row.get('uploadInfoId')) is not int
            or type(row.get('reportName')) is not str or '产品资料概要' not in row['reportName']):
        raise ValueError('DIVIDEND_FEE_SOURCE_IDENTITY')
    if row.get('reportCode', 'FA010080') != 'FA010080' or row.get('tableName', 'PDF') != 'PDF':
        raise ValueError('DIVIDEND_FEE_SOURCE_TYPE')
    source = document_url(str(row['uploadInfoId']))
    identities = summary_identities(text, shares=identity_scope)
    if (code, 'CNY') not in identities:
        raise ValueError('DIVIDEND_FEE_SHARE_CURRENCY')
    publication = _publication(text)
    if date.fromisoformat(row['reportSendDate']).isoformat() != publication:
        raise ValueError('DIVIDEND_FEE_PUBLICATION_DATE')
    comprehensive = comprehensive_fee(text, code=code, shares=identity_scope)
    fee_start = re.search(r'基金\s*销售\s*相关\s*费用', text)
    operating_start = re.search(r'基金\s*运作\s*相关\s*费用', text)
    start = fee_start or operating_start
    excerpt = (re.split(r'四\s*[、.]', text[start.start():], maxsplit=1)[0][:20000]
               if start else None)
    kept = {key: row[key] for key in ('fundCode', 'uploadInfoId', 'reportSendDate', 'reportName')}
    kept.update({key: row[key] for key in ('reportCode', 'tableName') if key in row})
    result = dict(comprehensive_rate=(normalized_percent(comprehensive['comprehensive_rate'])
                                     if comprehensive['comprehensive_rate'] is not None else None),
                  reason=comprehensive['comprehensive_rate_reason'], publication_date=publication,
                  document_url=source, document_sha256=body_sha256, legal_fee_excerpt=excerpt,
                  catalog_row=kept)
    result.update(_components(text, identities=identities))
    return result
