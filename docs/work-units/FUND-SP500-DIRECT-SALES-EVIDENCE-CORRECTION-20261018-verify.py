"""Offline conservation, source, exact-share and research-scope verification."""
import ast, csv, hashlib, ipaddress, json, pathlib, re, subprocess, sys
from datetime import datetime, timezone

D=pathlib.Path(__file__).resolve().parent;ROOT=D.parent.parent
P='FUND-SP500-DIRECT-SALES-EVIDENCE-CORRECTION-20261018'
OLD='FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'
FULL='FUND-CURRENT-DIRECT-SALES-SP500-CORRECTION-20261018-results.csv'
SOURCE='bfb5cf3d718363e62734c07d2ef6002798642ed4'
TARGETS={'007721','007722','022523'}

def read(name):
    return json.loads((D/name).read_text('utf-8-sig'))

def rows(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def counts(data):
    return {k:sum(r['eligibility']==k for r in data) for k in ['CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED']}

def write(name,value):
    (D/name).write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))

mode=sys.argv[1] if len(sys.argv)>1 else 'final'
assert mode in {'preflight','final'}
baseline_name=OLD+'-79-row-preserved-baseline.csv'
blob=subprocess.run(['git','cat-file','blob',SOURCE+':docs/work-units/'+baseline_name],cwd=ROOT,capture_output=True,check=True).stdout
assert hashlib.sha256(blob).hexdigest()==sha(D/baseline_name)
baseline=rows(baseline_name);full=rows(FULL);sp=rows(P+'.csv')
assert len(full)==len({r['share_code'] for r in full})==79
assert [r['share_code'] for r in baseline]==[r['share_code'] for r in full]
assert len(sp)==len({r['share_code'] for r in sp})==21
assert sp==[r for r in full if r['target_index']=='SP500']
changed=[]
for old,new in zip(baseline,full):
    if any(new[k]!=v for k,v in old.items()):
        changed.append(old['share_code'])
    if old['share_code'] not in TARGETS:
        assert all(new[k]==v for k,v in old.items())
        assert all(v=='' for k,v in new.items() if k not in old)
