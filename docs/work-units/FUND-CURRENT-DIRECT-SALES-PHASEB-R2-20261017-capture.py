"""Bounded serial public manager research. No production integration or account state."""
import argparse,hashlib,io,ipaddress,json,logging,socket,time,importlib.util
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,urljoin
import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader
logging.getLogger('pypdf').setLevel(logging.ERROR)
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017';E=D/'evidence'/P;LOG=D/(P+'-request-manifest.jsonl')
INVENTORY=json.loads((D/('FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-manager-inventory.json')).read_text('utf-8'))
ROOTS={x['official_domain'].removeprefix('www.'):x['manager_name'] for x in INVENTORY}
def now():return datetime.now(timezone.utc).isoformat()
def root(url):
 h=(urlsplit(url).hostname or '').lower()
 return next((r for r in ROOTS if h==r or h.endswith('.'+r)),None)
def allowed(url):return urlsplit(url).scheme in ['https','http'] and root(url) is not None and not urlsplit(url).username
def readlog():return [json.loads(x) for x in LOG.read_text('utf-8').splitlines()] if LOG.exists() else []
def request_key(item):return (item.get('method','GET'),item.get('URL',item.get('url')),json.dumps(item.get('form'),sort_keys=True))
def capture(queue):
 E.mkdir(parents=True,exist_ok=True)
 (E/'.gitattributes').write_bytes(b'* -text\n*.body -diff\n')
 log=readlog();done={request_key(x) for x in log};stopped={x['host'] for x in log if x['host_stop']}
 spec=importlib.util.spec_from_file_location('old_common',D/'FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-common.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
 retained={}
 for rid,r in old.records().items():
  if not r.get('raw_path') or r.get('HTTP_status')!=200 or r.get('host_stop') or r.get('error_type'):continue
  if not (D/r['raw_path']).exists() or old.sha(D/r['raw_path'])!=r.get('body_sha256'):continue
  sample=old.raw_text(r).lower()
  if any(x in sample for x in ['cf_app_waf','aliyun_waf_','aliyuncaptcha','acw_sc__v2']):continue
  retained[r['url']]=dict(request_id=rid,source_url=r['url'],raw_path=r['raw_path'],body_sha256=r['body_sha256'],text_path=r.get('text_path'),source_retrieved_at=r.get('request_start'),reuse_reason='COMPLETE_VALID_RETAINED_OFFICIAL_RAW_NO_DOWNLOAD')
 reuse_path=D/(P+'-reused-evidence.json')
 reused=json.loads(reuse_path.read_text('utf-8')) if reuse_path.exists() else {}
 audit_path=D/(P+'-content-classification-audit.json')
 audits=json.loads(audit_path.read_text('utf-8')) if audit_path.exists() else {}
 stopped.update(x['host'] for x in log if audits.get(x['request_id'],{}).get('stop_host') and audits[x['request_id']].get('body_hash')==x.get('body_hash'))
 for item in queue:
  url=item['url'];assert allowed(url),url
  host=urlsplit(url).hostname;domain=root(url);assert ROOTS[domain]==item['manager_name']
  if item.get('method','GET')=='GET' and url in retained:
   reused[url]=retained[url];reuse_path.write_text(json.dumps(reused,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');continue
  if request_key(item) in done:continue
  if host in stopped and not item.get('alternate_official_path'):continue
  assert len(log)<240 and sum(x['manager_name']==item['manager_name'] for x in log)<60,'REQUEST_BOUND'
  prior=[x for x in log if (root(x['URL'])==domain if domain=='cifm.com' else x['host']==host)]
  interval=30.1 if domain=='cifm.com' else 5.2
  if prior:time.sleep(max(0,interval-(time.time()-datetime.fromisoformat(prior[-1]['request_finished_at']).timestamp())))
  method=item.get('method','GET');assert method in ['GET','POST']
  row=dict(item,request_id=f'C{len(log)+1:04d}',URL=url,host=host,method=method,request_start=now(),request_end=None,request_started_at=now(),request_finished_at=None,HTTP_status=None,redirects=[],retry_count=0,body_hash=None,content_type=None,financial_login=False,cookies_reused=False,ambient_proxy_auth=False,host_stop=False,complete_response=False,prior_path_failure=host in stopped)
  started=time.monotonic();body=bytearray()
  try:
   ips=sorted({x[4][0] for x in socket.getaddrinfo(host,urlsplit(url).port or (443 if urlsplit(url).scheme=='https' else 80),type=socket.SOCK_STREAM)})
   row['public_dns_ips']=ips;assert ips and all(ipaddress.ip_address(x).is_global for x in ips),'NON_PUBLIC_DNS'
   with httpx.Client(follow_redirects=False,trust_env=False,timeout=httpx.Timeout(10,connect=5,pool=5),verify=True) as client:
    with client.stream(method,url,data=item.get('form'),headers={'Accept':'text/html,application/json,application/pdf,*/*'}) as response:
     row.update(HTTP_status=response.status_code,content_type=response.headers.get('content-type'),response_headers={k:v for k,v in response.headers.items() if k.lower() not in ['set-cookie','authorization']})
     location=response.headers.get('location')
     if location:row['redirects']=[dict(location=location,target=urljoin(url,location),followed=False)]
     stream=response.extensions.get('network_stream');peer=stream.get_extra_info('server_addr') if stream else None
     if not peer and stream:
      sock=stream.get_extra_info('socket');peer=sock.getpeername() if sock else None
     row['peer_address']=list(peer) if peer else None
     assert peer and ipaddress.ip_address(peer[0]).is_global,'PUBLIC_PEER_NOT_VERIFIED'
     for chunk in response.iter_bytes():
      body.extend(chunk);assert len(body)<=2*1024*1024,'BODY_LIMIT_2MIB';assert time.monotonic()-started<=30,'WALL_TIMEOUT_30S'
     row['complete_response']=True
   row['body_hash']=hashlib.sha256(body).hexdigest();raw=E/(row['body_hash']+'.body');raw.write_bytes(body);row['raw_path']=raw.relative_to(D).as_posix();row['bytes']=len(body)
   text=''
   if body[:4]==b'%PDF':
    pages=[x.extract_text() or '' for x in PdfReader(io.BytesIO(body)).pages];row['pdf_pages']=len(pages);text='\n'.join(f'\n[PDF PAGE {i+1}]\n{x}' for i,x in enumerate(pages))
   else:
    try:decoded=bytes(body).decode('utf-8')
    except UnicodeDecodeError:decoded=bytes(body).decode('gb18030',errors='replace')
    if 'html' in (row['content_type'] or '').lower() or '<html' in decoded[:2000].lower():
     soup=BeautifulSoup(decoded,'html.parser');text=soup.get_text('\n',strip=True)
     row['links']=[dict(text=x.get_text(' ',strip=True),url=urljoin(url,x['href'])) for x in soup.select('a[href]') if allowed(urljoin(url,x['href']))]
     row['scripts']=[urljoin(url,x['src']) for x in soup.select('script[src]') if allowed(urljoin(url,x['src']))]
    else:text=decoded
   txt=E/(row['body_hash']+'.txt');txt.write_bytes(text.encode('utf-8'));row.update(text_path=txt.relative_to(D).as_posix(),text_sha256=hashlib.sha256(txt.read_bytes()).hexdigest())
   html='html' in (row['content_type'] or '').lower()
   challenge=html and (any(x in text.lower() for x in ['access denied','访问验证','访问过于频繁','请完成安全验证']) or any(x in decoded.lower() for x in ['aliyun_waf_','aliyuncaptcha','acw_sc__v2']))
   row['host_stop']=row['HTTP_status'] in [401,403,405,412,429] or challenge
   row['outcome']='HTTP_OK_REQUIRES_SEMANTIC_REVIEW' if row['HTTP_status']==200 and not challenge else 'TECHNICAL_OR_REDIRECT_NOT_BUSINESS_NEGATIVE'
  except Exception as exc:
   row.update(error_type=type(exc).__name__,error=str(exc)[:350],outcome='UNRESOLVED_TECHNICAL_FAILURE',host_stop=True)
   if body:
    digest=hashlib.sha256(body).hexdigest();raw=E/(digest+'.partial');raw.write_bytes(body);row.update(partial_raw_path=raw.relative_to(D).as_posix(),partial_body_hash=digest)
  row['request_finished_at']=now();row['request_end']=row['request_finished_at'];row['request_start']=row['request_started_at'];row['content_hash']=row['body_hash'];row['status']=row['HTTP_status'];row['redirect']=row['redirects'];row['retry']=row['retry_count']
  with LOG.open('a',encoding='utf-8',newline='') as out:out.write(json.dumps(row,ensure_ascii=False)+'\r\n')
  log.append(row);done.add(request_key(row))
  if row['host_stop']:stopped.add(host)
  print(json.dumps({k:row.get(k) for k in ['request_id','manager_name','HTTP_status','outcome','bytes','error_type']},ensure_ascii=False),flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('queue',type=Path);args=parser.parse_args();capture(json.loads(args.queue.read_text('utf-8-sig')))
