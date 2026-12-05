"""Serial, guard-bound latest exact-share summary acquisition.

This returns evidence to its caller. It does not publish account data, switch a
live job, write production configuration, or use alternate official hosts.
"""
from datetime import timedelta
from hashlib import sha256

from .eid_product_transport import ProductSummaryRequest
from .eid_product_summaries import catalog_page, catalog_summary_identities, parse_summary
from .fund_announcements import extract_pdf


def collect_product_summary(code, *, client, guard, observed_on, extract=None):
    from .confirmed_funds import catalog
    from .fund_fee_contracts import fee_codes
    if code not in fee_codes() or not callable(guard):
        raise ValueError('EID_SUMMARY_SCOPE')
    if extract is None:
        extract = getattr(client, 'extract_summary_text', extract_pdf)
    shares = catalog()['shares']
    parent = shares.get(code, {}).get('parent_code', code)
    rows, evidence, total = [], [], None
    for offset in range(0,400,20):
        guard()
        request = ProductSummaryRequest('summary',parent,observed_on-timedelta(days=366),observed_on,offset)
        response = client.get(request,guard=guard)
        count, page = catalog_page(parent,response.body,observed_on=observed_on)
        evidence.append(dict(kind='catalog',request_url=response.url,body=response.body,captured_at=response.fetched_at))
        if total is not None and count != total or not page and offset < count:
            raise ValueError('EID_SUMMARY_CATALOG_CHANGED_OR_INCOMPLETE')
        total = count; rows.extend(page)
        if len(rows) >= total: break
    if len(rows) != total or len({r['uploadInfoId'] for r in rows}) != total:
        raise ValueError('EID_SUMMARY_CATALOG_INCOMPLETE')
    matches = []; selected_date = None
    for row in sorted(rows,key=lambda r:(r['reportSendDate'],r['uploadInfoId']),reverse=True):
        if selected_date is not None and row['reportSendDate'] < selected_date: break
        if sum(e['kind']=='document' for e in evidence) >= 16:
            raise ValueError('EID_SUMMARY_DOCUMENT_BUDGET')
        guard(); request = ProductSummaryRequest('document',parent,offset=row['uploadInfoId'])
        response = client.get(request,guard=guard)
        evidence.append(dict(kind='document',request_url=response.url,body=response.body,captured_at=response.fetched_at))
        cached=getattr(client,'cached_summary',lambda *_:None)(code,row,response.body)
        if cached is not None:
            parsed=cached
            selected_date=row['reportSendDate']
            parsed['verified_on']=observed_on.isoformat()
            parsed['catalog_sha256s']=[sha256(item['body']).hexdigest()for item in evidence if item['kind']=='catalog']
            parsed['catalog_sha256']=parsed['catalog_sha256s'][0]
            parsed['captured_at']=response.fetched_at.isoformat()
            matches.append(parsed)
            continue
        text = extract(response.body)
        # An unreadable newer document cannot be silently skipped in favour of
        # an older fee. Exclude verified advisory-only PDFs and other shares/currencies.
        if (code, 'CNY') not in catalog_summary_identities(text, row=row, shares=shares):
            continue
        selected_date = row['reportSendDate']
        parsed = parse_summary(code,text,row=row,body_sha256=sha256(response.body).hexdigest())
        parsed['verified_on'] = observed_on.isoformat()
        parsed['catalog_sha256s'] = [sha256(item['body']).hexdigest() for item in evidence if item['kind'] == 'catalog']
        parsed['catalog_sha256'] = parsed['catalog_sha256s'][0]
        parsed['captured_at'] = response.fetched_at.isoformat()
        matches.append(parsed)
    if len(matches) != 1:
        raise ValueError('EID_SUMMARY_MISSING_OR_AMBIGUOUS')
    from .fund_fee_supplement import supplement,REVISION
    value=matches[0]
    # Supplement only a missing subscription clause; the main summary remains
    # the source of its comprehensive operating rate.
    value=supplement(value,client=client,guard=guard,observed_on=observed_on)
    value['parser_revision']=REVISION
    return value, evidence
