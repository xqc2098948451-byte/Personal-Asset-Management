"""R3 research-only primitives. No production imports or account state."""
import collections, csv, hashlib, importlib.util, json, subprocess
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, unquote

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
P = 'FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018'
R2 = 'FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017'
O = 'FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
M = 'FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-R3'
G = 'FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-R3'
MAIN = 'f8755c497314995171a86ea1c009ebcef819b83c'
OLD_MAIN = 'a949d88ca81d8994a033aa795a80c85876ac7181'
R2_SHA = '0ba1fc7e41e3cfa6b1fab8044363543bcc055ec8'
BRANCH = 'fund-current-direct-sales-phase-b-r3-20261018'
ALLOWED_GROUPS = {'DIRECT_SALES_ELIGIBILITY', 'PURCHASE_STATUS', 'PURCHASE_LIMIT'}

def read(n): return json.loads((D/n).read_text('utf-8-sig'))
def write(n, v): (D/n).write_bytes((json.dumps(v, ensure_ascii=False, indent=2)+'\n').replace('\n','\r\n').encode('utf-8'))
def rows(n):
    with (D/n).open(encoding='utf-8-sig', newline='') as f: return list(csv.DictReader(f))
def csv_write(n, values, fields=None):
    values=list(values)
    fields=fields or list(dict.fromkeys(k for r in values for k in r))
    with (D/n).open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f, fieldnames=fields);w.writeheader()
        for r in values:
            w.writerow({k:json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(v): return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()
def normalized_url(url):
    u=urlsplit(url)
    # Preserve parameter order and semantic query; remove fragment/default port only.
    host=(u.hostname or '').lower();port=u.port
    netloc=host+(f':{port}' if port and (u.scheme,port) not in [('https',443),('http',80)] else '')
    return urlunsplit((u.scheme.lower(),netloc,unquote(u.path or '/'),unquote(u.query),''))
def old_records():
    s=importlib.util.spec_from_file_location('phase_b_common_r3',D/(O+'-common.py'))
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    rec=m.records()
    for line in (D/(R2+'-request-manifest.jsonl')).read_text('utf-8').splitlines():
        r=json.loads(line);rec[r['request_id']]=dict(r,url=r['URL'],body_sha256=r.get('body_hash'))
    for rid,meta in read(R2+'-doc-extraction.json').items():
        # Word extraction's "method" is not an HTTP verb.
        rec[rid].update({k:v for k,v in meta.items() if k!='method'})
        rec[rid]['document_extraction_method']=meta.get('method')
    return rec
def valid_raw(r):
    historical=r.get('HTTP_status')=='UNKNOWN_RETAINED_METADATA_NOT_EXPOSED' and r.get('provenance')=='REUSED_HISTORICAL_OFFICIAL_RAW_NO_NEW_REQUEST'
    if (r.get('HTTP_status')!=200 and not historical) or r.get('error_type') or r.get('host_stop') or not r.get('raw_path'):return False
    p=D/r['raw_path']
    if not p.exists() or sha(p)!=r.get('body_sha256'):return False
    sample=p.read_bytes().lower()
    if historical and not (sample.startswith(b'%pdf') and sample.rstrip().endswith(b'%%eof')):return False
    return not any(x in sample for x in [b'cf_app_waf',b'aliyun_waf_',b'aliyuncaptcha',b'acw_sc__v2'])

def init():
    assert git('rev-parse','origin/main')==MAIN,'BLOCKED_BY_NEW_MAIN_DRIFT'
    assert git('rev-parse',MAIN+'^')==OLD_MAIN
    changed=git('diff','--name-only',OLD_MAIN,MAIN).splitlines()
    assert changed and all(x.startswith('docs/investment-framework/') for x in changed),'BLOCKED_BY_NEW_MAIN_DRIFT'
    assert git('branch','--show-current')==BRANCH
    rs=rows(R2+'-results.csv');un=rows(R2+'-unresolved.csv');ls=rows(R2+'-limit-scope.csv')
    typed=read(R2+'.json')['results']
    assert len(rs)==len({r['share_code'] for r in rs})==79
    assert collections.Counter(r['eligibility'] for r in rs)==dict(CURRENTLY_AVAILABLE=20,TEMPORARY_CURRENT_EXCLUSION=28,INELIGIBLE=2,UNRESOLVED=29)
    assert {r['share_code'] for r in un}=={r['share_code'] for r in rs if r['eligibility']=='UNRESOLVED'}
    targets=[r['share_code'] for r in ls if r['eligibility']=='CURRENTLY_AVAILABLE' and r['purchase_limit_resolution']=='LIMIT_SCOPE_PARTIAL']
    assert len(targets)==3
    reason_map={'SHARE_NOT_FOUND_ON_CURRENT_STATUS_PAGE':'STATUS_BINDING_INSUFFICIENT'}
    reasons=collections.Counter(reason_map.get(r['primary_unresolved_reason'],r['primary_unresolved_reason']) for r in un)
    assert sorted(reasons.values())==[2,3,24]
    rec=old_records();index=[]
    for rid,r in rec.items():
        if r.get('url') and r.get('raw_path') and (D/r['raw_path']).exists():
            index.append(dict(request_id=rid,normalized_url=normalized_url(r['url']),body_sha256=r.get('body_sha256'),raw_path=r['raw_path'],text_path=r.get('text_path'),HTTP_status=r.get('HTTP_status'),valid_complete_official_raw=valid_raw(r),method=r.get('method','GET'),form=r.get('form')))
    write(P+'-cache-index.json',index)
    inventory=[]
    managers=sorted({r['manager_name'] for r in un}|{r['manager_name'] for r in ls if r['share_code'] in targets})
    for manager in managers:
        codes=[r['share_code'] for r in un if r['manager_name']==manager]
        scope=[r['share_code'] for r in ls if r['manager_name']==manager and r['share_code'] in targets]
        ids=list(dict.fromkeys(x for r in typed if r['share_code'] in codes+scope for x in r.get('current_check_request_ids',[])+r.get('r2_request_ids',[])))
        previous=[dict(request_id=i,url=rec[i]['url'],HTTP_status=rec[i].get('HTTP_status'),body_sha256=rec[i].get('body_sha256'),error=rec[i].get('error'),host_stop=rec[i].get('host_stop',False)) for i in ids if i in rec]
        inventory.append(dict(manager=manager,unresolved_share_count=len(codes),share_codes=codes,limit_scope_share_codes=scope,primary_failure_reason=sorted({reason_map.get(r['primary_unresolved_reason'],r['primary_unresolved_reason']) for r in un if r['manager_name']==manager}),previous_requests=previous,previous_urls=[x['url'] for x in previous],previous_http_status=[x['HTTP_status'] for x in previous],previous_body_hashes=[x['body_sha256'] for x in previous],maximum_primary_paths=1,maximum_alternate_paths=2))
    write(P+'-manager-inventory.json',inventory)
    inputs=[R2+x for x in ['-results.csv','-unresolved.csv','-limit-scope.csv','-evidence.csv','-manager-summary.csv','-request-manifest.jsonl','.json','-sha256.json']]+['FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.json','FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.csv','FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261017-R2.csv']
    write(P+'-baseline.json',dict(source_r2_sha=R2_SHA,current_main_sha=MAIN,old_main_sha=OLD_MAIN,main_direct_child=True,main_diff_paths=changed,main_drift_classification='NON_INTERFERING_DOCUMENTATION_ONLY',input_sha256={n:sha(D/n) for n in inputs},source01_sha256=sha(ROOT/'backend/pam/market/data/source01-v1.json'),input_rows=79,targeted_unresolved=[r['share_code'] for r in un],targeted_limit_scope=targets,regression_only_codes=[r['share_code'] for r in rs if r['share_code'] not in {x['share_code'] for x in un}|set(targets)],input_reason_counts=dict(reasons),input_reason_alias=reason_map,cache_record_count=len(index),valid_cache_record_count=sum(x['valid_complete_official_raw'] for x in index)))
    print(json.dumps(dict(input_rows=79,reason_counts=reasons,scope_targets=targets,manager_groups=len(inventory),regression_only=47,cache_records=len(index)),ensure_ascii=False))

if __name__=='__main__': init()
