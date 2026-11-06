"""Re-derive financial summary fields from archived EID originals, offline."""
from hashlib import sha256
from datetime import date
from urllib.parse import parse_qs, urlsplit
import json

from .restore import RestoreInvalid


def validate_originals(objects,read_body):
    from pam.market.eid_product_summaries import parse_summary,catalog_page
    from pam.market.fund_announcements import extract_pdf
    texts={}; catalogs={}
    try:
        for evidence in objects['market_fundproductsummaryevidence'].values():
            body=read_body(evidence.body_id)
            if sha256(body).hexdigest()!=evidence.body_id: raise ValueError('Original hash differs.')
            if evidence.kind!='catalog': continue
            query=parse_qs(urlsplit(evidence.request_url).query)
            values=json.loads(query['aoData'][0]); params={v['name']:v['value'] for v in values}
            if params.get('reportType')!='FA010080': raise ValueError('Not a product summary catalog.')
            total,rows=catalog_page(params['fundCode'],body,observed_on=date.fromisoformat(params['endUploadDate']))
            catalogs[evidence.body_id]=(total,rows)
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
            if any(payload.get(key)!=value for key,value in expected.items()):
                raise ValueError('Parsed financial fields differ from original.')
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
        raise RestoreInvalid('MARKET_LATEST product summary original differs.') from exc
