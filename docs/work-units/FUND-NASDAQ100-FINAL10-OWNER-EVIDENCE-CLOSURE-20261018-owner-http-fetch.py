"""One ordinary GET to the exact HTTP notice URL explicitly provided by Owner."""
import hashlib, importlib.util, io, json, pathlib, socket, datetime
import httpx
from pypdf import PdfReader
D=pathlib.Path(__file__).resolve().parent
P='FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018'
URL='http://www.byfunds.com/2026/wsnotice/20260924/86ef8dc72fc44fc1b4966c76acdaf383.pdf'
spec=importlib.util.spec_from_file_location('normal',D/'FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-capture.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
log=D/(P+'-request-manifest.jsonl')
records=[json.loads(x) for x in log.read_text('utf-8').splitlines()]
assert not any(r['url']==URL for r in records),'NO_REPEAT_URL'
row=dict(request_id=f'AR{len(records)+1:04d}',manager='宝盈基金管理有限公司',share_codes=['019736','019737'],
         url=URL,host='www.byfunds.com',method='GET',transport='LOCAL_SYSTEM_STACK_OWNER_EXPLICIT_HTTP_URL',
         source_type='MANAGER_OFFICIAL_DIRECT_FETCH',purpose='OWNER_EXPLICIT_HTTP_NOTICE_ORIGINAL',
         started_at=m.now(),http_status=None,raw_path=None,body_sha256=None,financial_login=False,
         cookies_reused=False,proxy_used=False,security_guard_bypass=False,retry_count=0)
try:
    ips=sorted({a[4][0] for a in socket.getaddrinfo(row['host'],80,type=socket.SOCK_STREAM)})
    assert m.allpublic(ips),'NONPUBLIC_DNS'
    row['resolved_target_ips']=ips
    with socket.create_connection((row['host'],80),timeout=4) as s:
        row['tcp80_peer']=s.getpeername()[0];assert m.classify(row['tcp80_peer'])=='PUBLIC_GLOBAL'
    with httpx.Client(verify=True,trust_env=False,follow_redirects=False,timeout=15) as c:
        with c.stream('GET',URL,headers={'Accept':'application/pdf,*/*'}) as res:
            row['http_status']=res.status_code;row['content_type']=res.headers.get('content-type')
            row['location']=res.headers.get('location')
            stream=res.extensions.get('network_stream');peer=stream.get_extra_info('server_addr')
            row['remote_address']=list(peer);assert m.allpublic([peer[0]])
            data=bytearray()
            for chunk in res.iter_bytes():
                data.extend(chunk);assert len(data)<=8*1024*1024
    body=bytes(data);h=hashlib.sha256(body).hexdigest();p=D/'evidence'/P/(h+'.body');p.write_bytes(body)
    row.update(body_sha256=h,raw_path=p.relative_to(D).as_posix(),bytes=len(body))
    if body.startswith(b'%PDF'):
        pdf=PdfReader(io.BytesIO(body));text='\n'.join(f'[PAGE {i+1}]\n{page.extract_text() or ""}' for i,page in enumerate(pdf.pages))
        tp=p.with_suffix('.txt');tp.write_text(text,encoding='utf-8')
        row.update(text_path=tp.relative_to(D).as_posix(),pdf_pages=len(pdf.pages))
    row['access_result']='ACCESS_RESOLVED' if row['http_status']==200 and body.startswith(b'%PDF') else 'REDIRECT_NOT_FOLLOWED' if 300<=row['http_status']<400 else 'HTTP_SECURITY_POLICY_BLOCK' if row['http_status'] in [403,405] else 'HTTP_OR_CONTENT_ERROR'
except Exception as e:
    row.update(access_result='TRANSPORT_TOOL_FAILURE',error_type=type(e).__name__,error=str(e))
row['finished_at']=m.now()
with log.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
print(json.dumps(row,ensure_ascii=False))
