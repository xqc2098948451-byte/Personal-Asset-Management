"""Offline structural/provenance/scope checks; never grants business approval."""
import argparse,collections,datetime,hashlib,importlib.util,json,subprocess
from pathlib import Path
from urllib.parse import urlsplit
D=Path(__file__).resolve().parent;P='FUND-CURRENT-SHARE-VECTOR-R3-20261017';ROOT=D.parent.parent
spec=importlib.util.spec_from_file_location('ev',D/(P+'-research.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def allowed(path):return path.startswith('docs/work-units/'+P) or path.startswith('docs/work-units/evidence/'+P+'/')
assert git('rev-parse','origin/main').decode().strip()=='a949d88ca81d8994a033aa795a80c85876ac7181'
assert git('cat-file','-t',e.R2_SHA).decode().strip()=='commit'
assert git('cat-file','-t','569150f908a87ea5266ef6c55e5691ea762ee65c').decode().strip()=='commit'
# All pre-existing tracked files are immutable in R3, including every rejected R2 file.
for row in git('diff','--name-status','-z',e.R2_SHA).decode().split('\0'):
 if row and row not in ['A']:assert allowed(row),row
for path in git('ls-files','--others','--exclude-standard','-z').decode().split('\0'):
 if path:assert allowed(path),path
r2m=e.read(e.R2+'-final-sha256.json');assert e.sha(D/(e.R2+'-final-sha256.json'))=='f1bd19c4ac695763d0f09b8641b1d1140dff4fc241eaa4b524b1329b077724d6'
for path,sha in r2m['files'].items():assert e.sha(D/path)==sha,path
c=e.read(P+'.json');ss=c['shares'];pp=c['parents'];xx=c['extra_legal_records'];s=c['summary'];old=e.read(e.R2+'.json')
prior=e.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv');priorcodes={x['share_code'] for x in prior}
assert len(prior)==78;assert set(pp)=={x['parent_primary_code'] for x in prior};assert len(pp)==23
codes={x['share_code'] for x in ss};assert len(ss)==len(codes);assert priorcodes<=codes
oldby={x['share_code']:x for x in old['shares']}
for row in ss:
 assert row['share_code'].isdigit() and len(row['share_code'])==6
 assert row['current_active'] is True and row['share_code_status']=='SHARE_CODE_PROVEN'
 assert row['currency'] in ['CNY','USD'] and row['share_class']
 prev=oldby.get(row['share_code'])
 if prev:
  for key in ['parent_code','share_code','official_share_name','currency','currency_form','current_active']:assert row[key]==prev[key],(row['share_code'],key)
  if row['share_code']!='160213':assert row['share_class']==prev['share_class']
  if row['share_code'] not in ['018066','000055','008971']:
   for key in ['effective_from_exact','effective_from_upper_bound','effective_date_status']:assert row[key]==prev[key]
 if row['effective_date_status']=='EXACT':assert row['effective_from_exact']!='UNKNOWN'
 else:assert row['effective_from_exact']=='UNKNOWN' and row['effective_from_upper_bound']!='UNKNOWN'
 assert row['identity_evidence'] and row['date_evidence']
for code,parent in pp.items():
 subset=[x for x in ss if x['parent_code']==code]
 assert parent['current_share_count']==len(subset)
 assert parent['current_share_codes']==sorted(x['share_code'] for x in subset)
 assert parent['classes']==sorted({x['share_class'] for x in subset})
 assert parent['currencies']==sorted({x['currency'] for x in subset})
 assert parent['evidence_refs'] and parent['target_index'] in ['SP500','NASDAQ100']
 assert parent['completeness_basis'] in ['CURRENT_LEGAL_DOCUMENT_EXPLICIT_COMPLETE_SHARE_TABLE','CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION','CURRENT_PRODUCT_SUMMARIES_PLUS_SHARE_CHANGE_CHAIN','MANAGER_CURRENT_PRODUCT_PAGE_PLUS_COMPLETE_CHANGE_CHAIN','MULTI_DOCUMENT_COMPLETE_ENUMERATION','UNRESOLVED']
 if parent['unresolved_extra_share_signals']:assert parent['parent_status']=='UNRESOLVED' and not parent['current_share_code_list_is_exhaustive']
counts=collections.Counter(x['parent_status'] for x in pp.values());dates=collections.Counter(x['effective_date_status'] for x in ss)
assert s['CURRENT_ACTIVE_EXACT_SHARES']==len(codes)
assert s['NEW_VS_ORIGINAL_78']==len(codes-priorcodes);assert s['NEW_VS_R2_79']==len(codes-set(oldby))
assert s['TERMINATED_PRIOR_SHARES']==0
assert (s['PARENTS_CLOSED_EXACT'],s['PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL'],s['PARENTS_UNRESOLVED'])==(counts['CLOSED_EXACT'],counts['CLOSED_CURRENT_BUT_HISTORY_PARTIAL'],counts['UNRESOLVED'])
assert (s['SHARES_WITH_EXACT_EFFECTIVE_FROM'],s['SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY'])==(dates['EXACT'],dates['UPPER_BOUND_ONLY'])
assert len(xx)==4 and all(x['classification']=='UNRESOLVED' and x['current_active']=='UNRESOLVED' and x['scope_related'] for x in xx)
assert {x['share_code'] for x in xx if x['share_code']}=={'019738','019739'}
assert all(x['share_code']=='' for x in xx if x['parent_code']=='017028')
assert s['COMPLETE_CURRENT_SHARE_VECTOR']=='UNRESOLVED' and s['PHASE_B_INPUT_IDENTITY_SUFFICIENT']=='NO'
for key in ['PHASE_B_STATUS','DIRECT_SALES','PURCHASE_STATUS','PURCHASE_LIMIT','NAV','FEES']:assert s[key]=='NOT_PERFORMED'
fixes={x['share_code']:x for x in c['effective_date_precision']};assert set(fixes)=={'018066','000055','008971'}
assert (fixes['000055']['effective_from_exact'],fixes['018066']['effective_from_upper_bound'],fixes['008971']['effective_from_upper_bound'])==('2015-01-16','2023-05-20','2026-06-03')
assert all(x['CURRENT_PHASE_B_IDENTITY_BLOCKING']=='NO' for x in fixes.values())
assert c['target_etf_precision']['target_etf_code']=='159696' and c['target_etf_precision']['relation_type']=='DESIGNATED_TARGET_ETF_OF_ETF_FEEDER_LOF'
assert s['015518_REGRESSION']==s['040046_REGRESSION']=='PASS'
assert (next(x for x in ss if x['share_code']=='015518')['currency_form'])=='SPOT'
assert set(pp['040046']['current_share_codes'])=={'040046','014978','040047','040048'}
rs=e.records();new=[x for x in rs.values() if x['request_id'].startswith('T')];assert len(new)<=80
roots={'eid.csrc.gov.cn','byfunds.com','gtfund.com','efunds.com.cn','chinaamc.com','dcfund.com.cn','gffunds.com.cn'};targets={'019736','017028','160213','161130','000834','018064','270042'}
minimum=None;stopped=set()
for i,row in enumerate(new):
 host=urlsplit(row['url']).hostname
 assert any(host==root or host.endswith('.'+root) for root in roots)
 assert set(row['parents'])<=targets and not row['financial_login'] and not row['cookies_reused'] and row['retry']==0
 assert host not in stopped
 if row['host_stop']:stopped.add(host)
 if i:
  delta=(datetime.datetime.fromisoformat(row['request_start'])-datetime.datetime.fromisoformat(new[i-1]['request_start'])).total_seconds();assert delta>=5.1;minimum=delta if minimum is None else min(minimum,delta)
 assert row['request_start']<=row['request_end']
 for pathkey,hashkey in [('raw_path','body_sha256'),('text_path','text_sha256')]:
  if row.get(pathkey):assert e.sha(D/row[pathkey])==row[hashkey]
assert s['NETWORK_REQUESTS']==len(new) and s['FAILURES']==sum(x['HTTP_status'] is None or x['HTTP_status']>=400 for x in new)
proofrows=e.rows(P+'-evidence.csv');assert proofrows
for proof in proofrows:
 r=rs[proof['request_id']];assert r['HTTP_status']==200 and r['body_sha256']==proof['body_sha256']
 assert e.sha(D/proof['raw_path'])==r['body_sha256']
 if proof.get('quote'):assert e.norm(proof['quote']) in e.norm(e.text(r)),proof['request_id']
assert len(e.rows(P+'.csv'))==len(ss) and len(e.rows(P+'-parent-closure.csv'))==23
assert len(e.rows(P+'-extra-legal-records.csv'))==4 and len(e.rows(P+'-document-metadata.csv'))==len(new)
for name in ['FC','FA','ORIGINAL_FA']:
 chain=pp['160213']['complete_change_chain'][name];assert chain['pagination_complete'] and chain['total_records']==chain['unique_records']
result=dict(status='STRUCTURAL_PROVENANCE_AND_SCOPE_CHECKS_PASS',business_completeness='UNRESOLVED_NOT_APPROVED',frozen_r2_files_unchanged=len(r2m['files'])+1,parent_count=len(pp),current_confirmed_identities=len(ss),extra_legal_records=len(xx),new_official_http_requests=len(new),minimum_request_interval_seconds=minimum,all_claim_quotes_match_saved_official_text=True,runtime_unchanged=True,r2_unchanged=True,phase_b='NOT_PERFORMED',worker_parent_counts=dict(counts),review_still_required=True)
args=argparse.ArgumentParser();args.add_argument('--no-write',action='store_true');opt=args.parse_args()
if not opt.no_write:e.write(P+'-validation.json',result)
print(json.dumps(result,ensure_ascii=False,indent=2))
