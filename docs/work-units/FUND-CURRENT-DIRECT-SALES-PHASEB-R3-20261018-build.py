"""Offline R3 rebuild from all 79 R2 decisions; no network or production writes."""
import collections, copy, importlib.util, json, re, unicodedata
from pathlib import Path
from urllib.parse import urlsplit
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018'
s=importlib.util.spec_from_file_location('r3_common_build',D/(P+'-common.py'));c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
def norm(t):return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
def main():
    base=c.read(P+'-baseline.json');old=c.read(c.R2+'.json')['results'];rows=copy.deepcopy(old);by={r['share_code']:r for r in rows}
    log=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf8').splitlines()]
    audit=c.read(P+'-path-audit.json');a_by={x['manager']:x for x in audit};rec=c.old_records()
    for r in log:rec[r['request_id']]=dict(r,url=r['URL'])
    ev=c.rows(c.R2+'-evidence.csv');new=[]
    def proof(rid,pattern,codes,claim,kind,after=100,raw=False):
        r=rec[rid];assert c.valid_raw(r),rid
        content=(D/r['raw_path']).read_bytes().decode('utf8',errors='replace') if raw else (D/r['text_path']).read_text('utf8')
        text=norm(content);match=re.search(pattern,text,re.I);assert match,(rid,pattern)
        eid=f'R3E{len(new)+1:04d}'
        e=dict(evidence_id=eid,manager_name=by[codes[0]]['manager_name'],share_codes=codes,request_id=rid,source_url=r['url'],retrieved_at=r['request_start'],HTTP_status=r['HTTP_status'],body_sha256=r['body_sha256'],raw_path=r['raw_path'],text_path=r['text_path'],text_sha256=c.sha(D/r['text_path']),locator='NFKC/whitespace-only regex: '+pattern,observed_status=claim,effective_date='2025-01-07_HISTORICAL_ONLY' if rid=='D0011' else 'NOT_A_CURRENT_TRANSACTION_STATUS_CLAIM',quote=text[match.start():match.end()+after],quote_matching='NFKC and whitespace removal only; raw bytes unchanged',quote_match_source='RAW_RESPONSE_HTML' if raw else 'SAVED_EXTRACTED_TEXT',covered_share_codes=codes,evidence_kind=kind,provenance='R3_OFFICIAL_CAPTURE' if rid.startswith('D') else 'REUSED_OFFICIAL_RAW')
        new.append(e);return eid
    gt=['017028','017030']
    gt_table=proof('D0011',r'下属分级基金的交易代码017028017030',gt,'Historical exact A/C own-direct1000CNY grant; not current ordinary-purchase permission','HISTORICAL_EXACT_MANAGER_DIRECT_GRANT',90)
    gt_scope=proof('D0011',r'本基金直销渠道单日每个基金账户',gt,'Historical daily direct account cap pools different classes; retail qualification/current applicability not inferred from this notice alone','HISTORICAL_DIRECT_SCOPE',170)
    wj={}
    for code in ['019441','019442']:
        wj[code]=proof('D0010',r'fundcode='+code+r'&(?:amp;)?balance=1000"', [code],'Exact-code public own-direct action link exists; generic申购 action and curStatus do not prove active subscription state or a1000 cap','EXACT_CODE_ACTION_LINK_DIAGNOSTIC_NOT_POSITIVE_STATUS',60,raw=True)
    nf=c.read(P+'-baseline.json')['targeted_limit_scope']
    nf_dir=proof('D0014',r'南方基金开放式基金电子直销交易业务规则2026-07-16',nf,'Official static rules directory is reachable; listing title does not supply a cross-channel pooling rule','SCOPE_DIRECTORY_ONLY_NOT_POOLING_PROOF',220)
    wj_dir=proof('D0015',r'2026-10-16',['019441','019442'],'General official announcement directory page2 is reachable; its contents are not a complete exact-fund latest restriction search','GENERAL_DIRECTORY_NOT_ABSENCE_PROOF',160)
    for e in new:
        for code in e['share_codes']:ev.append(dict(e,share_code=code))
    target_set=set(base['targeted_unresolved']+base['targeted_limit_scope'])
    for r in rows:
        code=r['share_code']
        if code not in target_set:continue
        mr=[x for x in log if x['manager_name']==r['manager_name']];a=a_by[r['manager_name']]
        r.update(r3_update='TARGETED_REMAINS_UNRESOLVED' if code in base['targeted_unresolved'] else 'LIMIT_SCOPE_ONLY_ELIGIBILITY_INHERITED',r3_checked_at=max(x['finished_at'] for x in mr),r3_request_ids=[x['request_id'] for x in mr],r3_path_audit_ref=P+'-path-audit.json#/manager='+r['manager_name'])
        r['checked_at']=r['r3_checked_at'];r['current_check_cutoff']=r['r3_checked_at']
        r['current_check_request_ids']=list(dict.fromkeys(r.get('current_check_request_ids',[])+r['r3_request_ids']))
        r['current_source_urls']=list(dict.fromkeys(r.get('current_source_urls',[])+[x['URL'] for x in mr]))
        if code in base['targeted_unresolved']:
            r['r3_primary_reason_before']=base['input_reason_alias'].get(r['primary_unresolved_reason'],r['primary_unresolved_reason'])
            r['official_access_paths_exhausted']=a['official_access_paths_exhausted']
            if a['official_access_paths_exhausted']:
                r['primary_unresolved_reason']='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED'
                r['unresolved_reason']='Bounded primary plus two alternate source paths evaluated; current ordinary subscription source remains technically inaccessible. '+ '; '.join(x['request_id']+':'+(x.get('error') or 'HTTP'+str(x['HTTP_status'])) for x in mr)+'. Accessible identity/legal materials do not repair current state. Access failure is not a business-negative fact.'
            else:
                r['primary_unresolved_reason']=r['r3_primary_reason_before']
            if code in gt:
                r['r3_historical_exact_manager_direct_positive_found']=True
                r['r3_historical_direct_evidence_refs']=[gt_table,gt_scope]
                r['diagnostic_evidence_refs']=list(dict.fromkeys(r.get('diagnostic_evidence_refs',[])+[gt_table,gt_scope]))
                r['unresolved_reason']='R3 exact017028/017030 historical own-direct1000CNY notice found (2025-01-07). The notice does not explicitly bind mainland-personal direct scope, and a successful complete current ordinary-subscription/notice check is not established; retained disabled/declare flags are not promoted to suspension. Current qualification remains unclosed; no absence-rule or historical-cap promotion.'
            elif code=='160213':
                r['unresolved_reason']='Retained unified manager catalog lists160213 with forInstitution=false and buyDisabled=true; neither boolean is treated as an explicit mainland-personal direct grant/current suspension. Exact public own-direct alternative D0012 fails public-DNS preflight. No sibling017028/017030 qualification or1000 limit borrowed.'
            elif code in wj:
                r['diagnostic_evidence_refs']=list(dict.fromkeys(r.get('diagnostic_evidence_refs',[])+[wj[code],wj_dir]))
                r['unresolved_reason']='R3 unified official product table binds exact'+code+' to a manager-own direct action URL. It publishes no explicit open/suspended ordinary-subscription state for that code; action label申购, balance=1000 and curStatus=0 are not status/limit semantics. Generic directory page2 is not an exhaustive exact-fund later-notice check. No business classification inferred.'
        else:
            # Amount, eligibility and all source business dates are inherited, not refreshed by a directory fetch.
            agg=r['aggregation_scope'];r.update(period_scope=agg['period'],account_scope=agg['account'],channel_scope=agg['channels'],aggregation_scope=copy.deepcopy(agg),r3_scope_directory_evidence_refs=[nf_dir],r3_scope_conclusion='PARTIAL: exact active notices establish account/day/class/transaction aggregation; no explicit direct+distribution pooling rule was obtained within bounded paths. Eligibility remains CURRENTLY_AVAILABLE.')
    c.csv_write(P+'-evidence.csv',ev)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    c.csv_write(P+'-results.csv',rows,fields)
    statuses={'available':'CURRENTLY_AVAILABLE','temporary-exclusion':'TEMPORARY_CURRENT_EXCLUSION','ineligible':'INELIGIBLE','unresolved':'UNRESOLVED'}
    subsets={k:[r for r in rows if r['eligibility']==v] for k,v in statuses.items()}
    for n,rr in subsets.items():c.csv_write(P+'-'+n+'.csv',rr,fields)
    scope_fields=['share_code','manager_name','eligibility','purchase_limit_amount','purchase_limit_currency','limit_scope_type','aggregation_scope','period_scope','account_scope','channel_scope','execution_constraint','purchase_limit_resolution','limit_effective_from','limit_status_as_of','purchase_limit_evidence_refs','r3_scope_directory_evidence_refs']
    scope=[{k:by[code].get(k) for k in scope_fields} for code in nf]
    for r in scope:r.update(effective_from=r['limit_effective_from'],status_as_of=r['limit_status_as_of'])
    c.csv_write(P+'-limit-scope.csv',scope)
    eligible='FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-R3.csv';navname='FUND-NAV-SOURCE-NEXT-INPUT-20261018-R3.csv'
    c.csv_write(eligible,subsets['available'],fields)
    registry=ROOT_REGISTRY=c.ROOT/'backend/pam/market/data/source01-v1.json';src=json.loads(registry.read_text('utf8'));contracts={x['code']:x for x in src['funds']};assert len(contracts)==6
    nav=[]
    for r in subsets['available']:
        x=contracts.get(r['share_code']);nav.append(dict(parent_code=r['parent_code'],share_code=r['share_code'],manager=r['manager_name'],currency=r['currency'],share_class=r['share_class'],eligibility=r['eligibility'],existing_source01_contract='EXACT_CODE_COVERED' if x else 'NO_EXACT_CONTRACT',existing_nav_source_url=x['source_url'] if x else '',candidate_nav_source='',nav_source_gap='EXISTING_EXACT_SOURCE01_CONTRACT' if x else 'MISSING_EXACT_SOURCE01_CONTRACT; adapter/refresh/fail-safe/source-admission not performed',phase_b_r3_result_ref=P+'.json#/results/share_code='+r['share_code']))
    c.csv_write(navname,nav)
    manager_csv=[]
    for a in audit:
        rs=[r for r in rows if r['manager_name']==a['manager']];manager_csv.append(dict(manager=a['manager'],unresolved_share_count_before=a['unresolved_share_count'],share_codes=a['share_codes'],limit_scope_share_codes=a['limit_scope_share_codes'],primary_failure_reason_before=a['primary_failure_reason'],primary_path_count=1,alternate_path_count=2,path_details=a['paths'],new_request_ids=a['new_request_ids'],OFFICIAL_ACCESS_PATHS_EXHAUSTED=a['official_access_paths_exhausted'],final_counts=dict(collections.Counter(r['eligibility'] for r in rs)),remaining_reason_counts=dict(collections.Counter(r['primary_unresolved_reason'] for r in rs if r['eligibility']=='UNRESOLVED')),remaining_gap=a['remaining_gap'],stop_rule=a['stop_rule']))
    c.csv_write(P+'-manager-gap-closure.csv',manager_csv)
    # Matrix: only the three authorized business groups may differ.
    matrix=c.read('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.json');protected=copy.deepcopy([x for x in matrix['records'] if x['field_group'] not in c.ALLOWED_GROUPS]);ev_by={x['evidence_id']:x for x in ev}
    for m in matrix['records']:
        group=m['field_group']
        if group not in c.ALLOWED_GROUPS:continue
        r=by[m['share_code']]
        refkey={'DIRECT_SALES_ELIGIBILITY':'direct_sales_evidence_refs','PURCHASE_STATUS':'purchase_status_evidence_refs','PURCHASE_LIMIT':'purchase_limit_evidence_refs'}[group]
        refs=r.get(refkey,[]);refs=refs if isinstance(refs,list) else [refs]
        urls=list(dict.fromkeys(ev_by[x]['source_url'] for x in refs if x in ev_by))
        source_urls=urls or r.get('current_source_urls',[])
        source_requests=[rec[ev_by[x]['request_id']] for x in refs if x in ev_by]
        methods=sorted({x.get('method','UNKNOWN_RETAINED_METADATA') if x.get('method','UNKNOWN_RETAINED_METADATA') in ['GET','POST'] else 'UNKNOWN_RETAINED_METADATA' for x in source_requests}) or ['UNVERIFIED_CANDIDATE_GET']
        resolved=r['eligibility']!='UNRESOLVED'
        value=({k:r.get(k) for k in ['direct_sales_qualified','mainland_personal_eligible','manager_own_direct_eligible','eligibility','primary_unresolved_reason']} if group=='DIRECT_SALES_ELIGIBILITY' else {k:r.get(k) for k in ['purchase_status','eligibility','evidence_basis','effective_from','status_as_of','primary_unresolved_reason']} if group=='PURCHASE_STATUS' else {k:r.get(k) for k in ['purchase_limit_amount','purchase_limit_currency','purchase_limit_scope','purchase_limit_resolution','limit_effective_from','limit_status_as_of']})
        m.update(source_url_or_endpoint=' | '.join(source_urls),source_host=' | '.join(sorted({urlsplit(u).hostname or '' for u in source_urls})),http_method=' | '.join(methods),http_method_basis='Actual retained/captured source request methods by evidence IDs; missing historical HTTP metadata stays UNKNOWN; mixed methods are not one executable adapter contract.',response_format='REUSED_OR_CAPTURED_OFFICIAL_RAW; RESEARCH_ONLY',parser_or_locator='Evidence IDs bind exact code/class/currency/channel; see claim-level locator' if refs else 'Exact current business fact remains unclosed',business_date_semantics='Official effective/status dates in field_value_or_scope; retrieval date never substituted',fallback_validation_status='BUSINESS_RESEARCH_EVIDENCE_LINKED' if resolved else 'UNRESOLVED_SOURCE_CHANNEL',access_status='R3_TARGETED_BOUNDED_PATHS_EVALUATED' if r['share_code'] in target_set else 'R2_TERMINAL_EVIDENCE_REUSED_NO_R3_NETWORK',validation_status='PARTIAL_EXECUTION_SCOPE' if group=='PURCHASE_LIMIT' and r.get('purchase_limit_resolution')=='LIMIT_SCOPE_PARTIAL' else 'BUSINESS_RESEARCH_TERMINAL' if resolved else 'UNRESOLVED_CURRENT_BUSINESS_FACT',evidence_ref=P+'.json#/results/share_code='+r['share_code'],field_value_or_scope=value,evidence_ids=refs,current_check_cutoff=r['current_check_cutoff'],notes='R3 research snapshot only. Ordinary purchase separate from DCA; no sibling currency/channel borrowing. Runtime/terms/parser/fail-safe not admitted; SOURCE02 NOT_PASS.')
    assert [x for x in matrix['records'] if x['field_group'] not in c.ALLOWED_GROUPS]==protected
    matrix.update(summary=dict(revision='R3',rows=len(matrix['records']),updated_field_groups=sorted(c.ALLOWED_GROUPS),protected_records=len(protected),SOURCE02_STATUS='NOT_PASS'),protected_records_canonical_sha256=c.canonical(protected),r3_result_ref=P+'.json',r3_input_sha256=base['input_sha256'])
    c.write(c.M+'.json',matrix)
    oldcsv=c.rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.csv');lookup={(x['share_code'],x['field_group']):x for x in matrix['records']};outcsv=[]
    for x in oldcsv:
        outcsv.append({k:lookup[(x['share_code'],x['field_group'])].get(k,'') for k in x} if x['field_group'] in c.ALLOWED_GROUPS else x)
    c.csv_write(c.M+'.csv',outcsv,list(oldcsv[0]))
    oldgaps=c.rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261017-R2.csv');gaps=[copy.deepcopy(x) for x in oldgaps if x['field_group'] not in c.ALLOWED_GROUPS]
    for r in rows:
        for group in sorted(c.ALLOWED_GROUPS):
            closed=r['eligibility']!='UNRESOLVED';partial=group=='PURCHASE_LIMIT' and r.get('purchase_limit_resolution')=='LIMIT_SCOPE_PARTIAL'
            gaps.append(dict(share_code=r['share_code'],field_group=group,missing_requirement='Explicit cross-channel aggregation scope' if partial else '' if closed else 'Close exact current '+group+' fact',candidate_source=' | '.join(r.get('current_source_urls',[])),reason_not_fixed='Cross-channel pooling not explicitly established' if partial else '' if closed else r['unresolved_reason'],next_validation_needed='Owner decision on remaining access/nontechnical evidence gaps; no automatic R4' if not closed else 'Retain execution constraint' if partial else 'No business research gap; production source admission remains separate',phase_b_gap_status='PARTIAL_LIMIT_SCOPE' if partial else 'CLOSED_CURRENT_BUSINESS_RESEARCH' if closed else r['primary_unresolved_reason'],current_operational_identity_blocking='NO',resolution_ref=P+'.json#/results/share_code='+r['share_code']))
    c.csv_write(c.G+'.csv',gaps,list(oldgaps[0]))
    (D/(c.M+'.md')).write_text('R3 source matrix revises only DIRECT_SALES_ELIGIBILITY, PURCHASE_STATUS and PURCHASE_LIMIT from the final79 rows. All '+str(len(protected))+' other records (including SHARE_CLASS_CURRENCY, NAV, all fees, index and FX) are identical to the R2 source matrix. Gap rows outside these three groups are preserved, including their original fields and order. This is research evidence routing, not source admission; SOURCE02 remains NOT_PASS.\n',encoding='utf8')
    reason_enums=['CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED','DIRECT_SALES_ELIGIBILITY_NOT_PROVEN','STATUS_BINDING_INSUFFICIENT','OFFICIAL_SOURCE_CONFLICT','OTHER']
    reasons={k:dict(share_count=len(rr:=[r for r in subsets['unresolved'] if r['primary_unresolved_reason']==k]),manager_count=len({r['manager_name'] for r in rr}),share_codes=[r['share_code'] for r in rr]) for k in reason_enums}
    reused_ids=set(c.read(P+'-reused-evidence.json'))|{x['request_id'] for x in ev if not x['request_id'].startswith('D')}
    reused_hashes={rec[i]['body_sha256'] for i in reused_ids if i in rec and c.valid_raw(rec[i])}
    counts={status:sum(r['eligibility']==status for r in rows) for status in statuses.values()}
    failures=sum(r['outcome']!='HTTP_OK_REQUIRES_SEMANTIC_REVIEW' and not r['redirect'] for r in log);redirects=sum(bool(r['redirect']) for r in log)
    network=dict(NETWORK_REQUESTS=len(log),SUCCESS=len(log)-failures-redirects,FAILURES=failures,REDIRECTS=redirects,RETRIES=sum(r['retry_count'] for r in log),SEARCH_LOCATOR_QUERIES=c.read(P+'-search-locators.json')['query_count'],THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',RAW_EVIDENCE_REUSED=len(reused_hashes),NEW_RAW_EVIDENCE=len({r['body_sha256'] for r in log if r.get('raw_path')}),NEW_RAW_RESPONSE_COUNT=sum(bool(r.get('raw_path')) for r in log),DUPLICATE_RAW_DOWNLOADS=sum(bool(r.get('duplicate_prior_valid_url_body')) for r in log),raw_reuse_definition='Distinct complete valid old raw hashes actually referenced by inherited/new evidence or targeted path/authenticity audit; cache-only entries excluded',new_raw_definition='Distinct complete new response bodies, including retained technical response bodies; HTTP success counted separately')
    review=c.read(P+'-accuracy-review.json') if (D/(P+'-accuracy-review.json')).exists() else {'status':'PENDING_FRESH_REVIEW'}
    next_action='RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE' if not subsets['unresolved'] else 'RETURN_TO_OWNER_FOR_RESIDUAL_ACCESS_GAP_POLICY_DECISION' if all(r['primary_unresolved_reason']==reason_enums[0] for r in subsets['unresolved']) else 'RETURN_TO_OWNER_WITH_SPECIFIC_NONTECHNICAL_EVIDENCE_GAPS'
    artifacts=[P+x for x in ['-results.csv','-available.csv','-temporary-exclusion.csv','-ineligible.csv','-unresolved.csv','-limit-scope.csv','-evidence.csv','-manager-gap-closure.csv','-request-manifest.jsonl','.json','.md','-accuracy-review.json','-accuracy-review.md','-sha256.json']]+[eligible,navname,c.M+'.json',c.M+'.csv',c.M+'.md',c.G+'.csv']
    summary=dict(RESULT='FUND_CURRENT_DIRECT_SALES_PHASEB_R3_COMPLETE' if review['status']=='PASS' else 'RESEARCH_BUILT_PENDING_FRESH_REVIEW',CURRENT_MAIN_SHA=c.MAIN,MAIN_DRIFT_CLASSIFICATION=base['main_drift_classification'],SOURCE_PHASEB_R2_SHA=c.R2_SHA,INPUT_ROWS=len(rows),TARGETED=dict(UNRESOLVED=len(base['targeted_unresolved']),LIMIT_SCOPE_PARTIAL=len(nf)),R3_INPUT_REASON_COUNTS=base['input_reason_counts'],FINAL={**counts,'OFFICIAL_CURRENT_POSITIVE':sum(r['eligibility']=='CURRENTLY_AVAILABLE' and r['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE' for r in rows),'NO_CURRENT_RESTRICTION_PUBLISHED':sum(r['eligibility']=='CURRENTLY_AVAILABLE' and r['evidence_basis']=='NO_CURRENT_RESTRICTION_PUBLISHED' for r in rows)},BY_TARGET={t:{status:sum(r['eligibility']==status for r in rows if r['target_index']==t) for status in statuses.values()} for t in ['SP500','NASDAQ100']},UNRESOLVED_FINAL_REASON_COUNTS=reasons,LIMIT_SCOPE=dict(scope='THREE_R3_NF_TARGETS_ONLY',FULLY_RESOLVED=0,PARTIAL=len(nf),UNRESOLVED=0),ALL_AVAILABLE_LIMIT_SCOPE_COUNTS=dict(collections.Counter(r['purchase_limit_resolution'] for r in subsets['available'])),CURRENT_ELIGIBLE_EXACT_SHARES=len(nav),TOTAL_SOURCE01_CONTRACTS=len(contracts),ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01=sum(r['share_code'] in contracts for r in subsets['available']),ELIGIBLE_SHARES_NEED_NAV_SOURCE=sum(r['share_code'] not in contracts for r in subsets['available']),NAV_NEXT_INPUT_ROWS=len(nav),NETWORK=network,SOURCE02_BUSINESS_UNIVERSE_STATUS='PARTIAL' if subsets['unresolved'] else 'CLOSED_CURRENT_DIRECT_SALES_SCOPE',SOURCE02_STATUS='NOT_PASS',CONSERVATION=dict(ROWS=len(rows),UNIQUE_CODES=len(by),DUPLICATES=len(rows)-len(by),MISSING=len({r['share_code'] for r in old}-set(by)),EXTRA=len(set(by)-{r['share_code'] for r in old})),INDEPENDENT_ACCURACY_REVIEW=review['status'],BRANCH=c.BRANCH,PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',NEXT_ACTION=next_action,ARTIFACTS=artifacts,SHA256_MANIFEST=P+'-sha256.json')
    blockers=[dict(manager=a['manager'],codes=a['share_codes'],gap=a['remaining_gap'],paths_exhausted=a['official_access_paths_exhausted']) for a in audit if a['share_codes']]
    c.write(P+'.json',dict(summary=summary,results=rows,source01_join=dict(path=registry.relative_to(c.ROOT).as_posix(),sha256=c.sha(registry),covered_codes=[r['share_code'] for r in subsets['available'] if r['share_code'] in contracts],needs_nav_codes=[r['share_code'] for r in subsets['available'] if r['share_code'] not in contracts]),business_blockers=blockers,raw_evidence_reused_request_ids=sorted(reused_ids),scope_boundary='29 unresolved + NF3 limit scope; remaining47 rows exactly inherited. No new terminal classification from failure, stale notice, action button or absence.',source_matrix_protection=dict(protected_record_count=len(protected),protected_records_canonical_sha256=c.canonical(protected),protected_gap_rows=len([x for x in oldgaps if x['field_group'] not in c.ALLOWED_GROUPS])),process_limitations=['Huatai alternate static PDF is a reused manager-authored official regulatory filing, not an accessible manager current trading source. Bounded URL discovery found no manager-CDN URL; the alternate apex portal also fails public DNS.','NF general rules listing points to further documents; no explicit pooling rule was obtained within the fixed three selected URL paths. Listing titles are not substantive rule evidence.','WJ generic current directory page2 is not an exhaustive targeted latest-notice check. No absence inference was made.']))
    report='# FUND CURRENT DIRECT SALES — PHASE B R3 FINAL GAP CLOSURE\n\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n\n'
    report+='本轮完成有界补证流程，不代表29条业务缺口已闭合。最终可购20、暂时排除28、不适格2、未决29。S&P500已确认可购4条，仍有9条未决；不可写成“没有可购S&P500”。\n\n'
    report+='24条访问缺口在每家一个主路径加两个替代路径后停止，改为ACCESS_FAILURE_EXHAUSTED。华泰替代静态材料为复用的管理人监管披露PDF，不能替代当前交易状态；管理人CDN路径未在有界发现中找到，apex官网仍DNS失败。其余技术失败均不产生暂停、不适格或关闭的业务结论。\n\n'
    report+='国泰新公告明确017028/017030历史直销1000元，但没有明确个人直销适用文字，也没有本轮完整当前普通申购/公告检查；160213不能借用这份公告。保留3条资格缺口及未决，不把旧1000元带入当前结果。万家两个精确代码的申购动作链接不等于明确开放状态，balance=1000也不是限额；2条状态绑定仍未决。\n\n'
    report+='南方3条仅做范围补证，继续AVAILABLE及10/10/200CNY；单账户、单日、类别分别计算及申购/定投/转入合计来自R2确证，跨直销与代销累计仍PARTIAL。目录页可访问但其链接标题不能证明聚合规则。LIMIT_SCOPE统计仅指这3条；全部20条可购份额的范围状态另行列示。\n\n'
    report+='R3来源矩阵从最终79行重建三个业务组；1171条其他组记录及所有非业务gap原字段与顺序保持。SOURCE02始终NOT_PASS；未开发NAV adapter，未修改SOURCE01、R5、运行时或投资框架。\n\n'
    report+='Owner需决定24条残余访问缺口的处理方式，并取得国泰017028/017030/160213明确大陆个人自身直销资格和当前状态、万家019441/019442精确普通申购状态、南方3条跨销售渠道累计规则。不得自动开始R4。\n'
    (D/(P+'.md')).write_bytes(report.replace('\n','\r\n').encode('utf8'))
    print(json.dumps({k:summary[k] for k in ['RESULT','FINAL','LIMIT_SCOPE','NETWORK','NEXT_ACTION']},ensure_ascii=False))
if __name__=='__main__':main()
