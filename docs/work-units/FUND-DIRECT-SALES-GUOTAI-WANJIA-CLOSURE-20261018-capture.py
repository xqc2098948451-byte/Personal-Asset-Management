"""Bounded, ordinary, public official GET collector. Address guards never disabled."""
import argparse, hashlib, io, ipaddress, json, pathlib, socket, time
from datetime import datetime, timezone
from urllib.parse import urlsplit, urljoin
import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader
D=pathlib.Path(__file__).resolve().parent;P='FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018';E=D/'evidence'/P;LOG=D/(P+'-request-manifest.jsonl')
TARGETS={'017028','017030','160213','019441','019442'}
def now():return datetime.now(timezone.utc).isoformat()
def official(url):
    u=urlsplit(url);h=u.hostname or ''
    return u.scheme=='https' and not u.username and u.port in [None,443] and any(h==r or h.endswith('.'+r) for r in ['gtfund.com','wjasset.com'])
def capture(queue):
    records=[json.loads(x) for x in LOG.read_text('utf-8').split('\n') if x.strip()] if LOG.exists() else []
    E.mkdir(parents=True,exist_ok=True)
    for item in queue:
        url=item['url'];assert official(url);assert set(item['share_codes'])<=TARGETS
        previous=[r for r in records if r['url']==url]
        if previous:
            if not item.get('owner_authorized_revisit'):continue
            assert len(previous)==1 and not previous[0]['http_request_sent'],'Only one Owner-requested revisit of a preflight-rejected URL is authorized here'
        assert sum(r['http_request_sent'] for r in records)<28,'BOUNDED_REQUEST_LIMIT'
        if any(r['host']==urlsplit(url).hostname and r.get('security_stop') for r in records):
            print('HOST_SECURITY_STOP',url,flush=True);continue
        method=item.get('method','GET');assert method in ['GET','POST']
        if method=='POST':assert url=='https://www.wjasset.com/common-web/cms/content/getContents' and set(item['form'])=={'categoryId','pageNumber','pageSize'},'Only the public read-only CMS query observed in cmsPage.js is allowed'
        row=dict(item,request_id=f'GW{len(records)+1:04d}',host=urlsplit(url).hostname,method=method,started_at=now(),finished_at=None,http_request_sent=False,http_status=None,complete_response=False,redirect_followed=False,retry_count=0,financial_login=False,proxy_used=False,cookies_used=False,source_type='MANAGER_OFFICIAL_DIRECT_FETCH')
        body=bytearray()
        try:
            ips=sorted({x[4][0] for x in socket.getaddrinfo(row['host'],443,type=socket.SOCK_STREAM)})
            row['resolved_ips']=ips
            assert ips and all(ipaddress.ip_address(x).is_global and not ipaddress.ip_address(x).is_multicast for x in ips),'NON_PUBLIC_DNS_ADDRESS_PREFLIGHT_REJECTION'
            with httpx.Client(follow_redirects=False,trust_env=False,verify=True,timeout=httpx.Timeout(15,connect=7,pool=5)) as client:
                row['http_request_sent']=True
                with client.stream(method,url,data=item.get('form'),headers={'Accept':'text/html,application/json,application/pdf,*/*'}) as response:
                    row.update(http_status=response.status_code,content_type=response.headers.get('content-type'),response_headers={k:v for k,v in response.headers.items() if k.lower() not in ['set-cookie','authorization']})
                    stream=response.extensions.get('network_stream');peer=stream.get_extra_info('server_addr') if stream else None
                    if not peer and stream:
                        sock=stream.get_extra_info('socket');peer=sock.getpeername() if sock else None
                    row['peer_address']=list(peer) if peer else None
                    assert peer and ipaddress.ip_address(peer[0]).is_global,'PUBLIC_PEER_NOT_VERIFIED'
                    if response.headers.get('location'):row['redirect_target']=urljoin(url,response.headers['location'])
                    start=time.monotonic()
                    for chunk in response.iter_bytes():
                        body.extend(chunk);assert len(body)<=8*1024*1024,'BODY_LIMIT';assert time.monotonic()-start<45,'BODY_TIME_LIMIT'
                    row['complete_response']=True
            digest=hashlib.sha256(body).hexdigest();raw=E/(digest+'.body');raw.write_bytes(body)
            row.update(body_sha256=digest,raw_path=raw.relative_to(D).as_posix(),bytes=len(body))
            if body.startswith(b'%PDF'):
                pdf=PdfReader(io.BytesIO(body));text='\n'.join('[PDF PAGE '+str(i+1)+']\n'+(p.extract_text() or '') for i,p in enumerate(pdf.pages));row['pdf_pages']=len(pdf.pages);row['source_type']='MANAGER_OFFICIAL_PDF'
            else:
                try:decoded=bytes(body).decode('utf-8')
                except UnicodeDecodeError:decoded=bytes(body).decode('gb18030',errors='replace')
                soup=BeautifulSoup(decoded,'html.parser');text=soup.get_text('\n',strip=True) if '<' in decoded[:500] else decoded
                row['links']=[dict(text=a.get_text(' ',strip=True),url=urljoin(url,a['href'])) for a in soup.select('a[href]') if official(urljoin(url,a['href']))]
                row['scripts']=[urljoin(url,a['src']) for a in soup.select('script[src]') if official(urljoin(url,a['src']))]
                row['security_stop']=row['http_status'] in [401,403,405,412,429] or any(x in decoded.lower() for x in ['cf_app_waf','aliyun_waf_','aliyuncaptcha','acw_sc__v2','请求已被阻断','已被拦截','请完成安全验证'])
            txt=E/(digest+'.txt');txt.write_bytes(text.encode('utf-8'));row.update(text_path=txt.relative_to(D).as_posix(),text_sha256=hashlib.sha256(txt.read_bytes()).hexdigest())
        except Exception as e:row.update(error_type=type(e).__name__,error=str(e))
        row['finished_at']=now()
        with LOG.open('a',encoding='utf-8',newline='') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        records.append(row);print(json.dumps({k:row.get(k) for k in ['request_id','url','http_status','http_request_sent','error','bytes']},ensure_ascii=False),flush=True)
        if row['http_request_sent']:time.sleep(1)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('queue',type=pathlib.Path);args=a.parse_args();capture(json.loads(args.queue.read_text('utf-8-sig')))
