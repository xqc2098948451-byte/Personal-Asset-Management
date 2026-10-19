"""Deterministic R2 exact-share decisions and all-79 artifact rebuild. Offline only."""
import collections, copy, csv, hashlib, importlib.util, json, re
from pathlib import Path
D=Path(__file__).resolve().parent;ROOT=D.parent.parent
P='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017';O='FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
sp=importlib.util.spec_from_file_location('old_common',D/(O+'-common.py'));c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)
BASE=c.read(P+'-baseline.json');OLD=c.read(O+'.json')['results']
LOG=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
R=c.records()
for r in LOG:R[r['request_id']]=dict(r,url=r['URL'],body_sha256=r.get('body_hash'))
DOC=c.read(P+'-doc-extraction.json')
for rid,meta in DOC.items():R[rid].update(meta)
NOW=max(r['request_end'] for r in LOG)
ROWS={r['share_code']:copy.deepcopy(r) for r in OLD}
EV=c.rows(O+'-evidence.csv');new_ev=[]
INV=c.read(P+'-manager-inventory.json');ALLINV=c.read(O+'-manager-inventory.json')
DOMAINS={x['manager_name']:x['official_domain'] for x in ALLINV}
REASONS={x['share_code']:x for x in c.rows(P+'-unresolved-reasons-before.csv')}

def proof(rid,pattern,claim,codes,kind,after=100):
    r=R[rid];assert c.sha(D/r['raw_path'])==r['body_sha256']
    text=c.norm((D/r['text_path']).read_text('utf-8'))
    match=re.search(pattern,text);source='SAVED_EXTRACTED_TEXT'
    if not match:
        text=c.norm(c.raw_text(r));match=re.search(pattern,text);source='RAW_RESPONSE_TEXT_INLINE_SCRIPT'
    assert match,(rid,pattern)
    quote=text[match.start():match.end()+after]
    eid=f'R2E{len(new_ev)+1:04d}'
    item=dict(evidence_id=eid,manager_name=ROWS[codes[0]]['manager_name'],share_codes=codes,
        request_id=rid,source_url=r['url'],retrieved_at=r.get('request_start',r.get('request_started_at')),
        HTTP_status=r['HTTP_status'],body_sha256=r['body_sha256'],raw_path=r['raw_path'],text_path=r['text_path'],
        text_sha256=c.sha(D/r['text_path']),locator='Exact normalized main text/JSON selector: '+pattern,
        observed_status=claim,effective_date='SEE_RESULT_EFFECTIVE_FROM_NOT_RETRIEVAL_DATE',quote=quote,
        quote_matching='NFKC and whitespace removal only; raw bytes unchanged',quote_match_source=source,
        covered_share_codes=codes,evidence_kind=kind,
        provenance='REUSED_OFFICIAL_RAW' if not rid.startswith('C') else 'R2_OFFICIAL_CAPTURE')
    new_ev.append(item);return eid

def current(code,qual,state,extra=()):
    r=ROWS[code];mr=[x for x in LOG if x['manager_name']==r['manager_name']]
    r.update(checked_at=NOW,current_check_cutoff=max(x['request_end'] for x in mr),
        current_check_request_ids=list(dict.fromkeys(r['current_check_request_ids']+[x['request_id'] for x in mr])),
        current_source_urls=list(dict.fromkeys(r['current_source_urls']+[x['URL'] for x in mr])),
        mainland_personal_eligible=True,manager_own_direct_eligible=True,direct_sales_qualified=True,
        personal_scope_evidence_refs=qual,manager_direct_scope_evidence_refs=qual,
        direct_sales_evidence_refs=qual,direct_sales_evidence_ref=qual,
        purchase_status_evidence_refs=state,purchase_status_evidence_ref=state,
        evidence_refs=list(dict.fromkeys(qual+state+list(extra))),r2_update='TARGETED_ELIGIBILITY_RESOLVED',
        status_as_of='NOT_SEPARATELY_PUBLISHED_ACTIVE_NOTICE_REVALIDATED',
        status_as_of_semantics='Dated effective official notice revalidated against current complete manager fund-specific announcement index; retrieval time is not publication/status date.',
        source_retrieved_at=max(x['request_start'] for x in mr),unresolved_reason='',primary_unresolved_reason='',
        conflict=False,absence_rule_used=False)
    return r

