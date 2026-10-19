"""Research-only public evidence collector. Never imported by production.

Usage: inventory | get URL PURPOSE PROVENANCE | post URL FORM_JSON PURPOSE PROVENANCE
All EID traffic in this work unit goes through this serial, persistent requester.
"""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import hashlib, json, sys, time
import requests

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs/work-units'
PREFIX = 'FUND-EID-NAV-VALIDATION-20261018'
EVID = DOCS / 'evidence' / PREFIX
MANIFEST = DOCS / (PREFIX + '-request-manifest.jsonl')
INDEX = EVID / 'local-cache-index.json'
HOST = 'eid.csrc.gov.cn'

def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def norm(url):
    p = urlsplit(url)
    assert p.hostname == HOST and p.scheme in ('http', 'https') and p.port in (None, 80, 443)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path, urlencode(sorted(parse_qsl(p.query, keep_blank_values=True))), ''))
def readlines(p):
    return [json.loads(x) for x in p.read_text('utf-8-sig').splitlines() if x.strip()] if p.exists() else []
def append(row):
    with MANIFEST.open('a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
def inventory():
    """Local IO only. Store compact pointers, retain full receipts only when reused."""
    found = []
    for root in Path(r'D:\Asset Manage').iterdir():
        if not root.is_dir() or 'evidence' not in root.name or root.name.startswith(('PAM-', 'Personal-')): continue
        for p in root.rglob('*.json*'):
            if not any(k in p.name.lower() for k in ('receipt', 'manifest', 'request', 'capture', 'result')): continue
            if p.stat().st_size > 30000000: continue
            try:
                data = readlines(p) if p.suffix == '.jsonl' else json.loads(p.read_text('utf-8-sig'))
            except (ValueError, UnicodeError, OSError): continue
            def visit(v):
                if isinstance(v, list):
                    for z in v: visit(z)
                elif isinstance(v, dict):
                    u = v.get('url', v.get('query_url', v.get('source_url', '')))
                    path = v.get('path', v.get('raw_path', v.get('raw_response_path', v.get('body_path'))))
                    if isinstance(u, str) and isinstance(path, str) and Path(path).is_file():
                        if HOST in u or any(h in u for h in ('nffund.com/nfwebApi/fund/historyNewValue', 'cifm.com/images/week/net_value_week.xml')):
                            found.append(dict(url=u, raw_path=path, receipt_file=str(p), record=v))
                    else:
                        for z in v.values():
                            if isinstance(z, (dict, list)): visit(z)
            visit(data)
    EVID.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(found, ensure_ascii=False, separators=(',', ':')), 'utf-8')
    print(json.dumps({'cache_records': len(found), 'index': str(INDEX)}))

