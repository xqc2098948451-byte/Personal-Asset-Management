"""Rebuild full R4 candidate from immutable R3; new business decisions only for A/B."""
import collections,copy,hashlib,importlib.util,json,re
from pathlib import Path
D=Path(__file__).resolve().parent;P='FUND-CURRENT-SHARE-VECTOR-R4-20261017'
spec=importlib.util.spec_from_file_location('ev',D/(P+'-research.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
R=e.records();old=e.read(e.R2+'.json');review=e.read(e.R2+'-accuracy-review.json');loc=e.read(P+'-locator-log.json')
def canonical(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def pr(rid,pattern,claim,after=140):
 q=e.excerpt(rid,pattern,after=after);t=e.norm(e.text(R[rid]));i=t.index(q);pages=re.findall(r'\[PDFPAGE(\d+)\]',t[:i]);locator='physical PDF page '+pages[-1] if pages else 'Official directory or text'
 return e.proof(rid,locator,claim,q)
# This is the operative section9, not the historical fundraising section7.
clause=pr('V0001',r'第九部分基金份额的申购与赎回本基金目前仅开通人民币份额的销售业务','Current operative law explicitly limits enabled business to RMB; USD/other currencies are future opening, not termination',100)
assert clause['locator']=='physical PDF page 67'
bycodes=pr('R0084',r'019738','Original exact legal USD code/name setting, not current activation',100)
bylegal=pr('V0001',r'本基金对A类人民币份额、A类美元份额、C类人民币份额、C类美元份额分别设置代码','Full legal settings grid qualified by operative section9',70)
bycurrent=e.proof('V0003','Complete current2026 legal directory: latest prospectus1445514 and current RMB summaries1445527/1445531','Version identification for operative clause; directory absence is not nonactivation proof')
# B remains unresolved: current law still states four legal slots, but exact USD values and activation not established.
gtlegal=pr('V0002',r'四类基金份额分设不同的基金代码','Current four-slot legal setting; not an exact USD code or activation proof',70)
chains={};chainrows=[]
for parent,ids,total in [('019736',['V0007'],9),('017028',['V0008','V0010','V0011'],49)]:
 rows=[]
 for rid in ids:
  data=e.data(R[rid]);assert data['iTotalDisplayRecords']==total
  for item in data['aaData']:
   rows.append(item);chainrows.append(dict(parent_code=parent,directory_request=rid,uploadInfoId=str(item['uploadInfoId']),document_date=item['reportSendDate'],document_title=item['reportName']))
 assert len(rows)==len({str(x['uploadInfoId']) for x in rows})==total
 chains[parent]=dict(request_ids=ids,total_records=total,unique_records=total,pagination_complete=True,meaning='Bounded complete returned official change index; never a standalone absence/termination/activation proof.')
shares=copy.deepcopy(old['shares'])
# No positive new-current or termination event found. The set is still computed, not capped at79.
new_current=[];terminated_current=[]
current={x['share_code']:x for x in shares}
for x in new_current:assert x['share_code'] not in current;current[x['share_code']]=x
for code in terminated_current:del current[code]
shares=list(current.values());extra=copy.deepcopy(old['extra_legal_records'])
for row in extra:
 if row['parent_code']=='019736':
  assert row['share_code'] in ['019738','019739']
  row.update(current_active=False,current_status='LEGAL_SETTING_NOT_CURRENTLY_ENABLED',classification='LEGAL_SETTING_NOT_CURRENTLY_ENABLED',is_current_effective_share=False,is_historical_terminated_share='NO_TERMINATION_CONCLUSION',termination_status='NOT_A_TERMINATION_FINDING',effective_to='UNKNOWN_NO_TERMINATION_EVENT_PROVEN',CURRENT_PHASE_B_IDENTITY_BLOCKING='NO',resolution_basis='Positive current operative section9 explicitly says only RMB enabled; USD/other currencies to open in future. This is not inference from a missing product, a technical failure, historical fundraising, or temporary purchase suspension.',current_status_evidence=[clause,bylegal,bycurrent],r3_status='UNRESOLVED')
  row['note']='Exact legal USD code and category retained from R0084. R4 current operative section9 positively states only RMB business is enabled and USD opening is future; the R3 activation gap is resolved by this current clause in the worker proposal, subject to Fresh Review. Legal setting persists; no termination or precise commencement date is asserted.'
 else:
  assert row['parent_code']=='017028';row['termination_status']='UNRESOLVED';row['CURRENT_PHASE_B_IDENTITY_BLOCKING']='YES'
parents=copy.deepcopy(old['parents']);a=parents['019736'];a.update(parent_status='CLOSED_EXACT',completeness_basis='CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION',unresolved_extra_share_signals=[],qualified_extra_signals=[copy.deepcopy(x) for x in extra if x['parent_code']=='019736'],current_share_code_list_is_exhaustive=True,unresolved_gaps=[],exhaustiveness_argument='Current full legal section defines A/C x CNY/USD settings. The operative section9 positively restricts currently enabled shares to RMB and places USD opening in the future. Current exact RMB identities are019736/019737. USD settings019738/019739 stay visible, are not currently enabled, and are not declared terminated. Latest legal version and subsequent change index retained. Worker proposal requires Fresh Review.')
a['evidence_refs'] += [clause,bylegal,bycurrent];a['r4_change_chain']=chains['019736']
parents['017028']['evidence_refs'] += [gtlegal];parents['017028']['r4_change_chain']=chains['017028'];parents['017028']['unresolved_gaps']=['USD A/C exact codes and current operative status not established. Current prospectus and periodic law retain four slots; initial2022 RMB-only opening V0016 is historical only. Empty/current code-name searches do not establish absence.']
# Other21 parents and their accepted histories remain byte-equivalent as data.
others=set(parents)-{'019736','017028'}
assert len(others)==21 and all(parents[k]==old['parents'][k] for k in others)
assert shares==old['shares']
inheritance=dict(r3_sha=e.R2_SHA,other21_parents={k:canonical(parents[k]) for k in sorted(others)},all_r3_confirmed_share_rows={x['share_code']:canonical(x) for x in shares},same_as_r3=True,regressions={'160213':'CLOSED_EXACT','015518':'PASS','040046':'PASS','161130_target_etf':'159696_RESOLVED'},historical_upper_bounds=[dict(share_code=x['share_code'],effective_from_upper_bound=x['effective_from_upper_bound'],CURRENT_PHASE_B_IDENTITY_BLOCKING='NO',basis='R3 Fresh Reviewer explicit per-code nonblocking ruling retained; no new conflict') for x in shares if x['effective_date_status']=='UPPER_BOUND_ONLY'])
assert len(inheritance['historical_upper_bounds'])==8 and parents['160213']['parent_status']=='CLOSED_EXACT' and parents['161130']['target_etf']['target_etf_code']=='159696'
new=[x for x in R.values() if x['request_id'].startswith('V')];codes={x['share_code'] for x in shares};prior={x['share_code'] for x in old['shares']};counts=collections.Counter(x['parent_status'] for x in parents.values());dates=collections.Counter(x['effective_date_status'] for x in shares);pending=[x for x in extra if x['current_active']=='UNRESOLVED']
app_reject=[x['request_id'] for x in new if e.data(x).get('success') is False]
summary=dict(TARGET_PARENT_FUNDS=len(parents),CURRENT_ACTIVE_EXACT_SHARES=len(codes),NEW_VS_R3_79=len(codes-prior),REMOVED_VS_R3_79=len(prior-codes),PARENTS_CLOSED_EXACT=counts['CLOSED_EXACT'],PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL=counts['CLOSED_CURRENT_BUT_HISTORY_PARTIAL'],PARENTS_UNRESOLVED=counts['UNRESOLVED'],CURRENT_SHARE_IDENTITY_COMPLETENESS='PARTIAL' if pending else 'COMPLETE',HISTORICAL_EFFECTIVE_DATE_COMPLETENESS='PARTIAL' if dates['UPPER_BOUND_ONLY'] else 'COMPLETE',HISTORICAL_DATE_GAPS_BLOCK_PHASE_B='NO',SHARES_WITH_EXACT_EFFECTIVE_FROM=dates['EXACT'],SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY=dates['UPPER_BOUND_ONLY'],CURRENT_TARGET_IDENTITY_DRIFT=0,EXTRA_CURRENT_SHARE_SIGNALS_UNRESOLVED=len(pending),COMPLETE_CURRENT_SHARE_VECTOR='UNRESOLVED' if pending else 'CLOSED',PHASE_B_INPUT_IDENTITY_SUFFICIENT='NO',PHASE_B_READINESS='NOT_READY',PHASE_B_STATUS='NOT_PERFORMED',DIRECT_SALES='NOT_PERFORMED',PURCHASE_STATUS='NOT_PERFORMED',PURCHASE_LIMIT='NOT_PERFORMED',NAV='NOT_PERFORMED',FEES='NOT_PERFORMED',DIRECT_OFFICIAL_HTTP_REQUESTS=len(new),WEB_OPEN_SOURCE_ATTEMPTS=loc['web_open_source_attempt_count'],NETWORK_REQUESTS=len(new)+loc['web_open_source_attempt_count'],FAILURES=sum(x['HTTP_status'] is None or x['HTTP_status']>=400 for x in new)+len(loc['web_open_failures']),APPLICATION_QUERY_REJECTIONS=len(app_reject),RETRIES=sum(x['retry'] for x in new),SEARCH_LOCATOR_QUERIES=loc['search_query_count'],THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',INDEPENDENT_ACCURACY_REVIEW='PENDING_FRESH_REVIEW',CANDIDATE_APPROVAL_STATUS='UNREVIEWED_CANDIDATE')
finaltwo=[]
for row in shares:
 if row['parent_code'] in ['019736','017028']:
  x={k:copy.deepcopy(row.get(k)) for k in ['parent_code','share_code','official_share_name','share_class','currency','currency_form','current_active','effective_from_exact','effective_from_upper_bound','effective_to']};x.update(record_type='CONFIRMED_CURRENT',termination_status='NO_POSITIVE_TERMINATION_EVENT_OBSERVED',parent_status=parents[row['parent_code']]['parent_status'],evidence_ref=row['identity_evidence']);finaltwo.append(x)
for row in extra:
 x={k:copy.deepcopy(row.get(k)) for k in ['parent_code','share_code','share_class','currency','currency_form','current_active','effective_from_exact','effective_from_upper_bound','effective_to','termination_status']};x.update(official_share_name=row['observed_share_name'],record_type=row['classification'],parent_status=parents[row['parent_code']]['parent_status'],evidence_ref=row.get('current_status_evidence',row['evidence']));finaltwo.append(x)
sentinels={
 '019736':dict(STATUS=a['parent_status'],CURRENT_SHARE_CODES=a['current_share_codes'],**{'019738_CURRENT_ACTIVE':False,'019739_CURRENT_ACTIVE':False},COMPLETENESS_BASIS=a['completeness_basis'],EVIDENCE=[clause,bylegal,bycurrent],USD_RECORDS=[x for x in extra if x['parent_code']=='019736']),
 '017028':dict(STATUS='UNRESOLVED',CURRENT_SHARE_CODES=parents['017028']['current_share_codes'],USD_A_CODE='UNKNOWN',USD_C_CODE='UNKNOWN',USD_A_CURRENT_ACTIVE='UNRESOLVED',USD_C_CURRENT_ACTIVE='UNRESOLVED',COMPLETENESS_BASIS='UNRESOLVED',EVIDENCE=parents['017028']['evidence_refs'],USD_RECORDS=[x for x in extra if x['parent_code']=='017028'])}
candidate=dict(work_unit=P,source_main_sha=old['source_main_sha'],source_freeze_sha=old['source_freeze_sha'],r3_sha=e.R2_SHA,r3_status='REJECTED',summary=summary,parents=parents,shares=shares,extra_legal_records=extra,sentinels=sentinels,inheritance=inheritance,scope='New business research only019736/017028; other21 and historical8 bounds inherit explicit R3 acceptance without re-research.',target_identity_scope='R3 accepted target identities inherited. No incidental drift found in new A/B material; no new target identity proof attempted.',network_accounting='NETWORK_REQUESTS includes direct official HTTP plus2 web.open official-source fetch attempts; SEARCH_LOCATOR_QUERIES separate. Web tool did not expose origin status/exact request times; failures retained transparently in locator log. V0009 application date-window rejection is separately counted, not absence.',date_semantics='71 exact/8 upper bounds concern only confirmed current shares. Legal USD settings not currently enabled are not fabricated termination events. All historical8 bounds explicitly remain nonblocking pending reviewer reconfirmation.')
e.write(P+'.json',candidate);e.csv_write(P+'.csv',shares);e.csv_write(P+'-parent-closure.csv',list(parents.values()));e.csv_write(P+'-final-two.csv',finaltwo);e.csv_write(P+'-legal-settings.csv',extra);e.csv_write(P+'-change-chain.csv',chainrows);e.write(P+'-inheritance.json',inheritance)
e.write(P+'-decisions.json',dict(blocker_a=sentinels['019736'],blocker_b='UNRESOLVED_EXACT_USD_CODES_AND_CURRENT_STATUS',direct_network_complete=True,new_current_share_additions=new_current,terminated_old_current_codes=terminated_current,application_query_rejections=app_reject,phase_b='NOT_PERFORMED',correction_to_r3='Operative section9 RMB-only current business clause was previously missed. R3 immutable FAIL/REJECTED is not rewritten.'))
proofs=[]
for x in shares:proofs+=x['identity_evidence']+x['date_evidence']
for x in parents.values():proofs+=x['evidence_refs']+[x['current_target_index_evidence']]
for x in extra:proofs+=x.get('current_status_evidence',x.get('evidence',[]))
uniq={json.dumps(x,sort_keys=True,ensure_ascii=False):x for x in proofs};fields=['request_id','source_url','retrieved_at','HTTP_status','body_sha256','text_sha256','raw_path','text_path','locator','claim','quote','quote_normalization','reference_via_r3_sha']
e.csv_write(P+'-evidence.csv',list(uniq.values()),fields)
meta=[]
for row in new:
 head=[x for x in e.text(row).splitlines() if x.strip() and not x.startswith('[PDF PAGE')]
 meta.append(dict(request_id=row['request_id'],document_title=row['document_title'],observed_document_head=' '.join(head[:9])[:650],document_date=row['document_date'],document_effective_date=row['document_effective_date'],date_semantics='Publication/catalog date is not substituted for legal or share effective date',URL=row['url'],method=row['method'],request_start=row['request_start'],request_end=row['request_end'],status=row['HTTP_status'],redirect=row['redirect'],retry=row['retry'],body_sha256=row.get('body_sha256')))
e.csv_write(P+'-document-metadata.csv',meta)
md=['# R4完整23-parent候选（待Fresh Review）','','新补证只针对019736/017028；其余21及8条历史日期上界按R3已接受事实原样继承。R3继续REJECTED。','','```json',json.dumps(summary,ensure_ascii=False,indent=2),'```','','## 最终两项候选','',
 '019736提出CLOSED_EXACT：当前确认人民币019736/019737；当前招募说明书物理第67页第九部分明确目前仅开通人民币销售、美元申赎未来开通。该正面条款不同于历史募集；019738/019739保留为法律配置但当前未启用，current_active=FALSE，不宣称已终止，不编造effective_to。',
 '017028仍UNRESOLVED：人民币017028/017030成立；美元A/C仍缺官方exact code及当前启用正面证据。新取得当前中期/年度报告与原始开放公告、完整49条变更目录，不把仅列人民币或无命中推为美元不存在。','','## 完整候选','','|Parent|当前确认代码|状态|','|---|---|---|']
for row in parents.values():md.append('|'+row['parent_code']+'|'+','.join(row['current_share_codes'])+'|'+row['parent_status']+'|')
md+=['','所有79条确认身份及其日期字段与R3相同，新增/移除均从逐码集实算。8条历史上界未出现当前身份冲突，仍非PhaseB阻断；当前阻断是017028美元代码/启用未决。',
 '网络：16直接官方HTTP+2次web.open官方源失败=18源请求，失败3（managerHTTP403及两个web工具取源失败），重试0；另1次HTTP200应用层日期窗口拒绝单列，不作absence；7次搜索仅定位官方URL。',
 'R4目前所有闭合均为Worker候选；只有Fresh Reviewer PASS且23/23当前身份完整才可批准输入。PhaseB、直销、申购状态、限额、NAV、费率均NOT_PERFORMED。','']
(D/(P+'.md')).write_text('\n'.join(md),encoding='utf-8',newline='\r\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
