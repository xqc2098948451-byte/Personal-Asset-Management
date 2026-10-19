"""Rebuild Phase B research outputs from the fixed R5 input and explicit decisions."""
import collections,copy,importlib.util,json
from pathlib import Path
from urllib.parse import urlsplit
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
spec=importlib.util.spec_from_file_location('common',D/(P+'-common.py'));e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
assert e.sha(D/e.INPUT)==e.INPUT_SHA
inputs=e.rows(e.INPUT);dec=e.read(P+'-decisions.json');source01=json.loads((e.ROOT/'backend/pam/market/data/source01-v1.json').read_text('utf-8'));oldmatrix=e.read(e.MATRIX+'.json');oldgaps=e.rows(e.GAPS+'.csv');audit=e.read(P+'-content-classification-audit.json');requests=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
assert len(inputs)==len({x['share_code'] for x in inputs}) and set(dec['rows'])=={x['share_code'] for x in inputs}
proof_fields=['direct_sales_evidence_refs','purchase_status_evidence_refs','purchase_limit_evidence_refs','diagnostic_evidence_refs'];registry={};evidence=[];results=[]
for src in inputs:
 d=copy.deepcopy(dec['rows'][src['share_code']]);row={k:src[k] for k in ['parent_code','share_code','official_share_name','share_class','currency','currency_form','target_index']};row['manager_name']=src['manager'];row.update(d)
 for field in proof_fields:
  ids=[]
  for proof in row[field]:
   key=e.canonical(proof)
   if key not in registry:
    eid=f'E{len(evidence)+1:04d}';registry[key]=eid;codes=proof['covered_share_codes'];managers={x['manager'] for x in inputs if x['share_code'] in codes};assert len(managers)==1
    item=dict(evidence_id=eid,manager_name=next(iter(managers)),share_codes=codes,**proof)
    rid=item['request_id']
    if rid=='B0064':item['effective_date']='2026-07-21' if codes==['021000'] else '2026-07-09'
    elif rid=='B0042':item['effective_date']='2026-10-14'
    elif rid=='B0076':item['effective_date']='2026-09-24'
    elif rid=='H0001':item['effective_date']='2025-01-13_HISTORICAL_QUALIFICATION_NOT_CURRENT_LIMIT'
    elif rid=='R0086':item['effective_date']='2022-04-21_HISTORICAL_BUSINESS_OPENING_NOT_SHARE_CREATION'
    else:item['effective_date']='UNKNOWN_OR_NOT_APPLICABLE_NO_PUBLICATION_DATE_SUBSTITUTION'
    evidence.append(item)
   ids.append(registry[key])
  row[field]=ids
 row['evidence_refs']=list(dict.fromkeys(i for field in proof_fields for i in row[field]));row['direct_sales_evidence_ref']=row['direct_sales_evidence_refs'];row['purchase_status_evidence_ref']=row['purchase_status_evidence_refs'];results.append(row)
by={x['share_code']:x for x in results};ev={x['evidence_id']:x for x in evidence}
buckets={k:[x for x in results if x['eligibility']==k] for k in ['CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED']};eligible=buckets['CURRENTLY_AVAILABLE'];eligible_codes={x['share_code'] for x in eligible};contracts={x['code']:x for x in source01['funds']};covered=eligible_codes&set(contracts)
targets={}
for target in sorted({x['target_index'] for x in results}):
 c=collections.Counter(x['eligibility'] for x in results if x['target_index']==target);targets[target]=dict(AVAILABLE=c['CURRENTLY_AVAILABLE'],TEMPORARY=c['TEMPORARY_CURRENT_EXCLUSION'],INELIGIBLE=c['INELIGIBLE'],UNRESOLVED=c['UNRESOLVED'])
parents=[]
for parent in sorted({x['parent_code'] for x in results}):
 rr=[x for x in results if x['parent_code']==parent];c=collections.Counter(x['eligibility'] for x in rr);available=c['CURRENTLY_AVAILABLE'];unresolved=c['UNRESOLVED']
 pattern='ALL_SHARES_AVAILABLE' if available==len(rr) else 'PARTIALLY_AVAILABLE' if available else 'NO_CURRENTLY_AVAILABLE_SHARE'
 status='HAS_UNRESOLVED_SHARE' if unresolved else pattern
 parents.append(dict(parent_code=parent,manager_name=rr[0]['manager_name'],target_index=rr[0]['target_index'],share_codes=[x['share_code'] for x in rr],share_count=len(rr),available=available,temporary=c['TEMPORARY_CURRENT_EXCLUSION'],ineligible=c['INELIGIBLE'],unresolved=unresolved,parent_status=status,availability_pattern=pattern,has_unresolved_share=unresolved>0))