def scope(code,amount,types,aggregation,effective,refs,partial=True,status_as_of=None):
    r=ROWS[code]
    r.update(purchase_limit_amount=amount,purchase_limit_currency=r['currency'],limit_scope_type=types,
        aggregation_scope=aggregation,limit_effective_from=effective,
        limit_status_as_of=status_as_of or 'NOT_SEPARATELY_PUBLISHED_ACTIVE_NOTICE_REVALIDATED',
        purchase_limit_scope=dict(scope_types=types,**aggregation),
        purchase_limit_resolution='LIMIT_SCOPE_PARTIAL' if partial else 'FULLY_RESOLVED',
        purchase_limit_status='POSITIVE_AMOUNT_PROVEN_SCOPE_PARTIAL' if partial else 'POSITIVE_AMOUNT_AND_SCOPE_PROVEN',
        execution_constraint='LIMIT_SCOPE_PARTIAL' if partial else 'FULLY_RESOLVED',
        purchase_limit_evidence_refs=refs)

# Exactly the 47 unresolved codes are reconsidered; other terminal eligibility is immutable.
for code,oldreason in REASONS.items():
    r=ROWS[code];mr=[x for x in LOG if x['manager_name']==r['manager_name']]
    r.update(r2_update='TARGETED_REMAINS_UNRESOLVED',primary_reason_before=oldreason['primary_reason_before'],
        primary_unresolved_reason=oldreason['primary_reason_before'],r2_request_ids=[x['request_id'] for x in mr],
        mainland_personal_eligible='NOT_CLOSED_IN_CURRENT_EXACT_SCOPE',manager_own_direct_eligible='NOT_CLOSED_IN_CURRENT_EXACT_SCOPE',
        personal_scope_evidence_refs=[],manager_direct_scope_evidence_refs=[],r2_checked_at=NOW)
    if mr:
        r.update(checked_at=NOW,current_check_cutoff=max(x['request_end'] for x in mr),
            current_check_request_ids=list(dict.fromkeys(r['current_check_request_ids']+[x['request_id'] for x in mr])),
            current_source_urls=list(dict.fromkeys(r['current_source_urls']+[x['URL'] for x in mr])))
    if DOMAINS[r['manager_name']]=='www.efunds.com.cn':
        r['primary_unresolved_reason']='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE'
        r['unresolved_reason']='Exact anonymous ordinary transaction-status API discovered in retained current official HTML, but api.efunds.com.cn public-DNS preflight failed (C0005). No calendar/NAV/private/login API called; no current per-share individual/direct status established. USD legal center-only exclusion is not broadened to every own-direct channel.'
    if DOMAINS[r['manager_name']]=='www.wjasset.com':
        r['unresolved_reason']+=' R2 exact-share announcement categories both redirect to official error.jsp (C0026/C0027); no inferred negative result.'
    if DOMAINS[r['manager_name']]=='www.gtfund.com':
        r['unresolved_reason']+=' R2 official report directory is reachable; supplied GET search is ignored (identical bodies for distinct parent filters). No reliable targeted latest-status/qualification closure; no absence rule applied.'
    if DOMAINS[r['manager_name']]=='www.thfund.com.cn':
        r['unresolved_reason']+=' R2 root and UI status semantics are accessible, but unified public product API and announcement directory return WAF (C0008/C0009), not business evidence.'

