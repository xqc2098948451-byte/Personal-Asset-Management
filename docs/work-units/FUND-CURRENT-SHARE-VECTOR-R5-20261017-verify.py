"""Independent offline invariants for R5 policy provenance, input admission and immutable R4."""
import argparse,ast,collections,importlib.util,json,re,subprocess
from pathlib import Path
D=Path(__file__).resolve().parent;ROOT=D.parent.parent;P='FUND-CURRENT-SHARE-VECTOR-R5-20261017'
spec=importlib.util.spec_from_file_location('common',D/(P+'-common.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def allowed(p):return p.startswith('docs/work-units/'+P) or p in ['docs/work-units/'+e.POL+'.json','docs/work-units/'+e.POL+'.md']
assert git('rev-parse','origin/main').decode().strip()==e.MAIN
for ref in [e.R4_SHA,e.FREEZE]:assert git('cat-file','-t',ref).decode().strip()=='commit'
parts=git('diff','--name-status','-z',e.R4_SHA).decode().split('\0')
for i in range(0,len(parts)-1,2):assert parts[i]=='A' and allowed(parts[i+1]),parts[i:i+2]
for p in git('ls-files','--others','--exclude-standard','-z').decode().split('\0'):
 if p:assert allowed(p),p
upstream=e.read(e.R4+'-final-sha256.json')
assert e.sha(D/(e.R4+'-final-sha256.json'))=='72b42c8044c8fc1a56123719dc56c1cdd810481bd31db65242c6395b32626f7b'
for p,h in upstream['files'].items():assert e.sha(D/p)==h,p
old=e.read(e.R4+'.json');r4review=e.read(e.R4+'-accuracy-review.json')
assert r4review['verdict']=='CHANGES_REQUIRED' and r4review['CANDIDATE_APPROVAL_STATUS']=='REJECTED'
assert git('show',e.R4_SHA+':docs/work-units/'+e.R4+'.json')==(D/(e.R4+'.json')).read_bytes()
policy=e.read(e.POL+'.json');c=e.read(P+'.json');s=c['summary'];pp=c['parents'];shares=c['current_operational_share_vector'];forms=c['legal_configured_forms'];rc=c['reconciliation']
assert c['source_main_sha']==e.MAIN and c['source_freeze_sha']==e.FREEZE and c['r4_sha']==e.R4_SHA and c['r4_status']=='REJECTED'
assert policy==c['owner_policy'] and policy['decision_authority']=='OWNER_ADJUDICATION'
assert policy['owner_instruction_sha256']==e.sha(D/(P+'-instruction.txt'))
assert policy['required_preserved_fields']==dict(legal_share_form_defined=True,exact_share_code_status='NOT_PROVEN',current_activation_status='NOT_PROVEN',current_operational_vector_inclusion='FALSE_BY_OWNER_ACTIVATION_POLICY',termination_event='NOT_PROVEN',decision_authority='OWNER_ADJUDICATION')
assert set(pp)==set(old['parents']) and len(pp)==23
oldby={x['share_code']:x for x in old['shares']};by={x['share_code']:x for x in shares};assert len(shares)==len(by) and set(by)==set(oldby)
managers={x['parent_primary_code']:x['manager_name'] for x in e.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv')}
for x in shares:
 prev=oldby[x['share_code']]
 for k,v in prev.items():assert x[k]==v,(x['share_code'],k)
 assert e.canonical(prev)==rc['r4_original_share_row_hashes'][x['share_code']]
 assert re.fullmatch(r'\d{6}',x['share_code']) and x['current_active'] is True and x['current_operational_vector_inclusion'] is True
 assert x['share_class'] and x['currency'] in ['CNY','USD'] and x['official_share_name']
 assert x['manager']==managers[x['parent_code']] and x['target_index']==old['parents'][x['parent_code']]['target_index']
 assert x['current_share_identity_status']=='CURRENT_ACTIVE_EXACT_IDENTITY_PROVEN_R4' and x['decision_authority']=='OFFICIAL_EVIDENCE_INHERITED_R4'
codes=set(by);prior=set(oldby);counts=collections.Counter()
for code,parent in pp.items():
 source=old['parents'][code];current=[x for x in shares if x['parent_code']==code];extra=[x for x in forms if x['parent_code']==code]
 assert parent['parent_name']==source['parent_name'] and parent['target_index']==source['target_index']
 assert parent['current_operational_share_codes']==sorted(x['share_code'] for x in current)==source['current_share_codes']
 assert parent['current_operational_share_count']==len(current)
 assert parent['legal_configured_not_activated_forms']==extra
 assert parent['historical_terminated_shares']==source['historical_terminated_shares']
 assert parent['evidence_refs']==source['evidence_refs'] and parent['current_target_index_evidence']==source['current_target_index_evidence']
 assert e.canonical(source)==rc['r4_original_parent_hashes'][code]
 assert parent['current_operational_vector_closed'] is True
 if code=='017028':
  assert parent['parent_current_vector_status']=='CLOSED_BY_OWNER_OPERATIONAL_POLICY'
  assert parent['decision_authority']=='OWNER_ADJUDICATION' and parent['closure_basis']=='OWNER_CURRENT_OPERATIONAL_ACTIVATION_POLICY'
  assert parent['official_complete_enumeration_proven'] is False and parent['owner_policy_ref']==e.POL+'.json'
 else:
  assert parent['parent_current_vector_status']==source['parent_status']
  assert parent['decision_authority']=='OFFICIAL_EVIDENCE_INHERITED_R4' and parent['closure_basis']==source['completeness_basis']
 counts[parent['parent_current_vector_status']]+=1
 legal=c['legal_share_configuration'][code]
 assert {x['share_code'] for x in legal['active_exact_share_forms']}=={x['share_code'] for x in current}
 assert legal['configured_not_activated_or_unproven_forms']==extra and legal['historical_terminated_shares']==source['historical_terminated_shares']
assert len(forms)==4 and {x['parent_code'] for x in forms}=={'019736','017028'}
assert all(set(x)==set(forms[0]) for x in forms),'Same field schema for both parents'
for x in forms:
 assert x['legal_share_form_defined'] is True and x['classification']=='LEGAL_CONFIGURED_NOT_ACTIVATED'
 assert x['currency']=='USD' and x['currency_form']=='SPOT' and x['share_class'] in ['A','C']
 assert x['termination_event']=='NOT_PROVEN' and not x['official_termination_asserted'] and not x['official_nonexistence_asserted'] and not x['official_inactivity_asserted']
 assert x['share_code'] not in codes and x['evidence_refs']
 for proof in x['evidence_refs']:
  assert proof['HTTP_status']==200 and e.sha(D/proof['raw_path'])==proof['body_sha256']
 if x['parent_code']=='017028':
  assert x['share_code']=='' and x['exact_share_code_status']=='NOT_PROVEN' and x['current_activation_status']=='NOT_PROVEN'
  assert x['current_active']=='NOT_PROVEN' and x['current_operational_vector_inclusion']=='FALSE_BY_OWNER_ACTIVATION_POLICY'
  assert x['decision_authority']=='OWNER_ADJUDICATION' and x['termination_status']=='NOT_PROVEN'
  assert not x['official_current_nonenablement_proven'] and x['owner_policy_ref']==e.POL+'.json' and x['owner_instruction_sha256']==policy['owner_instruction_sha256']
 else:
  prev=next(z for z in old['extra_legal_records'] if z['share_code']==x['share_code'])
  assert x['share_code'] in ['019738','019739'] and x['exact_share_code_status']=='PROVEN'
  assert x['current_active'] is False and prev['current_active'] is False and x['current_activation_status']=='NOT_CURRENTLY_ENABLED_BY_ACCEPTED_OFFICIAL_EVIDENCE'
  assert x['current_operational_vector_inclusion']=='FALSE_BY_ACCEPTED_OFFICIAL_CURRENT_EVIDENCE' and x['decision_authority']=='OFFICIAL_EVIDENCE_INHERITED_R4'
  assert x['official_current_nonenablement_proven'] and x['termination_status']=='NOT_A_TERMINATION_FINDING' and x['effective_to']==prev['effective_to']
  assert x['owner_policy_ref'] is None and x['owner_instruction_sha256'] is None
assert set(x['form_id'] for x in forms if x['parent_code']=='017028')=={'USD_A','USD_C'}
assert s['CURRENT_ACTIVE_EXACT_SHARES']==len(codes) and s['CHANGE_VS_R4_79']==len(codes)-len(prior)
assert s['NEW_VS_R4_79']==len(codes-prior) and s['REMOVED_VS_R4_79']==len(prior-codes)
assert (s['PARENTS_OFFICIAL_CLOSED_EXACT'],s['PARENTS_CURRENT_CLOSED_HISTORY_PARTIAL'],s['PARENTS_CLOSED_BY_OWNER_OPERATIONAL_POLICY'],s['PARENTS_UNRESOLVED'])==(counts['CLOSED_EXACT'],counts['CLOSED_CURRENT_BUT_HISTORY_PARTIAL'],counts['CLOSED_BY_OWNER_OPERATIONAL_POLICY'],counts['UNRESOLVED'])
assert len(rc['changed_parent_closure'])==1 and rc['changed_parent_closure'][0]['parent_code']=='017028'
assert s['CURRENT_SHARE_IDENTITY_COMPLETENESS']=='COMPLETE_FOR_OPERATIONAL_SCOPE' and s['COMPLETE_CURRENT_SHARE_VECTOR']=='CLOSED_FOR_CURRENT_OPERATIONAL_SCOPE'
assert s['EXTRA_CURRENT_SHARE_SIGNALS_UNRESOLVED']==0 and s['LEGAL_CONFIGURED_ACTIVATION_NOT_PROVEN']==2
assert s['PHASE_B_INPUT_IDENTITY_SUFFICIENT']=='NO' and s['INDEPENDENT_ACCURACY_REVIEW']=='PENDING_FRESH_REVIEW' and s['CANDIDATE_APPROVAL_STATUS']=='UNREVIEWED_CANDIDATE'
assert s['PHASE_B_INPUT_RELEASE_STATUS']=='PENDING_FRESH_REVIEW_NOT_APPROVED'
dates=collections.Counter(x['effective_date_status'] for x in shares)
assert (dates['EXACT'],dates['UPPER_BOUND_ONLY'])==(71,8)
bounds={x['share_code']:x['effective_from_upper_bound'] for x in shares if x['effective_date_status']=='UPPER_BOUND_ONLY'}
assert bounds=={x['share_code']:x['effective_from_upper_bound'] for x in rc['historical_upper_bounds']}
assert bounds=={x['share_code']:x['effective_from_upper_bound'] for x in r4review['historical_effective_dates']['rows']}
assert all(x['CURRENT_PHASE_B_IDENTITY_BLOCKING']=='NO' and x['effective_from_exact']=='UNKNOWN' for x in rc['historical_upper_bounds'])
assert s['HISTORICAL_EFFECTIVE_DATE_COMPLETENESS']=='PARTIAL' and s['HISTORICAL_DATE_GAPS_BLOCK_PHASE_B']=='NO'
assert s['CURRENT_TARGET_IDENTITY_DRIFT']==0
for k in ['019736_REGRESSION','015518_REGRESSION','040046_REGRESSION','160213_REGRESSION','161130_TARGET_ETF_REGRESSION']:assert s[k]==rc['regressions'][k]=='PASS'
assert by['015518']['currency_form']=='SPOT' and set(pp['040046']['current_operational_share_codes'])=={'014978','040046','040047','040048'}
assert pp['160213']['parent_current_vector_status']=='CLOSED_EXACT' and pp['161130']['target_etf']==old['parents']['161130']['target_etf']
inputs=e.rows(P+'-phase-b-input.csv');assert len(inputs)==len(codes)==s['PHASE_B_INPUT_ROWS']
assert {x['share_code'] for x in inputs}==codes
required=['parent_code','share_code','official_share_name','share_class','currency','target_index','manager','current_share_identity_status']
for x in inputs:
 assert all(x.get(k) for k in required) and x['current_active']=='True' and x['current_operational_vector_inclusion']=='True'
 assert all(x[k]==str(by[x['share_code']][k]) for k in x)
assert len(e.rows(P+'.csv'))==len(shares) and len(e.rows(P+'-parent-closure.csv'))==len(pp) and len(e.rows(P+'-legal-configured-forms.csv'))==4
network=e.read(P+'-network-audit.json')
assert network['new_external_requests']==s['NEW_EXTERNAL_REQUESTS']==0 and (D/(P+'-request-manifest.jsonl')).read_bytes()==b''
for name in [P+'-rebuild.py',P+'-common.py']:
 tree=ast.parse((D/name).read_text('utf-8'));imports=[]
 for node in ast.walk(tree):
  if isinstance(node,ast.Import):imports += [a.name.split('.')[0] for a in node.names]
  if isinstance(node,ast.ImportFrom):imports.append(node.module.split('.')[0])
 assert set(imports)<={'collections','copy','importlib','json','pathlib','csv','hashlib'},imports
for k in ['PHASE_B_STATUS','DIRECT_SALES','PURCHASE_STATUS','PURCHASE_LIMIT','NAV','FEES']:assert s[k]=='NOT_PERFORMED'
result=dict(status='OFFLINE_POLICY_PROVENANCE_AND_RECONCILIATION_PASS',r4_bound_files_unchanged=len(upstream['files'])+1,parents=len(pp),current_exact_operational_rows=len(shares),parent_counts=dict(counts),other22_closure_facts_inherited=True,all79_original_identity_date_fields_unchanged=True,uniform_legal_form_schema=True,owner_policy_not_official_fact=True,legal_extra_forms=4,unproved_activation_forms_kept=2,current_operational_unresolved=0,historical_exact=71,historical_upper_bounds=8,historical_date_gaps_nonblocking_subject_to_review=True,phase_b_candidate_input_exact_only=True,regressions=rc['regressions'],new_external_requests=0,runtime_unchanged=True,phase_b='NOT_PERFORMED',fresh_review_required=True)
parser=argparse.ArgumentParser();parser.add_argument('--no-write',action='store_true');args=parser.parse_args()
if not args.no_write:e.write(P+'-validation.json',result)
print(json.dumps(result,ensure_ascii=False,indent=2))