def capture(url, purpose, provenance, method='GET', form=None):
    normalized = norm(url)
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / 'raw').mkdir(exist_ok=True)
    old = readlines(MANIFEST)
    existing = [x for x in old if x['normalized_url'] == normalized and x['method'] == method and x.get('form') == form]
    if existing:
        x = existing[-1]
        # A saved denial/failure is a terminal outcome too; no mechanical re-request.
        print(json.dumps({'request_id': x['request_id'], 'status': x['http_status'], 'raw_path': x['raw_path'], 'existing': True}))
        return x
    if method == 'GET' and INDEX.exists():
        candidates = [x for x in json.loads(INDEX.read_text('utf-8')) if x['url'] == url and x['record'].get('method', 'GET').upper() == 'GET']
        for x in reversed(candidates):
            r = x['record']; b = Path(x['raw_path']).read_bytes()
            expected = r.get('sha256', r.get('body_sha256', r.get('raw_response_sha256')))
            if expected != sha(b) or r.get('status', r.get('http_status')) != 200: continue
            path = EVID / 'raw' / (sha(b) + '.body')
            if not path.exists(): path.write_bytes(b)
            rid = 'R%04d' % (len(old) + 1)
            row = dict(request_id=rid, network_request=False, origin='REUSED_VERIFIED_RAW',
                started_at=r.get('started_at', r.get('started_at_utc', r.get('start_utc'))),
                finished_at=r.get('finished_at', r.get('completed_at', r.get('ended_at_utc', r.get('end_utc')))),
                url=url, normalized_url=normalized, method=method, form=form, http_status=200,
                redirect_count=0, retry_count=r.get('retry_count', 0), content_type=r.get('content_type', r.get('response_headers', {}).get('content-type')),
                body_sha256=sha(b), raw_path=str(path.relative_to(ROOT)).replace('\\', '/'),
                purpose=purpose, provenance=provenance, inherited_receipt_file=x['receipt_file'],
                inherited_receipt=r, inherited_receipt_file_sha256=sha(Path(x['receipt_file']).read_bytes()),
                reused_at=now(), missing_inherited_metadata='null fields were not retained in original receipt; not reconstructed')
            append(row)
            print(json.dumps({'request_id': rid, 'status': 200, 'origin': row['origin'], 'raw_path': row['raw_path']}))
            return row
    for prior in old:
        if prior['network_request'] and prior.get('raw_path'):
            prior_body=(ROOT/prior['raw_path']).read_bytes().lower()
            if b'<title>waf' in prior_body:
                raise RuntimeError('Recorded WAF denial: no further EID network traffic in this work unit')
    for attempt in range(2):
        latest = [x for x in readlines(MANIFEST) if x['network_request']]
        if latest:
            elapsed = datetime.now(timezone.utc).timestamp() - datetime.fromisoformat(latest[-1]['started_at']).timestamp()
            time.sleep(max(0, 5.15 - elapsed))
        rid = 'N%04d' % (sum(x['network_request'] for x in readlines(MANIFEST)) + 1)
        started = now(); status = None; ct = None; err = None; headers = {}; b = None
        # No login, cookies, token, proxy workaround, redirects or library retries.
        session = requests.Session(); session.trust_env = False
        try:
            resp = session.request(method, url, data=form, timeout=(10, 25), allow_redirects=False,
                headers={'User-Agent': 'PAM-Research-EID-NAV-Validation/1.0', 'Accept': '*/*'})
            status = resp.status_code; ct = resp.headers.get('Content-Type'); headers = dict(resp.headers); b = resp.content
            if len(b) > 8 * 1024 * 1024: raise ValueError('Unexpected large public response')
        except requests.RequestException as e:
            err = type(e).__name__ + ': ' + str(e)
        finally: session.close()
        finished = now(); digest = sha(b) if b is not None else None
        path = EVID / 'raw' / (digest + '.body') if b is not None else None
        if path and not path.exists(): path.write_bytes(b)
        row = dict(request_id=rid, network_request=True, origin='NEW_NETWORK', started_at=started, finished_at=finished,
            url=url, normalized_url=normalized, method=method, form=form, http_status=status, redirect_count=0, retry_count=attempt,
            content_type=ct, body_sha256=digest, raw_path=str(path.relative_to(ROOT)).replace('\\', '/') if path else None,
            purpose=purpose, provenance=provenance, response_headers=headers, error=err,
            financial_login_used=False, cookie_used=False)
        append(row)
        print(json.dumps({'request_id':rid,'status':status,'error':err,'raw_path':row['raw_path']},ensure_ascii=False),flush=True)
        security = status in (401,403,405,412,429) or (b is not None and any(s in b.lower() for s in (b'captcha', b'access denied', b'web application firewall', b'<title>waf')))
        if security or (status and 300 <= status < 400): return row
        transient = (status is not None and 500 <= status < 600) or (err is not None and 'Timeout' in err)
        if transient and attempt == 0: continue
        return row

if __name__ == '__main__':
    if sys.argv[1] == 'inventory': inventory()
    elif sys.argv[1] == 'get': capture(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == 'post': capture(sys.argv[2], sys.argv[4], sys.argv[5], 'POST', json.loads(sys.argv[3]))
