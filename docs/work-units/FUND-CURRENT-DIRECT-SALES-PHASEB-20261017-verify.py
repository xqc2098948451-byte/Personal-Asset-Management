"""Offline admission, exact conservation, provenance and protected-scope checks."""
import argparse,collections,copy,datetime,importlib.util,ipaddress,json,re,subprocess
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
D=Path(__file__).resolve().parent;ROOT=D.parent.parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
spec=importlib.util.spec_from_file_location('common',D/(P+'-common.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
allowed_extra={e.ELIG,e.NAV,e.MATRIX+'-R2.csv',e.MATRIX+'-R2.json',e.MATRIX+'-R2.md',e.GAPS+'-R2.csv'}
def allowed(path):return path.startswith('docs/work-units/'+P) or path.startswith('docs/work-units/evidence/'+P+'/') or path.removeprefix('docs/work-units/') in allowed_extra
assert git('rev-parse','origin/main').decode().strip()==e.MAIN
assert git('cat-file','-t',e.R5_SHA).decode().strip()=='commit'
parts=git('diff','--name-status','-z',e.R5_SHA).decode().split('\0')
for i in range(0,len(parts)-1,2):assert parts[i]=='A' and allowed(parts[i+1]),parts[i:i+2]
for p in git('ls-files','--others','--exclude-standard','-z').decode().split('\0'):
 if p:assert allowed(p),p
assert e.sha(D/(e.R5+'-final-sha256.json'))=='cb760878184f6142cf3b9845fd4adac1471a57a81e30d90fbf5be5e5bfb8728f'
r5manifest=e.read(e.R5+'-final-sha256.json')
for p,h in r5manifest['files'].items():assert e.sha(D/p)==h,p
assert e.sha(D/e.INPUT)==e.INPUT_SHA and git('show',e.R5_SHA+':docs/work-units/'+e.INPUT)==(D/e.INPUT).read_bytes()
admission=e.read(e.R5+'-phase-b-input-admission.json');assert admission['status']=='APPROVED_FOR_PHASE_B_INPUT' and admission['input_csv_sha256']==e.INPUT_SHA
inputs=e.rows(e.INPUT);ib={x['share_code']:x for x in inputs};assert len(inputs)==len(ib)==79
c=e.read(P+'.json');rows=c['results'];ev={x['evidence_id']:x for x in c['evidence_registry']};by={x['share_code']:x for x in rows};s=c['summary'];R=e.records();audit=e.read(P+'-content-classification-audit.json')
assert set(by)==set(ib) and len(rows)==len(by)
assert not {'019738','019739'}&set(by) and all(re.fullmatch(r'\d{6}',x) for x in by)
for row in rows:
 src=ib[row['share_code']]
 for k in ['parent_code','share_code','official_share_name','share_class','currency','currency_form','target_index']:assert row[k]==src[k],(row['share_code'],k)
 assert row['manager_name']==src['manager']
 for k in ['checked_at','current_check_cutoff','status_as_of','effective_from','source_retrieved_at','limit_effective_from','limit_status_as_of']:assert row.get(k),k
 assert row['status_as_of']!='2026-10-15','NAV date cannot silently become status as-of'
 assert datetime.datetime.fromisoformat(row['checked_at'])>=datetime.datetime.fromisoformat(row['current_check_cutoff'])
 for i in row['evidence_refs']:
  assert row['share_code'] in ev[i]['covered_share_codes'],(row['share_code'],i)
 for k in ['direct_sales_evidence_refs','purchase_status_evidence_refs','purchase_limit_evidence_refs','diagnostic_evidence_refs']:assert set(row[k])<=set(row['evidence_refs'])
def guard(rr,registry):
 for row in rr:
  state=row['eligibility'];ps=row['purchase_status'];assert state in ['CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED']
  assert ps in ['OPEN','LIMITED_OPEN','TEMPORARILY_SUSPENDED','CLOSED','UNRESOLVED']
  if state=='CURRENTLY_AVAILABLE':
   assert row['direct_sales_qualified'] is True and row['direct_sales_evidence_refs']
   assert ps in ['OPEN','LIMITED_OPEN'] and not row['conflict'] and not row['unresolved_reason']
   assert row['evidence_basis'] in ['OFFICIAL_CURRENT_POSITIVE','NO_CURRENT_RESTRICTION_PUBLISHED']
   if row['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE':
    assert row['explicit_current_positive'] is True and not row['absence_rule_used'] and row['purchase_status_evidence_refs']
    assert any(registry[i]['request_id'].startswith('B') and registry[i]['HTTP_status']==200 for i in row['purchase_status_evidence_refs'])
   else:
    assert row['absence_rule_used'] is True and row.get('absence_rule_preconditions') and all(row['absence_rule_preconditions'].get(str(i)) is True for i in range(1,10))
   if ps=='LIMITED_OPEN':assert isinstance(row['purchase_limit_amount'],(int,float)) and row['purchase_limit_amount']>0
  elif state=='TEMPORARY_CURRENT_EXCLUSION':
   assert row['direct_sales_qualified'] is True and row['direct_sales_evidence_refs'] and row['purchase_status_evidence_refs'] and ps=='TEMPORARILY_SUSPENDED'
   assert row['purchase_limit_amount'] is None and row['purchase_limit_status']=='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED'
  elif state=='INELIGIBLE':
   assert row['direct_sales_qualified'] is False and row['direct_sales_evidence_refs'] and row['evidence_basis']=='OFFICIAL_PERSONAL_MANAGER_DIRECT_QUALIFICATION_EXCLUSION'
  else:assert row['unresolved_reason'] and not row['explicit_current_positive'] and not row['absence_rule_used']
  if row['purchase_limit_resolution']=='UNRESOLVED':assert row['purchase_limit_status'] in ['UNRESOLVED','POSITIVE_AMOUNT_PROVEN_SCOPE_PARTIAL']
  for i in row['evidence_refs']:assert row['share_code'] in registry[i]['covered_share_codes']
guard(rows,ev)
# Negative controls exercise the same admission gate without touching artifacts.
negative=[]
def rejected(name,mutate):
 rr=copy.deepcopy(rows);mutate(rr)
 try:guard(rr,ev)
 except AssertionError:negative.append(name);return
 raise AssertionError('NEGATIVE_CONTROL_NOT_REJECTED:'+name)
def first_available(rr):return next(x for x in rr if x['eligibility']=='CURRENTLY_AVAILABLE')
rejected('available_without_own_personal_direct_proof',lambda rr:first_available(rr).update(direct_sales_evidence_refs=[]))
rejected('unsubstantiated_absence_rule',lambda rr:first_available(rr).update(evidence_basis='NO_CURRENT_RESTRICTION_PUBLISHED',absence_rule_used=True,explicit_current_positive=False))
rejected('zero_cap_not_available',lambda rr:first_available(rr).update(purchase_limit_amount=0))
rejected('dca_or_suspension_cannot_replace_subscription',lambda rr:first_available(rr).update(purchase_status='TEMPORARILY_SUSPENDED'))
other_ev=next(i for i,p in ev.items() if '000834' in p['covered_share_codes'])
rejected('sibling_or_manager_evidence_borrowing',lambda rr:next(x for x in rr if x['share_code']=='014978').update(evidence_refs=[other_ev]))
for proof in ev.values():
 source=R[proof['request_id']];assert source['url']==proof['source_url'] and source['body_sha256']==proof['body_sha256']
 assert e.sha(D/proof['raw_path'])==proof['body_sha256']
 assert e.sha(D/proof['text_path'])==proof['text_sha256']
 text=e.text(source) if proof['quote_match_source']=='SAVED_EXTRACTED_TEXT' else e.raw_text(source)
 assert e.norm(proof['quote']) in e.norm(text),proof['evidence_id']
 if proof['request_id'].startswith('B'):assert source['HTTP_status']==200 and source['complete_response'] and proof['request_id']!='B0010'
# Independently validate key source semantics, including the non-borrowed positive paths.
south=json.loads((D/R['B0064']['raw_path']).read_text('utf-8'));assert south['data']['currentDate']=='2026年10月17日'
for code,amount in [('016452',10),('016453',10),('021000',200)]:
 src=next(x for x in south['data']['fundlist'] if x.get('fundCode')==code);assert src['sgStatus']=='1' and str(amount)+'元' in src['remark'];assert by[code]['purchase_limit_amount']==amount
assert '0:"暂停申购",1:"开放申购"' in e.text(R['B0028'])
assert '2025年1月13日' in e.text(R['H0001'])
for code in ['016452','016453','021000']:assert any(ev[i]['request_id']=='H0001' for i in by[code]['direct_sales_evidence_refs'])
for code,rid in [('040046','B0003'),('014978','B0025')]:
 assert '交易状态单日单账户限额5元限额申购' in e.norm(e.text(R[rid])) and by[code]['purchase_limit_amount']==5
 assert code in e.raw_text(R[rid]) and by[code]['currency']=='CNY'
soup=BeautifulSoup(e.raw_text(R['B0009']),'html.parser');banner=soup.select_one("li[data-value-fund_code='000834']")
assert banner and 'A/C各限额100元' in banner.get_text(' ',strip=True)
assert {ib[x]['share_class'] for x in ['000834','008971']}=={'A','C'}
for code in ['000834','008971']:assert by[code]['purchase_limit_amount']==100 and by[code]['purchase_limit_resolution']=='UNRESOLVED'
for code in ['040047','040048']:
 assert by[code]['eligibility']=='INELIGIBLE' and ib[code]['currency']=='USD' and ib[code]['parent_code']=='040046'
 assert '直销机构不开通个人投资者外币申购业务以及美元现钞申购业务' in e.norm(e.text(R['A0174']))
for code in ['019547','019548']:assert by[code]['effective_from']=='2026-10-14' and by[code]['purchase_limit_amount'] is None and by[code]['conflict_resolution_note']
assert all(code in e.text(R['B0076']) for code in ['018966','018967','018968','018969','021773'])
for code in ['018966','018967','018968','018969','021773']:assert by[code]['eligibility']=='TEMPORARY_CURRENT_EXCLUSION' and by[code]['effective_from']=='2026-09-24'
assert any(ev[i]['request_id']=='R0086' for i in by['015518']['direct_sales_evidence_refs'])
assert all(by[x]['eligibility']=='UNRESOLVED' for x in ['019441','019442','017028','017030','160213'])
# Every new source attempt is within manager and exact-input scope; failures never grant.
req=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()];assert len(req)<=180 and len({x['URL'] for x in req})==len(req)
inventory=e.read(P+'-manager-inventory.json');roots={x['official_domain'].removeprefix('www.'):x['manager_name'] for x in inventory};last={};stopped=set();min_intervals={};failures=success=redirects=0
for r in req:
 host=r['host'];root=next((h for h in roots if host==h or host.endswith('.'+h)),None);assert root and roots[root]==r['manager_name']
 assert set(r['target_share_codes'])<=set(ib) and all(ib[x]['manager']==r['manager_name'] for x in r['target_share_codes'])
 assert not r['financial_login'] and not r['cookies_reused'] and not r['ambient_proxy_auth'] and r['retry_count']==0
 assert r['request_started_at']<=r['request_finished_at'] and host not in stopped
 key='cifm.com_SHARED_ROOT' if root=='cifm.com' else host
 if key in last:
  delta=(datetime.datetime.fromisoformat(r['request_started_at'])-datetime.datetime.fromisoformat(last[key]['request_finished_at'])).total_seconds();assert delta>= (30.1 if root=='cifm.com' else 5.2),(key,delta);min_intervals[key]=min(min_intervals.get(key,delta),delta)
 last[key]=r
 stop=r['host_stop'] or audit.get(r['request_id'],{}).get('stop_host',False)
 if stop:stopped.add(host)
 if r['HTTP_status'] is not None:
  assert r['peer_address'] and ipaddress.ip_address(r['peer_address'][0]).is_global
  assert all(ipaddress.ip_address(x).is_global for x in r['public_dns_ips'])
 elif r.get('error')=='NON_PUBLIC_DNS':assert not all(ipaddress.ip_address(x).is_global for x in r['public_dns_ips'])
 if r.get('raw_path'):assert e.sha(D/r['raw_path'])==r['body_hash'] and r['bytes']<=2*1024*1024
 if r.get('text_path'):assert e.sha(D/r['text_path'])==r['text_sha256']
 if r.get('partial_raw_path'):assert e.sha(D/r['partial_raw_path'])==r['partial_body_hash']
 assert all(not x['followed'] for x in r['redirects'])
 redirects+=bool(r['redirects'])
 failed=r['HTTP_status'] is None or r['HTTP_status']>=400 or stop or not r['complete_response']
 failures+=failed;success+=r['HTTP_status']==200 and not failed
 if r['method']=='POST':assert r['request_id']=='B0064' and r['URL'].endswith('/customer/subscriptionAndRedemptionStatus') and r.get('form')=={}
for manager in {x['manager_name'] for x in req}:assert sum(x['manager_name']==manager for x in req)<=20
assert s['NETWORK']['NETWORK_REQUESTS']==len(req) and s['NETWORK']['SUCCESS']==success and s['NETWORK']['FAILURES']==failures and s['NETWORK']['REDIRECTS']==redirects and success+failures+redirects==len(req)
assert s['NETWORK']['RETRIES']==0 and s['NETWORK']['THIRD_PARTY_SOURCES_USED']==0 and s['NETWORK']['FINANCIAL_LOGIN_USED']=='NO'
counts=collections.Counter(x['eligibility'] for x in rows);ps=collections.Counter(x['purchase_status'] for x in rows);lim=collections.Counter(x['purchase_limit_resolution'] for x in rows)
for k in ['CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED']:assert s['RESULT_COUNTS'][k]==counts[k]
assert sum(counts.values())==len(inputs)
assert s['RESULT_COUNTS']['OFFICIAL_CURRENT_POSITIVE']+s['RESULT_COUNTS']['NO_CURRENT_RESTRICTION_PUBLISHED']==counts['CURRENTLY_AVAILABLE']
for k,v in s['PURCHASE_STATUS'].items():assert v==ps[k]
for k,v in s['PURCHASE_LIMIT'].items():assert v==lim[k]
for target in ['SP500','NASDAQ100']:
 for field,state in [('AVAILABLE','CURRENTLY_AVAILABLE'),('TEMPORARY','TEMPORARY_CURRENT_EXCLUSION'),('INELIGIBLE','INELIGIBLE'),('UNRESOLVED','UNRESOLVED')]:assert s['BY_TARGET'][target][field]==sum(x['target_index']==target and x['eligibility']==state for x in rows)
pc=collections.Counter(x['parent_status'] for x in c['parent_summary']);assert len(c['parent_summary'])==23 and sum(s['PARENT_STATUS'].values())==23
for k,v in s['PARENT_STATUS'].items():assert v==pc[k]
for row in c['parent_summary']:
 rr=[x for x in rows if x['parent_code']==row['parent_code']];assert row['share_count']==len(rr) and row['share_codes']==[x['share_code'] for x in rr]
 assert row['unresolved']==sum(x['eligibility']=='UNRESOLVED' for x in rr)
 assert (row['parent_status']=='HAS_UNRESOLVED_SHARE')==(row['unresolved']>0)
for suffix,state in [('available','CURRENTLY_AVAILABLE'),('temporary-exclusion','TEMPORARY_CURRENT_EXCLUSION'),('ineligible','INELIGIBLE'),('unresolved','UNRESOLVED')]:assert {x['share_code'] for x in e.rows(P+'-'+suffix+'.csv')}=={x['share_code'] for x in rows if x['eligibility']==state}
available={x['share_code'] for x in rows if x['eligibility']=='CURRENTLY_AVAILABLE'};assert {x['share_code'] for x in e.rows(e.ELIG)}==available=={x['share_code'] for x in e.rows(e.NAV)}
source01=json.loads((ROOT/'backend/pam/market/data/source01-v1.json').read_text('utf-8'));contracts={x['code']:x for x in source01['funds']};assert len(contracts)==6
assert (s['ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01'],s['ELIGIBLE_SHARES_NEED_NAV_SOURCE'],s['NAV_NEXT_INPUT_ROWS'])==(len(available&set(contracts)),len(available-set(contracts)),len(available))
assert s['SOURCE02_STATUS']=='NOT_PASS' and s['SOURCE02_BUSINESS_UNIVERSE_STATUS']==('PARTIAL' if counts['UNRESOLVED'] else 'CLOSED_CURRENT_DIRECT_SALES_SCOPE')
matrix=e.read(e.MATRIX+'-R2.json');old=e.read(e.MATRIX+'.json');allowed_groups={'DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT','SHARE_CLASS_CURRENCY'}
protected=[x for x in old['records'] if x['field_group'] not in allowed_groups];assert [x for x in matrix['records'] if x['field_group'] not in allowed_groups]==protected
assert matrix['protected_records_canonical_sha256']==e.canonical(protected)
for group in allowed_groups:
 rr=[x for x in matrix['records'] if x['field_group']==group];assert {x['share_code'] for x in rr}==set(ib) and len(rr)==len(ib)
 if group=='SHARE_CLASS_CURRENCY':
  for x in rr:
   src=ib[x['share_code']];assert x['field_value_or_scope']['share_class']==src['share_class'] and x['field_value_or_scope']['currency']==src['currency'] and x['field_value_or_scope']['currency_form']==src['currency_form']
gaps=e.rows(e.GAPS+'-R2.csv');oldgaps=e.rows(e.GAPS+'.csv');direct={'DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT'};oldfields=list(oldgaps[0]);kept=[{k:x[k] for k in oldfields} for x in gaps if x['field_group'] not in direct and x['phase_b_gap_status']!='OPEN_NEW_R5_CODE_NON_SALES_SOURCE_GAP'];assert kept==[x for x in oldgaps if x['field_group'] not in direct]
assert all(any(g['share_code']==code and g['field_group']=='PURCHASE_LIMIT' and g['phase_b_gap_status']=='OPEN_CURRENT_BUSINESS_FACT' for g in gaps) for code in ['000834','008971','016452','016453','021000'])
assert s['INDEPENDENT_ACCURACY_REVIEW']=='PENDING_FRESH_REVIEW'
for k in ['NAV_ADAPTER','FEES_CLOSURE','SCHEDULER','PRODUCTION_SOURCE_ADMISSION','PUSH','MERGE']:assert s[k]=='NOT_PERFORMED'
result=dict(status='OFFLINE_CURRENT_SALES_SCOPE_AND_PROVENANCE_PASS',input_rows=len(inputs),r5_bound_files_unchanged=len(r5manifest['files'])+1,unique_current_codes=len(by),eligibility_counts=dict(counts),target_counts=s['BY_TARGET'],source01_join=c['source01_join'],evidence_claims=len(ev),all_quotes_and_body_hashes_match=True,negative_controls_rejected=negative,network=dict(source_attempts=len(req),success=success,failures=failures,redirects=redirects,retries=0,minimum_end_to_start_seconds_by_host=min_intervals),protected_matrix_records_unchanged=len(protected),non_direct_gap_original_fields_unchanged=True,legal_only_forms_excluded=True,runtime_unchanged=True,SOURCE02_STATUS='NOT_PASS',fresh_business_accuracy_review_still_required=True)
parser=argparse.ArgumentParser();parser.add_argument('--no-write',action='store_true');args=parser.parse_args()
if not args.no_write:e.write(P+'-validation.json',result)
print(json.dumps(result,ensure_ascii=False,indent=2))
