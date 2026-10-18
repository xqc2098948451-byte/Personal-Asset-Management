"""Bounded research diagnostics only; ordinary DNS/TCP/HTTPS, no production imports."""
import csv, hashlib, ipaddress, json, pathlib, socket, subprocess, sys, io, time
from datetime import datetime, timezone

D=pathlib.Path(__file__).resolve().parent
P='FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018'
BASE='FUND-CURRENT-DIRECT-SALES-PHASEB-GT-WJ-REVISION-20261018-results.csv'
def now(): return datetime.now(timezone.utc).isoformat()
def readcsv(n): return list(csv.DictReader((D/n).open(encoding='utf-8-sig',newline='')))
def write(n,v): (D/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def csvwrite(n,rs,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rs for k in r))
    with (D/n).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rs:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def classify(x):
    a=ipaddress.ip_address(x)
    if a.version==6 and a.ipv4_mapped:return classify(str(a.ipv4_mapped))
    if a in ipaddress.ip_network('198.18.0.0/15'):return 'BENCHMARK_198_18'
    if a.is_loopback:return 'LOOPBACK'
    if a.is_link_local:return 'LINK_LOCAL'
    if a.version==4 and a in ipaddress.ip_network('100.64.0.0/10'):return 'CGNAT'
    if a.is_reserved:return 'RESERVED'
    if a.is_private:return 'PRIVATE'
    if a.is_global and not a.is_multicast:return 'PUBLIC_GLOBAL'
    return 'OTHER_NON_GLOBAL'
def allpublic(ips):return bool(ips) and all(classify(x)=='PUBLIC_GLOBAL' for x in ips)
def prepare():
    rows=readcsv(BASE);targets=[r for r in rows if r['eligibility']=='UNRESOLVED']
    assert len(rows)==len({r['share_code'] for r in rows})==79 and len(targets)==27
    reqs=readcsv('FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018-requests.csv')
    gt_history=[json.loads(x) for x in (D/'FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018-request-manifest.jsonl').read_text('utf-8').splitlines()]
    hist=readcsv('FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018-hosts.csv')
    path=readcsv('FUND-OFFICIAL-SITE-ACCESS-PATH-20261018-hosts.csv')
    hosts=sorted({x['host'] for x in hist}|{x['host'] for x in path}|{'e.gtfund.com','st.gtfund.com','www.gtfund.com','www.wjasset.com'})
    mappings=[]
    for h in hosts:
        prior=[r for r in reqs if r['host']==h]
        ips=sorted({ip for r in prior for ip in json.loads(r['logged_dns_addresses'])})
        ips+= [ip for r in path if r['host']==h for ip in json.loads(r['historical_resolved_ips']) if ip not in ips]
        ips += [ip for r in gt_history if r['host']==h for ip in r.get('resolved_ips',[]) if ip not in ips]
        managers=sorted({r['manager_name'] for r in prior})
        if h.endswith('gtfund.com'):managers=sorted({r['manager_name'] for r in targets if r['share_code']=='017028'})
        if h=='www.wjasset.com':managers=sorted({r['manager_name'] for r in rows if r['share_code']=='019441'})
        codes=sorted({c for r in prior for c in json.loads(r['share_codes_covered'])}&{r['share_code'] for r in targets})
        if h.endswith('gtfund.com'):codes=['017028','017030','160213']
        if h=='www.wjasset.com':codes=['019441','019442']
        mappings.append(dict(host=h,manager_names=managers,share_codes=codes,historical_resolution=sorted(set(ips)),historical_nonpublic_request_ids=[r['request_id'] for r in prior if r['dns_address_preflight_rejected']=='True']+[r['request_id'] for r in gt_history if r['host']==h and r.get('error')=='NON_PUBLIC_DNS_ADDRESS_PREFLIGHT_REJECTION'],historical_request_keys=[r['diagnostic_request_key'] for r in prior],historical_gt_wj_request_ids=[r['request_id'] for r in gt_history if r['host']==h],scope='REGRESSION_CONTROL' if h=='www.wjasset.com' else 'HISTORICAL_OFFICIAL_HOST'))
    write(P+'-baseline.json',dict(source_gt_wj_sha='51e13e9b444df0d28f7f3258eeafa4868f070433',source_access_diagnostic_sha='0392e2a6ba2e68a4528f9086a6a5a4ca56427a95',current_main_sha=subprocess.check_output(['git','rev-parse','origin/main'],text=True).strip(),main_drift='NONE',source_sha256=hashlib.sha256((D/BASE).read_bytes()).hexdigest(),target_codes=[r['share_code'] for r in targets],regression_codes=[r['share_code'] for r in rows if r['eligibility']!='UNRESOLVED'],target_official_hosts=hosts,host_mappings=mappings,created_at=now()))
    print(json.dumps(dict(targets=len(targets),hosts=hosts),ensure_ascii=False))
