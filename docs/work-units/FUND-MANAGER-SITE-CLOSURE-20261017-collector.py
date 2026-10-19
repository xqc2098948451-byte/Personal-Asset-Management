"""Serial, resumable official-manager research capture; no production access."""
from pathlib import Path
from urllib.parse import urljoin, urlsplit, quote
from datetime import datetime, timezone
import argparse, hashlib, io, json, re, time, zipfile
import xml.etree.ElementTree as ET
import urllib.request, urllib.error, http.client
import lxml.html

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs/work-units'
PREFIX = 'FUND-MANAGER-SITE-CLOSURE-20261017'
EVIDENCE = Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')
MIN_PAUSE = 3.1

def now():
    return datetime.now(timezone.utc).isoformat()

def transport_url(url):
    return quote(url,safe=':/?&=%+#;,@!$()*[]-._~')

def allowed(url, domains):
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower()
    return parsed.scheme in ('http','https') and not parsed.username and not parsed.password and any(host == d or host.endswith('.'+d) for d in domains)

def response_outcome(status, body, content_type):
    if status != 200:
        return 'HTTP_FAILURE'
    if body.lstrip().startswith(b'{'):
        try:
            data=json.loads(body.decode('utf-8-sig'))
            if isinstance(data,dict) and (str(data.get('code','')) in ('9999','401','403','500') or data.get('success') is False):
                return 'APPLICATION_FAILURE'
        except (ValueError,UnicodeDecodeError):
            pass
    if 'html' in content_type or body.lstrip().lower().startswith((b'<html',b'<!doctype')):
        text = body[:80000].decode('utf-8',errors='replace').lower()
        if re.search(r'captcha|verify you are human|access denied|acw_sc__v2|virtual container shield|人机验证|安全验证|访问过于频繁', text):
            return 'SOFT_BLOCK'
    return 'SUCCESS'

def extract(body, content_type, url):
    if body.startswith(b'PK\x03\x04'):
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            if 'word/document.xml' in archive.namelist():
                root=ET.fromstring(archive.read('word/document.xml'))
                ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                paragraphs=[''.join(p.itertext()) for p in root.findall('.//w:p',ns)]
                return dict(kind='DOCX',title='',paragraphs=paragraphs,text='\n'.join(paragraphs),links=[])
    if body.startswith(b'%PDF'):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(body))
        pages = [p.extract_text() or '' for p in reader.pages]
        return dict(kind='PDF', title=str((reader.metadata or {}).get('/Title','')), pages=pages, physical_pages=len(pages), links=[])
    if 'html' in content_type or body.lstrip().startswith(b'<'):
        soup = lxml.html.fromstring(body)
        title = ''.join(soup.xpath('//title/text()'))
        links = [dict(url=urljoin(url,a.get('href','')), text=' '.join(a.text_content().split())) for a in soup.xpath('//a[@href]') if not a.get('href','').lower().startswith(('javascript:', '#','mailto:','tel:'))]
        scripts = [urljoin(url,s.get('src')) for s in soup.xpath('//script[@src]')]
        for s in soup.xpath('//script|//style'):
            s.drop_tree()
        return dict(kind='HTML',title=title,text=' '.join(soup.text_content().split()),links=links,scripts=scripts)
    return dict(kind='TEXT',title='',text=body.decode('utf-8-sig',errors='replace'),links=[])

def lines(path):
    return [json.loads(s) for s in path.read_text('utf-8').split('\n') if s.strip()] if path.exists() else []

def append(path, obj):
    with path.open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n')

