"""One-off EID research collector. No requests on import; sole root requester."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit
import argparse, csv, hashlib, ipaddress, json, os, re, socket, subprocess, time, uuid
import httpx

ROOT = Path(__file__).parent
WORK = Path(r'D:\Asset Manage\PAM-fund-eid-final-pass-20261016')
RAW = ROOT / 'raw'
LOG = ROOT / 'requests.jsonl'
STATE = ROOT / 'queries.jsonl'
LOCK = ROOT / 'requester.lock'
MAX_REQUESTS = 32000  # scope bound including finite retries; not a target
LOADED_SCRIPT_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

def now(): return datetime.now(timezone.utc).isoformat()
def read(path): return [json.loads(s) for s in path.read_text('utf-8').splitlines() if s.strip()] if path.exists() else []
def append(path, value):
    with path.open('a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n'); f.flush(); os.fsync(f.fileno())

def application_failure(data,kind):
    if b'aaData' in data or b'tabItem1_fundIntro' in data or kind=='detail' and b'sp_fundCode' in data:return ''
    text=data.decode('utf-8',errors='replace').upper()
    if re.search(r'验证码|访问受限|访问频繁|CAPTCHA|ACW_SC__V2|ACCESS\s*DENIED|访问验证',text):return 'SOURCE_CHALLENGE'
    if re.search(r'系统异常|系统错误|服务繁忙|请求繁忙|服务器繁忙|稍后重试|请稍后再试|INTERNAL\s*SERVER\s*ERROR|SERVICE\s*UNAVAILABLE',text):return 'TRANSIENT_APPLICATION_ERROR'
    return ''

def url_for(code, kind='fund', offset=0):
    assert len(code) == 6 and code.isascii() and code.isdigit()
    cols = ['code','idStr','fundCompany','fundType'] if kind == 'fund' else ['fundcode','fundshortName','name','name','reportDesp','reportSendDate']
    pairs = [('sEcho',1),('iColumns',len(cols)),('sColumns',''),('iDisplayStart',offset),('iDisplayLength',20)]
    pairs += [('mDataProp_'+str(i),v) for i,v in enumerate(cols)]
    pairs += [('fundType','')]
    if kind != 'fund': pairs += [('reportTypeCode','FB020' if kind == 'interim' else ''),('reportYear','2026' if kind == 'interim' else '')]
    pairs += [('fundCompanyShortName',''),('fundCode',code),('fundShortName','')]
    if kind != 'fund': pairs += [('startUploadDate',''),('endUploadDate','')]
    params = [{'name':k,'value':v} for k,v in pairs]
    endpoint = 'http://eid.csrc.gov.cn/fund/disclose/advanced_search_'+('fund' if kind == 'fund' else 'xbrl')+'.do'
    return endpoint+'?'+urlencode({'aoData':json.dumps(params,ensure_ascii=False,separators=(',',':'))}), params

def request(code, kind, url, params, retry):
    p = urlsplit(url)
    assert p.hostname == 'eid.csrc.gov.cn' and p.scheme in ('http','https') and not p.username and not p.password
    records = read(LOG)
    assert len([r for r in records if r['event'] == 'REQUEST_STARTED']) < MAX_REQUESTS
    assert not any(r.get('source_stop') for r in records), 'SOURCE_STOP_REQUIRES_EXPLICIT_REASSESSMENT'
    starts = {r['attempt_id'] for r in records if r['event'] == 'REQUEST_STARTED'}
    ends = {r['attempt_id'] for r in records if r['event'] == 'REQUEST_COMPLETED'}
    assert starts == ends, 'INTERRUPTED_ATTEMPT_REQUIRES_MANUAL_REASSESSMENT'
    if records:
        previous = max(r['request_finished_at'] for r in records if r.get('request_finished_at'))
        time.sleep(max(0,5.1-(datetime.now(timezone.utc)-datetime.fromisoformat(previous)).total_seconds()))
    event = dict(event='REQUEST_STARTED',attempt_id=uuid.uuid4().hex,primary_code=code,query_kind=kind,
        source_url=url,endpoint=url.split('?')[0],query_params=params,request_started_at=now(),retry_count=retry,
        authentication='NONE',cookies='NONE',environment_proxy=False,automatic_redirects=False,
        throttle='END_TO_START_5.1_SECONDS',script_sha256=LOADED_SCRIPT_SHA256,process_id=os.getpid())
    append(LOG,event)
    r = dict(event,event='REQUEST_COMPLETED',HTTP_status=None,complete=False)
    try:
        addresses = sorted({x[4][0] for x in socket.getaddrinfo(p.hostname,443 if p.scheme=='https' else 80,type=socket.SOCK_STREAM)})
        assert addresses and all(ipaddress.ip_address(x).is_global for x in addresses), 'NONPUBLIC_DNS'
        r['dns_addresses'] = addresses
        with httpx.Client(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(25,connect=8),limits=httpx.Limits(max_connections=1,max_keepalive_connections=0)) as client:
            with client.stream('GET',url,headers={'Accept':'application/json,text/html'}) as response:
                r.update(HTTP_status=response.status_code,response_headers=dict(response.headers),location=response.headers.get('location'))
                stream=response.extensions.get('network_stream'); peer=stream.get_extra_info('server_addr') if stream else None
                assert peer and ipaddress.ip_address(peer[0]).is_global, 'NONPUBLIC_OR_UNOBSERVED_PEER'
                r['peer']=peer
                data=bytearray()
                for chunk in response.iter_bytes():
                    if len(data)+len(chunk)>16*1024*1024: raise RuntimeError('BODY_LIMIT_EXCEEDED')
                    data.extend(chunk)
                raw=RAW/(event['attempt_id']+'.body');raw.write_bytes(data)
                r.update(raw_path=str(raw),sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),complete=True)
                if response.status_code in (401,403,412,429): r['source_stop']=True
                if application_failure(data,kind)=='SOURCE_CHALLENGE':r['source_stop']=True
                r['outcome']='CAPTURED' if response.status_code in (200,302) else 'HTTP_FAILURE_NOT_ABSENCE'
    except Exception as exc:
        r.update(outcome='TECHNICAL_FAILURE_NOT_ABSENCE',exception_type=type(exc).__name__,error_detail=str(exc)[:400])
    r['request_finished_at']=now(); append(LOG,r)
    return r

def obtain(code,kind,url=None,params=None):
    old=next((r for r in reversed(read(STATE)) if r['primary_code']==code and r['query_kind']==kind),None)
    if old: return old
    if url is None:
        if kind=='detail':
            fund=next(r for r in reversed(read(STATE)) if r['primary_code']==code and r['query_kind']=='fund' and r['outcome']=='SUCCESS')
            ids=sorted({str(r['idStr']) for r in fund['rows']})
            assert len(ids)==1, 'DETAIL_REQUIRES_UNAMBIGUOUS_EXACT_CODE_FUND_ID'
            params={'fundId':ids[0],'exact_code_lookup_attempt_ids':fund['attempt_ids']}
            url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?'+urlencode({'fundId':ids[0]})
        else: url,params=url_for(code,kind)
    attempts=[]; rows=None; outcome='TECHNICAL_FAILURE'
    for retry in range(4):
        if retry: time.sleep(10*(2**(retry-1)))
        receipt=request(code,kind,url,params,retry);attempts.append(receipt['attempt_id'])
        if receipt.get('source_stop'): raise RuntimeError('SOURCE_CHALLENGE_STOP')
        if receipt['HTTP_status']==200 and receipt['complete']:
            data=Path(receipt['raw_path']).read_bytes()
            failure=application_failure(data,kind)
            if failure=='TRANSIENT_APPLICATION_ERROR':
                append(LOG,dict(event='APPLICATION_RESPONSE_INVALID',attempt_id=receipt['attempt_id'],primary_code=code,query_kind=kind,
                    outcome='TEMPORARY_APPLICATION_ERROR_NOT_ABSENCE',observed_at=now()))
                continue
            if kind in ('fund','interim','reports'):
                try:
                    document=json.loads(data)
                    assert isinstance(document,dict) and document.get('success') is not False and isinstance(document.get('aaData'),list)
                    code_key='code' if kind=='fund' else 'fundCode'
                    rows=[r for r in document['aaData'] if str(r.get(code_key,''))==code]
                    outcome='SUCCESS';break
                except (ValueError,AssertionError,TypeError): pass
            else:
                outcome='SUCCESS';break
        elif receipt['HTTP_status']==302 and kind=='view' and receipt['complete']:
            outcome='REDIRECT_OBSERVED';break
        elif receipt['HTTP_status'] is not None and 400<=receipt['HTTP_status']<500:
            outcome='RESOURCE_NOT_AVAILABLE'
            break
    result=dict(primary_code=code,query_kind=kind,attempt_ids=attempts,outcome=outcome,receipt=receipt,rows=rows,checkpoint_at=now())
    if rows is not None: result['reported_total']=document.get('iTotalDisplayRecords')
    append(STATE,result);return result

def main():
    cli=argparse.ArgumentParser();cli.add_argument('--kind',default='fund');cli.add_argument('--codes');cli.add_argument('--limit',type=int,default=9999);args=cli.parse_args()
    ROOT.mkdir(exist_ok=True);RAW.mkdir(exist_ok=True)
    raw=subprocess.check_output(['git','show','d03bedef805655e271788a38545c2941b22cac3f:docs/work-units/FUND-FINAL-IDENTIFICATION-INPUT-20261016.csv'],cwd=WORK)
    assert hashlib.sha256(raw).hexdigest()=='eeaff04aecc955cd2e255246c6e9cbe079df4635679937cfdc05c9b48b33e8e1'
    rows=list(csv.DictReader(raw.decode('utf-8-sig').splitlines()));assert len(rows)==len({r['primary_code'] for r in rows})==1715
    order={k:i for i,k in enumerate('BCDFEG')}
    rows.sort(key=lambda r:(order[r['final_route'][0]],r['primary_code']))
    codes=args.codes.split(',') if args.codes else [r['primary_code'] for r in rows]
    fd=os.open(LOCK,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.write(fd,json.dumps({'pid':os.getpid(),'started_at':now(),'owner':'root','kind':args.kind}).encode());os.close(fd)
    try:
        n=0;consecutive_failures=0
        for code in codes:
            if (ROOT/'pause-requested').exists():
                print('CONTROLLED_PAUSE_BETWEEN_CODES',flush=True);break
            if n>=args.limit:break
            old=any(r['primary_code']==code and r['query_kind']==args.kind for r in read(STATE))
            if old:continue
            result=obtain(code,args.kind);n+=1
            consecutive_failures=consecutive_failures+1 if result['outcome']=='TECHNICAL_FAILURE' else 0
            print(json.dumps({'processed_this_run':n,'primary_code':code,'kind':args.kind,'outcome':result['outcome'],'rows':len(result['rows'] or []),'total_checkpointed':len(read(STATE))}),flush=True)
            if consecutive_failures>=3:raise RuntimeError('THREE_CONSECUTIVE_QUERY_FAILURES_REASSESS_SOURCE')
    finally: LOCK.unlink()

if __name__=='__main__': main()