def phase_a():
    dest=D/(P+'-phase-a-raw.json');assert not dest.exists(),'DO_NOT_REPEAT_CAPTURE'
    base=json.loads((D/(P+'-baseline.json')).read_text('utf-8'));dns=[];hosts=[]
    ps=json.loads((D/(P+'-resolve-dnsname-raw.json')).read_text('utf-8-sig'))
    for mapping in base['host_mappings']:
        h=mapping['host'];row=dict(mapping,checked_at=now(),resolved_ipv4=[],resolved_ipv6=[],tcp_443_success=False,remote_address='',tcp_error='',resolver_errors=[])
        pres=[r for r in ps if r['host']==h];pips=sorted({x['IPAddress'] for r in pres for x in r['records'] if x.get('IPAddress')})
        try:ips=sorted({a[4][0] for a in socket.getaddrinfo(h,443,type=socket.SOCK_STREAM)})
        except Exception as e:ips=[];row['resolver_errors'].append(str(e))
        for r in pres:
            pip=sorted({a['IPAddress'] for a in r['records'] if a.get('IPAddress')})
            dns.append(dict(host=h,resolver='Resolve-DnsName_SYSTEM',query_type=r['query_type'],resolved_ipv4=[x for x in pip if ipaddress.ip_address(x).version==4],resolved_ipv6=[x for x in pip if ipaddress.ip_address(x).version==6],classification=[dict(ip=x,classification=classify(x)) for x in pip],error=r.get('error'),checked_at=r['checked_at']))
        dns.append(dict(host=h,resolver='socket.getaddrinfo_SYSTEM',query_type='AF_UNSPEC',resolved_ipv4=[x for x in ips if ipaddress.ip_address(x).version==4],resolved_ipv6=[x for x in ips if ipaddress.ip_address(x).version==6],classification=[dict(ip=x,classification=classify(x)) for x in ips],error=row['resolver_errors'],checked_at=row['checked_at']))
        combined=sorted(set(ips+pips));row['resolved_ipv4']=[x for x in combined if ipaddress.ip_address(x).version==4];row['resolved_ipv6']=[x for x in combined if ipaddress.ip_address(x).version==6]
        row['classification']=[dict(ip=x,classification=classify(x)) for x in combined]
        row['HOST_HTTP_ADMISSION']='YES' if allpublic(ips) and allpublic(pips) else 'NO'
        if row['HOST_HTTP_ADMISSION']=='YES':
            try:
                # Recheck the normal resolver immediately before a normal hostname connection.
                assert allpublic({a[4][0] for a in socket.getaddrinfo(h,443,type=socket.SOCK_STREAM)})
                with socket.create_connection((h,443),timeout=4) as s:
                    row['remote_address']=s.getpeername()[0]
                    row['tcp_443_success']=classify(row['remote_address'])=='PUBLIC_GLOBAL'
            except Exception as e:row['tcp_error']=type(e).__name__+': '+str(e)
        historical_bad=any(classify(x)!='PUBLIC_GLOBAL' for x in mapping['historical_resolution'])
        row['environment_status']=('ENVIRONMENT_BLOCKER_STILL_PRESENT' if row['HOST_HTTP_ADMISSION']=='NO' else 'RESOLUTION_CHANGED_BUT_TRANSPORT_FAILED' if not row['tcp_443_success'] else 'ENVIRONMENT_BLOCKER_RESOLVED' if historical_bad else 'PUBLIC_RESOLUTION_CONFIRMED')
        hosts.append(row);write(P+'-phase-a-raw.json',dict(hosts=hosts,dns=dns,complete=len(hosts)==len(base['host_mappings']),python_version=sys.version,normal_system_stack=True))
        print(json.dumps({k:row[k] for k in ['host','resolved_ipv4','resolved_ipv6','HOST_HTTP_ADMISSION','tcp_443_success','environment_status']},ensure_ascii=False),flush=True)
    csvwrite(P+'-dns.csv',dns);csvwrite(P+'-hosts.csv',hosts)