# Five execution-constraint targets are independent of the seven inherited positive eligibilities.
dc_codes=['000834','008971']
dc_table=proof('A0035',r'下属基金份额的交易代码000834008971','Exact A/C table binds100CNY direct subscription cap',dc_codes,'LIMIT_SCOPE_EXACT_CODE_BINDING',110)
dc_scope=proof('A0035',r'投资人通过本公司直销渠道','Own-direct APP/site/WeChat/counter, single day/account/class, subscription+DCA aggregation',dc_codes,'LIMIT_SCOPE',285)
for code in dc_codes:
    scope(code,100,['SINGLE_DAY','SINGLE_ACCOUNT','MANAGER_DIRECT_ONLY','LARGE_SUBSCRIPTION'],
        dict(account='single fund account',period='single day',transactions='single or multiple subscription and DCA combined',share_classes='A and C counted separately',channels='all manager-own direct channels: APP, website, WeChat and direct counter',large_subscription_semantics='amount above100 may be rejected; positive100 remains available'),'2026-06-04',[dc_table,dc_scope],partial=False,status_as_of=ROWS[code]['limit_status_as_of'])
    ROWS[code].update(r2_update='LIMIT_SCOPE_ONLY_ELIGIBILITY_INHERITED',evidence_refs=list(dict.fromkeys(ROWS[code]['evidence_refs']+[dc_table,dc_scope])))

nf_codes=['016452','016453'];nf_ids=[]
nf_ids.append(proof('C0031',r'下属基金份额的代码016452016453021000','A/C10CNY; I1000 in this older notice is not used after separate I revision',nf_codes,'LIMIT_SCOPE_EXACT_CODE_BINDING',120))
nf_ids.append(proof('C0031',r'各类基金份额的申请金额每类单独计算','Per-class, single account/day, combined ordinary subscription/DCA/conversion-in; no explicit all-channel pooling statement',nf_codes,'LIMIT_SCOPE',420))
ni_table=proof('C0034',r'下属基金份额的代码021000该基金份额的限制金额200元','I021000200CNY; no sibling amount borrowing',['021000'],'LIMIT_SCOPE_EXACT_CODE_BINDING',50)
ni_scope=proof('C0034',r'本公司自2026年7月21日起','I single account/day, combined subscription/DCA/conversion-in; channel pooling not explicit',['021000'],'LIMIT_SCOPE',420)
for code in nf_codes+['021000']:
    refs=nf_ids if code!='021000' else [ni_table,ni_scope]
    scope(code,10 if code!='021000' else 200,['SINGLE_DAY','SINGLE_ACCOUNT','LARGE_SUBSCRIPTION'],
        dict(account='single fund account',period='single day',transactions='single and multiple ordinary subscription + DCA + conversion-in combined',share_classes='each class separately',channels='NOT_EXPLICITLY_STATED_WHETHER_CROSS_CHANNEL_POOLING',remaining_gap='explicit account aggregation across sales channels',large_subscription_semantics='personal oversized order may be partially confirmed; multiple orders sorted largest first within cap'),
        '2026-07-09' if code!='021000' else '2026-07-21',refs,partial=True,status_as_of=ROWS[code]['limit_status_as_of'])
    ROWS[code].update(r2_update='LIMIT_SCOPE_ONLY_ELIGIBILITY_INHERITED',r2_request_ids=[x['request_id'] for x in LOG if x['manager_name']==ROWS[code]['manager_name']],evidence_refs=list(dict.fromkeys(ROWS[code]['evidence_refs']+refs)))

