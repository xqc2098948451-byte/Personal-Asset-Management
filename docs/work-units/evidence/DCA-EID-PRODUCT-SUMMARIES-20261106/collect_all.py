"""Reproducible bounded anonymous public EID evidence acquisition, 2026-11-06."""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from datetime import date, datetime, timezone, timedelta
from hashlib import sha256

import httpx

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pam.config.settings')
import django
django.setup()
from pam.market.confirmed_funds import catalog
from pam.market.fund_fee_contracts import fee_codes
from pam.market.eid_product_transport import ProductSummaryRequest
from pam.market.eid_product_summaries import catalog_page, summary_identities
from pam.market.fund_announcements import extract_pdf

OUT = Path(__file__).resolve().parent
CACHE = ROOT / '.superpowers' / 'eid-fee-source'
OBSERVED = date(2026, 11, 6)
START = OBSERVED - timedelta(days=366)
LOG = OUT / 'all-request-receipts.jsonl'
next_request = 0.


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def get(url, *, path, kind):
    global next_request
    if path.exists():
        return path.read_bytes()
    time.sleep(max(0., next_request - time.monotonic()))
    next_request = time.monotonic() + 5.1
    entry = dict(url=url, kind=kind, captured_at=datetime.now(timezone.utc).isoformat(), path=path.name)
    try:
        with httpx.Client(auth=None, cookies={}, trust_env=False, follow_redirects=False,
                          timeout=httpx.Timeout(30., connect=10.), limits=httpx.Limits(max_connections=1, max_keepalive_connections=0)) as client:
            with client.stream('GET', url, headers={'Accept': 'application/pdf, application/json'}) as response:
                entry.update(status=response.status_code, content_type=response.headers.get('content-type', ''))
                if response.is_redirect or response.status_code in (401,403,405,412,429) or response.status_code >= 500:
                    raise RuntimeError('EID_STOP_STATUS_' + str(response.status_code))
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > (16*1024*1024 if kind == 'document' else 2*1024*1024):
                        raise RuntimeError('EID_BODY_BOUND')
                body = bytes(body)
                if kind == 'document' and not body.startswith(b'%PDF-'):
                    raise RuntimeError('EID_DOCUMENT_NOT_PDF_STOP')
                if kind == 'catalog':
                    json.loads(body)
                entry.update(body_sha256=sha256(body).hexdigest(), bytes=len(body))
                path.write_bytes(body)
                return body
    except Exception as exc:
        entry['error'] = str(exc)
        raise
    finally:
        with LOG.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + '\n')


def text_for(path):
    target = path.with_suffix('.txt')
    if not target.exists():
        target.write_text(extract_pdf(path.read_bytes()), encoding='utf-8')
    return target.read_text(encoding='utf-8')


def main():
    parents = {}
    for code in fee_codes():
        parent = catalog()['shares'].get(code, {}).get('parent_code', code)
        parents.setdefault(parent, []).append(code)
    catalogs = {}
    for parent, codes in parents.items():
        rows, hashes, total = [], [], None
        for offset in range(0,400,20):
            path = OUT / (parent + '-catalog' + (('-' + str(offset)) if offset else '') + '.json')
            request = ProductSummaryRequest('summary', parent, START, OBSERVED, offset)
            raw = get(request.url.replace('https://','http://',1), path=path, kind='catalog')
            count, page = catalog_page(parent, raw, observed_on=OBSERVED)
            if total is not None and total != count:
                raise RuntimeError('EID_CATALOG_CHANGED')
            total = count
            hashes.append(sha256(raw).hexdigest())
            rows.extend(page)
            if len(rows) >= total:
                break
        if len(rows) != total or len(set(r['uploadInfoId'] for r in rows)) != total:
            raise RuntimeError('EID_INCOMPLETE_CATALOG_' + parent)
        catalogs[parent] = dict(codes=codes, rows=rows, catalog_hashes=hashes)
        print('catalog', parent, len(rows), codes, flush=True)
    save_json(OUT / 'all-catalogs.json', catalogs)

    result = {}
    for parent, info in catalogs.items():
        pending = set(info['codes'])
        selected = {}
        examined = []
        for row in sorted(info['rows'], key=lambda r:(r['reportSendDate'], r['uploadInfoId']), reverse=True):
            # Finish every same-day document so duplicate exact-share reports are visible.
            if not pending and row['reportSendDate'] < min(x['row']['reportSendDate'] for x in selected.values()):
                break
            if len(examined) >= 16:
                print('DOCUMENT_BUDGET', parent, flush=True)
                break
            ident = str(row['uploadInfoId'])
            path = OUT / (ident + '.pdf')
            if not path.exists() and (CACHE / path.name).exists():
                shutil.copyfile(CACHE / path.name, path)
            body = get('http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=' + ident,
                       path=path, kind='document')
            text = text_for(path)
            try:
                identities = summary_identities(text)
                identity = dict(shares=[dict(code=code,currency=currency) for code,currency in identities])
                for code,currency in identities:
                    if code in pending and currency == 'CNY':
                        selected[code] = dict(row=row, body_sha256=sha256(body).hexdigest(), path=path.name,
                                              catalog_hashes=info['catalog_hashes'])
                        pending.remove(code)
            except ValueError as exc:
                identity = dict(error=str(exc))
            examined.append(dict(row=row, body_sha256=sha256(body).hexdigest(), identity=identity))
            print('document', parent, ident, identity, 'pending', sorted(pending), flush=True)
        result[parent] = dict(codes=info['codes'], selected=selected, unresolved=sorted(pending), examined=examined)
        save_json(OUT / 'all-selection.json', result)
    print('DONE', sum(len(x['selected']) for x in result.values()), 'unresolved', sum(len(x['unresolved']) for x in result.values()), flush=True)


if __name__ == '__main__':
    main()
