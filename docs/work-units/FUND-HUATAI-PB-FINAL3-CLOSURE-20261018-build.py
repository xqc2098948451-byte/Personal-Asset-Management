"""Offline research revision. Only the three SOURCE unresolved shares can change."""
import copy,csv,hashlib,io,json,pathlib,re,subprocess
D=pathlib.Path(__file__).resolve().parent
ROOT=D.parent.parent
P='FUND-HUATAI-PB-FINAL3-CLOSURE-20261018'
E=D/'evidence'/P
SOURCE='093a7ddd13914f15b86154771f6e23223d139495'
BASE='FUND-CURRENT-DIRECT-SALES-NASDAQ100-FINAL10-CLOSURE-20261018-results.csv'
FULL='FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
ELIGIBLE='FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv'
NAV='FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv'
MATRIX='FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-CLOSED'
GAPS='FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-CLOSED.csv'
BGAPS='FUND-CURRENT-DIRECT-SALES-BUSINESS-GAPS-20261018-CLOSED.csv'
FREEZE='FUND-CURRENT-DIRECT-SALES-BUSINESS-FREEZE-20261018'
OLD='FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018'
OLDMATRIX='FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-FINAL10-OWNER-CLOSURE.csv'
OLDGAPS='FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-FINAL10-OWNER-CLOSURE.csv'
NOTICE='https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf'
LEGAL='https://www.huatai-pb.com/upload/pdf/1791544200281-796-1l38lx6bdbgkr.pdf'
GROUPS=('DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT')
STATES=('CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def js(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def read(name):return json.loads((D/name).read_text('utf-8-sig'))
def write(name,x):(D/name).write_bytes((json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def rows(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def csvwrite(name,data,fields=None):
    fields=fields or list(dict.fromkeys(k for row in data for k in row))
    with (D/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in data:w.writerow({k:js(v) if isinstance(v,(dict,list)) else v for k,v in row.items()})
def counts(rs):return {x:sum(r['eligibility']==x for r in rs) for x in STATES}

def build():
    blob=git('show',SOURCE+':docs/work-units/'+BASE)
    assert blob==(D/BASE).read_bytes()
    original=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'),newline='')))
    selected={r['share_code']:r for r in original if r['eligibility']=='UNRESOLVED'}
    assert len(original)==len({r['share_code'] for r in original})==79
    assert set(selected)=={r['share_code'] for r in rows(P+'-input.csv')} and len(selected)==3
    assert all(r['direct_sales_eligibility']=='PROVEN' for r in selected.values())
    text=(E/'HT-current-limit-20260922.txt').read_text('utf-8-sig')
    codes=re.search(r'下属分级基金的交易代码\s+((?:\d{6}\s*){3})',text).group(1).split()
    oldcap,cap=map(int,re.search(r'业务限制金额由\s*(\d+)\s*元调整为\s*(\d+)',text).groups())
    assert set(codes)==set(selected) and cap>0
    assert 'A、C、I份额合并计算' in text and '不含5元' in text and '单日单个基金账户' in text
    compact=re.sub(r'\s+','',text)
    assert '恢复办理正常申购' in compact and '具体时间将另行公告' in compact
    dateparts=re.search(r'公告送出日期：(\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日',text).groups()
    sent='-'.join([dateparts[0],dateparts[1].zfill(2),dateparts[2].zfill(2)])
    effective=re.search(r'限制大额申购起\s*始日\s*(\d+)年(\d+)月(\d+)日',text).groups()
    effective='-'.join([effective[0],effective[1].zfill(2),effective[2].zfill(2)])
    observations=read('evidence/'+P+'/browser-observations.json')
    cutoff=max(x['capture_saved_at'] for x in observations)
    upstream_evidence=rows(OLD+'-evidence.csv')
    evidence=[];semantics=[];timeline=[]
    def ev(c,suffix,group,url,file,locator,value,source_type):
        path=E/file;identifier='HT3-'+c+'-'+suffix
        evidence.append(dict(evidence_id=identifier,share_code=c,field_group=group,source_url=url,source_authority='HUATAI_PB_MANAGER_OFFICIAL_NOTICE' if file.endswith('.pdf') else 'HUATAI_PB_MANAGER_OFFICIAL_PAGE',source_type=source_type,raw_path=path.relative_to(D).as_posix(),retained_artifact_sha256=sha(path),body_sha256=sha(path) if file.endswith('.pdf') else 'NOT_PDF_BINARY;SEE_RETAINED_ARTIFACT_SHA256',exact_locator=locator,observed_value=value,financial_login=False,security_guard_bypass=False))
        return identifier
    final=copy.deepcopy(original)
    for r in final:
        c=r['share_code']
        if c not in selected:continue
        url=f'https://www.huatai-pb.com/products/zhishu/{c}/index.html'
        page=(E/f'HT-{c}-current-overview.ax.txt').read_text('utf-8-sig')
        assert c in page and '正常开放' in page and '直销起购金额' in page and '10 元' in page and '立即购买' in page
        saved=next(x['capture_saved_at'] for x in observations if x['share_code']==c and x['section']=='CURRENT_OVERVIEW')
        oldev=next(x for x in upstream_evidence if x['share_code']==c and x['evidence_id'].endswith('DIRECT-MINIMUM'))
        notice_links=read('evidence/'+P+f'/HT-{c}-current-notice-links.json')
        assert notice_links[0]['url']==NOTICE and sent in notice_links[0]['text']
        fund_links=read('evidence/'+P+f'/HT-{c}-current-fund-notice-links.json')
        dated=[x for x in fund_links if (re.search(r'\d{4}-\d{2}-\d{2}',x['text']) or [''])[0]>sent]
        assert all('增加' in x['text'] and '代销机构' in x['text'] for x in dated)
        scope=dict(limit_amount=cap,currency='CNY',account_scope='SINGLE_FUND_ACCOUNT',period_scope='SINGLE_DAY',transaction_scope='SINGLE_AND_DAILY_CUMULATIVE_SUBSCRIPTION_INCLUDING_DCA',aggregation_scope='A_C_I_COMBINED',threshold_inclusive=True,reject_comparator='GT_CAP; MANAGER_MAY_REFUSE_EXCESS_ORDER_OR_ORDERS',channel_scope='FUND_GENERAL; NO_DIRECT_EXEMPTION_STATED',cross_channel_aggregation='NOT_SEPARATELY_STATED',first_or_additional='NOT_SEPARATELY_STATED',effective_from=effective,displayed_direct_minimum_cny=10,displayed_minimum_effective_date='NOT_PUBLISHED',displayed_minimum_current_order_type_applicability='UNVERIFIED',minimum_override_or_waiver_proven=False,all_positive_amounts_up_to_cap_guaranteed_executable=False)
        direct=ev(c,'PAGE-DIRECT-STATUS',GROUPS[0],url,f'HT-{c}-current-overview.ax.txt','Exact code/class header; product status正常开放; buttons定投/立即购买; adjacent直销起购金额10元.',dict(exact_code=c,share_class=r['share_class'],currency=r['currency'],normal_open=True,display_field='直销起购金额',displayed_cny=10,semantics='DIRECT_SALES_MINIMUM_DISPLAY_FIELD',capture_saved_at=saved,source_status_date='NOT_PUBLISHED',default_stale_or_waived_claimed=False),'CURRENT_NORMAL_BROWSER_RENDERED_EXACT_MANAGER_PAGE')
        notice=ev(c,'NOTICE5',GROUPS[2],NOTICE,'HT-current-limit-20260922.pdf','p1 sent date; p2 exact A/C/I code table and section2; p3 continuation of excess-order refusal, ordinary redemption and resumption separately announced.',scope|dict(announcement_date=sent,prior_large_subscription_cap_cny=oldcap,prior_cap_is_not_minimum=True,not_full_suspension=True),'REUSED_COMMITTED_MANAGER_OFFICIAL_PDF_ORIGINAL_RE_READ_THIS_ROUND')
        directory=ev(c,'CURRENT-NOTICES',GROUPS[1],url,f'HT-{c}-current-notices.ax.txt','Exact product临时公告 current page1, sorted newest first; latest related transaction notice Sep22.',dict(latest_listed_transaction_notice=sent,later_override_identified=False,scope='BOUNDED_EXACT_PRODUCT_CURRENT_DIRECTORY; NOT_EXHAUSTIVE_ALL_SITE',absence_is_not_positive_purchase_proof=True),'CURRENT_NORMAL_BROWSER_MANAGER_OFFICIAL_DIRECTORY')
        fnotes=ev(c,'FUND-NOTICE-SCREEN',GROUPS[1],url,f'HT-{c}-current-fund-notices.ax.txt','Exact product基金通知 current page1; title screening of entries after Sep22; no external distributor page used.',dict(later_entries=dated,screening='TITLE_ONLY; ADD_DISTRIBUTOR_NOT_DIRECT_STATUS_OVERRIDE',notice_bodies_read=False),'CURRENT_NORMAL_BROWSER_MANAGER_OFFICIAL_DIRECTORY')
        refs=[direct,notice,directory,fnotes]
        previous=selected[c]
        assert previous['unresolved_reason']=='CURRENT_PURCHASE_STATUS_NOT_PROVEN'
        assert previous['final10_previous_reason']=='OFFICIAL_SOURCE_CONFLICT'
        resolution='RESOLVED_SEMANTIC_FIELD_MISMATCH'
        basis='Current exact normal-open manager page + PROVEN own-direct qualification + latest dated exact-share positive large-subscription notice. Undated displayed minimum is retained as execution-scope uncertainty, not proof of a current same-type/channel/time no-executable interval. No minimum waiver, stale/default display or guaranteed amount is inferred.'
        r.update(eligibility='CURRENTLY_AVAILABLE',purchase_status='LIMITED_OPEN',dca_status='LIMITED_OPEN',evidence_basis='OFFICIAL_CURRENT_POSITIVE',purchase_status_scope='CURRENT_MANAGER_DIRECT_BUSINESS_CLASSIFICATION; ORDER_TYPE_EXECUTION_RULES_PARTIAL',purchase_limit_status='LIMIT_SCOPE_PARTIAL',purchase_limit_resolution='CAP_SCOPE_PROVEN_EXECUTION_DETAILS_PARTIAL',purchase_limit_amount=str(cap),purchase_limit_currency='CNY',purchase_limit_scope=js(scope),limit_scope_status='PARTIAL',limit_scope_type='LARGE_SUBSCRIPTION_LIMIT',account_scope=scope['account_scope'],period_scope=scope['period_scope'],transaction_scope=scope['transaction_scope'],aggregation_scope=scope['aggregation_scope'],channel_scope=scope['channel_scope'],threshold_inclusive='True',direct_sales_limit_threshold='GT_'+str(cap)+'_CNY_EXCLUDED',limit_effective_from=effective,limit_status_as_of=sent,announcement_date=sent,effective_from=effective,effective_date=effective,status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE',status_as_of_semantics='Page business date unpublished; NAV date is not transaction-status date; dated notice remains effective after bounded current directory check.',checked_at=cutoff,current_check_cutoff=cutoff,source_retrieved_at='SEE_INDIVIDUAL_CAPTURE_AND_REUSED_ORIGINAL_PROVENANCE',explicit_current_positive='True',absence_rule_used='False',conflict='False',unresolved_reason='',primary_unresolved_reason='',current_blocker='',suspension_reason='',suspension_status='LIMITED_OPEN_NOT_FULL_SUSPENSION',business_status_resolved_this_round='YES',mainland_personal_eligible='PROVEN',access_revalidation_result='OFFICIAL_EXACT_CURRENT_PAGE_AND_SPECIFIC_POSITIVE_CAP',current_official_product_url=url,execution_constraint='Current classifiable limited-open business state; confirm actual minimum/first-additional/channel execution rules before any order; no transaction performed.',single_transaction_limit_rule='Single fund account, single day, single subscription including DCA >'+str(cap)+' CNY may be refused; cap included; A/C/I combined.',daily_cumulative_limit_rule='Single fund account, single day, cumulative subscription including DCA >'+str(cap)+' CNY: excess order or orders may be refused; cap included; A/C/I combined.',conflict_resolution_note=basis,latest_upstream_unresolved_reason=previous['unresolved_reason'],previous_unresolved_reason=previous['final10_previous_reason'],previous_conflict_resolution=resolution,resolution_basis=basis,resolution_status=resolution,final3_revision=P,final3_source_commit=SOURCE,final3_evidence_refs=js(refs),final3_review_ref=P+'-accuracy-review.json',final3_current_direct_minimum='DISPLAYED10_CNY; ACTUAL_FIRST_ADDITIONAL_CURRENT_EXECUTION_APPLICABILITY_UNVERIFIED',final3_execution_scope_gaps=js(['Displayed minimum effective/type applicability','First versus additional subscription minimum','Cross-sales-channel cumulative implementation','Channel-specific exceptions or extra constraints']),final3_no_executable_interval_proven='False',final3_product_display_stale_or_default_proven='False',final3_minimum_waiver_proven='False',final3_latest_legal_body_read='False',final3_semantic_rule='LATEST_DATED_SPECIFIC_TRANSACTION_RULE_FOR_STATUS; NOT_PROOF_OF_MINIMUM_OVERRIDE',final3_history_namespace_note='r2/r3/final/final10 fields are preserved historical stage metadata; final3 and current unprefixed business fields are authoritative.',source_refs=js([url,NOTICE]),final_current_direct_minimum='DISPLAYED10_CNY; ACTUAL_CURRENT_EXECUTION_APPLICABILITY_UNVERIFIED',final_latest_access_result='NORMAL_BROWSER_EXACT_PAGE_AND_POSITIVE_CAP_READ')
        for field,newrefs in [('evidence_refs',refs),('direct_sales_evidence_refs',[direct]),('direct_sales_evidence_ref',[direct]),('purchase_status_evidence_refs',[direct,notice,directory,fnotes]),('purchase_status_evidence_ref',[direct,notice,directory,fnotes]),('purchase_limit_evidence_refs',[notice])]:
            r[field]=js(list(dict.fromkeys(json.loads(r.get(field) or '[]')+newrefs)))
        r['current_source_urls']=js(list(dict.fromkeys(json.loads(r['current_source_urls'])+[url,NOTICE])))
        for kind,amount,field,when,source,locator in [('PRODUCT_PAGE_MINIMUM',10,'DIRECT_SALES_MINIMUM_DISPLAY_FIELD','UNPUBLISHED_EFFECTIVE_DATE',url,'Current exact page label直销起购金额'),('HISTORICAL_MAXIMUM',oldcap,'PRIOR_LARGE_SUBSCRIPTION_MAXIMUM','SUPERSEDED_'+effective,NOTICE,'p2 section2由10元调整为5元'),('CURRENT_MAXIMUM',cap,'MAXIMUM_SINGLE_AND_ACCOUNT_DAILY_CUMULATIVE_SUBSCRIPTION','EFFECTIVE_'+effective,NOTICE,'p2 exact table and section2, p3 continuation')]:
            semantics.append(dict(share_code=c,share_class=r['share_class'],currency=r['currency'],field_kind=kind,field_semantics=field,value_cny=amount,source_url=source,exact_locator=locator,effective_date_semantics=when,channel_binding='MANAGER_DIRECT_DISPLAY_LABEL' if kind=='PRODUCT_PAGE_MINIMUM' else scope['channel_scope'],transaction_scope='FIRST_ADDITIONAL_DCA_NOT_SPECIFIED' if kind=='PRODUCT_PAGE_MINIMUM' else scope['transaction_scope'],current_same_order_applicability='UNVERIFIED' if kind=='PRODUCT_PAGE_MINIMUM' else 'SUPERSEDED' if kind=='HISTORICAL_MAXIMUM' else 'CURRENT_SPECIFIC_MAXIMUM',same_field_minimum_vs_maximum=False,upstream_evidence_ref=oldev['evidence_id'],upstream_artifact_saved_at=oldev['artifact_saved_at'] if kind=='PRODUCT_PAGE_MINIMUM' else '',upstream_exact_fetch_time='NOT_RETAINED_IN_UPSTREAM_EVIDENCE_ROW',current_page_capture_saved_at=saved if kind=='PRODUCT_PAGE_MINIMUM' else '',current_body_sha256=sha(E/'HT-current-limit-20260922.pdf') if kind!='PRODUCT_PAGE_MINIMUM' else '',no_executable_interval_proven=False,default_stale_or_waiver_proven=False))
        timeline.extend([dict(share_code=c,event='SPECIFIC_CAP_CHANGE',announcement_date=sent,effective_date=effective,observed_at='RE_READ_THIS_ROUND_FROM_COMMITTED_BINARY',source_url=NOTICE,source_ref=notice,current_applicability=True,note=f'Historical maximum{oldcap} replaced by current maximum{cap}; neither is product minimum.'),dict(share_code=c,event='CURRENT_EXACT_PAGE_DISPLAY_AND_OPEN_STATE',announcement_date='NOT_PUBLISHED',effective_date='NOT_PUBLISHED',observed_at=saved,source_url=url,source_ref=direct,current_applicability='CURRENT_DISPLAY; ACTUAL_MINIMUM_EXECUTION_SCOPE_UNVERIFIED',note='Capture date is later than notice but is not the minimum rule effective date. No evidence that display is stale/default or explicitly waived.'),dict(share_code=c,event='LATER_LEGAL_DOCUMENT_LISTED_ONLY',announcement_date='UNVERIFIED_DIRECTORY_LABEL_2026-10-10',effective_date='UNVERIFIED',observed_at='REUSED_COMMITTED_DIRECTORY',source_url=LEGAL,source_ref='evidence/'+P+'/HT-current-legal-links.json',current_applicability='UNVERIFIED_BODY_NOT_READ',note='Do not say Sep22 notice is later than Oct10 legal document; no legal-body rule inferred.'),dict(share_code=c,event='BOUNDED_LATER_NOTICE_CHECK',announcement_date='SEE_LISTED_TITLE_DATES',effective_date='NOT_INFERRED',observed_at=next(x['capture_saved_at'] for x in observations if x['share_code']==c and x['section']=='FUND_NOTICE_DIRECTORY_PAGE1'),source_url=url,source_ref=directory+';'+fnotes,current_applicability=True,note='Temporary notice latest Sep22; any later fund-note titles add distributors. No listed later target suspension/resumption/cap/termination/direct-exit found. Not a whole-site absence proof.')])
    for old,new in zip(original,final):
        if old['share_code'] not in selected:assert all(new[k]==v for k,v in old.items())
    target=[r for r in final if r['share_code'] in selected];available=[r for r in final if r['eligibility']=='CURRENTLY_AVAILABLE']
    csvwrite(FULL,final);csvwrite(ELIGIBLE,available);csvwrite(P+'-results.csv',target);csvwrite(P+'-evidence.csv',evidence);csvwrite(P+'-field-semantics.csv',semantics);csvwrite(P+'-source-timeline.csv',timeline)
    contracts={r['code']:r for r in json.loads(git('show',SOURCE+':backend/pam/market/data/source01-v1.json').decode('utf-8-sig'))['funds']}
    assert all((r['share_code'],r['share_class'],r['currency'])==(contracts[r['share_code']]['code'],contracts[r['share_code']]['share_class'],contracts[r['share_code']]['currency']) for r in available if r['share_code'] in contracts)
    nav=[dict(parent_code=r['parent_code'],share_code=r['share_code'],manager=r['manager_name'],share_class=r['share_class'],currency=r['currency'],eligibility=r['eligibility'],existing_source01_contract='EXACT_CONTRACT_EXISTS' if r['share_code'] in contracts else 'NO_EXACT_CONTRACT',existing_nav_source_url=contracts.get(r['share_code'],{}).get('source_url',''),nav_source_gap='EXISTING_CONTRACT_NO_NEW_ADMISSION' if r['share_code'] in contracts else 'EXACT_NAV_SOURCE_CONTRACT_ADAPTER_REFRESH_FAILSAFE_TERMS_ADMISSION_REQUIRED',current_result_ref=FULL+'#share_code='+r['share_code'],business_classification_closed=True,production_admitted=False) for r in available]
    csvwrite(NAV,nav)
    matrix=copy.deepcopy(rows(OLDMATRIX));historical_matrix_count=len(matrix)
    for r in target:
        for group in GROUPS:
            keys=['direct_sales_eligibility'] if group==GROUPS[0] else ['purchase_status','eligibility','effective_date','evidence_basis'] if group==GROUPS[1] else ['purchase_limit_amount','purchase_limit_currency','purchase_limit_scope','limit_scope_status']
            matrix.append(dict(parent_code=r['parent_code'],share_code=r['share_code'],manager=r['manager_name'],field_group=group,source_role='FINAL3_CURRENT_BUSINESS_RESEARCH',source_priority='LATEST_RESEARCH_OVERLAY',source_host='www.huatai-pb.com',source_url_or_endpoint=r['current_official_product_url'] if group==GROUPS[0] else NOTICE,http_method='NORMAL_BROWSER_AND_REUSED_COMMITTED_OFFICIAL_PDF',identity_parameters=js({k:r[k] for k in ['share_code','share_class','currency']}),response_format='RETAINED_PDF_AND_AX',parser_or_locator=P+'-evidence.csv',business_date_semantics='Sep22 notice sent/effective; current page business date unpublished; capture/NAV dates not business dates.',refresh_cadence='NOT_IMPLEMENTED',freshness_rule='BOUNDED_EXACT_THREE_CURRENT_DIRECTORIES',fallback_source=r['source_refs'],terms_review_status='NOT_ADMITTED',fallback_validation_status='NOT_PRODUCTION_VALIDATED',http_method_basis='Actual rendered pages; no invented HTTP status; PDF exact committed binary reused.',access_status=r['access_revalidation_result'],validation_status='BUSINESS_CLASSIFICATION_PROVEN_REVIEW_REQUIRED',evidence_ref=P+'.json#/results/share_code='+r['share_code'],field_value_or_scope=js({k:r[k] for k in keys}),adapter_contract_status='NOT_ADMITTED',notes='Only three current layers supersede historical conclusions; PARTIAL execution scope retained; no minimum waiver proved.',evidence_ids=r['final3_evidence_refs'],current_check_cutoff=cutoff))
    csvwrite(MATRIX+'.csv',matrix)
    gaps=copy.deepcopy(rows(OLDGAPS));bycode={r['share_code']:r for r in final}
    for row in gaps:
        if row['share_code'] in bycode and row['field_group'] in GROUPS:
            row.update(business_classification_gap_status='CLOSED',business_classification_ref=FULL+'#share_code='+row['share_code'],source_or_execution_production_requirement_status='RETAINED_NOT_ADMITTED',historical_reason_is_not_current_business_gap=True)
            if row['share_code'] in selected:
                row.update(reason_not_fixed='Business classification resolved. Minimum/type/cross-channel execution precision and downstream production validation remain separate requirements.',phase_b_gap_status='BUSINESS_CLASSIFICATION_CLOSED_EXECUTION_AND_PRODUCTION_SCOPE_SEPARATE',next_validation_needed='Preserve explicit execution-scope audit; NAV/adapters/refresh/fail-safe/terms/admission remain unvalidated.',resolution_ref=P+'.json#/results/share_code='+row['share_code'])
    csvwrite(GAPS,gaps)
    business_gaps=[dict(share_code=r['share_code'],field_group='PURCHASE_STATUS',missing_requirement=r['unresolved_reason'],current_blocker=r['current_blocker']) for r in final if r['eligibility']=='UNRESOLVED']
    csvwrite(BGAPS,business_gaps,['share_code','field_group','missing_requirement','current_blocker'])
    matrixmeta=dict(source_sha=SOURCE,matrix_csv=MATRIX+'.csv',source_production_gaps_csv=GAPS,authoritative_business_gaps_csv=BGAPS,current_business_authority=FULL,historical_matrix_rows_preserved=historical_matrix_count,new_target3_layer_rows=len(matrix)-historical_matrix_count,original_source_gap_requirement_rows_preserved=len(gaps),only_new_field_groups=list(GROUPS),DIRECT_SALES_BUSINESS_GAPS_REMAINING=len(business_gaps),gap_semantics='Business classification gaps from final79 eligibility; separate historical source/adapter/execution requirements remain. PARTIAL limit scope does not mean unresolved eligibility.',protected_fields_preserved=['UNIT_NAV','CUMULATIVE_NAV','FEES','INDEX_REFERENCE','FX_REFERENCE','adapter','refresh','fail-safe','terms'],SOURCE02_STATUS='NOT_PASS')
    write(MATRIX+'.json',matrixmeta)
    (D/(MATRIX+'.md')).write_bytes(('当前业务分类以'+FULL+'为权威；历史矩阵保留，仅新增三条×三组的当前覆盖层。业务分类gap单独从79行UNRESOLVED筛选为'+str(len(business_gaps))+'；源/生产gap保留全部原missing_requirement，保护NAV、费用、指数、FX、adapter、refresh、fail-safe及terms要求。三条执行scope精度仍PARTIAL；不保证任意金额可下单，SOURCE02保持NOT_PASS。\n').encode('utf-8'))
    sp=[r for r in final if r['target_index']=='SP500'];ndx=[r for r in final if r['target_index']=='NASDAQ100']
    summary=dict(RESULT='FUND_DIRECT_SALES_BUSINESS_FINAL_CLOSURE_COMPLETE',RESULT_GATE='EFFECTIVE_ONLY_AFTER_FRESH_REVIEW_PASS_AND_BOUND_FREEZE',SOURCE_SHA=SOURCE,CURRENT_MAIN_SHA=read(P+'-baseline.json')['current_main_sha'],TARGET_CODES=list(selected),BUSINESS_CUTOFF='2026-10-18',BUSINESS_CUTOFF_TIMEZONE='Asia/Shanghai',CURRENT_CHECK_CUTOFF=cutoff,HUATAI_PB={r['share_code']:{k:r[k] for k in ['direct_sales_eligibility','purchase_status','purchase_limit_amount','limit_scope_status','eligibility','previous_conflict_resolution']} for r in target},PRODUCT_PAGE_10_CNY_FIELD_SEMANTICS='DIRECT_SALES_MINIMUM_DISPLAY_FIELD; FIRST_ADDITIONAL_EFFECTIVE_APPLICABILITY_UNVERIFIED',OFFICIAL_5_CNY_NOTICE_FIELD_SEMANTICS='CURRENT_MAXIMUM_SINGLE_AND_ACCOUNT_DAILY_CUMULATIVE_SUBSCRIPTION; A_C_I_COMBINED; INCLUDING_DCA',NOTICE_HISTORICAL_10_CNY_FIELD_SEMANTICS='PRIOR_LARGE_SUBSCRIPTION_MAXIMUM_SUPERSEDED_BY5; NOT_MINIMUM',TRUE_SAME_FIELD_CONFLICT='NO',NO_EXECUTABLE_POSITIVE_INTERVAL_PROVEN=False,FINAL_SP500=counts(sp),FINAL_NASDAQ100=counts(ndx),FINAL_79=counts(final),CURRENT_DIRECT_SALES_BUSINESS_SCOPE='CLOSED' if not business_gaps else 'PARTIAL',CURRENT_ELIGIBLE_EXACT_SHARES=len(available),TOTAL_SOURCE01_CONTRACTS=len(contracts),SOURCE01_COVERED=sum(r['share_code'] in contracts for r in available),NEED_NAV_SOURCE=sum(r['share_code'] not in contracts for r in available),NAV_NEXT_INPUT_ROWS=len(nav),DIRECT_SALES_BUSINESS_GAPS_REMAINING=len(business_gaps),EXECUTION_SCOPE_STATUS='PARTIAL_RETAINED_FOR_TARGET3; NOT_A_CLASSIFICATION_GAP',SOURCE02_STATUS='NOT_PASS',THIRD_PARTY_BUSINESS_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',SECURITY_GUARD_BYPASS_USED='NO',CONSERVATION=dict(ROWS=len(final),UNIQUE_CODES=len({r['share_code'] for r in final}),DUPLICATES=len(final)-len({r['share_code'] for r in final}),MISSING=len({r['share_code'] for r in original}-{r['share_code'] for r in final}),EXTRA=len({r['share_code'] for r in final}-{r['share_code'] for r in original}),NON_TARGET_ORIGINAL_FIELDS_INHERITED=len(final)-len(selected)),INDEPENDENT_ACCURACY_REVIEW='SEE_BOUND_ACCURACY_REVIEW_JSON',CANDIDATE_APPROVAL_STATUS='SEE_REVIEW_GATED_BUSINESS_FREEZE_ARTIFACT',BRANCH='fund-direct-sales-final3-huatai-pb-closure-20261018',PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',NEXT_ACTION='RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE' if not business_gaps else 'RETURN_TO_OWNER_WITH_ONLY_TRUE_HUATAI_PB_RESIDUAL_GAPS')
    artifacts=[P+x for x in ['.md','.json','-results.csv','-evidence.csv','-field-semantics.csv','-source-timeline.csv','-input.csv','-accuracy-review.json','-accuracy-review.md','-sha256.json']]+[FULL,ELIGIBLE,NAV,MATRIX+'.csv',MATRIX+'.json',MATRIX+'.md',GAPS,BGAPS,FREEZE+'.md',FREEZE+'.json']
    write(P+'.json',dict(summary=summary,results=target,artifacts=artifacts,evidence_ref=P+'-evidence.csv',field_semantics_ref=P+'-field-semantics.csv',source_timeline_ref=P+'-source-timeline.csv',full79_ref=FULL,limitations=['Product display10 is retained as an explicit own-direct minimum display; not proved stale/default/waived. Actual current first/additional execution applicability remains partial.','Specific notice contains a separate historical maximum10 changed to5; do not claim it never contains10.','Latest dated specific transaction rule is used for business classification, not proof that it is later than current capture or Oct10 legal directory. Oct10 legal body is not read.','No assertion that every amount in(0,5] is executable; current classification is positive official limited-open scope with order-specific execution constraints separate.','Bounded exact-product directories, not exhaustive manager-wide absence search. Other76 fund facts inherited without research.','Freeze requires PASS and zero unresolved; SOURCE02, NAV/fees/index/FX/adapter/refresh/fail-safe/terms/admission remain NOT_PASS.']))
    report='# 华泰柏瑞最后3条证据裁决与当前业务冻结候选\n\n'
    report+='本轮从SOURCE最新79行筛出3条，其他76条所有原字段完整继承。原公告三页原件重读并哈希绑定；三条精确产品页、临时公告与基金通知目录分别有界核验。正式业务冻结仅在Fresh Review PASS后生成。\n\n'
    report+='产品页10元是“直销起购金额”的展示字段；公告第2节另有旧的大额上限10元调整为5元。两种10元严格分列，未证明页面旧/默认/已豁免，也没有把10元写成公告最低申购。最新有日期的专项公告精确覆盖A/C/I，9/22起单基金账户单日单笔或累计超过5元（不含5元）可拒绝，三类合并，含定投。三条当前精确页面仍正常开放。以这些正面证据判LIMITED_OPEN/CURRENTLY_AVAILABLE；保留首次/追加、最低金额实际适用、跨渠道及额外执行规则scope PARTIAL，不推断任意正数金额均可执行。10/10法律原文未读，不把9/22说成晚于该文件或当前页面采集。\n\n'
    report+='历史OFFICIAL_SOURCE_CONFLICT与最新上游CURRENT_PURCHASE_STATUS_NOT_PROVEN分别保留；本轮RESOLVED_SEMANTIC_FIELD_MISMATCH，未证明同渠道同申购类型同一时点且无例外的最低10/最高5同时适用。直销资格继续PROVEN。\n\n'
    report+='| share_code | direct_sales_eligibility | purchase_status | cap CNY | limit_scope_status | eligibility |\n|---|---|---|---:|---|---|\n'
    report+=''.join('| '+' | '.join(r[k] for k in ['share_code','direct_sales_eligibility','purchase_status','purchase_limit_amount','limit_scope_status','eligibility'])+' |\n' for r in target)
    report+='\n```json\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n```\n\n全部文件及SHA入口见同名JSON与sha256清单。生产代码/SOURCE01未改，无NAV adapter，无push/merge。\n'
    (D/(P+'.md')).write_bytes(report.encode('utf-8'))
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':build()
