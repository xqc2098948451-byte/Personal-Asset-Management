"""Deterministic R3 candidate regeneration. Only scoped evidence decisions differ from R2."""
import collections, copy, importlib.util, json, re
from pathlib import Path
D=Path(__file__).resolve().parent;P='FUND-CURRENT-SHARE-VECTOR-R3-20261017'
spec=importlib.util.spec_from_file_location('ev',D/(P+'-research.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
R=e.records();old=e.read(e.R2+'.json');review=e.read(e.R2+'-accuracy-review.json');prior=e.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv')
assert len(prior)==78 and len({x['parent_primary_code'] for x in prior})==23
prior_codes={x['share_code'] for x in prior}
def page(rid,quote):
 t=e.norm(e.text(R[rid]));i=t.index(e.norm(quote));pages=re.findall(r'\[PDFPAGE(\d+)\]',t[:i]);return 'physical PDF page '+(pages[-1] if pages else 'UNKNOWN')
def pr(rid,pattern,claim,after=140):
 q=e.excerpt(rid,pattern,after=after);return e.proof(rid,page(rid,q) if R[rid].get('pdf_pages') else 'Official text / embedded current product identity',claim,q)
# Explicit precision decisions, each bound to its own observed official source.
precision=[
 dict(share_code='018066',parent_code='018064',r2_exact='UNKNOWN',r2_upper_bound='2026-05-29',effective_from_exact='UNKNOWN',effective_from_upper_bound='2023-05-20',effective_date_status='UPPER_BOUND_ONLY',CURRENT_PHASE_B_IDENTITY_BLOCKING='NO',date_evidence=[pr('A0023',r'公告送出日期[:：]2023年5月20日','Dated announcement explicitly binds018066 USD spot; publication bound, not creation',60),pr('A0023',r'018066','Exact USD spot code binding',80)],reason='Independent exact creation remains unproved. The dated exact-code announcement already existed on2023-05-20; business opening2023-05-22 and parent inception2023-05-10 are separate. T0014 confirms early own summary but its parent inception is not borrowed.'),
 dict(share_code='000055',parent_code='270042',r2_exact='UNKNOWN',r2_upper_bound='2026-06-05',effective_from_exact='2015-01-16',effective_from_upper_bound='2015-01-16',effective_date_status='EXACT',CURRENT_PHASE_B_IDENTITY_BLOCKING='NO',date_evidence=[pr('T0015',r'自2015年1月16日起增设A类美元现汇份额','Own current legal summary expressly dates A USD spot creation',80),pr('T0015',r'000055','Own exact-code summary table',65)],reason='Own current000055 A USD summary expressly states creation on2015-01-16; not parent2012 inception. R0138 also preserves old A USD000055 continuity. Manager PDF405 is not evidence; EID current own summary is the decision evidence.'),
 dict(share_code='008971',parent_code='000834',r2_exact='UNKNOWN',r2_upper_bound='2026-06-30',effective_from_exact='UNKNOWN',effective_from_upper_bound='2026-06-03',effective_date_status='UPPER_BOUND_ONLY',CURRENT_PHASE_B_IDENTITY_BLOCKING='NO',date_evidence=[pr('A0035',r'008971','Exact C code in the already-saved dated2026-06-03 official announcement; identity/date only',65)],reason='Retain conservative positive dated bound2026-06-03; exact creation unresolved. Targeted2019/2020 directories,2020 prospectus and2021 summary did not establish the independent C-code commencement. Empty008971 directory cannot imply absence. No inference of nonexistence before the bound.')]
# Complete official directory pagination for blocker C, not a search-engine hit count.
chains={}
chainrows=[]
for typ,ids,total in [('FC',['T0022','T0023','T0024','T0025'],67),('FA',['T0028','T0031','T0032','T0033'],68),('ORIGINAL_FA',['T0034'],5)]:
 rows=[]
 for rid in ids:
  data=e.data(R[rid]);assert data['iTotalDisplayRecords']==total
  for item in data['aaData']:
   rows.append(item);chainrows.append(dict(parent_code='160213',directory_type=typ,directory_request_id=rid,uploadInfoId=str(item['uploadInfoId']),document_date=item['reportSendDate'],document_title=item['reportName'],classification='CONTRACT_OR_CLASS_CHANGE_REVIEW' if any(x in item['reportName'] for x in ['合同','增设','新增','类别','分类']) else 'OTHER_DISCLOSURE_TITLE_NO_CLASS_CHANGE_CLAIM'))
 assert len(rows)==len({str(x['uploadInfoId']) for x in rows})==total
 chains[typ]=dict(request_ids=ids,total_records=total,unique_records=total,pagination_complete=True,earliest=min(x['reportSendDate'] for x in rows),latest=max(x['reportSendDate'] for x in rows))
# Positive current legal regime applies to EVERY share, supplemented by all indexed contract versions and full historical change directory.
cproof=[]
for rid in ['T0040','T0036','T0037','T0038','T0010']:
 cproof += [pr(rid,r'基金份额净值[:：]指计算日基金资产净值除以计算日基金份额总数','Uniform all-share valuation unit in this complete contract version',20),pr(rid,r'每份基金份额具有同等的合法权益','Universal equal-rights clause in the same single-unit contract',15)]
cproof += [pr('T0010',r'本基金的每份基金份额享有同等分配权','Current universal distribution-rights regime',50),pr('A0176',r'本基金以人民币募集和计价','Current legal denomination',70),pr('T0039',r'160213','Original sole fund-code offering binding',100)]
# Retain current exact identities, removing out-of-scope historical operating fields from the new vector.
keep=['parent_code','share_code','official_share_name','share_class','currency','currency_form','current_active','current_status','share_existence_status','share_code_status','effective_from_exact','effective_from_upper_bound','effective_date_status','effective_to','date_evidence','identity_evidence','date_gap','date_source_strength','lineage_note','current_class_designation_effective_from','current_parent_identity_effective_from_exact','operational_launch_date']
shares=[{k:copy.deepcopy(x[k]) for k in keep if k in x} for x in old['shares']]
for row in shares:
 row['prior_known_share']=row['share_code'] in prior_codes;row['r2_identity_reference']=e.R2+'.json#/shares/'+row['share_code'];row['observation_semantics']='Per-source retrieved_at; reuse does not refresh R2 observations.'
 for fix in precision:
  if row['share_code']==fix['share_code']:
   for key in ['effective_from_exact','effective_from_upper_bound','effective_date_status','date_evidence']:row[key]=copy.deepcopy(fix[key])
   row['date_gap']='NONE' if fix['effective_date_status']=='EXACT' else 'Independent exact inception unresolved; corrected positive upper bound only.'
   row['date_source_strength']='LEVEL_2_EXPLICIT_OWN_LEGAL_CREATION_NOTE' if fix['effective_date_status']=='EXACT' else 'LEVEL_3_DATED_EXACT_CODE_EXISTENCE_BOUND'
   row['lineage_note']=fix['reason']
 if row['parent_code']=='160213':
  row['share_class']='UNLETTERED_SINGLE_CLASS';row['identity_evidence'] += cproof[-3:];row['class_label_semantics']='Single uniform contractual unit; no A/C label invented.'
extra=[]
for n,row in enumerate(old['additional_legal_share_records'],1):
 x=copy.deepcopy(row);x.update(record_identity='R2_EXTRA_LEGAL_'+str(n),related_share=row.get('share_code') or row['share_class']+':USD:SPOT',current_active='UNRESOLVED',is_current_effective_share='UNRESOLVED',is_historical_terminated_share='UNRESOLVED',is_alias_or_reference_only=False,classification='UNRESOLVED',scope_related=True,scope_blocker='A' if row['parent_code']=='019736' else 'B')
 assert x['parent_code'] in ['019736','017028'];extra.append(x)
# Target ETF relation and exact code are separately bound to the legal designation and ETF own manager page.
etf=dict(parent_code='161130',status='RESOLVED',target_index='NASDAQ100',target_etf_code='159696',target_etf_name='易方达纳斯达克100交易型开放式指数证券投资基金（QDII）',relation_type='DESIGNATED_TARGET_ETF_OF_ETF_FEEDER_LOF',benchmark_is_target_etf=False,evidence=[pr('R0037',r'9、目标ETF[:：]指易方达纳斯达克100交易型开放式指数证券投资基金\(QDII\)','Own legal definition expressly designates ETF; LOF form does not exclude feeder relation',40),e.proof('T0004','Official basic information: full legal fund name and fund code159696','Exact ETF code bound by its own official manager page',e.excerpt('T0004',r'基金名称:',after=180))],benchmark_separation='Target index familyNASDAQ100 is separate from the specifically designated ETF159696 and from the fund performance benchmark; no benchmark calculation performed.')
parents={}
accepted={x['parent_code']:x for x in review['parent_closure_acceptance']}
for code,oldp in old['parents'].items():
 ss=[x for x in shares if x['parent_code']==code and x['current_active'] is True];xx=[x for x in extra if x['parent_code']==code]
 status='UNRESOLVED' if xx else ('CLOSED_CURRENT_BUT_HISTORY_PARTIAL' if any(x['effective_date_status']!='EXACT' for x in ss) else 'CLOSED_EXACT')
 pp=dict(parent_code=code,parent_name=oldp['official_parent_name'],target_index=oldp['target_index'],parent_status=status,completeness_basis=oldp['completeness_basis'],current_share_count=len(ss),current_share_codes=sorted(x['share_code'] for x in ss),classes=sorted({x['share_class'] for x in ss}),currencies=sorted({x['currency'] for x in ss}),currency_forms=sorted({x['currency_form'] for x in ss}),historical_terminated_shares=copy.deepcopy(oldp['historical_terminated_shares']),unresolved_extra_share_signals=xx,evidence_refs=copy.deepcopy(oldp['proof']),current_target_index_evidence=oldp['target_index_evidence'],current_share_code_list_is_exhaustive=not xx,r2_review_current_enumeration_accepted=accepted[code]['current_complete_enumeration_accepted'],r2_reference=e.R2+'.json#/parents/'+code,qualified_extra_signals=copy.deepcopy(oldp.get('qualified_extra_signals',[])))
 if code not in ['019736','017028','160213']:
  assert accepted[code]['current_complete_enumeration_accepted']
  pp['reuse_basis']='R2 official raw and per-parent independent acceptance retained; no broad network refresh.'
 if code in ['019736','017028']:
  pp['completeness_basis']='UNRESOLVED';pp['unresolved_gaps']=oldp['unresolved_gaps'];pp['evidence_refs'] += [e.proof('T0016' if code=='019736' else 'T0017','Fund share categories / denomination grid','Legal class-setting exists; does not establish current USD activation')]
 if code=='160213':
  pp['completeness_basis']='MULTI_DOCUMENT_COMPLETE_ENUMERATION';pp['evidence_refs']=cproof+[e.proof('T0002','Current public product embedded gtOptions.detail.code/name/fullName','Current exact code160213 corroboration; not standalone completeness proof')];pp['complete_change_chain']=chains;pp['exhaustiveness_argument']='Initial single160213 offering + five complete contract versions (2010/2019/2021/2025Jan/2025Mar) universally define one denomination/value/rights regime; current own prospectus corroborates CNY single regime. Full official FC67 and FA68 directories plus initialFA5 preserve the contract/class-change chain. Closure is this positive combined legal regime and continuity, not a missing search hit or absent product field. This is a WORKER PROPOSAL requiring Fresh Reviewer acceptance.';pp['unresolved_gaps']=[]
 if code=='161130':pp['target_etf']=etf
 parents[code]=pp
codes={x['share_code'] for x in shares if x['current_active'] is True};assert len(codes)==len(shares)
counts=collections.Counter(x['parent_status'] for x in parents.values());dates=collections.Counter(x['effective_date_status'] for x in shares);excounts=collections.Counter(x['classification'] for x in extra)
reg15=next(x for x in shares if x['share_code']=='015518');reg40={x['share_code']:(x['share_class'],x['currency'],x['currency_form']) for x in shares if x['parent_code']=='040046'}
assert (reg15['share_class'],reg15['currency'],reg15['currency_form'])==('A','USD','SPOT')
assert reg40=={'040046':('A','CNY','RMB'),'014978':('C','CNY','RMB'),'040047':('A','USD','CASH'),'040048':('A','USD','SPOT')}
new=[r for r in R.values() if r['request_id'].startswith('T')]
summary=dict(TARGET_PARENT_FUNDS=len(parents),SP500_PARENT=sum(x['target_index']=='SP500' for x in parents.values()),NASDAQ100_PARENT=sum(x['target_index']=='NASDAQ100' for x in parents.values()),CURRENT_ACTIVE_EXACT_SHARES=len(codes),NEW_VS_ORIGINAL_78=len(codes-prior_codes),NEW_VS_R2_79=len(codes-{x['share_code'] for x in old['shares']}),TERMINATED_PRIOR_SHARES=len(prior_codes-codes),PARENTS_CLOSED_EXACT=counts['CLOSED_EXACT'],PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL=counts['CLOSED_CURRENT_BUT_HISTORY_PARTIAL'],PARENTS_UNRESOLVED=counts['UNRESOLVED'],HISTORICAL_EFFECTIVE_DATE_COMPLETENESS='PARTIAL' if dates['UPPER_BOUND_ONLY'] or extra else 'COMPLETE',SHARES_WITH_EXACT_EFFECTIVE_FROM=dates['EXACT'],SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY=dates['UPPER_BOUND_ONLY'],SHARES_WITH_EFFECTIVE_DATE_UNRESOLVED=dates['UNRESOLVED'],EXTRA_CURRENT_SHARE_SIGNALS_UNRESOLVED=len([x for x in extra if x['classification']=='UNRESOLVED']),COMPLETE_CURRENT_SHARE_VECTOR='UNRESOLVED' if counts['UNRESOLVED'] or extra else 'CLOSED',PHASE_B_INPUT_IDENTITY_SUFFICIENT='NO',PHASE_B_STATUS='NOT_PERFORMED',DIRECT_SALES='NOT_PERFORMED',PURCHASE_STATUS='NOT_PERFORMED',PURCHASE_LIMIT='NOT_PERFORMED',NAV='NOT_PERFORMED',FEES='NOT_PERFORMED',NETWORK_REQUESTS=len(new),FAILURES=sum(x['HTTP_status'] is None or x['HTTP_status']>=400 for x in new),RETRIES=sum(x['retry'] for x in new),SEARCH_LOCATOR_QUERIES=e.read(P+'-search-locator-log.json')['query_count'],THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',INDEPENDENT_ACCURACY_REVIEW='PENDING_FRESH_REVIEW',CANDIDATE_APPROVAL_STATUS='UNREVIEWED_CANDIDATE',**{'015518_REGRESSION':'PASS','040046_REGRESSION':'PASS','161130_TARGET_ETF_FIELD':'RESOLVED'})
summary['EFFECTIVE_DATE_PRECISION_FIXES']={'EXACT_RESOLVED':sum(x['effective_date_status']=='EXACT' for x in precision),'UPPER_BOUND_RETAINED':sum(x['effective_date_status']=='UPPER_BOUND_ONLY' for x in precision),'UNRESOLVED':0}
summary['EXTRA_LEGAL_RECORDS']={k:excounts[k] for k in ['CURRENT_SHARE_ADD','HISTORICAL_ONLY','DUPLICATE_IDENTITY','NOT_A_SHARE','UNRESOLVED']}
assert prior_codes<=codes
candidate=dict(work_unit=P,source_main_sha=old['source_main_sha'],source_freeze_sha=old['source_freeze_sha'],r2_sha=e.R2_SHA,r2_remains='REJECTED',summary=summary,statistics_scope='79-style count is confirmed current subset computed from rows, never final total while extra signals unresolved. Date counts use confirmed shares only;4 legal records remain independently unresolved.',parents=parents,shares=shares,extra_legal_records=extra,effective_date_precision=precision,target_etf_precision=etf,sentinels={code:dict(STATUS=parents[code]['parent_status'],CURRENT_SHARES=[x for x in shares if x['parent_code']==code],USD_SHARES=[x for x in extra if x['parent_code']==code],COMPLETENESS_BASIS=parents[code]['completeness_basis'],EVIDENCE=parents[code]['evidence_refs']) for code in ['019736','017028','160213']},current_target_identity_drift='No new family drift found in scoped checks; other20 reuse R2 observations, not a fresh global target review.',final_scope_statement='本R3没有重跑23个父基金的无边界研究，而是只针对R2独立审查暴露的份额完整性缺口补证，并重新生成完整23-parent候选。只有current share exact identity和完整枚举经Fresh Reviewer确认足以作为输入后，才允许进入Phase B。')
e.write(P+'.json',candidate);e.csv_write(P+'.csv',shares)
e.csv_write(P+'-parent-closure.csv',list(parents.values()))
e.csv_write(P+'-effective-date-precision.csv',precision)
e.csv_write(P+'-extra-legal-records.csv',extra)
e.csv_write(P+'-change-chain.csv',chainrows)
gaps=[dict(item=code,category='BLOCKER',r2_status=old['parents'][code]['PARENT_SHARE_VECTOR_STATUS'],r3_status=parents[code]['parent_status'],resolved_worker=parents[code]['parent_status']!='UNRESOLVED',reason=parents[code].get('exhaustiveness_argument',parents[code].get('unresolved_gaps')),evidence_refs=parents[code]['evidence_refs']) for code in ['019736','017028','160213']]
gaps += [dict(item=x['share_code'],category='PRECISION_D',r2_status='UPPER_BOUND_ONLY',r3_status=x['effective_date_status'],resolved_worker=True,reason=x['reason'],evidence_refs=x['date_evidence']) for x in precision]
gaps += [dict(item='161130',category='PRECISION_E',r2_status='FIELD_OMITTED_BY_LOF_FILTER',r3_status='RESOLVED',resolved_worker=True,reason=etf['relation_type'],evidence_refs=etf['evidence'])]
e.csv_write(P+'-gap-closure.csv',gaps)
# Flatten all official claim proofs, not unrelated account/operating data.
proofs=[]
for row in shares:proofs += row.get('identity_evidence',[])+row.get('date_evidence',[])
for row in parents.values():proofs+=row['evidence_refs']+[row['current_target_index_evidence']]
for row in extra:proofs+=row.get('evidence',[])
proofs+=etf['evidence']
uniq={json.dumps(x,sort_keys=True,ensure_ascii=False):x for x in proofs}
fields=['request_id','source_url','retrieved_at','HTTP_status','body_sha256','text_sha256','raw_path','text_path','locator','claim','quote','quote_normalization','reference_via_r2_sha']
e.csv_write(P+'-evidence.csv',list(uniq.values()),fields)
# Preserve request receipts unchanged; enrich exact observed document heads separately.
meta=[]
for row in new:
 text=e.text(row);head=[x for x in text.splitlines() if x.strip() and not x.startswith('[PDF PAGE')]
 meta.append(dict(request_id=row['request_id'],catalog_title=row['document_title'],observed_document_head=' '.join(head[:9])[:650],catalog_document_date=row['document_date'],date_semantics='Document publication/catalog date, not share inception',source_url=row['url'],body_sha256=row.get('body_sha256',''),request_start=row['request_start'],request_end=row['request_end']))
e.csv_write(P+'-document-metadata.csv',meta)
md=['# R3份额向量候选（待Fresh Review）','','只针对R2的A/B/C、D/E补证；R2仍REJECTED。以下当前枚举与160213闭合是Worker候选，不构成PhaseB准入。','','```json',json.dumps(summary,ensure_ascii=False,indent=2),'```','','## Parent闭合候选','','| Parent | 当前份额代码 | 状态 |','|---|---|---|']
for pp in parents.values():md.append('| '+pp['parent_code']+' | '+','.join(pp['current_share_codes'])+' | '+pp['parent_status']+' |')
md+=['','019736美元019738/019739当前状态未决；017028两条美元法律记录的代码及当前状态未决。四条均单独列示，不因当前目录空结果消失。160213提出基于当前统一法律单位、五个合同版本、原始单代码发售及完整FC/FA披露链的组合闭合，需独立审查接受。','',f'日期{dates["EXACT"]}精确/{dates["UPPER_BOUND_ONLY"]}上界仅为当前确认份额的实算结果；008971与018066仍只有历史上界，未借用母基金生效日或业务开放日。161130目标ETF159696与自身NASDAQ100标的指数、业绩比较基准分开。','','网络请求统计仅计直接捕获的官方HTTP；另有10次搜索定位查询，摘要不作证据。无第三方decision evidence，无登录，无PhaseB。','',candidate['final_scope_statement'],'']
(D/(P+'.md')).write_text('\n'.join(md),encoding='utf-8',newline='\r\n')
e.write(P+'-decisions.json',dict(precision=precision,target_etf=etf,blocker_c_contract_chain=chains,blocker_c_positive_proofs=cproof,blocker_c_exhaustiveness_argument=parents['160213']['exhaustiveness_argument'],scope_network_complete=True,no_further_network_planned=True))
print(json.dumps(summary,ensure_ascii=False,indent=2))
