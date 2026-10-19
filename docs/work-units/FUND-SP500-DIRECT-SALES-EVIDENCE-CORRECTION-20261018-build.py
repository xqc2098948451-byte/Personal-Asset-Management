"""Rebuild complete79 from the committed baseline, changing only three SP500 shares."""
import copy, csv, hashlib, json, pathlib, re

D = pathlib.Path(__file__).resolve().parent
P = 'FUND-SP500-DIRECT-SALES-EVIDENCE-CORRECTION-20261018'
OLD = 'FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'
FULL = 'FUND-CURRENT-DIRECT-SALES-SP500-CORRECTION-20261018-results.csv'
TARGETS = {'007721','007722','022523'}

def read(name):
    return json.loads((D/name).read_text('utf-8-sig'))

def write(name, value):
    (D/name).write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))

def rows(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def csvwrite(name, data):
    fields = list(dict.fromkeys(k for r in data for k in r))
    with (D/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in data:
            w.writerow({k:json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(list,dict)) else v for k,v in r.items()})

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def counts(data):
    return {k:sum(r['eligibility']==k for r in data) for k in ['CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED']}

def add_refs(row, key, values):
    row[key]=json.dumps(list(dict.fromkeys(json.loads(row.get(key) or '[]')+values)),ensure_ascii=False,separators=(',',':'))

def build():
    review = read(P+'-accuracy-review.json')['verdict'] if (D/(P+'-accuracy-review.json')).exists() else 'PENDING'
    if review=='FAIL':
        raise SystemExit('FRESH_REVIEW_FAIL: no canonical promotion; return exact blocker to Owner')
    baseline = rows(OLD+'-79-row-preserved-baseline.csv')
    full = copy.deepcopy(baseline)
    assert len(full)==len({r['share_code'] for r in full})==79
    requests={r['request_id']:r for r in map(json.loads,(D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines())}
    assert set(requests)=={'AR0001','AR0002','AR0003'}
    for item in requests.values():
        assert item['access_result']=='ACCESS_RESOLVED' and item['body_sha256']==item['previous_sha256']
    E=D/'evidence'/P
    current=read('evidence/'+P+'/TH-current-browser-observations.json')
    cutoff=max(x['observed_at'] for x in current['observations'])
    observations={x['code']:x for x in current['observations']}
    direct=(D/requests['AR0001']['text_path']).read_text('utf-8')
    direct_flat=re.sub(r'\s+','',direct)
    assert all(c in direct_flat for c in TARGETS)
    for fragment in ['基金销售机构及直销机构','直销机构（含直销中心和网上直销系统，下同）','投资者通过本公司直销机构的首次申购单笔最低金额为人民币1元','追加申购单笔最低金额为人民币1元']:
        assert fragment in direct_flat,fragment
    sept18=re.sub(r'\s+','',(D/requests['AR0003']['text_path']).read_text('utf-8'))
    start=sept18.index('暂停本基金D类基金份额单笔金额')
    single=sept18[start:sept18.index('，且',start)]
    start=sept18.index('单个基金账户单日累计申购D类基金份额')
    daily=sept18[start:sept18.index('。',start)]
    start=sept18.index('如单日累计申购D类基金份额金额')
    reject=sept18[start:sept18.index('。',start)]
    assert '100元以上（不含100元）' in single and '不得超过100元（不含100元）' in daily
    evidence=[];bindings=[]
    def ev(code,suffix,group,claim,request_id=None,filename=None,locator='',value=None):
        req=requests.get(request_id)
        path=D/req['raw_path'] if req else E/filename
        item=dict(evidence_id='SPC-'+code+'-'+suffix,share_code=code,field_group=group,claim=claim,official_url=req['url'] if req else f'https://www.thfund.com.cn/fundinfo/{code}',source_type='MANAGER_OFFICIAL_DIRECT_FETCH' if req else 'MANAGER_OFFICIAL_RENDERED_PAGE',request_id=request_id or '',raw_path=path.relative_to(D).as_posix(),source_sha256=sha(path),retrieved_at=req['finished_at'] if req else observations[code]['observed_at'],exact_locator=locator,observed_value=value)
        evidence.append(item);return item['evidence_id']
    for row in full:
        code=row['share_code']
        if code not in TARGETS:
            continue
        ob=observations[code];status='开放' if code=='022523' else '关闭'
        overview=(E/f'TH-{code}-overview.ax.txt').read_text('utf-8')
        sales=(E/f'TH-{code}-sales.ax.txt').read_text('utf-8')
        notices=(E/f'TH-{code}-notices.ax.txt').read_text('utf-8')
        assert '基金代码：'+code in overview and row['official_share_name'] in overview
        assert ob['subscription']==ob['dca']==status
        assert '直销机构' in sales and '天弘基金管理有限公司' in sales
        segment=notices[notices.index('临时公告 ('):notices.index('定期公告 (')]
        dates=re.findall(r'\btext (\d{4}-\d{2}-\d{2})',segment)
        assert len(dates)==int(ob['temporary_announcements_declared'])==ob['temporary_announcements_rendered']
        assert dates==sorted(dates,reverse=True) and not ob['newer_than_2026_09_18']
        direct_ref=ev(code,'DIRECT-NOTICE','DIRECT_SALES_ELIGIBILITY','Manager-specific direct first/additional subscription rules expressly apply to this exact share; qualification established under the Owner evidence hierarchy. Business exceptions are preserved separately.','AR0001',locator='PDF page1 exact-code table, introductory direct definition and section2; page2 section3(1)-(2)',value=dict(exact_code=code,direct_center=True,online_direct_system=True,first_minimum_cny=1,additional_minimum_cny=1,announcement_date='2025-06-03',effective_from='2025-06-04',qualification_basis='EXACT_SHARE_MANAGER_OFFICIAL_DIRECT_SALES_NOTICE',unopened_suspended_exception_preserved=True))
        overview_ref=ev(code,'CURRENT','PURCHASE_STATUS','Current exact official product page separately establishes the displayed subscription/DCA state.',filename=f'TH-{code}-overview.ax.txt',locator='Exact code/title header; subscription and DCA status',value=dict(subscription=status,dca=status,status_date='NOT_PUBLISHED',nav_date_used_as_status_date=False))
        sales_ref=ev(code,'GENERIC-CAVEAT','EVIDENCE_HIERARCHY','The exact sales tab lists manager direct institution and preserves rollout-query text; this is not an exact-code cancellation of the specific direct-sales rules.',filename=f'TH-{code}-sales.ax.txt',locator='Sales institutions: manager direct institution and rollout-query paragraph',value=dict(caveat_preserved=True,standalone_cancellation=False))
        later_ref=ev(code,'LATER-CHECK','PURCHASE_STATUS','Bounded current exact-product temporary directory contains no entry after Sep18 through this capture; current positive/suspended state, not search absence, controls the decision.',filename=f'TH-{code}-notices.ax.txt',locator='Complete rendered temporary directory; no later entries',value=dict(entry_count=len(dates),newest=dates[0],oldest=dates[-1],checked_after='2026-09-18',cutoff=ob['observed_at'],newer_entries=[],scope='ONLY_THIS_EXACT_PRODUCT_DIRECTORY',direct_cancellation_identified=False))
        sept18_ref=ev(code,'SEPT18','PURCHASE_STATUS','A/C suspension effective Sep21, yes/yes/no table and D-specific preservation of Sep01 limits.','AR0003',locator='PDF page1 code/class table; page2 yes/yes/no and section2(1),(3)',value=dict(announcement_date='2026-09-18',ac_effective_from='2026-09-21',d_full_suspension=False,d_limit_continues=True))
        sept01_ref=ev(code,'SEPT01','PURCHASE_LIMIT','Exact A/C/D classes resume Sep02 with positive 100CNY subscription/DCA restriction and per-account/day/class scope.','AR0002',locator='PDF page1 code/class table and Sep02 date; page2 section2(1)',value=dict(announcement_date='2026-09-01',effective_from='2026-09-02',single_limit_cny=100,daily_threshold_cny=100,dca_included=True,per_fund_account=True,per_exact_class=True))
        refs=[direct_ref,overview_ref,sales_ref,later_ref,sept18_ref,sept01_ref]
        row.update(direct_sales_eligibility='PROVEN',direct_sales_qualified='PROVEN',manager_own_direct_eligible='PROVEN',mainland_personal_eligible='PROVEN',direct_sales_provenance='MANAGER_OFFICIAL_EXACT_SHARE_DIRECT_SALES_NOTICE',direct_sales_decision_authority='EXACT_SHARE_MANAGER_OFFICIAL_DIRECT_SALES_NOTICE',direct_sales_positive_evidence_date='2025-06-04',direct_sales_observation_timestamp=ob['observed_at'],checked_at=ob['observed_at'],current_check_cutoff=cutoff,source_retrieved_at=ob['observed_at'],status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE',status_as_of_semantics='Observed current exact page at correction cutoff; NAV date is not transaction status date.',explicit_current_positive='True' if code=='022523' else 'False',absence_rule_used='False',unresolved_reason='',primary_unresolved_reason='',business_status_resolved_this_round='YES',access_revalidation_result='OFFICIAL_CURRENT_EXACT_EVIDENCE_CORRECTION_RESOLVED',current_page_inactive_limit_observation='',correction_revision='SP500_PHASE_A_EVIDENCE_CORRECTION',correction_source_commit='bfb5cf3d718363e62734c07d2ef6002798642ed4',correction_evidence_refs=refs,correction_evidence_hierarchy_ref=P+'-evidence-hierarchy.json',correction_review_ref=P+'-accuracy-review.json',correction_previous_direct_status='NOT_PROVEN_CURRENT',correction_previous_eligibility='UNRESOLVED',current_blocker='',direct_qualification_announcement_date='2025-06-03',direct_qualification_effective_from='2025-06-04',correction_latest_official_announcement_date=ob['newest'],current_official_product_url=ob['url'])
        if code!='022523':
            row.update(eligibility='TEMPORARY_CURRENT_EXCLUSION',purchase_status='TEMPORARILY_SUSPENDED',dca_status='TEMPORARILY_SUSPENDED',evidence_basis='OFFICIAL_CURRENT_SUSPENSION',effective_from='2026-09-21',suspension_reason='2026-09-18 exact A/C notice effective 2026-09-21; current exact product page closed.',purchase_limit_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',purchase_limit_resolution='RESOLVED',limit_scope_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',purchase_limit_amount='',purchase_limit_currency='CNY',purchase_limit_scope='Full A/C subscription and DCA suspension; no D-class inheritance.',limit_effective_from='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',limit_status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE')
        else:
            limit=dict(single_transaction_limit_rule=single,daily_cumulative_limit_rule=daily,daily_excess_rejection_rule=reject,original_text_normalization='Whitespace removed only; original PDF/text retained',currency='CNY',single_transaction_limit=100,single_rejection_comparator='GT',single_threshold_inclusive=True,daily_cumulative_limit_threshold=100,daily_threshold_inclusive='AMBIGUOUS_OFFICIAL_WORDING',daily_threshold_exclusive='AMBIGUOUS_OFFICIAL_WORDING',dca_included=True,per_fund_account=True,period='SINGLE_DAY',aggregation='EXACT_SHARE_CLASS_SEPARATE',direct_first_minimum_cny=1,direct_additional_minimum_cny=1,channel_scope='MANAGER_DIRECT_AND_DISTRIBUTION',positive_range_below_ambiguous_boundary='1 CNY <= amount < 100 CNY, subject to account/day aggregation and channel rules',unconditional_exact_daily_100_permission=False)
            row.update(eligibility='CURRENTLY_AVAILABLE',purchase_status='LIMITED_OPEN',dca_status='LIMITED_OPEN',evidence_basis='OFFICIAL_CURRENT_POSITIVE',effective_from='2026-09-02',suspension_reason='',purchase_limit_status='POSITIVE_LIMIT_WITH_DAILY_BOUNDARY_QUALIFIER',purchase_limit_resolution='LIMIT_SCOPE_PARTIAL',limit_scope_status='PARTIAL',purchase_limit_amount='100',purchase_limit_currency='CNY',purchase_limit_scope=json.dumps(limit,ensure_ascii=False,separators=(',',':')),limit_effective_from='2026-09-02',limit_status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE',single_transaction_limit_rule=single,daily_cumulative_limit_rule=daily,threshold_inclusive='SINGLE_TRANSACTION_TRUE;DAILY_AMBIGUOUS',transaction_scope='SINGLE_AND_DAILY_CUMULATIVE',business_scope='SUBSCRIPTION_AND_DCA',account_scope='SINGLE_FUND_ACCOUNT',period_scope='SINGLE_DAY',aggregation_scope='EXACT_SHARE_CLASS_SEPARATE',channel_scope='MANAGER_DIRECT_AND_DISTRIBUTION',execution_constraint='RETAIN_DAILY100_BOUNDARY_QUALIFIER; NO_TRANSACTION_EXECUTED')
        for key,values in [('direct_sales_evidence_refs',[direct_ref,sales_ref]),('direct_sales_evidence_ref',[direct_ref]),('purchase_status_evidence_refs',[overview_ref,sept18_ref,later_ref]),('purchase_status_evidence_ref',[overview_ref,sept18_ref]),('purchase_limit_evidence_refs',[sept01_ref,sept18_ref]),('evidence_refs',refs)]:
            add_refs(row,key,values)
        add_refs(row,'current_source_urls',[ob['url']]+[x['url'] for x in requests.values()])
        add_refs(row,'current_check_request_ids',['SP500_CORRECTION:'+key for key in requests]+['SP500_CORRECTION:BROWSER:'+code])
        bindings.append({k:row[k] for k in ['share_code','parent_code','official_share_name','manager_name','share_class','currency','direct_sales_eligibility','purchase_status','eligibility','evidence_basis','effective_from','limit_effective_from','limit_scope_status','direct_qualification_announcement_date','direct_qualification_effective_from','direct_sales_decision_authority','correction_latest_official_announcement_date','current_official_product_url']})
    assert all({k:r[k] for k in old}==old for old,r in zip(baseline,full) if old['share_code'] not in TARGETS)
    sp=[r for r in full if r['target_index']=='SP500'];ndx=[r for r in full if r['target_index']=='NASDAQ100']
    assert len(sp)==21 and len(ndx)==58
    assert len([r for r in sp if r['eligibility']=='UNRESOLVED'])==0
    csvwrite(FULL,full);csvwrite(P+'.csv',sp);csvwrite(P+'-target-binding.csv',bindings);csvwrite(P+'-evidence.csv',evidence)
    input_data=dict(source_commit='bfb5cf3d718363e62734c07d2ef6002798642ed4',full79_results_ref=FULL,SP500=counts(sp),NASDAQ100=counts(ndx),FULL79=counts(full),target_bindings=bindings,evidence=evidence,current_cutoff=cutoff,evidence_hierarchy_ref=P+'-evidence-hierarchy.json',phase_b_authorized=False)
    snapshot=D/(P+'-review-input.json')
    expected=(json.dumps(input_data,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    if snapshot.exists():
        assert snapshot.read_bytes()==expected,'REVIEW_INPUT_MUST_REMAIN_IMMUTABLE'
    else:
        snapshot.write_bytes(expected)
    summary=dict(RESULT='SP500_DIRECT_SALES_EVIDENCE_CORRECTION_COMPLETE' if review=='PASS' else 'SP500_CORRECTION_CANDIDATE_AWAITING_FRESH_REVIEW',SOURCE_SHA='bfb5cf3d718363e62734c07d2ef6002798642ed4',ORIGINAL_RESEARCH_SHA='0d0f0c7a8a05c87adf388e3a8152510115df6dbf',SP500=counts(sp),NASDAQ100=counts(ndx),FULL79=counts(full),SP500_UNRESOLVED=sum(r['eligibility']=='UNRESOLVED' for r in sp),NASDAQ100_UNRESOLVED_REMAINING=sum(r['eligibility']=='UNRESOLVED' for r in ndx),SP500_CURRENT_DIRECT_SALES_SCOPE='CLOSED' if review=='PASS' else 'PARTIAL_REVIEW_PENDING',PHASE_A_REVIEW=review,PHASE_B='NOT_STARTED_NOT_AUTHORIZED_THIS_ROUND',NON_TARGET_ORIGINAL_FIELDS_INHERITED=76,NASDAQ_ORIGINAL_FIELDS_INHERITED=58,SOURCE02_STATUS='NOT_PASS',THIRD_PARTY_BUSINESS_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',SECURITY_GUARD_BYPASS_USED='NO',NETWORK=dict(official_hosts=sorted({'cdn-thweb.tianhongjijin.com.cn','www.thfund.com.cn'}),direct_pdf_requests=len(requests),browser_top_level_navigations=3,automatic_resource_requests='NOT_EXPOSED',search_queries=0),CURRENT_CHECK_CUTOFF=cutoff,NEXT_ACTION='RETURN_TO_OWNER_FOR_NASDAQ100_13_RESIDUAL_REVIEW')
    write(P+'.json',dict(summary=summary,results=sp,target_bindings=bindings,full79_results_ref=FULL,reviewed_immutable_input_ref=P+'-review-input.json',reviewed_immutable_input_sha256=sha(snapshot),evidence_hierarchy_ref=P+'-evidence-hierarchy.json',evidence_ref=P+'-evidence.csv',review_ref=P+'-accuracy-review.json',historical_fail_ref=OLD+'-accuracy-review.json',limitations=['Specific direct qualification is not a guarantee of any individual transaction; no financial login or trade was used.','D daily100 exact boundary remains PARTIAL; current positive sub100 limited-open eligibility is separately determined.','Later-notice check is bounded to the three current official exact-product directories through the recorded cutoff; no claim of exhaustive all-site discovery.']))
    report='# SP500 Phase A 直销证据裁决纠正\n\n'
    report+='本轮只处理007721、007722、022523。直销公告上一轮已采集；纠正的是证据层级及资格/当前业务状态的裁决，不是把旧原件冒称新发现。三份官方PDF本轮重新直接取回，SHA256均与上一轮一致，6页图已核对。\n\n'
    report+='2025-06-03公告（06-04生效）精确列出A007721/C007722/D022523，定义直销中心和网上直销系统，并规定本公司直销首次及追加申购各最低1元。因此按Owner本轮证据规则，三条direct_sales_eligibility=PROVEN，依据EXACT_SHARE_MANAGER_OFFICIAL_DIRECT_SALES_NOTICE。\n\n'
    report+='GENERIC_CAVEAT vs EXACT_SHARE_SPECIFIC_DIRECT_SALES_POSITIVE_EVIDENCE：当前销售页和2025-10-21招募说明书保留上线查询语句；该招募说明书日期确实晚于06-03公告，不能伪造先后。其通用查询语句没有明确取消三code直销资格。同一06-03公告第2页的尚未开通/暂停例外也完整保留，作为业务开通/暂停条件解释，不将其单独提升为某exact份额直销资格被撤销的证据。实际暂停/开放另由2026-09公告与当前精确页共同决定。\n\n'
    report+='A/C：09-18公告自09-21暂停申购、定投，当前两exact页均关闭，最终TEMPORARY_CURRENT_EXCLUSION。D：09-01公告自09-02恢复并限额，09-18表格明确“否”且第2(3)条继续09-01限制，当前D页开放，最终CURRENTLY_AVAILABLE / LIMITED_OPEN / OFFICIAL_CURRENT_POSITIVE。本轮三个精确临时公告目录74/73/18条全部保存，未出现09-18之后条目；该有界检查不冒称全站无限检索。\n\n'
    report+='D原文规则（仅去排版空白，PDF与原始text均保留）：\n\n- single_transaction_limit_rule：'+single+'\n- daily_cumulative_limit_rule：'+daily+'\n- daily_excess_rejection_rule：'+reject+'\n\n'
    report+='单基金账户、单日累计、含定投、按D份额独立计；单笔超过100限制。单日原文“不含100元”与“超过100元有权拒绝”并存，故daily边界不强行归一，limit_scope_status=PARTIAL，不将每日恰好100写成无条件可执行。该边界不改变存在正数限额申购的资格裁决。\n\n'
    report+='其余76条原字段逐值继承，NASDAQ58条没有重新研究或改写。即使Fresh Review PASS，本轮也禁止启动NASDAQ Phase B。SOURCE02仍NOT_PASS。\n\n```json\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n```\n'
    (D/(P+'.md')).write_bytes(report.encode('utf-8'))
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':
    build()
