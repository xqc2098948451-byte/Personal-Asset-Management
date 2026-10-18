"""Bounded, serial EID evidence acquisition. Research only; no runtime adapter."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, urljoin
import csv, hashlib, json, sys, time
import requests
from bs4 import BeautifulSoup

D = Path(__file__).resolve().parent
ROOT = D.parents[1]
P = 'SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018'
E = D / 'evidence' / P
M = D / (P + '-request-manifest.jsonl')
HOST = 'eid.csrc.gov.cn'

def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def rows(p): return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def records(): return [json.loads(x) for x in M.read_text('utf-8').splitlines() if x] if M.exists() else []
def canonical(u):
    p = urlsplit(u)
    assert p.hostname == HOST and p.scheme in ('http', 'https') and p.port in (None, 80, 443)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path, urlencode(sorted((k,v) for k,v in parse_qsl(p.query, keep_blank_values=True) if k.lower() != 'rnd')), ''))
def local(p):
    p = str(p).replace('\\', '/')
    if '/docs/work-units/' in p: return D / p.split('/docs/work-units/',1)[1]
    return ROOT / p if p.startswith('docs/work-units/') else D / p
def append(r):
    E.mkdir(parents=True, exist_ok=True)
    with M.open('a', encoding='utf-8', newline='\n') as f: f.write(json.dumps(r, ensure_ascii=False, separators=(',',':'))+'\n')
def reuse(u, path, digest, retrieved_at, provenance, method='GET', form=None):
    if any(r['canonical_url']==canonical(u) for r in records()): return
    p = local(path); b = p.read_bytes()
    assert sha(b)==digest, str(p)
    append(dict(request_id='R%04d'%(len(records())+1),network_request=False,origin='REUSED_VERIFIED_EID_RAW',url=u,canonical_url=canonical(u),
        method=method,form=form,http_status=200,body_sha256=digest,raw_path=p.relative_to(ROOT).as_posix(),retrieved_at=retrieved_at,
        reused_at=now(),provenance=provenance,retry_count=0))
def init():
    obs=json.loads((D/'SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json').read_text('utf-8-sig'))
    for o in obs:
        if urlsplit(o['source_url']).hostname!=HOST or not o.get('hash_verified'): continue
        reuse(o['source_url'],o['raw_path'],o['body_or_rendered_artifact_sha256'],o['retrieved_at'],dict(artifact='SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json',observation_id=o['observation_id'],receipt=o.get('recent_automated_receipt')))
    n=D/'FUND-EID-NAV-VALIDATION-20261018-request-manifest.jsonl'
    for r in [json.loads(x) for x in n.read_text('utf-8').splitlines() if x]:
        if r.get('http_status')==200 and r.get('raw_path'):
            reuse(r['url'],r['raw_path'],r['body_sha256'],r.get('retrieved_at') or r.get('finished_at') or r.get('started_at'),dict(artifact=n.name,request_id=r['request_id']),r.get('method','GET'),r.get('form'))
    print(json.dumps({'reused_raw_urls':len(records())}))
def capture(u,purpose):
    cu=canonical(u)
    old=records()
    prior=[r for r in old if r['canonical_url']==cu]
    if prior:return prior[-1]
    if any(r.get('security_stop') for r in old): raise RuntimeError('EID security response retained; stop further network requests')
    net=[r for r in old if r['network_request']]
    if net:
        elapsed=datetime.now(timezone.utc).timestamp()-datetime.fromisoformat(net[-1]['started_at']).timestamp()
        time.sleep(max(0,5.15-elapsed))
    start=now(); b=None; status=None; headers={}; error=None
    s=requests.Session(); s.trust_env=False
    try:
        res=s.get(cu,timeout=(10,30),allow_redirects=False,headers={'User-Agent':'PAM-EID-Source-Consolidation/1.0','Accept':'*/*'})
        status=res.status_code; b=res.content
        headers={k:v for k,v in res.headers.items() if k.lower() in ('content-type','content-length','date','location','retry-after')}
        if len(b)>16*1024*1024: raise ValueError('Public response exceeds research bound')
    except requests.RequestException as ex: error=type(ex).__name__+': '+str(ex)
    finally:s.close()
    end=now(); h=sha(b) if b is not None else None
    ep=E/'raw'/(h+'.body') if h else None
    if ep:
        ep.parent.mkdir(parents=True,exist_ok=True)
        if not ep.exists():ep.write_bytes(b)
    stop=status in (401,403,405,412,429) or bool(b and any(x in b.lower() for x in (b'<title>waf',b'web application firewall',b'access denied')))
    r=dict(request_id='N%04d'%(len(net)+1),network_request=True,origin='NEW_NETWORK',url=cu,canonical_url=cu,method='GET',started_at=start,finished_at=end,retrieved_at=end,
        http_status=status,body_sha256=h,raw_path=ep.relative_to(ROOT).as_posix() if ep else None,purpose=purpose,response_headers=headers,error=error,
        security_stop=stop,retry_count=0,redirect_count=0,financial_login_used=False,security_bypass_used=False,cookies_reused=False,environment_proxy=False)
    append(r)
    print(json.dumps(dict(request_id=r['request_id'],status=status,path=urlsplit(cu).path,purpose=purpose,security_stop=stop,error=error),ensure_ascii=False),flush=True)
    return r
def detail_map():
    f=rows(D/'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv')
    meta=rows(D/'FUND-EID-METADATA-20261016-normalized-metadata.csv')
    for c in sorted({r['parent_code'] for r in f}):
        ids={r['fundId'] for r in meta if r['fundCode']==c}; assert len(ids)==1,(c,ids)
        r=capture('http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+next(iter(ids)), 'Exact-share sections and public disclosure links for frozen parent '+c)
        if r['http_status']!=200: break
def details():
    for r in records():
        if r['http_status']==200 and urlsplit(r['url']).path.endswith('/fund_detail.do'):
            yield r,BeautifulSoup((ROOT/r['raw_path']).read_bytes(),'html.parser')
def discoveries():
    result=[]
    for r,soup in details():
        pc=soup.select_one('#sp_fundCode').get_text(strip=True)
        for a in soup.select('a[href*="instance_show_pdf_id.do"]'):
            tr=a.find_parent('tr'); text=tr.get_text(' ',strip=True); dates=__import__('re').findall(r'\d{4}-\d{2}-\d{2}',text)
            result.append(dict(parent_code=pc,url=canonical(urljoin(r['url'],a['href'])),title=' '.join(a.get_text(' ',strip=True).split()),document_date=dates[-1] if dates else '',detail_request_id=r['request_id']))
    (E/'discovery.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'disclosed_documents':len(result),'parents':len({r['parent_code'] for r in result})}))
def latest_legal():
    ds=json.loads((E/'discovery.json').read_text('utf-8'))
    parents=sorted({x['parent_code'] for x in ds},key=lambda c:(c not in ('161125','018966'),c))
    for pc in parents:
        docs=sorted((x for x in ds if x['parent_code']==pc and '招募说明书' in x['title']),key=lambda x:x['document_date'],reverse=True)
        if not docs:continue
        r=capture(docs[0]['url'],'Latest EID prospectus from observed detail; '+pc+'; '+docs[0]['document_date'])
        if r['http_status']!=200:break
def report_query(code,typ='FC',offset=0,start='2026-09-01',end='2026-10-18'):
    vals=[('sEcho',1),('iColumns',6),('sColumns',''),('iDisplayStart',offset),('iDisplayLength',20)]
    vals += [('mDataProp_'+str(i),x) for i,x in enumerate(('fundCode','fundId','reportName','organName','reportDesp','reportSendDate'))]
    vals += [('fundType',''),('reportType',typ),('reportYear',''),('fundCompanyShortName',''),('fundCode',code),('fundShortName',''),('startUploadDate',start),('endUploadDate',end)]
    return 'http://eid.csrc.gov.cn/fund/disclose/advanced_search_report.do?'+urlencode({'aoData':json.dumps([{'name':k,'value':v} for k,v in vals],ensure_ascii=False,separators=(',',':'))})
def catalogs():
    for pc in sorted({r['parent_code'] for r in rows(D/'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv')}):
        offset=0
        while True:
            r=capture(report_query(pc,offset=offset),'Complete paged EID FC metadata 2026-09-01..2026-10-18; parent '+pc+'; no title search filter')
            if r['http_status']!=200:return
            data=json.loads((ROOT/r['raw_path']).read_text('utf-8'))
            if 'aaData' not in data:raise ValueError(data)
            print(json.dumps({'parent':pc,'offset':offset,'total':data['iTotalRecords'],'received':len(data['aaData'])}),flush=True)
            offset+=len(data['aaData'])
            if offset>=int(data['iTotalRecords']) or not data['aaData']:break
def nav_query(code):
    vals=[('sEcho',1),('iColumns',5),('sColumns',''),('iDisplayStart',0),('iDisplayLength',20)]
    vals += [('mDataProp_'+str(i),x) for i,x in enumerate(('fund','fund','fund','fund','valuationDate'))]
    vals += [('fundType','all'),('fundCompanyShortName',''),('fundCode',code),('fundName',''),('startDate','2026-09-18'),('endDate','2026-10-18')]
    return 'http://eid.csrc.gov.cn/fund/disclose/getPublicFundJZInfoMore.do?'+urlencode({'aoData':json.dumps([{'name':k,'value':v} for k,v in vals],separators=(',',':'))})
def missing_identities():
    import re
    found=set()
    for r,s in details():
        found.add(s.select_one('#sp_fundCode').get_text(strip=True))
        for div in s.select('div[id^="isShowClassification"]'):
            a=div.select('a[href*="list_net_classification.do"]')
            if a:
                match=re.search(r'\((\d{6})\)',a[0].parent.parent.get_text(' ',strip=True))
                if match:found.add(match[1])
    for r in records():
        if 'getPublicFundJZInfoMore.do?' in r['url'] and r['http_status']==200:
            j=json.loads((ROOT/r['raw_path']).read_text('utf-8'))
            for x in j['aaData']:
                if x.get('code') and x.get('fund',{}).get('idStr'):found.add(x['code'])
    for x in rows(D/'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'):
        if x['share_code'] not in found:
            r=capture(nav_query(x['share_code']),'Exact-code EID fund.idStr identity query, not WU014 NAV admission; '+x['share_code'])
            if r['http_status']!=200:return
def notice_queue():
    import re
    ds=json.loads((E/'discovery.json').read_text('utf-8'))
    selected=[]
    for pc in sorted({x['parent_code'] for x in ds}):
        # Select substantive own-fund transaction notices, retaining all metadata separately.
        candidates=[x for x in ds if x['parent_code']==pc and re.search('申购|直销|份额',x['title']) and not re.search('代办|代理|代销|新增|部分货币|关联|承销|基金经理|非港股通|境外主要|10月19日|节假日',x['title'])]
        candidates.sort(key=lambda x:x['document_date'],reverse=True)
        selected.extend(candidates[:2])
        # A different currency's most recent suspension must not be replaced by RMB.
        selected.extend(x for x in candidates[2:] if '美元' in x['title'])
    (E/'notice-fetch-plan.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2)+'\n','utf-8')
    for x in selected:
        r=capture(x['url'],'Own-fund EID notice body; '+x['parent_code']+'; '+x['document_date']+'; '+x['title'][:80])
        if r['http_status']!=200:return
def supplement():
    ds=json.loads((E/'discovery.json').read_text('utf-8'))
    queue=[x for x in ds if x['parent_code'] in ('161125','018966') and '基金产品资料概要' in x['title'] and x['document_date'] in ('2026-08-11','2026-08-14')]
    for iid,purpose in [('1487831','050025 A/C complete suspension; fills class-specific chronology'),('1465096','050025 A/C preceding resumption; exact USD and CNY code table'),('1585901','018966 direct-sales specific preceding limit; exact-share scope')]:
        queue.append(dict(url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid='+iid,title=purpose,parent_code=purpose[:6],document_date='SEE_OBSERVED_DETAIL_DISCOVERY'))
    for x in queue:
        r=capture(x['url'],'Supplement from observed EID detail links; '+x['parent_code']+'; '+x['title'])
        if r['http_status']!=200:return
def chronology_catalogs():
    ds=json.loads((E/'notice-fetch-plan.json').read_text('utf-8'))
    starts={pc:min(x['document_date'] for x in ds if x['parent_code']==pc) for pc in {x['parent_code'] for x in ds}}
    starts.update({'050025':'2026-04-09','040046':'2025-03-05'})
    for pc,start in sorted(starts.items()):
        offset=0
        while True:
            r=capture(report_query(pc,offset=offset,start=start),'EID own-fund chronology metadata since earliest retained controlling/predecessor notice; '+pc+'; '+start)
            if r['http_status']!=200:return
            data=json.loads((ROOT/r['raw_path']).read_text('utf-8')); offset+=len(data['aaData'])
            print(json.dumps({'chronology_parent':pc,'since':start,'rows':len(data['aaData']),'total':data['iTotalRecords']}),flush=True)
            if offset>=int(data['iTotalRecords']) or not data['aaData']:break
def final_bodies():
    ds=json.loads((E/'discovery.json').read_text('utf-8'))
    # Currency-specific summaries bridge exact code/class/currency without frozen values.
    for pc in ('161130','050025','018064','015299'):
        docs=[x for x in ds if x['parent_code']==pc and '基金产品资料概要' in x['title']]
        latest=max(x['document_date'] for x in docs)
        for x in docs:
            if x['document_date']!=latest:continue
            r=capture(x['url'],'Exact-share currency/code summary from detail; '+pc+'; '+x['document_date'])
            if r['http_status']!=200:return
    for iid,pc in [('1411046','016055'),('1588878','019441'),('1413003','040046'),('1235546','040046'),('1590895','270042'),('1408553','161125'),('1408555','161130')]:
        r=capture('http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid='+iid,'Observed disclosure metadata: chronology/calendar or exact USD suspension; '+pc)
        if r['http_status']!=200:return
def xbrl_legal(code):
    q=json.loads((D/'FUND-EID-METADATA-20261016-query-profile.json').read_text('utf-8'))
    vals=q['parameters']
    for x in vals:
        if x['name'] in ('reportYear','reportTypeCode','fundCode','startUploadDate','endUploadDate'):
            x['value']={'reportYear':'','reportTypeCode':'FA','fundCode':code,'startUploadDate':'','endUploadDate':'2026-10-18'}[x['name']]
    u=q['base_url']+'?'+urlencode({'aoData':json.dumps(vals,ensure_ascii=False,separators=(',',':'))})
    capture(u,'Observed EID XBRL catalogue schema; legal FA query for exact parent '+code+'; compare PDF catalogue zero-result')
def xbrl_view(iid):
    r=capture('http://eid.csrc.gov.cn/fund/disclose/instance_html_view.do?instanceid='+iid,'Observed public XBRL instance '+iid)
    if r['http_status']==302:
        loc=r.get('response_headers',{}).get('Location','');p=urlsplit(loc)
        if p.hostname==HOST and p.path.startswith('/xbrl/REPORT/HTML/') and p.path.endswith('.html'):
            capture(loc,'Normal same-host official static disclosure Location from '+r['request_id']+'; instance '+iid)
if __name__=='__main__':
    action=sys.argv[1]
    if action=='init':init()
    elif action=='details':detail_map();discoveries()
    elif action=='get':capture(sys.argv[2],sys.argv[3])
    elif action=='discover':discoveries()
    elif action=='legal':latest_legal()
    elif action=='catalogs':catalogs()
    elif action=='identities':missing_identities()
    elif action=='notices':notice_queue()
    elif action=='supplement':supplement()
    elif action=='chronology':chronology_catalogs()
    elif action=='final-bodies':final_bodies()
    elif action=='xbrl-legal':xbrl_legal(sys.argv[2])
    elif action=='xbrl-view':xbrl_view(sys.argv[2])
    elif action=='report':capture(report_query(sys.argv[2],sys.argv[3],start='',end='2026-10-18'),'Observed EID report query; exact parent '+sys.argv[2])