assert set(changed)==TARGETS
ndx=[r for r in full if r['target_index']=='NASDAQ100']
assert len(ndx)==58
summary=read(P+'.json')['summary'];snap=read(P+'-review-input.json')
assert summary['SP500']==snap['SP500']==counts(sp)==dict(CURRENTLY_AVAILABLE=5,TEMPORARY_CURRENT_EXCLUSION=16,INELIGIBLE=0,UNRESOLVED=0)
assert summary['NASDAQ100']==snap['NASDAQ100']==counts(ndx)==dict(CURRENTLY_AVAILABLE=18,TEMPORARY_CURRENT_EXCLUSION=25,INELIGIBLE=2,UNRESOLVED=13)
assert summary['FULL79']==snap['FULL79']==counts(full)==dict(CURRENTLY_AVAILABLE=23,TEMPORARY_CURRENT_EXCLUSION=41,INELIGIBLE=2,UNRESOLVED=13)
assert summary['PHASE_B']=='NOT_STARTED_NOT_AUTHORIZED_THIS_ROUND' and snap['phase_b_authorized'] is False
assert summary['SOURCE02_STATUS']=='NOT_PASS'
assert summary['NETWORK']['direct_pdf_requests']==summary['NETWORK']['browser_top_level_navigations']==3
assert summary['NETWORK']['search_queries']==0
targets={r['share_code']:r for r in full if r['share_code'] in TARGETS}
for code,r in targets.items():
    assert r['direct_sales_eligibility']==r['direct_sales_qualified']==r['manager_own_direct_eligible']=='PROVEN'
    assert r['direct_sales_decision_authority']=='EXACT_SHARE_MANAGER_OFFICIAL_DIRECT_SALES_NOTICE'
    assert r['direct_qualification_announcement_date']=='2025-06-03' and r['direct_qualification_effective_from']=='2025-06-04'
    assert r['unresolved_reason']==r['primary_unresolved_reason']==r['current_blocker']==''
    assert r['absence_rule_used']=='False'
    if code!='022523':
        assert r['purchase_status']==r['dca_status']=='TEMPORARILY_SUSPENDED'
        assert r['eligibility']=='TEMPORARY_CURRENT_EXCLUSION' and r['effective_from']=='2026-09-21'
    else:
        assert r['purchase_status']==r['dca_status']=='LIMITED_OPEN'
        assert r['eligibility']=='CURRENTLY_AVAILABLE' and r['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE'
        assert r['effective_from']==r['limit_effective_from']=='2026-09-02'
        assert r['limit_scope_status']=='PARTIAL' and r['purchase_limit_resolution']=='LIMIT_SCOPE_PARTIAL'
        limit=json.loads(r['purchase_limit_scope'])
        assert limit['single_threshold_inclusive'] is True and limit['single_rejection_comparator']=='GT'
        assert limit['daily_threshold_inclusive']==limit['daily_threshold_exclusive']=='AMBIGUOUS_OFFICIAL_WORDING'
        assert limit['dca_included'] is True and limit['per_fund_account'] is True and limit['unconditional_exact_daily_100_permission'] is False
        assert '100元以上（不含100元）' in r['single_transaction_limit_rule']
        assert '不得超过100元（不含100元）' in r['daily_cumulative_limit_rule']
evidence=rows(P+'-evidence.csv')
assert len(evidence)==18
for e in evidence:
    assert e['share_code'] in TARGETS and sha(D/e['raw_path'])==e['source_sha256']
hosts={r['host']:r for r in read(P+'-phase-a-raw.json')['hosts']}
assert set(hosts)=={'cdn-thweb.tianhongjijin.com.cn','www.thfund.com.cn'}
assert all(r['HOST_HTTP_ADMISSION']=='YES' and r['tcp_443_success'] for r in hosts.values())
log=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
assert len(log)==3
for r in log:
    assert set(r['share_codes'])==TARGETS and r['host']=='cdn-thweb.tianhongjijin.com.cn'
    assert r['http_status']==200 and r['access_result']=='ACCESS_RESOLVED'
    assert sha(D/r['raw_path'])==r['body_sha256']==r['previous_sha256']
    assert sha(D/r['text_path'])==r['text_sha256']
    assert datetime.fromisoformat(r['started_at'])>=datetime.fromisoformat(hosts[r['host']]['checked_at'])
    assert all(ipaddress.ip_address(ip).is_global for ip in r['resolved_target_ips'])
    assert ipaddress.ip_address(r['remote_address'][0]).is_global
    assert all(r[k] is False for k in ['financial_login','cookies_reused','proxy_used','security_guard_bypass'])
observations=read('evidence/'+P+'/TH-current-browser-observations.json')['observations']
for ob in observations:
    assert ob['code'] in TARGETS and not ob['newer_than_2026_09_18']
    assert int(ob['temporary_announcements_declared'])==ob['temporary_announcements_rendered']
    assert ob['financial_login_used'] is False and ob['security_bypass_used'] is False
    notices=(D/'evidence'/P/('TH-'+ob['code']+'-notices.ax.txt')).read_text('utf-8')
    segment=notices[notices.index('临时公告 ('):notices.index('定期公告 (')]
    dates=re.findall(r'\btext (\d{4}-\d{2}-\d{2})',segment)
    assert len(dates)==ob['temporary_announcements_rendered'] and dates==sorted(dates,reverse=True)
    assert all(date<='2026-09-18' for date in dates)
    assert all(targets[ob['code']][key]==ob['observed_at'] for key in ['checked_at','source_retrieved_at','direct_sales_observation_timestamp'])
hierarchy=read(P+'-evidence-hierarchy.json')
assert hierarchy['same_notice_exception']['preserved'] is True
assert hierarchy['generic_sources'][1]['later_than_minimum_notice'] is True
assert hierarchy['proposed_adjudication']['unconditional_trade_execution_claim'] is False
assert sha(D/hierarchy['generic_sources'][1]['raw_path'])==hierarchy['generic_sources'][1]['sha256']
assert not list(D.glob('FUND-NASDAQ100-RESIDUAL-REVIEW-20261018*'))
guard=subprocess.run([sys.executable,str(D/(P+'-capture.py')),'B'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
assert guard.returncode!=0 and 'No Phase B or other operations' in guard.stderr
for f in D.glob(P+'*.py'):
    ast.parse(f.read_text('utf-8-sig'))
if mode=='final':
    review=read(P+'-accuracy-review.json')
    assert review['verdict']=='PASS' and summary['PHASE_A_REVIEW']=='PASS'
    assert summary['SP500_CURRENT_DIRECT_SALES_SCOPE']=='CLOSED' and summary['RESULT']=='SP500_DIRECT_SALES_EVIDENCE_CORRECTION_COMPLETE'
    review_text=json.dumps(review,ensure_ascii=False)
    assert sha(D/(P+'-review-input.json')) in review_text and sha(D/FULL) in review_text
    for path,wanted in review.get('reviewed_artifact_sha256',{}).items():
        f=pathlib.Path(path)
        if not f.is_absolute():
            f=(ROOT if path.startswith('docs/') else D)/f
        assert sha(f)==wanted,path
else:
    assert summary['PHASE_A_REVIEW']=='PENDING'
result=dict(verification='PASS',mode=mode,checked_at=datetime.now(timezone.utc).isoformat(),source_commit=SOURCE,source_baseline_blob_exact=True,complete79_unique=True,sp50021_unique=True,changed_exact_codes=sorted(changed),non_target_original_fields_preserved=76,nasdaq_original_fields_preserved=58,SP500=counts(sp),NASDAQ100=counts(ndx),FULL79=counts(full),evidence_source_hashes_verified=len(evidence),normal_stack_pdf_requests_verified=3,only_two_existing_official_hosts=True,no_search_engine_requests=True,no_phase_b=True,phase_b_guard='BLOCKED_BEFORE_NETWORK',daily100_boundary='PRESERVED_PARTIAL',source02='NOT_PASS',business_review=summary['PHASE_A_REVIEW'])
write(P+('-verification.json' if mode=='final' else '-preflight-verification.json'),result)
if mode=='final':
    files=sorted(set(D.glob(P+'*'))|set((D/'evidence'/P).rglob('*'))|{D/FULL,D/'.gitattributes'})
    files=[f for f in files if f.is_file() and f.name!=P+'-sha256.json']
    write(P+'-sha256.json',dict(algorithm='SHA256',files={f.relative_to(ROOT).as_posix():sha(f) for f in files}))
print(json.dumps(result,ensure_ascii=False,indent=2))