# Morgan: active positive limited-subscription notices, own-direct exact-class/currency
# grant, full retained prospectuses and fresh current per-fund announcement indexes.
for codes,law,direct,index,positive in [
    (['017641','019305','017642','017643'],'A0041','C0011','C0002','A0040'),
    (['019172','019173','019174','019175'],'A0044','C0023','C0004','A0043')]:
    q=[proof(law,r'个人投资者:指依据有关法律法规规定可投资于证券投资基金的自然人','Eligible personal investor and investor definition in exact fund prospectus',codes,'OFFICIAL_PERSONAL_QUALIFICATION',220),
       proof(law,r'直销机构:摩根基金管理\(中国\)有限公司','Own manager is exact-fund direct seller',codes,'OFFICIAL_MANAGER_DIRECT_QUALIFICATION',150),
       proof(law,r'首次申购的单笔最低金额为1元人民币或1美元','Exact prospectus covers both currencies with positive minimum1',codes,'OFFICIAL_CURRENCY_SCOPE',180),
       proof(direct,r'下属分级基金的交易代码','Exact four-code direct-channel grant including USD shares, not borrowed RMB evidence',codes,'OFFICIAL_EXACT_DIRECT_GRANT',420),
       proof(direct,r'直销渠道\(直销柜台、网','Own direct counter/online/APP/WeChat expressly scoped; later global notice supersedes earlier300/30 caps',codes,'OFFICIAL_EXACT_DIRECT_GRANT',430)]
    ix=proof(index,r'<items>','Fresh complete current first page includes the active July27 cap and all newer fund notices through August31; older pages precede the cap; pinned holiday notice checked separately',codes,'CURRENT_NOTICE_VERSION_CHECK',3150)
    state=proof(positive,r'下属分级基金的交易代码','Active latest positive10CNY/1USD cap by exact table, not a full suspension',codes,'OFFICIAL_CURRENT_POSITIVE_REVALIDATED',450)
    agg=proof(positive,r'投资者单个基金账户单个人民币份额类别的单日申购','Daily per fund account/class combined subscription/DCA/conversion-in; USD follows its own explicit1USD clause',codes,'LIMIT_SCOPE',350)
    for code in codes:
        r=current(code,q,[state,ix],[agg]);r.update(eligibility='CURRENTLY_AVAILABLE',evidence_basis='OFFICIAL_CURRENT_POSITIVE',purchase_status='LIMITED_OPEN',explicit_current_positive=True,effective_from='2026-07-27',direct_sales_positive_evidence_date='2026-07-10',conflict_resolution_note='The later2026-07-27 all-investor notice includes direct investors and supersedes the2026-07-10 direct300CNY/30USD cap. No later business restriction in the successfully retrieved current fund-specific directory; source dates remain distinct from retrieval.')
        scope(code,10 if r['currency']=='CNY' else 1,['SINGLE_DAY','SINGLE_ACCOUNT','LARGE_SUBSCRIPTION'],dict(account='single fund account',period='single day',share_classes='each currency/class independently',transactions='subscription and DCA combined; CNY also conversion-in',channels='general investor notice includes own direct; explicit cross-channel pooling wording not published'), '2026-07-27',[state,agg],partial=True)

# Harvest: exact five-column permanent-until-further-notice suspension, not a holiday
# or generic disabled buy button. The retained law is manager-authored official filing.
js_codes=['016532','016533','021838','016534','016535']
jq=[proof('A0164',r'个人投资者:指依据有关法律法规规定可投资于证券投资基金的自然人','Personal investor scope in current exact-fund law',js_codes,'REUSED_OFFICIAL_PERSONAL_QUALIFICATION',170),
    proof('A0164',r'对于人民币份额的申购,投资者通过嘉实基金管理有限公司网上直销','RMB A/C/I own direct grant; classes defined by same exact fund law',js_codes,'REUSED_OFFICIAL_MANAGER_DIRECT_QUALIFICATION',500),
    proof('A0164',r'对于美元份额的申购','Separate USD own direct grant, no RMB-to-USD borrowing',js_codes,'REUSED_OFFICIAL_CURRENCY_SCOPE',500)]
