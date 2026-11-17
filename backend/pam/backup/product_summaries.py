"""Re-derive financial summary fields from archived EID originals, offline."""
from hashlib import sha256
from datetime import date
from urllib.parse import parse_qs, urlsplit
import json

from .restore import RestoreInvalid


def _replay_supplement(snapshot, expected, evidence, prospectuses, read_body, texts):
    """Reproduce the saved zero clause from archive-local document and catalog."""
    from pam.market.eid_product_summaries import document_url
    from pam.market.fund_fee_supplement import parse_subscription
    from pam.market.fund_prospectus_pdf import extract_prospectus
    from pam.market.fund_return_contracts import catalog_data

    proof = snapshot.payload.get('subscription_evidence')
    if proof is None:
        return
    if (type(proof) is not dict or set(proof) != {'source_url', 'body_sha256', 'publication_date', 'title', 'method'}
            or proof['method'] != 'EXPLICIT_PROSPECTUS_ZERO_V1' or expected.get('subscription')):
        raise ValueError('PRODUCT_SUMMARY_SUPPLEMENT_METHOD')
    identity = parse_qs(urlsplit(proof['source_url']).query)['instanceid'][0]
    if proof['source_url'] != document_url(identity):
        raise ValueError('PRODUCT_SUMMARY_SUPPLEMENT_URL')
    parent = catalog_data()['shares'][snapshot.code]['parent_code']
    documents = [item for item in evidence if item.kind == 'document'
                 and item.body_id == proof['body_sha256']
                 and item.request_url.replace('https://', 'http://', 1) == proof['source_url']
                 and item.captured_at <= snapshot.observed_at]
    bound = any(item.captured_at <= snapshot.observed_at and code == parent
                and row['reportCode'] in ('FA010010', 'FA010030')
                and str(row['uploadInfoId']) == identity
                and row['reportSendDate'] == proof['publication_date']
                and row['reportName'] == proof['title']
                for item, code, rows in prospectuses for row in rows)
    if not documents or not bound or date.fromisoformat(proof['publication_date']) > date.fromisoformat(snapshot.payload['verified_on']):
        raise ValueError('PRODUCT_SUMMARY_SUPPLEMENT_ORIGINAL_MISSING')
    digest = proof['body_sha256']
    if digest not in texts:
        texts[digest] = extract_prospectus(read_body(digest))
    expected['subscription'] = [parse_subscription(snapshot.code, texts[digest], catalog_parent=parent)]
    expected['subscription_reason'] = None
    expected['subscription_evidence'] = dict(proof)


def validate_originals(objects,read_body):
    from pam.market.eid_product_summaries import parse_summary,catalog_page
    from pam.market.fund_announcements import extract_pdf
    texts={}; catalogs={}; prospectuses=[]; prospectus_texts={}
    evidence_rows = list(objects['market_fundproductsummaryevidence'].values())
    try:
        for evidence in evidence_rows:
            body=read_body(evidence.body_id)
            if sha256(body).hexdigest()!=evidence.body_id: raise ValueError('Original hash differs.')
            if evidence.kind!='catalog': continue
            query=parse_qs(urlsplit(evidence.request_url).query)
            values=json.loads(query['aoData'][0]); params={v['name']:v['value'] for v in values}
            report_type = params.get('reportType')
            if report_type not in ('FA010080', 'FA010'):
                raise ValueError('Not a product summary or prospectus catalog.')
            report_types = None if report_type == 'FA010080' else {'FA010010', 'FA010020', 'FA010030', 'FA010040'}
            total,rows=catalog_page(params['fundCode'],body,observed_on=date.fromisoformat(params['endUploadDate']),
                                   report_types=report_types)
            if report_type == 'FA010080':
                catalogs[evidence.body_id]=(total,rows)
            else:
                prospectuses.append((evidence, params['fundCode'], rows))
        for snapshot in objects['market_fundproductsummarysnapshot'].values():
            payload=snapshot.payload; evidence=snapshot.document
            if evidence.body_id not in texts: texts[evidence.body_id]=extract_pdf(read_body(evidence.body_id))
            hashes=payload.get('catalog_sha256s',[payload.get('catalog_sha256')])
            if not hashes or any(h not in catalogs for h in hashes): raise ValueError('Exact catalog original missing.')
            rows=[r for h in hashes for r in catalogs[h][1]]
            if len(rows)!=catalogs[hashes[0]][0] or len({r['uploadInfoId'] for r in rows})!=len(rows):
                raise ValueError('Catalog originals incomplete.')
            identity=parse_qs(urlsplit(evidence.request_url).query)['instanceid'][0]
            matching=[r for r in rows if str(r['uploadInfoId'])==identity]
            if len(matching)!=1 or matching[0]['reportSendDate']!=payload['publication_date'] or matching[0]['reportName']!=payload['title']:
                raise ValueError('Exact document catalog binding missing.')
            expected=parse_summary(snapshot.code,texts[evidence.body_id],row=matching[0],body_sha256=evidence.body_id)
            _replay_supplement(snapshot, expected, evidence_rows, prospectuses, read_body, prospectus_texts)
            if any(payload.get(key)!=value for key,value in expected.items()):
                raise ValueError('Parsed financial fields differ from original.')
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
        raise RestoreInvalid('MARKET_LATEST product summary original differs.') from exc