def fetch():
    import httpx
    from bs4 import BeautifulSoup
    from pypdf import PdfReader
    from urllib.parse import urlsplit,urljoin
    phase=json.loads((D/(P+'-phase-a-raw.json')).read_text('utf-8'));assert phase['complete']
    admitted={r['host'] for r in phase['hosts'] if r['HOST_HTTP_ADMISSION']=='YES'}
    queue=json.loads(pathlib.Path(sys.argv[2]).read_text('utf-8-sig'))
    logpath=D/(P+'-request-manifest.jsonl');log=[json.loads(x) for x in logpath.read_text('utf-8').splitlines()] if logpath.exists() else []
    E=D/'evidence'/P;E.mkdir(parents=True,exist_ok=True)
    (E/'.gitattributes').write_text('* -text\n*.body -diff\n',encoding='utf-8')
    for item in queue:
        if any(x['url']==item['url'] and x['method']==item.get('method','GET') and x.get('json_body')==item.get('json_body') for x in log):continue
        url=item['url'];host=urlsplit(url).hostname;assert host in admitted
        assert not urlsplit(url).username and urlsplit(url).scheme=='https'
        for attempt in range(2):
            if log:time.sleep(0.6)
            row=dict(item,request_id=f'AR{len(log)+1:04d}',transport='LOCAL_SYSTEM_STACK',host=host,method=item.get('method','GET'),started_at=now(),retry_count=attempt,http_status=None,body_sha256=None,raw_path=None,financial_login=False,cookies_reused=False,proxy_used=False,security_guard_bypass=False,source_type='MANAGER_OFFICIAL_DIRECT_FETCH',http_sent=False)
            retry=False
            try:
                ips=sorted({a[4][0] for a in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
                row['resolved_target_ips']=ips;row['target_ip_classification']=[dict(ip=x,classification=classify(x)) for x in ips]
                assert allpublic(ips),'ADDRESS_PREFLIGHT_REJECTION'
                with httpx.Client(verify=True,trust_env=False,follow_redirects=False,timeout=httpx.Timeout(15,connect=6)) as client:
                    with client.stream(row['method'],url,data=item.get('form'),json=item.get('json_body'),headers={'Accept':'text/html,application/json,application/pdf,*/*'}) as response:
                        row['http_sent']=True;row['http_status']=response.status_code
                        row['content_type']=response.headers.get('content-type','');row['location']=urljoin(url,response.headers['location']) if response.headers.get('location') else None
                        row['response_headers']={k:v for k,v in response.headers.items() if k.lower() not in ['set-cookie','authorization']}
                        stream=response.extensions.get('network_stream');peer=stream.get_extra_info('server_addr') if stream else None
                        if not peer and stream:
                            sock=stream.get_extra_info('socket');peer=sock.getpeername() if sock else None
                        row['remote_address']=list(peer) if peer else None
                        assert peer and allpublic([peer[0]]),'PUBLIC_PEER_NOT_VERIFIED'
                        content=bytearray();start=time.monotonic()
                        for chunk in response.iter_bytes():
                            content.extend(chunk);assert len(content)<=8*1024*1024,'BODY_LIMIT';assert time.monotonic()-start<40,'BODY_TIMEOUT'
                body=bytes(content);digest=hashlib.sha256(body).hexdigest();raw=E/(digest+'.body');raw.write_bytes(body)
                row.update(body_sha256=digest,raw_path=raw.relative_to(D).as_posix(),bytes=len(body),complete_response=True)
                if body.startswith(b'%PDF'):
                    pdf=PdfReader(io.BytesIO(body));txt='\n'.join(f'[PAGE {i+1}]\n{p.extract_text() or ""}' for i,p in enumerate(pdf.pages));decoded='';row['pdf_pages']=len(pdf.pages)
                else:
                    try:decoded=body.decode('utf-8')
                    except UnicodeDecodeError:decoded=body.decode('gb18030',errors='replace')
                    soup=BeautifulSoup(decoded,'html.parser');txt=soup.get_text('\n',strip=True)
                    row['links']=[dict(text=a.get_text(' ',strip=True),url=urljoin(url,a['href'])) for a in soup.select('a[href]')]
                    row['scripts']=[urljoin(url,a['src']) for a in soup.select('script[src]')]
                textpath=E/(digest+'.txt');textpath.write_text(txt,encoding='utf-8');row['text_path']=textpath.relative_to(D).as_posix();row['text_sha256']=hashlib.sha256(textpath.read_bytes()).hexdigest()
                # Generic English phrases inside JS libraries are not rendered challenges.
                is_js='javascript' in row['content_type'].lower()
                waf=any(x in decoded.lower() for x in ['cf_app_waf','aliyun_waf_','aliyuncaptcha','acw_sc__v2']) or (not is_js and any(x in txt.lower() for x in ['hashcash_challenge','access denied','访问验证','访问过于频繁','请完成安全验证']))
                row['waf_indicator']=waf
                parameter_error=not is_js and '"ARG_ERR"' in decoded
                row['access_result']='WAF_OR_ANTI_BOT' if waf else 'APPLICATION_PARAMETER_VALIDATION_FAILURE' if parameter_error else 'HTTP_SECURITY_POLICY_BLOCK' if row['http_status'] in [401,403,405,412,429] else 'ACCESS_RESOLVED' if row['http_status']==200 else 'REDIRECT_REQUIRES_ADMITTED_TARGET' if 300<=row['http_status']<400 else 'HTTP_ERROR'
                retry=row['http_status']>=500 and attempt==0
            except Exception as e:
                row.update(error_type=type(e).__name__,error=str(e),access_result='ENVIRONMENT_RESOLUTION_BLOCKER_STILL_PRESENT' if isinstance(e,AssertionError) and 'PREFLIGHT' in str(e) else 'TLS_OR_TRANSPORT_FAILURE')
                if isinstance(e,httpx.TransportError) and not row['http_sent']:row['http_sent']='UNKNOWN_NO_RESPONSE_HEADERS'
                retry=isinstance(e,(httpx.TimeoutException,TimeoutError)) and attempt==0
            row['finished_at']=now();row['retry_scheduled']=retry
            with logpath.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
            log.append(row);print(json.dumps({k:row.get(k) for k in ['request_id','url','http_status','access_result','bytes','error']},ensure_ascii=False),flush=True)
            if not retry:break
    csvwrite(P+'-http.csv',[{k:r.get(k) for k in ['request_id','manager','share_codes','purpose','url','host','method','started_at','finished_at','resolved_target_ips','remote_address','http_status','access_result','retry_count','body_sha256','raw_path','text_path','error']} for r in log])
if __name__=='__main__':globals()[sys.argv[1]]()