def failed(r):return r['HTTP_status'] is None or r['HTTP_status']>=400 or audit.get(r['request_id'],{}).get('classification')=='WAF_CHALLENGE' or r['host_stop'] or not r['complete_response']
network=dict(NETWORK_REQUESTS=len(requests),SUCCESS=sum(x['HTTP_status']==200 and not failed(x) for x in requests),FAILURES=sum(failed(x) for x in requests),REDIRECTS=sum(bool(x['redirects']) for x in requests),RETRIES=sum(x['retry_count'] for x in requests),HTTP_RESPONSES=sum(x['HTTP_status'] is not None for x in requests),SEARCH_LOCATOR_QUERIES=0,THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',semantics='NETWORK_REQUESTS counts bounded source attempts including DNS preflight/TLS failures. SUCCESS means complete HTTP200 not WAF, not successful business binding. Redirects are recorded/unfollowed and separate from failures; all literal followups are their own requests.',first_request_started_at=min(x['request_started_at'] for x in requests),last_request_finished_at=max(x['request_finished_at'] for x in requests))
counts=collections.Counter(x['eligibility'] for x in results);basis=collections.Counter(x['evidence_basis'] for x in eligible);purchase=collections.Counter(x['purchase_status'] for x in results);limits=collections.Counter(x['purchase_limit_resolution'] for x in results);pc=collections.Counter(x['parent_status'] for x in parents)
summary=dict(INPUT_ROWS=len(inputs),INPUT_SHA256=e.INPUT_SHA,UNIQUE_MANAGERS=len({x['manager_name'] for x in results}),RESULT_COUNTS={**dict(counts),'OFFICIAL_CURRENT_POSITIVE':basis['OFFICIAL_CURRENT_POSITIVE'],'NO_CURRENT_RESTRICTION_PUBLISHED':basis['NO_CURRENT_RESTRICTION_PUBLISHED']},BY_TARGET=targets,PURCHASE_STATUS={k:purchase[k] for k in ['OPEN','LIMITED_OPEN','TEMPORARILY_SUSPENDED','CLOSED','UNRESOLVED']},PURCHASE_LIMIT={k:limits[k] for k in ['RESOLVED','UNRESOLVED']},PARENT_STATUS={k:pc[k] for k in ['ALL_SHARES_AVAILABLE','PARTIALLY_AVAILABLE','NO_CURRENTLY_AVAILABLE_SHARE','HAS_UNRESOLVED_SHARE']},TOTAL_SOURCE01_CONTRACTS=len(contracts),ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01=len(covered),ELIGIBLE_SHARES_NEED_NAV_SOURCE=len(eligible_codes-covered),NAV_NEXT_INPUT_ROWS=len(eligible),SOURCE02_BUSINESS_UNIVERSE_STATUS='PARTIAL' if counts['UNRESOLVED'] else 'CLOSED_CURRENT_DIRECT_SALES_SCOPE',SOURCE02_STATUS='NOT_PASS',NETWORK=network,CONSERVATION=dict(FINAL_ROWS=len(results),UNIQUE_CODES=len(by),DUPLICATES=len(results)-len(by),MISSING=len(set(x['share_code'] for x in inputs)-set(by)),EXTRA=len(set(by)-set(x['share_code'] for x in inputs))),INDEPENDENT_ACCURACY_REVIEW='PENDING_FRESH_REVIEW',NAV_ADAPTER='NOT_PERFORMED',FEES_CLOSURE='NOT_PERFORMED',SCHEDULER='NOT_PERFORMED',PRODUCTION_SOURCE_ADMISSION='NOT_PERFORMED',PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',NEXT_ACTION='RETURN_TO_OWNER_FOR_DIRECT_SALES_GAP_REVIEW' if counts['UNRESOLVED'] else 'RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE')
e.csv_write(P+'-results.csv',results)
for suffix,bucket in [('available','CURRENTLY_AVAILABLE'),('temporary-exclusion','TEMPORARY_CURRENT_EXCLUSION'),('ineligible','INELIGIBLE'),('unresolved','UNRESOLVED')]:e.csv_write(P+'-'+suffix+'.csv',buckets[bucket],list(results[0]))
e.csv_write(P+'-evidence.csv',[dict(item,share_code=code) for item in evidence for code in item['covered_share_codes']]);e.csv_write(P+'-parent-summary.csv',parents)
manager_summary=[]
for manager in sorted({x['manager_name'] for x in results}):
 rr=[x for x in results if x['manager_name']==manager];net=[x for x in requests if x['manager_name']==manager];c=collections.Counter(x['eligibility'] for x in rr)
 manager_summary.append(dict(manager_name=manager,share_count=len(rr),parent_codes=sorted({x['parent_code'] for x in rr}),**{k:c[k] for k in buckets},source_attempts=len(net),HTTP200_complete_nonchallenge=sum(x['HTTP_status']==200 and not failed(x) for x in net),failures=sum(failed(x) for x in net),current_check_cutoff=max(x['request_finished_at'] for x in net),exact_code_complete_paths=sum(x['eligibility']!='UNRESOLVED' for x in rr),request_ids=[x['request_id'] for x in net],remaining_gaps=list(dict.fromkeys(x['unresolved_reason'] for x in rr if x['unresolved_reason']))))
e.csv_write(P+'-manager-summary.csv',manager_summary)
eligible_fields=['parent_code','share_code','official_share_name','share_class','currency','target_index','manager','evidence_basis','purchase_status','purchase_limit_status','purchase_limit_amount','purchase_limit_currency','purchase_limit_scope','status_as_of','identity_evidence_ref','direct_sales_evidence_ref','purchase_status_evidence_ref','current_check_cutoff','checked_at']
e.csv_write(e.ELIG,[dict(x,manager=x['manager_name']) for x in eligible],eligible_fields)
old_nav={x['share_code']:x for x in oldmatrix['records'] if x['field_group']=='UNIT_NAV'};navnext=[]
for x in eligible:
 code=x['share_code'];contract=contracts.get(code);candidate=old_nav.get(code,{}).get('source_url_or_endpoint','NOT_FIXED')
 navnext.append(dict(parent_code=x['parent_code'],share_code=code,manager=x['manager_name'],currency=x['currency'],share_class=x['share_class'],existing_source01_contract='backend/pam/market/data/source01-v1.json#/funds/code='+code if contract else 'NO_EXACT_CONTRACT',existing_nav_source_url=contract['source_url'] if contract else '',candidate_nav_source=candidate,nav_source_gap='EXACT_EXISTING_SOURCE01_CONTRACT; not refreshed or changed by this phase' if contract else 'MISSING_EXACT_SOURCE01_CONTRACT; candidate date/currency/source-use/adapter/refresh/fail-safe unvalidated',phase_b_result_ref=P+'.json#/results/share_code='+code))
e.csv_write(e.NAV,navnext,['parent_code','share_code','manager','currency','share_class','existing_source01_contract','existing_nav_source_url','candidate_nav_source','nav_source_gap','phase_b_result_ref'])
# Only three business field groups change. Identity rows are an explicit R5 projection;
# all remaining original records are deep-copied exactly, including NAV/fees/index/FX.
business={'DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT'};identity={'SHARE_CLASS_CURRENCY'};protected=[copy.deepcopy(x) for x in oldmatrix['records'] if x['field_group'] not in business|identity];oldkeys={(x['share_code'],x['field_group']):x for x in oldmatrix['records']};matrix=list(protected)
for src in inputs:
 code=src['share_code'];row=by[code]
 for group in ['SHARE_CLASS_CURRENCY','DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT']:
  template=oldkeys.get((code,group)) or next(x for x in oldmatrix['records'] if x['parent_code']==src['parent_code'] and x['field_group']==group)
  m=copy.deepcopy(template);m.update(parent_code=src['parent_code'],share_code=code,manager=src['manager'],identity_parameters=dict(parent_primary_code=src['parent_code'],share_code=code,share_class=src['share_class'],currency=src['currency'],currency_form=src['currency_form']),adapter_contract_status='NOT_ADMITTED_BY_THIS_WORK_UNIT')
  if group in identity:
   m.update(source_role='INHERITED_R5_APPROVED_IDENTITY',source_host='LOCAL_HASH_BOUND_INPUT',source_url_or_endpoint=e.INPUT,http_method='NOT_PERFORMED_REUSED_R5',response_format='HASH_BOUND_CSV',parser_or_locator='share_code='+code,access_status='REUSED_APPROVED_R5_IDENTITY',validation_status='R5_APPROVED_OPERATIONAL_IDENTITY_NOT_ADAPTER_ADMISSION',evidence_ref=e.INPUT+' SHA256='+e.INPUT_SHA,field_value_or_scope={k:src[k] for k in ['share_class','currency','currency_form','current_share_identity_status']},notes='R5 approved identity projection only; no legal-only excluded form added and no identity re-research.')
  else:
   refs=row['direct_sales_evidence_refs'] if group=='DIRECT_SALES_ELIGIBILITY' else row['purchase_status_evidence_refs'] if group=='PURCHASE_STATUS' else row['purchase_limit_evidence_refs']
   manager_proofs=[ev[i] for i in refs if ev[i]['request_id'].startswith('B')];url=manager_proofs[0]['source_url'] if manager_proofs else row['current_source_urls'][-1]
   value={k:row[k] for k in (['eligibility','evidence_basis','direct_sales_qualified','unresolved_reason'] if group=='DIRECT_SALES_ELIGIBILITY' else ['purchase_status','effective_from','status_as_of','unresolved_reason'] if group=='PURCHASE_STATUS' else ['purchase_limit_status','purchase_limit_resolution','purchase_limit_amount','purchase_limit_currency','purchase_limit_scope','limit_effective_from','limit_status_as_of'])}
   unresolved=row['eligibility']=='UNRESOLVED' if group!='PURCHASE_LIMIT' else row['purchase_limit_resolution']=='UNRESOLVED'
   m.update(source_role='OFFICIAL_EXACT_SHARE_CURRENT_DIRECT_SALES_RESEARCH',source_host=urlsplit(url).hostname,source_url_or_endpoint=url,http_method='POST' if any(ev[i]['request_id']=='B0064' for i in refs) else 'GET',response_format='RETAINED_OFFICIAL_HTTP_OR_PRIOR_QUALIFICATION_WITH_CURRENT_CHECK',parser_or_locator='; '.join(ev[i]['locator'] for i in refs) or 'No exact current business field binding established',access_status='CURRENT_BOUNDED_CHECK_RECORDED',validation_status='UNRESOLVED_CURRENT_BUSINESS_FACT' if unresolved else 'CURRENT_RESEARCH_OBSERVATION_PENDING_ACCURACY_REVIEW',evidence_ref=P+'.json#/results/share_code='+code,evidence_ids=refs,field_value_or_scope=value,business_date_semantics=row['status_as_of_semantics'],current_check_cutoff=row['current_check_cutoff'],notes='Phase B research snapshot only. Ordinary purchase separate from DCA; exact code/class/currency/channel not borrowed. Production, terms, parser/refresh/fail-safe not admitted; SOURCE02 NOT_PASS.')
  matrix.append(m)
# Preserve non-direct gap contents. Add explicit annotations separating R5 identity
# resolution from remaining historical/adapter requirements rather than erasing them.
gaps=[]
for old in oldgaps:
 if old['field_group'] in business:continue
 g=copy.deepcopy(old);group=g['field_group'];g['phase_b_gap_status']='OPEN_INHERITED_NOT_REASSESSED';g['current_operational_identity_blocking']='NOT_REASSESSED'
 if group=='EXACT_SHARE_NAME':g.update(phase_b_gap_status='RESOLVED_FOR_OPERATIONAL_IDENTITY_BY_R5',current_operational_identity_blocking='NO',resolution_ref=e.INPUT+' SHA256='+e.INPUT_SHA)
 elif group in ['SHARE_VECTOR_COMPLETENESS','SHARE_CLASS_CURRENCY']:g.update(phase_b_gap_status='R5_OPERATIONAL_IDENTITY_RESOLVED_HISTORICAL_OR_ADAPTER_REMAINDER_RETAINED',current_operational_identity_blocking='NO',resolution_ref=e.INPUT+' SHA256='+e.INPUT_SHA)
 gaps.append(g)
for row in results:
 code=row['share_code']
 for group in sorted(business):
  unresolved=row['eligibility']=='UNRESOLVED' if group=='DIRECT_SALES_ELIGIBILITY' else row['purchase_status']=='UNRESOLVED' if group=='PURCHASE_STATUS' else row['purchase_limit_resolution']=='UNRESOLVED'
  if unresolved:
   reason=row['unresolved_reason'] or 'Positive current cap amount is proved, but current period/account/channel aggregation scope is not fully specified; no unlimited or inherited scope assertion.'
   gaps.append(dict(share_code=code,field_group=group,missing_requirement='Close exact current '+group+' fact',candidate_source='; '.join(row['current_source_urls']),reason_not_fixed=reason,next_validation_needed='Owner-authorized targeted public official evidence; preserve current uncertainty and do not use login/private App interfaces',phase_b_gap_status='OPEN_CURRENT_BUSINESS_FACT',current_operational_identity_blocking='NO'))
  gaps.append(dict(share_code=code,field_group=group,missing_requirement='Recurring parser/refresh/conflict/fail-safe and source-use validation before production admission',candidate_source='; '.join(row['current_source_urls']),reason_not_fixed='Research fact judgment does not implement or admit production source/adapter',next_validation_needed='Separate authorized production/NAV/source-use work with independent validation; SOURCE02 remains NOT_PASS',phase_b_gap_status='OPEN_PRODUCTION_VALIDATION_OUT_OF_PHASE_B',current_operational_identity_blocking='NO'))
for code in set(by)-{x['share_code'] for x in oldmatrix['records']}:
 for group in ['UNIT_NAV','CUMULATIVE_NAV','NAV_DISCLOSURE_RULE','SUBSCRIPTION_FEE','PURCHASE_FEE','REDEMPTION_FEE','SALES_SERVICE_FEE','INDEX_REFERENCE','FX_REFERENCE']:
  gaps.append(dict(share_code=code,field_group=group,missing_requirement='New R5 exact identity lacks an inherited same-field source matrix row; source/adapter validation not performed',candidate_source='NOT_FIXED_THIS_PHASE',reason_not_fixed='Outside current direct-sales scope; no new NAV/fee/index/FX evidence asserted',next_validation_needed='Separate authorized exact source closure if appropriate; preserve Phase B eligibility filter',phase_b_gap_status='OPEN_NEW_R5_CODE_NON_SALES_SOURCE_GAP',current_operational_identity_blocking='NO'))
matrix_summary=dict(phase_b_summary=summary,matrix_rows=len(matrix),protected_original_records_unchanged=len(protected),protected_field_group_counts=dict(collections.Counter(x['field_group'] for x in protected)),r5_identity_projection_rows=len(inputs),updated_business_groups=sorted(business),protected_scope='Other14 original field groups remain exactly the old78 records; no new015518 NAV/fee/index/FX channel is asserted. Its missing non-sales rows are explicit gaps.',gap_rows=len(gaps),SOURCE02_STATUS='NOT_PASS')
e.write(e.MATRIX+'-R2.json',dict(summary=matrix_summary,records=matrix,source_role_policy=copy.deepcopy(oldmatrix['source_role_policy']),r5_sha=e.R5_SHA,input_sha256=e.INPUT_SHA,protected_records_canonical_sha256=e.canonical(protected)))
e.csv_write(e.MATRIX+'-R2.csv',matrix);e.csv_write(e.GAPS+'-R2.csv',gaps)
matrixmd='# Source Matrix R2（Phase B）\n\n只更新DIRECT_SALES_ELIGIBILITY、PURCHASE_STATUS、PURCHASE_LIMIT；SHARE_CLASS_CURRENCY只投影R5批准身份。其余14组原78行数据逐项原样保留，非本轮新验证。新015518非销售来源行未捏造，缺失列入gaps。\n\n```json\n'+json.dumps(matrix_summary,ensure_ascii=False,indent=2)+'\n```\n\n旧identity gap文字原样保全并另注R5当前运营身份已闭合；历史/adapter余项仍保留。NAV、费率、index、FX、来源使用条款和生产验证没有升级。SOURCE02_STATUS=NOT_PASS。\n'
(D/(e.MATRIX+'-R2.md')).write_text(matrixmd,encoding='utf-8',newline='\r\n')
candidate=dict(work_unit=P,source_main_sha=e.MAIN,r5_sha=e.R5_SHA,input_path=e.INPUT,input_sha256=e.INPUT_SHA,summary=summary,results=results,evidence_registry=evidence,parent_summary=parents,manager_summary=manager_summary,network=network,source01_join=dict(source01_path='backend/pam/market/data/source01-v1.json',source01_sha256=e.sha(e.ROOT/'backend/pam/market/data/source01-v1.json'),total_contracts=len(contracts),eligible_codes=sorted(eligible_codes),covered_eligible_codes=sorted(covered),eligible_needing_nav_source=sorted(eligible_codes-covered)),limits_semantics='RESOLVED includes explicitly non-applicable while fully suspended or ineligible in the assessed direct channel. Five positive caps remain scope-partial rather than guessing account/period scope. No numeric zero or unlimited amount is invented.',parent_status_semantics='Exclusive parent_status gives HAS_UNRESOLVED_SHARE priority, then all/partial/no available; availability_pattern is also saved.',source_matrix_reconciliation=dict(protected_original_records=len(protected),protected_canonical_sha256=e.canonical(protected),new_identity_vs_original_matrix=sorted(set(by)-{x['share_code'] for x in oldmatrix['records']}),non_direct_gap_original_fields_preserved=True),scope='Current official own-manager sales for mainland personal ordinary new subscriptions only. Fixed R5 operational input; legal-only forms excluded. No NAV adapter, fee closure, scheduler, source production admission or SOURCE02 PASS.',review_gate='Frozen research candidate; formal independent accuracy verdict and owner-return appended after review, without rewriting this input.')
e.write(P+'.json',candidate)
md=['# Phase B 当前管理人直销核验候选（待Fresh Review）','','输入严格等于R5批准79条；按17manager当前来源逐码判断。当前状态不使用旧可购结果、历史NAV日或通用购买按钮。','','```json',json.dumps(summary,ensure_ascii=False,indent=2),'```','','|Target|可购|暂停|资格不符|未决|','|---|---:|---:|---:|---:|']
for target,c in targets.items():md.append('|'+target+'|'+'|'.join(str(c[k]) for k in ['AVAILABLE','TEMPORARY','INELIGIBLE','UNRESOLVED'])+'|')
md+=['','7条候选可购：南方016452/016453各10元、021000为200元；华安040046/014978单日单账户各5元；大成000834/008971按当前A/C各100元横幅。南方当前表及大成横幅没有完整标明period/account聚合，限额scope如实记PARTIAL，不从旧公告补写。','华夏6条、博时10条、招商2条、汇添富5条候选暂停。招商10/14新暂停覆盖9月旧10元限额；汇添富当前原始暂停表逐列覆盖五代码，恢复另行公告。','华安040047/040048当前USD产品绑定+现行招募明确直销不向个人开通外币/美元现钞，候选INELIGIBLE；份额身份仍active，不新增termination。易方达较窄的“直销中心暂不开通个人外币”不推广为全部自有渠道永久资格失败，仍未决。','其余47条未决保留明确原因，包括技术阻断、空code echo、只有disabled旗标而资格/状态语义未闭合、只有身份/NAV目录或模板。NO_CURRENT_RESTRICTION_PUBLISHED使用0次；无关键词未命中或技术失败推出可购/不存在。','只有CURRENTLY_AVAILABLE进入eligible与NAV-next清单；SOURCE01的6条合同仅离线exact-code join。旧3/75未沿用。SOURCE02仍NOT_PASS，生产/NAV/fee/index/FX adapter及scheduler未实施。','新source matrix R2只变3销售组并投影R5身份；其余原14组数据原样保留。gaps保留旧NAV/fee/index/FX/adapter/terms余项，身份旧缺口明确标R5当前运营已闭合。','','## Manager coverage','','|管理人|输入|可购|暂停|不符|未决|','|---|---:|---:|---:|---:|---:|']
for x in manager_summary:md.append('|'+x['manager_name']+'|'+'|'.join(str(x[k]) for k in ['share_count','CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED'])+'|')
md+=['','全部官方观测仅代表实际checked_at/current_check_cutoff范围。无金融登录、账户token/cookie、私有App接口、CAPTCHA绕过或第三方决策来源；SEARCH=0。网络SUCCESS只表示HTTP200完整且非WAF，不代表业务绑定成功。','']
(D/(P+'.md')).write_text('\n'.join(md),encoding='utf-8',newline='\r\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
