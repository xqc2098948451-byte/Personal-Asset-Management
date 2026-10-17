"""Offline R4 scope/provenance/regression checks; business approval belongs to Fresh Review."""
import argparse,collections,datetime,hashlib,importlib.util,json,re,subprocess
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
D=Path(__file__).resolve().parent;ROOT=D.parent.parent;P='FUND-CURRENT-SHARE-VECTOR-R4-20261017'
spec=importlib.util.spec_from_file_location('ev',D/(P+'-research.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def allowed(path):return path.startswith('docs/work-units/'+P) or path.startswith('docs/work-units/evidence/'+P+'/')
def canonical(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
MAIN='a949d88ca81d8994a033aa795a80c85876ac7181';FREEZE='569150f908a87ea5266ef6c55e5691ea762ee65c'
assert git('rev-parse','origin/main').decode().strip()==MAIN
for ref in [e.R2_SHA,FREEZE]:assert git('cat-file','-t',ref).decode().strip()=='commit'
# Diff records are NUL separated status/path pairs; only added R4 files are permitted.
parts=git('diff','--name-status','-z',e.R2_SHA).decode().split('\0')
for i in range(0,len(parts)-1,2):assert parts[i]=='A' and allowed(parts[i+1]),parts[i:i+2]
for path in git('ls-files','--others','--exclude-standard','-z').decode().split('\0'):
 if path:assert allowed(path),path
upstream=e.read(e.R2+'-final-sha256.json')
assert e.sha(D/(e.R2+'-final-sha256.json'))=='d2da10dc26aefdf48f33b6effc5b3b1f0530c9a889dae55bce2ebd12c0151673'
for path,digest in upstream['files'].items():assert e.sha(D/path)==digest,path
r3review=e.read(e.R2+'-accuracy-review.json');assert r3review['verdict']=='CHANGES_REQUIRED' and r3review['CANDIDATE_APPROVAL_STATUS']=='REJECTED'
c=e.read(P+'.json');old=e.read(e.R2+'.json');pp=c['parents'];ss=c['shares'];xx=c['extra_legal_records'];s=c['summary'];inh=c['inheritance']
assert c['source_main_sha']==MAIN and c['source_freeze_sha']==FREEZE and c['r3_sha']==e.R2_SHA and c['r3_status']=='REJECTED'
assert set(pp)==set(old['parents']) and len(pp)==23
others=set(pp)-{'019736','017028'};assert len(others)==21
for code in others:
 assert pp[code]==old['parents'][code],code
 assert canonical(pp[code])==inh['other21_parents'][code],code
assert ss==old['shares']
codes={x['share_code'] for x in ss};prior={x['share_code'] for x in old['shares']}
original=e.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv');assert len(original)==78
assert len(ss)==len(codes) and {x['share_code'] for x in original}<=codes
for x in ss:
 assert re.fullmatch(r'\d{6}',x['share_code']) and x['current_active'] is True
 assert x['share_code_status']=='SHARE_CODE_PROVEN' and x['currency'] in ['CNY','USD'] and x['share_class']
 assert canonical(x)==inh['all_r3_confirmed_share_rows'][x['share_code']]
 assert x['identity_evidence'] and x['date_evidence']
 if x['effective_date_status']=='EXACT':assert x['effective_from_exact']!='UNKNOWN'
 else:assert x['effective_date_status']=='UPPER_BOUND_ONLY' and x['effective_from_exact']=='UNKNOWN' and x['effective_from_upper_bound']!='UNKNOWN'
for code,parent in pp.items():
 subset=[x for x in ss if x['parent_code']==code]
 assert parent['current_share_count']==len(subset)
 assert parent['current_share_codes']==sorted(x['share_code'] for x in subset)
 assert parent['classes']==sorted({x['share_class'] for x in subset})
 assert parent['currencies']==sorted({x['currency'] for x in subset})
 assert parent['evidence_refs'] and parent['target_index'] in ['SP500','NASDAQ100']
 if parent['unresolved_extra_share_signals']:assert parent['parent_status']=='UNRESOLVED' and not parent['current_share_code_list_is_exhaustive']
counts=collections.Counter(x['parent_status'] for x in pp.values());dates=collections.Counter(x['effective_date_status'] for x in ss)
assert s['CURRENT_ACTIVE_EXACT_SHARES']==len(codes) and s['NEW_VS_R3_79']==len(codes-prior) and s['REMOVED_VS_R3_79']==len(prior-codes)
assert (s['PARENTS_CLOSED_EXACT'],s['PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL'],s['PARENTS_UNRESOLVED'])==(counts['CLOSED_EXACT'],counts['CLOSED_CURRENT_BUT_HISTORY_PARTIAL'],counts['UNRESOLVED'])
assert (s['SHARES_WITH_EXACT_EFFECTIVE_FROM'],s['SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY'])==(dates['EXACT'],dates['UPPER_BOUND_ONLY'])==(71,8)
assert len(xx)==4 and all(x['scope_related'] for x in xx)
a=[x for x in xx if x['parent_code']=='019736'];b=[x for x in xx if x['parent_code']=='017028']
assert {x['share_code'] for x in a}=={'019738','019739'} and len(b)==2
for x in a:
 assert x['current_active'] is False and x['classification']=='LEGAL_SETTING_NOT_CURRENTLY_ENABLED'
 assert x['termination_status']=='NOT_A_TERMINATION_FINDING' and x['effective_to']=='UNKNOWN_NO_TERMINATION_EVENT_PROVEN'
 assert x['currency']=='USD' and x['currency_form']=='SPOT' and x['CURRENT_PHASE_B_IDENTITY_BLOCKING']=='NO'
 assert x['current_status_evidence'][0]['request_id']=='V0001' and x['current_status_evidence'][0]['locator']=='physical PDF page 67'
for x in b:
 assert x['share_code']=='' and x['current_active']=='UNRESOLVED' and x['CURRENT_PHASE_B_IDENTITY_BLOCKING']=='YES'
assert pp['019736']['parent_status']=='CLOSED_EXACT' and pp['019736']['current_share_code_list_is_exhaustive']
assert pp['017028']['parent_status']=='UNRESOLVED' and not pp['017028']['current_share_code_list_is_exhaustive']
assert s['EXTRA_CURRENT_SHARE_SIGNALS_UNRESOLVED']==len(b)==2
assert s['COMPLETE_CURRENT_SHARE_VECTOR']=='UNRESOLVED' and s['CURRENT_SHARE_IDENTITY_COMPLETENESS']=='PARTIAL'
assert s['HISTORICAL_EFFECTIVE_DATE_COMPLETENESS']=='PARTIAL' and s['HISTORICAL_DATE_GAPS_BLOCK_PHASE_B']=='NO'
assert s['PHASE_B_INPUT_IDENTITY_SUFFICIENT']=='NO' and s['PHASE_B_READINESS']=='NOT_READY'
for key in ['PHASE_B_STATUS','DIRECT_SALES','PURCHASE_STATUS','PURCHASE_LIMIT','NAV','FEES']:assert s[key]=='NOT_PERFORMED'
bounds={x['share_code']:x['effective_from_upper_bound'] for x in ss if x['effective_date_status']=='UPPER_BOUND_ONLY'}
assert bounds=={x['share_code']:x['effective_from_upper_bound'] for x in inh['historical_upper_bounds']}
assert all(x['CURRENT_PHASE_B_IDENTITY_BLOCKING']=='NO' for x in inh['historical_upper_bounds'])
assert {x['share_code']:x['effective_from_upper_bound'] for x in old['shares'] if x['effective_date_status']=='UPPER_BOUND_ONLY'}==bounds
assert pp['160213']['parent_status']=='CLOSED_EXACT'
assert next(x for x in ss if x['share_code']=='015518')['currency_form']=='SPOT'
assert set(pp['040046']['current_share_codes'])=={'040046','014978','040047','040048'}
assert pp['161130']['target_etf']['target_etf_code']=='159696' and pp['161130']['target_etf']['status']=='RESOLVED'
assert s['CURRENT_TARGET_IDENTITY_DRIFT']==0
rs=e.records();new=[x for x in rs.values() if x['request_id'].startswith('V')];assert len(new)==16 and len(new)<=48
roots={'eid.csrc.gov.cn','byfunds.com','gtfund.com'};targets={'019736','017028'};minimum=None;stopped=set()
for i,row in enumerate(new):
 host=urlsplit(row['url']).hostname
 assert any(host==r or host.endswith('.'+r) for r in roots)
 assert set(row['parents'])<=targets and not row['financial_login'] and not row['cookies_reused'] and row['retry']==0
 assert host not in stopped
 if row['host_stop']:stopped.add(host)
 if i:
  delta=(datetime.datetime.fromisoformat(row['request_start'])-datetime.datetime.fromisoformat(new[i-1]['request_start'])).total_seconds()
  assert delta>=5.1;minimum=delta if minimum is None else min(minimum,delta)
 assert row['request_start']<=row['request_end'] and row['method']=='GET' and row['redirect'] is None
 assert row['document_title'] and row['document_date'] and row['document_effective_date']
 for pathkey,hashkey in [('raw_path','body_sha256'),('text_path','text_sha256')]:
  if row.get(pathkey):assert e.sha(D/row[pathkey])==row[hashkey]
assert rs['V0014']['HTTP_status']==403 and rs['V0014']['host_stop']
assert e.data(rs['V0009'])['success'] is False and e.data(rs['V0015'])['iTotalDisplayRecords']==0
loc=e.read(P+'-locator-log.json');assert loc['search_query_count']==len(loc['search_queries'])==7
assert loc['web_open_source_attempt_count']==len(loc['web_open_failures'])==2
for row in loc['web_open_failures']:
 assert row['origin_HTTP_status']=='UNKNOWN' and row['request_start']==row['request_end']=='NOT_EXPOSED_BY_TOOL'
 assert row['source_bytes_obtained'] is False and urlsplit(row['url']).hostname=='www.byfunds.com'
assert s['DIRECT_OFFICIAL_HTTP_REQUESTS']==len(new) and s['WEB_OPEN_SOURCE_ATTEMPTS']==2 and s['NETWORK_REQUESTS']==18
assert s['FAILURES']==sum(x['HTTP_status'] is None or x['HTTP_status']>=400 for x in new)+2==3
assert s['APPLICATION_QUERY_REJECTIONS']==1 and s['RETRIES']==0 and s['SEARCH_LOCATOR_QUERIES']==7
assert s['THIRD_PARTY_SOURCES_USED']==0 and s['FINANCIAL_LOGIN_USED']=='NO'
# Operative current section is separately located from the historical offering clause.
text=e.norm(e.text(rs['V0001']));clause=e.norm(a[0]['current_status_evidence'][0]['quote']);start=text.index(clause)
assert re.findall(r'\[PDFPAGE(\d+)\]',text[:start])[-1]=='67'
assert e.norm('第九部分基金份额的申购与赎回本基金目前仅开通人民币份额的销售业务') in clause
assert e.norm('未来基金管理人可根据需要开通美元或其他币种份额的申赎业务') in clause
assert 'e8d918054e8c8e34f4e48defc05a16163862b6fd12c4da60b87b73be642c7be0'==rs['V0001']['body_sha256']
fa=e.data(rs['V0003']);assert fa['iTotalDisplayRecords']==len(fa['aaData'])==3
assert {str(x['uploadInfoId']) for x in fa['aaData']}=={'1445514','1445527','1445531'}
for parent,expected in [('019736',9),('017028',49)]:
 chain=pp[parent]['r4_change_chain'];items=[];offsets=[]
 for rid in chain['request_ids']:
  row=rs[rid];data=e.data(row);assert data['iTotalDisplayRecords']==expected;items+=data['aaData']
  query={v['name']:v['value'] for v in json.loads(parse_qs(urlsplit(row['url']).query)['aoData'][0])};offsets.append(query['iDisplayStart'])
 assert len(items)==len({str(x['uploadInfoId']) for x in items})==expected
 assert chain['pagination_complete'] and chain['total_records']==chain['unique_records']==expected
 assert offsets==([0] if parent=='019736' else [0,20,40])
proofrows=e.rows(P+'-evidence.csv');assert proofrows
for proof in proofrows:
 row=rs[proof['request_id']];assert row['HTTP_status']==200 and row['body_sha256']==proof['body_sha256'] and proof['source_url']==row['url']
 assert e.sha(D/proof['raw_path'])==row['body_sha256']
 if proof.get('text_sha256'):assert e.sha(D/proof['text_path'])==proof['text_sha256']
 if proof.get('quote'):assert e.norm(proof['quote']) in e.norm(e.text(row)),proof['request_id']
assert len(e.rows(P+'.csv'))==len(ss) and len(e.rows(P+'-parent-closure.csv'))==23
assert len(e.rows(P+'-final-two.csv'))==8 and len(e.rows(P+'-legal-settings.csv'))==4
assert len(e.rows(P+'-change-chain.csv'))==58 and len(e.rows(P+'-document-metadata.csv'))==len(new)
result=dict(status='STRUCTURAL_PROVENANCE_AND_SCOPE_CHECKS_PASS',business_completeness='UNRESOLVED_NOT_APPROVED',frozen_r3_files_unchanged=len(upstream['files'])+1,parent_count=len(pp),current_confirmed_identities=len(ss),other21_parents_unchanged=True,all79_confirmed_rows_unchanged=True,historical8_bounds_unchanged_nonblocking=True,extra_legal_records=len(xx),new_official_http_requests=len(new),web_open_source_attempts=2,total_source_requests=18,failures=3,application_query_rejections=1,minimum_direct_request_interval_seconds=minimum,all_claim_quotes_match_saved_official_text=True,runtime_unchanged=True,r3_unchanged=True,phase_b='NOT_PERFORMED',worker_parent_counts=dict(counts),review_still_required=True)
args=argparse.ArgumentParser();args.add_argument('--no-write',action='store_true');opt=args.parse_args()
if not opt.no_write:e.write(P+'-validation.json',result)
print(json.dumps(result,ensure_ascii=False,indent=2))