js_state=proof('C0048',r'下属分级基金的交易代码016532016533021838016534016535','Exact five codes all suspend ordinary subscription and DCA',js_codes,'OFFICIAL_CURRENT_SUSPENSION',110)
js_term=proof('C0048',r'恢复办理本基金的申购','Open-ended suspension until later announcement, not temporary holiday text',js_codes,'OFFICIAL_CURRENT_SUSPENSION',100)
js_ix=proof('C0046',r'"currentPage":1','Fresh current keyword subscription directory: newest2026-02-03 full suspension; exact parent product1950',js_codes,'CURRENT_NOTICE_VERSION_CHECK',1000)
for code in js_codes:
    r=current(code,jq,[js_state,js_term,js_ix]);r.update(eligibility='TEMPORARY_CURRENT_EXCLUSION',evidence_basis='OFFICIAL_CURRENT_SUSPENSION',purchase_status='TEMPORARILY_SUSPENDED',explicit_current_positive=False,effective_from='2026-02-03',suspension_reason='Official exact five-share full ordinary-subscription suspension until later notice',purchase_limit_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',purchase_limit_resolution='NOT_APPLICABLE',purchase_limit_amount=None,purchase_limit_evidence_refs=[],execution_constraint='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',direct_sales_positive_evidence_date='2026-08-11')

# CCB: decoded current official .doc law and exact five-code notice. Direct CNY A/C
# exception50 supersedes Aug13 direct10000; D10 and USD1 use their exact table scope.
cc_codes=['012751','539001','012753','012752','023422']
cq=[proof('A0038',r'个人投资者:指依据有关法律法规规定可投资于证券投资基金的自然人','Personal investor scope in exact current August2026 law',cc_codes,'OFFICIAL_PERSONAL_QUALIFICATION',260),
    proof('A0038',r'本基金直销机构为基金管理人直销柜台以及网上交易平台','Fund-specific manager-own direct channels',cc_codes,'OFFICIAL_MANAGER_DIRECT_QUALIFICATION',120),
    proof('A0038',r'1、A类份额人民币、C类份额人民币、D类份额人民币:','Explicit A/C/D CNY and A/C USD direct platform minimum1, exact class/currency scope',cc_codes,'OFFICIAL_CURRENCY_SCOPE',650)]
cc_state=proof('C0055',r'下属分级基金的交易代码012751539001012753012752023422','Latest positive exact table: USD A/C1, RMB A/C/D10 before own-direct A/C exception',cc_codes,'OFFICIAL_CURRENT_POSITIVE_REVALIDATED',155)
cc_except=proof('C0055',r'针对在建信基金直销渠道投资','Explicit own-direct CNY A539001/C012752 exception50, not10; excludes D/USD exception borrowing',['539001','012752'],'OFFICIAL_CURRENT_POSITIVE_DIRECT_EXCEPTION',210)
cc_general=proof('C0055',r'自2026年8月20日起,除了提示事项中的','General exact scope of CNY D10 and USD A/C1; daily account/class cumulative',cc_codes,'LIMIT_SCOPE',460)
cc_ix=proof('C0050',r'"date":"2026-08-19"','Fresh complete latest subscription notice index selects Aug19 over Aug12 and older notices',cc_codes,'CURRENT_NOTICE_VERSION_CHECK',550)
for code in cc_codes:
    states=[cc_state,cc_ix]+([cc_except] if code in ['539001','012752'] else [])
    r=current(code,cq,states,[cc_general]);r.update(eligibility='CURRENTLY_AVAILABLE',evidence_basis='OFFICIAL_CURRENT_POSITIVE',purchase_status='LIMITED_OPEN',explicit_current_positive=True,effective_from='2026-08-20',direct_sales_positive_evidence_date='2026-08-04',conflict_resolution_note='Aug19 notice effectiveAug20 supersedes Aug12 direct10000: own-direct CNY A/C50, D10, USD A/C1. Table alone would miss the A/C exception; - in prior direct table is not treated as ineligibility/zero.')
    amount=50 if code in ['539001','012752'] else (1 if r['currency']=='USD' else 10)
    scope(code,amount,['SINGLE_DAY','SINGLE_ACCOUNT','LARGE_SUBSCRIPTION']+(['MANAGER_DIRECT_ONLY'] if code in ['539001','012752'] else []),dict(account='single fund account',period='single day',share_classes='each class separately',transactions='single or multiple ordinary subscription + DCA cumulative',channels='own-direct A/C exception expressly scoped; global D/USD cap; cross-channel pooling wording not explicit'),'2026-08-20',states+[cc_general],partial=True)

def main():
    # Source objects have fixed identity; append only R2 fields to inherited terminal rows.
    for code,r in ROWS.items():
        r.setdefault('r2_update','INHERITED_TERMINAL_REGRESSION_ONLY')
        r.setdefault('primary_reason_before',REASONS.get(code,{}).get('primary_reason_before',''))
        r.setdefault('primary_unresolved_reason','')
    rows=[ROWS[x['share_code']] for x in OLD]
    for item in new_ev:
        for code in item['share_codes']:EV.append(dict(item,share_code=code))
    c.csv_write(P+'-evidence.csv',EV)
    c.csv_write(P+'-results.csv',rows)
    statuses={'available':'CURRENTLY_AVAILABLE','temporary-exclusion':'TEMPORARY_CURRENT_EXCLUSION','ineligible':'INELIGIBLE','unresolved':'UNRESOLVED'}
    subsets={k:[r for r in rows if r['eligibility']==v] for k,v in statuses.items()}
    for name,subset in subsets.items():c.csv_write(P+'-'+name+'.csv',subset,fields=list(rows[0])+list(dict.fromkeys(k for r in rows for k in r if k not in rows[0])))
    scope_rows=[]
    for code in BASE['targeted_limit_scope']:
        r=ROWS[code]
        scope_rows.append({k:r.get(k) for k in ['share_code','manager_name','eligibility','purchase_limit_amount','purchase_limit_currency','limit_scope_type','aggregation_scope','execution_constraint','purchase_limit_resolution','limit_effective_from','limit_status_as_of','purchase_limit_evidence_refs']})
        scope_rows[-1].update(effective_from=r['limit_effective_from'],status_as_of=r['limit_status_as_of'])
    c.csv_write(P+'-limit-scope.csv',scope_rows)
    c.csv_write('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv',subsets['available'])
    src_path=ROOT/'backend/pam/market/data/source01-v1.json';src=json.loads(src_path.read_text('utf-8-sig'));contracts={x['code']:x for x in src['funds']}
    nav=[]
    for r in subsets['available']:
        x=contracts.get(r['share_code']);nav.append(dict(parent_code=r['parent_code'],share_code=r['share_code'],manager=r['manager_name'],currency=r['currency'],share_class=r['share_class'],eligibility=r['eligibility'],existing_source01_contract='EXACT_CODE_COVERED' if x else 'NO_EXACT_CONTRACT',existing_nav_source_url=x['source_url'] if x else '',candidate_nav_source='',nav_source_gap='EXISTING_EXACT_SOURCE01_CONTRACT' if x else 'MISSING_EXACT_SOURCE01_CONTRACT; adapter/refresh/fail-safe/source-admission not performed',phase_b_r2_result_ref=P+'.json#/results/share_code='+r['share_code']))
    c.csv_write('FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv',nav)
    managers=[]
    for m in ALLINV:
        rs=[r for r in rows if r['manager_name']==m['manager_name']];logs=[x for x in LOG if x['manager_name']==m['manager_name']]
        managers.append(dict(manager_name=m['manager_name'],official_domain=m['official_domain'],share_count=len(rs),targeted_unresolved=sum(r['share_code'] in REASONS for r in rs),targeted_limit_scope=sum(r['share_code'] in BASE['targeted_limit_scope'] for r in rs),**{s:sum(r['eligibility']==s for r in rs) for s in statuses.values()},r2_source_attempts=len(logs),request_ids=[x['request_id'] for x in logs],remaining_codes=[r['share_code'] for r in rs if r['eligibility']=='UNRESOLVED'],remaining_gaps=list(dict.fromkeys(r['unresolved_reason'] for r in rs if r['eligibility']=='UNRESOLVED'))))
    c.csv_write(P+'-manager-summary.csv',managers)
    audit=[]
    for code in BASE['targeted_unresolved']:
        r=ROWS[code];audit.append(dict(share_code=code,target_index=r['target_index'],manager_name=r['manager_name'],before='UNRESOLVED',primary_reason_before=r['primary_reason_before'],final=r['eligibility'],primary_reason_final=r['primary_unresolved_reason'],personal_scope=r['mainland_personal_eligible'],direct_scope=r['manager_own_direct_eligible'],evidence_refs=r['evidence_refs'],r2_request_ids=[x['request_id'] for x in LOG if x['manager_name']==r['manager_name']],remaining_blocker=r['unresolved_reason']))
    c.csv_write(P+'-targeted-audit.csv',audit)
    counts=dict(collections.Counter(r['eligibility'] for r in rows))
    network=dict(NETWORK_REQUESTS=len(LOG),FAILURES=sum((r['HTTP_status'] is None or r['HTTP_status']>=400 or r['host_stop']) for r in LOG),REDIRECTS=sum(bool(r['redirects']) for r in LOG),RETRIES=sum(r['retry_count'] for r in LOG),SEARCH_LOCATOR_QUERIES=19,THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',COMPLETE_VALID_RETAINED_PAGES_REDOWNLOADED=2)
    review=c.read(P+'-accuracy-review.json') if (D/(P+'-accuracy-review.json')).exists() else {'status':'PENDING_FRESH_REVIEW'}
    summary=dict(RESULT='FUND_CURRENT_DIRECT_SALES_PHASEB_R2_COMPLETE',SOURCE_PHASEB_SHA=BASE['source_phaseb_sha'],INPUT_ROWS=len(rows),STARTING=BASE['starting_counts'],TARGETED_UNRESOLVED=len(BASE['targeted_unresolved']),TARGETED_LIMIT_SCOPE=len(BASE['targeted_limit_scope']),UNRESOLVED_REASON_COUNTS_BEFORE=BASE['unresolved_reason_counts_before'],FINAL={**counts,'OFFICIAL_CURRENT_POSITIVE':sum(r['eligibility']=='CURRENTLY_AVAILABLE' and r['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE' for r in rows),'NO_CURRENT_RESTRICTION_PUBLISHED':sum(r['eligibility']=='CURRENTLY_AVAILABLE' and r['evidence_basis']=='NO_CURRENT_RESTRICTION_PUBLISHED' for r in rows)},BY_TARGET={t:{s:sum(r['eligibility']==s for r in rows if r['target_index']==t) for s in statuses.values()} for t in ['SP500','NASDAQ100']},LIMIT_SCOPE=dict(FULLY_RESOLVED=sum(r['purchase_limit_resolution']=='FULLY_RESOLVED' for r in scope_rows),PARTIAL=sum(r['purchase_limit_resolution']=='LIMIT_SCOPE_PARTIAL' for r in scope_rows),UNRESOLVED=sum(r['purchase_limit_resolution'] not in ['FULLY_RESOLVED','LIMIT_SCOPE_PARTIAL'] for r in scope_rows)),CURRENT_ELIGIBLE_EXACT_SHARES=len(nav),ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01=sum(r['share_code'] in contracts for r in subsets['available']),ELIGIBLE_SHARES_NEED_NAV_SOURCE=sum(r['share_code'] not in contracts for r in subsets['available']),NAV_NEXT_INPUT_ROWS=len(nav),SOURCE02_BUSINESS_UNIVERSE_STATUS='PARTIAL' if counts.get('UNRESOLVED') else 'CLOSED_CURRENT_DIRECT_SALES_SCOPE',SOURCE02_STATUS='NOT_PASS',NETWORK=network,CONSERVATION=dict(ROWS=len(rows),UNIQUE_CODES=len(ROWS),DUPLICATES=len(rows)-len(ROWS),MISSING=len(set(BASE['original_decisions'])-set(ROWS)),EXTRA=len(set(ROWS)-set(BASE['original_decisions']))),INDEPENDENT_ACCURACY_REVIEW=review['status'],BRANCH='fund-current-direct-sales-phase-b-r2-20261017',PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',NAV_ADAPTER='NOT_PERFORMED',NEXT_ACTION='RETURN_TO_OWNER_FOR_REMAINING_DIRECT_SALES_GAPS' if counts.get('UNRESOLVED') else 'RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE')
    c.write(P+'.json',dict(summary=summary,source01_join=dict(path=src_path.relative_to(ROOT).as_posix(),sha256=c.sha(src_path),covered_codes=[r['share_code'] for r in subsets['available'] if r['share_code'] in contracts],needs_nav_codes=[r['share_code'] for r in subsets['available'] if r['share_code'] not in contracts]),checked_at=NOW,results=rows,scope_boundary='47 unresolved eligibility targets + five positive-limit scope targets; other terminal shares regression only; R5/runtime unchanged',known_process_deviations=[dict(request_id='C0003',prior_request_id='A0012',url=R['C0003']['url'],prior_body_sha256=R['A0012']['body_sha256'],body_sha256=R['C0003']['body_sha256'],deviation='Complete valid retained Tianhong root downloaded again before cross-round guard; only Drupal dynamic tokens differ; not independent business corroboration'),dict(request_id='C0006',prior_request_id='A0040',url=R['C0006']['url'],prior_body_sha256=R['A0040']['body_sha256'],body_sha256=R['C0006']['body_sha256'],deviation='Complete retained Morgan official notice downloaded again before cross-round guard; byte-identical duplicate; not independent corroboration')],business_blockers=[m for m in managers if m['UNRESOLVED']]))
    report='# FUND CURRENT DIRECT SALES — GAP CLOSURE R2\n\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n\n'
    report+='All79 rows are rebuilt from the exact PhaseB candidate. Five limit targets are not eligibility reclassifications. New positive outcomes rely on active dated exact-share limit notices revalidated against successfully accessed current manager-specific directories; no absence-rule promotion is used.\n\n'
    report+='CCB direct CNY A/C cap is50, not the general table10. USD1 applies only to each exact listed USD class. Morgan current10CNY/1USD supersedes older direct300/30. Harvest five-share open-ended full suspension is temporary exclusion.\n\n'
    report+='Limit targets: DCFund2 fully resolved; NF3 account/day/class/transaction scope clarified but cross-channel pooling remains partial. Positive eligibility is retained.\n\n'
    report+='Known request-discipline deviations: two complete valid retained official pages were downloaded again before the cross-round reuse guard. C0003 repeats A0012 Tianhong root with only Drupal dynamic token changes; C0006 repeats A0040 Morgan notice byte-for-byte. Both requests are logged and neither is counted as independent business corroboration. The independent reviewer found the initially omitted C0003 disclosure; automated cross-round audit now enumerates both. Search is discovery only; quoted evidence comes from saved official raw.\n\n'
    report+='Research date is the actual capture time in request manifest. The20261017 artifact suffix denotes the fixed source universe and does not backdate R2 captures. Retrieval time is never substituted for official publication/effective/status date.\n\n'
    report+='Business gaps remain for: '+', '.join(m['manager_name']+'('+str(m['UNRESOLVED'])+')' for m in managers if m['UNRESOLVED'])+'. Technical failures and ignored/static search parameters produce no business-negative inference.\n'
    (D/(P+'.md')).write_text(report,encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