def collect(queue, limit=None):
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE/'raw').mkdir(exist_ok=True)
    (EVIDENCE/'extracted').mkdir(exist_ok=True)
    manifest = EVIDENCE/'requests.jsonl'
    prior = lines(manifest)
    # A technical failure is preserved and can be retried explicitly in a later queue.
    completed = {r['source_url'] for r in prior if r['outcome']=='SUCCESS' and response_outcome(r['HTTP_status'],Path(r['raw_path']).read_bytes(),r.get('content_type',''))=='SUCCESS'}
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    session = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    count = 0
    for task in lines(Path(queue)):
        if task['url'] in completed:
            continue
        domains = task['approved_domains']
        if not allowed(task['url'],domains):
            raise ValueError('Outside manager-approved scope: '+task['url'])
        if limit is not None and count >= limit:
            break
        current = task['url']
        visited=set()
        for redirect in range(5):
            if current in visited:
                append(manifest,dict(task,source_url=current,retrieved_at=now(),HTTP_status=None,outcome='REDIRECT_LOOP_STOPPED_WITHOUT_REQUEST',redirect_hop=redirect))
                break
            visited.add(current)
            if not allowed(current,domains):
                append(manifest,dict(task,source_url=current,retrieved_at=now(),outcome='OUT_OF_SCOPE_REDIRECT',redirect_hop=redirect))
                break
            # The manifest spans resumed processes; always pause before each request.
            time.sleep(MIN_PAUSE)
            started = now()
            entry = dict(task,source_url=current,request_started_at=started,redirect_hop=redirect,
                         retry_count=max(task.get('retry_count',0),sum(r.get('source_url')==current and r.get('outcome')!='REDIRECT' for r in prior)),
                         concurrency=1,min_end_to_start_seconds=MIN_PAUSE)
            try:
                entry['transport_url']=transport_url(current)
                headers={'User-Agent':'Mozilla/5.0 (compatible; PublicFundEvidenceResearch/1.0)'}
                public_headers=task.get('public_headers',{})
                assert not public_headers or public_headers=={'zhdt-token':'1'}, 'Only the observed anonymous public-site compatibility header is permitted.'
                headers.update(public_headers)
                request=urllib.request.Request(entry['transport_url'],headers=headers)
                try:
                    response = session.open(request,timeout=25)
                except urllib.error.HTTPError as exc:
                    response = exc
                body = response.read()
                status = response.code
                content_hash = hashlib.sha256(body).hexdigest()
                path = EVIDENCE/'raw'/(content_hash+'.body')
                if not path.exists():
                    path.write_bytes(body)
                content_type = response.headers.get('Content-Type','')
                entry.update(retrieved_at=now(),HTTP_status=status,content_type=content_type,
                             sha256=content_hash,bytes=len(body),raw_path=str(path),
                             outcome=response_outcome(status,body,content_type))
                if status in (301,302,303,307,308):
                    entry['outcome']='REDIRECT'
                    entry['redirect_location']=urljoin(current,response.headers.get('Location',''))
                elif entry['outcome']=='SUCCESS':
                    try:
                        extracted=extract(body,content_type,current)
                        out=EVIDENCE/'extracted'/(content_hash+'.json')
                        out.write_text(json.dumps(extracted,ensure_ascii=False),encoding='utf-8')
                        entry.update(extracted_path=str(out),document_title=extracted['title'],document_kind=extracted['kind'])
                    except Exception as exc:
                        entry.update(extraction_error=type(exc).__name__+': '+str(exc))
            except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
                entry.update(retrieved_at=now(),HTTP_status=None,outcome='NETWORK_FAILURE',error=type(exc).__name__+': '+str(exc))
            append(manifest,entry)
            print(json.dumps({k:entry.get(k) for k in ('manager','primary_codes','HTTP_status','outcome','bytes','document_kind')},ensure_ascii=False),flush=True)
            if entry['outcome']=='REDIRECT':
                current=entry['redirect_location']
                continue
            if entry['outcome']=='SUCCESS':
                completed.add(task['url'])
            break
        count += 1
    print(json.dumps(dict(tasks_processed=count,request_rows=len(lines(manifest))),ensure_ascii=False),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('queue')
    parser.add_argument('--limit',type=int)
    args=parser.parse_args()
    collect(args.queue,args.limit)
