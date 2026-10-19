"""Bounded public research capture. Explicit queue, no login, retries or WAF evasion."""
import argparse, hashlib, importlib.util, io, ipaddress, json, logging, socket, time
from datetime import datetime, timezone
from urllib.parse import urlsplit, urljoin
import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader
from pathlib import Path

D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018'
s=importlib.util.spec_from_file_location('r3_common_capture',D/(P+'-common.py'));c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
E=D/'evidence'/P;LOG=D/(P+'-request-manifest.jsonl')
logging.getLogger('pypdf').setLevel(logging.ERROR)
ROOTS={x['official_domain'].removeprefix('www.'):x['manager_name'] for x in c.read(c.O+'-manager-inventory.json')}
ROOTS['tianhongjijin.com.cn']=ROOTS['thfund.com.cn']
def now():return datetime.now(timezone.utc).isoformat()
def official(url,manager):
    u=urlsplit(url);h=u.hostname or ''
    return u.scheme in ['https','http'] and not u.username and any((h==r or h.endswith('.'+r)) and m==manager for r,m in ROOTS.items())
def key(r):return (r.get('method','GET'),c.normalized_url(r.get('url',r.get('URL'))),json.dumps(r.get('form'),sort_keys=True))
def readlog():return [json.loads(x) for x in LOG.read_text('utf8').splitlines()] if LOG.exists() else []
def capture(queue):
    assert (D/(P+'-cache-index.json')).exists(),'INDEX_REQUIRED_BEFORE_NETWORK'
    index=c.read(P+'-cache-index.json');baseline=c.read(P+'-baseline.json')
    allowed_codes=set(baseline['targeted_unresolved']+baseline['targeted_limit_scope'])
    log=readlog();rec=c.old_records();reused=c.read(P+'-reused-evidence.json') if (D/(P+'-reused-evidence.json')).exists() else {}
    E.mkdir(parents=True,exist_ok=True);(E/'.gitattributes').write_bytes(b'* -text\n*.body -diff\n')
    for item in queue:
        url=item['url'];manager=item['manager_name'];assert official(url,manager),url
        assert set(item['share_codes_covered'])<=allowed_codes
        assert item['path_slot'] in [1,2,3]
        assert all(x['url']==url for x in log if x['manager_name']==manager and x['path_slot']==item['path_slot']),'PATH_SLOT_ALREADY_USED'
        if any(key(x)==key(item) for x in log):continue
        valid=[x for x in index if x['valid_complete_official_raw'] and key(dict(url=x['normalized_url'],method=x['method'],form=x['form']))==key(item)]
        if valid:
            found=valid[-1];reused[found['request_id']]=dict(found,manager=manager,purpose=item['purpose'],reuse_reason='VALID_COMPLETE_RAW_REUSED_WITHOUT_NETWORK')
            c.write(P+'-reused-evidence.json',reused);print('REUSED',found['request_id'],url,flush=True);continue
        # Previously explicit WAF/403/405 is never mechanically retried.
        prior_bad=[r for r in rec.values() if r.get('url') and key(r)==key(item) and (r.get('HTTP_status') in [403,405] or (r.get('host_stop') and r.get('HTTP_status')==200))]
        assert not prior_bad,'KNOWN_EXPLICIT_BLOCK_REUSE_FAILURE_IN_PATH_AUDIT_INSTEAD'
        assert len({x['path_slot'] for x in log if x['manager_name']==manager}|{item['path_slot']})<=3
        host=urlsplit(url).hostname
        prior=[x for x in log if x['host']==host]
        if prior:time.sleep(max(0,5.2-(time.time()-datetime.fromisoformat(prior[-1]['finished_at']).timestamp())))
        row=dict(item,request_id=f'D{len(log)+1:04d}',manager=manager,URL=url,host=host,method=item.get('method','GET'),started_at=now(),finished_at=None,HTTP_status=None,redirect=[],retry=0,retry_count=0,backoff_seconds=0,content_type=None,body_sha256=None,body_hash=None,financial_login=False,cookies_reused=False,ambient_proxy_auth=False,host_stop=False,complete_response=False)
        body=bytearray();start=time.monotonic()
        try:
            ips=sorted({x[4][0] for x in socket.getaddrinfo(host,urlsplit(url).port or (443 if urlsplit(url).scheme=='https' else 80),type=socket.SOCK_STREAM)})
            row['public_dns_ips']=ips;assert ips and all(ipaddress.ip_address(x).is_global for x in ips),'NON_PUBLIC_DNS'
            with httpx.Client(follow_redirects=False,trust_env=False,timeout=httpx.Timeout(12,connect=6,pool=5),verify=True) as client:
                with client.stream(row['method'],url,data=item.get('form'),headers={'Accept':'text/html,application/json,application/pdf,*/*'}) as response:
                    row.update(HTTP_status=response.status_code,content_type=response.headers.get('content-type'),response_headers={k:v for k,v in response.headers.items() if k.lower() not in ['set-cookie','authorization']})
                    location=response.headers.get('location')
                    if location:row['redirect']=[dict(location=location,target=urljoin(url,location),followed=False)]
                    stream=response.extensions.get('network_stream');peer=stream.get_extra_info('server_addr') if stream else None
                    if not peer and stream:
                        sock=stream.get_extra_info('socket');peer=sock.getpeername() if sock else None
                    row['peer_address']=list(peer) if peer else None
                    assert peer and ipaddress.ip_address(peer[0]).is_global,'PUBLIC_PEER_NOT_VERIFIED'
                    for chunk in response.iter_bytes():
                        body.extend(chunk);assert len(body)<=6*1024*1024,'BODY_LIMIT_6MIB';assert time.monotonic()-start<=35,'WALL_TIMEOUT_35S'
                    row['complete_response']=True
            digest=hashlib.sha256(body).hexdigest();raw=E/(digest+'.body');raw.write_bytes(body)
            row.update(body_sha256=digest,body_hash=digest,raw_path=raw.relative_to(D).as_posix(),bytes=len(body))
            decoded=''
            if body[:4]==b'%PDF':
                pages=[x.extract_text() or '' for x in PdfReader(io.BytesIO(body)).pages];row['pdf_pages']=len(pages);text='\n'.join(f'[PDF PAGE {i+1}]\n{x}' for i,x in enumerate(pages))
            else:
                try:decoded=bytes(body).decode('utf8')
                except UnicodeDecodeError:decoded=bytes(body).decode('gb18030',errors='replace')
                if 'html' in (row['content_type'] or '').lower() or '<html' in decoded[:2000].lower():
                    soup=BeautifulSoup(decoded,'html.parser');text=soup.get_text('\n',strip=True)
                    row['links']=[dict(text=a.get_text(' ',strip=True),url=urljoin(url,a['href'])) for a in soup.select('a[href]') if official(urljoin(url,a['href']),manager)]
                    row['scripts']=[urljoin(url,a['src']) for a in soup.select('script[src]') if official(urljoin(url,a['src']),manager)]
                else:text=decoded
            txt=E/(digest+'.txt');txt.write_bytes(text.encode('utf8'));row.update(text_path=txt.relative_to(D).as_posix(),text_sha256=c.sha(txt))
            challenge=any(x in decoded.lower() for x in ['cf_app_waf','aliyun_waf_','aliyuncaptcha','acw_sc__v2']) or any(x in text.lower() for x in ['access denied','访问验证','访问过于频繁','请完成安全验证'])
            row['host_stop']=row['HTTP_status'] in [401,403,405,412,429] or challenge
            row['outcome']='HTTP_OK_REQUIRES_SEMANTIC_REVIEW' if row['HTTP_status']==200 and not challenge else 'TECHNICAL_OR_REDIRECT_NOT_BUSINESS_NEGATIVE'
            row['duplicate_prior_valid_url_body']=any(x['valid_complete_official_raw'] and x['normalized_url']==c.normalized_url(url) and x['body_sha256']==digest for x in index)
            assert not row['duplicate_prior_valid_url_body'],'DUPLICATE_DOWNLOAD_GUARD_FAILED'
        except Exception as ex:
            row.update(error_type=type(ex).__name__,error=str(ex)[:350],outcome='UNRESOLVED_TECHNICAL_FAILURE',host_stop=True)
            if body and not row.get('raw_path'):
                digest=hashlib.sha256(body).hexdigest();partial=E/(digest+'.partial');partial.write_bytes(body);row.update(partial_raw_path=partial.relative_to(D).as_posix(),partial_body_hash=digest)
        row['finished_at']=now();row['request_start']=row['started_at'];row['request_end']=row['finished_at']
        row['request_started_at']=row['started_at'];row['request_finished_at']=row['finished_at'];row['normalized_url']=c.normalized_url(url)
        with LOG.open('a',encoding='utf8',newline='') as f:f.write(json.dumps(row,ensure_ascii=False)+'\r\n')
        log.append(row)
        print(json.dumps({k:row.get(k) for k in ['request_id','manager','HTTP_status','outcome','bytes','error']},ensure_ascii=False),flush=True)
    if not LOG.exists():LOG.write_bytes(b'')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('queue',type=Path);args=a.parse_args();capture(json.loads(args.queue.read_text('utf-8-sig')))
