"""Offline checks of the FAIL disposition and evidence package; never business PASS."""
import ast, csv, hashlib, ipaddress, json, pathlib, subprocess, sys
from datetime import datetime, timezone

D = pathlib.Path(__file__).resolve().parent
ROOT = D.parent.parent
P = 'FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'
SOURCE = '0d0f0c7a8a05c87adf388e3a8152510115df6dbf'
BASE = 'FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv'

def read(name):
    return json.loads((D/name).read_text('utf-8-sig'))

def rows(name):
    with (D/name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def counts(data):
    return {k: sum(x['eligibility']==k for x in data) for k in ['CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED']}

def write(name, value):
    (D/name).write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))

baseline = rows(BASE)
canonical = rows(P+'-79-row-preserved-baseline.csv')
assert baseline == canonical
assert len(canonical) == len({r['share_code'] for r in canonical}) == 79
source_blob = subprocess.run(['git','cat-file','blob',SOURCE+':docs/work-units/'+BASE],cwd=ROOT,capture_output=True,check=True).stdout
assert hashlib.sha256(source_blob).hexdigest() == sha(D/BASE)
sp = rows(P+'.csv')
before = [r for r in baseline if r['target_index']=='SP500']
assert len(sp) == len({r['share_code'] for r in sp}) == 21
assert all({k:r[k] for k in old} == old for old,r in zip(before,sp))
targets = [r for r in sp if r['share_code'] in {'007721','007722','022523'}]
assert len(targets)==3 and all(r['eligibility']=='UNRESOLVED' and r['phase_a_direct_sales_determination']=='NOT_PROVEN_CURRENT' and r['phase_a_business_promotion_approved']=='NO' for r in targets)
summary = read(P+'.json')['summary']
assert summary['SP500']==counts(sp)==dict(CURRENTLY_AVAILABLE=4,TEMPORARY_CURRENT_EXCLUSION=14,INELIGIBLE=0,UNRESOLVED=3)
assert summary['FULL79']==counts(canonical)==dict(CURRENTLY_AVAILABLE=22,TEMPORARY_CURRENT_EXCLUSION=39,INELIGIBLE=2,UNRESOLVED=16)
assert summary['PHASE_A_REVIEW']=='FAIL' and summary['SP500_CURRENT_DIRECT_SALES_SCOPE']=='PARTIAL'
assert summary['SOURCE02_STATUS']=='NOT_PASS' and summary['BUSINESS_STATE_PROMOTIONS']==0
review = read(P+'-accuracy-review.json')
assert review['verdict']=='FAIL' and review['phase_b_authorized'] is False
mapping = {x['original_path']:x for x in read(P+'-rejected-candidate-map.json')}
for item in review['candidate_snapshot']['candidate_hashes']:
    original = ROOT/item['path']
    key = original.relative_to(D).as_posix()
    resolved = D/mapping[key]['preserved_path'] if key in mapping else original
    assert sha(resolved)==item['sha256'], item['path']
for item in rows(P+'-evidence.csv'):
    assert sha(D/item['raw_path'])==item['source_sha256']
hosts = {x['host']:x for x in read(P+'-phase-a-raw.json')['hosts']}
assert len(hosts)==3
assert all(x['HOST_HTTP_ADMISSION']=='YES' and x['tcp_443_success'] and all(ipaddress.ip_address(a['ip']).is_global for a in x['classification']) for x in hosts.values())
log = [json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
assert len(log)==8
for req in log:
    assert sha(D/req['raw_path'])==req['body_sha256']
    assert sha(D/req['text_path'])==req['text_sha256']
    assert datetime.fromisoformat(req['started_at'])>=datetime.fromisoformat(hosts[req['host']]['checked_at'])
    assert ipaddress.ip_address(req['remote_address'][0]).is_global
    assert all(ipaddress.ip_address(ip).is_global for ip in req['resolved_target_ips'])
    assert all(req[k] is False for k in ['financial_login','cookies_reused','proxy_used','security_guard_bypass'])
assert sum(x['access_result']=='ACCESS_RESOLVED' for x in log)==4
assert sum(x['access_result']=='WAF_OR_ANTI_BOT' for x in log)==4
direct = read('evidence/'+P+'/TH-022523-public-direct-entry-observation.json')
assert direct['result']=='REDIRECT_TO_LOGIN_REQUIRED' and direct['exact_share_catalog_visible'] is False
assert direct['financial_login_used'] is False and direct['form_fields_filled'] is False
assert datetime.fromisoformat(direct['observed_at']) >= datetime.fromisoformat(hosts['etrade.thfund.com.cn']['checked_at'])
assert not list(D.glob('FUND-NASDAQ100-RESIDUAL-REVIEW-20261018*'))
assert not (D/'FUND-CURRENT-DIRECT-SALES-NDX-REVISION-20261018-results.csv').exists()
assert not (D/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-NDX-REVISION.csv').exists()
assert not (D/'FUND-NAV-SOURCE-NEXT-INPUT-20261018-NDX-REVISION.csv').exists()
gate = subprocess.run([sys.executable,str(D/(P+'-capture.py')),'dns','B'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
assert gate.returncode!=0 and 'PHASE_A_REVIEW_GATE_NOT_PASSED' in gate.stderr
rebuild = subprocess.run([sys.executable,str(D/(P+'-build.py'))],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
assert rebuild.returncode!=0 and 'PHASE_A_REVIEW_FAIL' in rebuild.stderr
for f in D.glob(P+'*.py'):
    ast.parse(f.read_text('utf-8-sig'))
result = dict(PACKAGING_CHECKS='PASS',PHASE_A_REVIEW='FAIL',PHASE_B='NOT_STARTED',checked_at=datetime.now(timezone.utc).isoformat(),source_blob_exact=True,canonical79_all_original_fields_unchanged=True,sp50021_all_original_fields_unchanged=True,review_snapshot_hashes_verified=len(review['candidate_snapshot']['candidate_hashes']),source_evidence_hashes_verified=len(rows(P+'-evidence.csv')),http_raw_and_text_hashes_verified=8,normal_host_admissions=3,rejected_business_promotions=3,phase_b_guard_test='BLOCKED_BEFORE_NETWORK',candidate_rebuild_guard_test='BLOCKED_BEFORE_OUTPUT',source02='NOT_PASS')
write(P+'-verification.json',result)
files = sorted(set(D.glob(P+'*'))|set((D/'evidence'/P).rglob('*'))|{D/'.gitattributes'})
files = [f for f in files if f.is_file() and f.name!=P+'-sha256.json']
write(P+'-sha256.json',dict(scope='Final FAIL disposition package and rejected candidate snapshots; this is not a business PASS.',algorithm='SHA256',files={f.relative_to(ROOT).as_posix():sha(f) for f in files}))
print(json.dumps(result,ensure_ascii=False,indent=2))
