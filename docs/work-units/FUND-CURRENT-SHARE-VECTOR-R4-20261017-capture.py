"""Bounded serial official-public research capture; no production integration."""
import argparse
import hashlib
import json
import time
import io
import logging
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

# Some old official PDFs contain invalid, unused xref entries. Preserve their raw
# bytes and extraction result; do not flood the console with repeated parser warnings.
logging.getLogger('pypdf').setLevel(logging.ERROR)

D = Path(__file__).resolve().parent
P = 'FUND-CURRENT-SHARE-VECTOR-R4-20261017'
E = D / 'evidence' / P
LOG = D / (P + '-request-manifest.jsonl')
ROOTS = {'eid.csrc.gov.cn','byfunds.com','gtfund.com'}

def now():
    return datetime.now(timezone.utc).isoformat()

def allowed(url):
    h = (urlsplit(url).hostname or '').lower()
    return urlsplit(url).scheme in ('https', 'http') and any(h == r or h.endswith('.' + r) for r in ROOTS)

def readlog():
    return [json.loads(x) for x in LOG.read_text('utf-8').splitlines()] if LOG.exists() else []

def source_failed(row):
    # A recorded, unfollowed public redirect is not a failed source request.
    status = row.get('HTTP_status')
    return status is None or status >= 400 or row.get('host_stop', False)

def capture(queue):
    E.mkdir(parents=True, exist_ok=True)
    old = readlog()
    done = {x['url'] for x in old}
    audit_path=D/(P+'-content-classification-audit.json')
    overrides=json.loads(audit_path.read_text('utf-8')) if audit_path.exists() else {}
    def actual_stop(x):
        audit=overrides.get(x['request_id'],{})
        return x.get('host_stop') and not (audit.get('classification')=='STATIC_JS_FALSE_POSITIVE' and
            audit.get('body_sha256')==x.get('body_sha256') and x.get('HTTP_status')==200)
    stopped = {x['source_host'] for x in old if actual_stop(x)}
    for item in queue:
        url = item['url']
        assert allowed(url), url
        host = urlsplit(url).hostname
        if url in done or host in stopped:
            continue
        assert len(old) < 48, 'FINITE_WORK_UNIT_REQUEST_BOUND'
        if old:
            elapsed = time.time() - datetime.fromisoformat(old[-1]['request_start']).timestamp()
            time.sleep(max(0, 5.2 - elapsed))
        method = item.get('method', 'GET')
        assert method in ('GET', 'POST')
        r = dict(item, request_id=f'V{len(old)+1:04d}', source_host=host, request_start=now(),
                 HTTP_status=None, retry=0, redirect=None, method=method, financial_login=False,
                 cookies_reused=False, host_stop=False)
        try:
            with httpx.Client(follow_redirects=False, trust_env=False, timeout=httpx.Timeout(22, connect=8)) as client:
                with client.stream(method, url, data=item.get('form'), headers={'Accept': 'text/html,application/pdf,application/json,*/*'}) as response:
                    r.update(HTTP_status=response.status_code, redirect=response.headers.get('location'),
                             response_headers=dict(response.headers))
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        assert len(body) <= 24*1024*1024, 'BODY_LIMIT'
            digest = hashlib.sha256(body).hexdigest()
            raw = E / (digest + '.body')
            raw.write_bytes(body)
            r.update(body_sha256=digest, raw_path=raw.relative_to(D).as_posix(), bytes=len(body))
            text = ''
            if body[:4] == b'%PDF':
                pages = [p.extract_text() or '' for p in PdfReader(io.BytesIO(body)).pages]
                text = '\n'.join(f'\n[PDF PAGE {i+1}]\n{p}' for i,p in enumerate(pages))
                r['pdf_pages'] = len(pages)
            elif b'html' in response.headers.get('content-type','').encode() or b'<html' in body[:2000].lower():
                soup = BeautifulSoup(bytes(body), 'html.parser')
                r['links'] = [{'text':a.get_text(' ',strip=True), 'url':urljoin(url,a['href'])}
                              for a in soup.select('a[href]') if allowed(urljoin(url,a['href']))]
                r['scripts'] = [urljoin(url,s['src']) for s in soup.select('script[src]') if allowed(urljoin(url,s['src']))]
                text = soup.get_text('\n',strip=True)
            else:
                try:
                    text = bytes(body).decode('utf-8')
                except UnicodeDecodeError:
                    text = bytes(body).decode('gb18030',errors='replace')
            txt = E / (digest + '.txt')
            txt.write_text(text, 'utf-8')
            r.update(text_path=txt.relative_to(D).as_posix(), text_sha256=hashlib.sha256(txt.read_bytes()).hexdigest())
            challenge = ('html' in response.headers.get('content-type','') or b'<html' in body[:2000].lower()) and any(x in text.lower() for x in ('acw_sc__v2','access denied','访问验证','访问过于频繁','请完成安全验证'))
            r['host_stop'] = response.status_code in (401,403,412,429) or challenge
            r['outcome'] = 'HTTP_OK_CONTENT_REQUIRES_REVIEW' if response.status_code == 200 and not challenge else 'UNRESOLVED_TRANSPORT_OR_CHALLENGE'
        except Exception as exc:
            r.update(outcome='UNRESOLVED_TECHNICAL_FAILURE', error_type=type(exc).__name__, error=str(exc)[:350])
        r['document_title'] = item.get('document_title', 'UNKNOWN')
        r['document_date'] = item.get('document_date', 'UNKNOWN')
        r['document_effective_date'] = item.get('document_effective_date', 'UNKNOWN_NOT_SUBSTITUTED_FROM_PUBLICATION')
        r['request_end'] = now()
        with LOG.open('a',encoding='utf-8') as out:
            out.write(json.dumps(r,ensure_ascii=False) + '\n')
        old.append(r)
        done.add(url)
        if r['host_stop']:
            stopped.add(host)
        print(json.dumps({k:r.get(k) for k in ('request_id','parents','role','HTTP_status','outcome','bytes')},ensure_ascii=False),flush=True)
        if host == 'eid.csrc.gov.cn':
            eid = [x for x in old if x['source_host'] == host]
            if len(eid) >= 3 and all(source_failed(x) for x in eid[-3:]):
                raise RuntimeError('THREE_CONSECUTIVE_EID_FAILURES_REASSESS_SOURCE')

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('queue', type=Path)
    args=parser.parse_args()
    capture(json.loads(args.queue.read_text('utf-8')))
