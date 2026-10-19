"""Offline final10 revalidation; preserve every original field of the other69 rows."""
import collections, copy, csv, datetime, hashlib, importlib.util, io, json, pathlib, subprocess
from urllib.parse import urlsplit
D=pathlib.Path(__file__).resolve().parent
ROOT=D.parent.parent
P='FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018'
E=D/'evidence'/P
SOURCE='eaa6eb77ea1526378fb75a60c9558530eff564fc'
BASE='FUND-CURRENT-DIRECT-SALES-NASDAQ100-FINAL-20261018-results.csv'
FULL='FUND-CURRENT-DIRECT-SALES-NASDAQ100-FINAL10-CLOSURE-20261018-results.csv'
ELIGIBLE='FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-FINAL.csv'
NAV='FUND-NAV-SOURCE-NEXT-INPUT-20261018-FINAL.csv'
MANUAL=P+'-remaining-gaps.csv'
MATRIX='FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-FINAL10-OWNER-CLOSURE'
GAPS='FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-FINAL10-OWNER-CLOSURE.csv'
GROUPS=('DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT')
STATES=('CURRENTLY_AVAILABLE','TEMPORARY_CURRENT_EXCLUSION','INELIGIBLE','UNRESOLVED')
GFRMB='https://www.gffunds.com.cn/jjgg/zdsj/202610/P020261014313441350967.pdf'
GFRESUME='https://www.gffunds.com.cn/jjgg/zdsj/202610/P020261012571415396720.pdf'
GFUSD='https://www.gffunds.com.cn/jjgg/zdsj/202609/P020260910307983942745.pdf'
GFLEGAL='https://www.gffunds.com.cn/jjgg/flwj/202606/P020260605334094923477.pdf'
HTLIMIT='https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf'
HTLEGAL='https://www.huatai-pb.com/upload/pdf/1791544200281-796-1l38lx6bdbgkr.pdf'
BYNOTICE='http://www.byfunds.com/2026/wsnotice/20260924/86ef8dc72fc44fc1b4966c76acdaf383.pdf'

def read(n): return json.loads((D/n).read_text('utf-8-sig'))
def write(n,v): (D/n).write_bytes((json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def rows(n):
    with (D/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def js(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def csvwrite(n,data,fields=None):
    fields=fields or list(dict.fromkeys(k for r in data for k in r))
    with (D/n).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in data:w.writerow({k:js(v) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mtime(p):return datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat()
def counts(rs):return {s:sum(r['eligibility']==s for r in rs) for s in STATES}
def add_refs(r,k,vs):r[k]=js(list(dict.fromkeys(json.loads(r.get(k) or '[]')+vs)))

def build():
    blob=subprocess.check_output(['git','show',SOURCE+':docs/work-units/'+BASE],cwd=ROOT)
    assert blob==(D/BASE).read_bytes()
    baseline=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'),newline='')))
    original={r['share_code']:r for r in baseline}
    inputs={c:r for c,r in original.items() if r['target_index']=='NASDAQ100' and r['eligibility']=='UNRESOLVED'}
    assert set(inputs)=={r['share_code'] for r in rows(P+'-input.csv')}
    assert len(inputs)==10 and len(baseline)==len(original)==79
    browser=read('evidence/'+P+'/browser-observations.json')
    owner_notice=read('evidence/'+P+'/BY-owner-rendered-evidence.json')
    cutoff=max([x['observed_at'] for x in browser]+[mtime(E/'HT-019524-current.ax.txt'),owner_notice['codex_read_at']])
    evs=[];timeline=[];manual=[]
    def ev(c,suffix,group,url,file,locator,value,kind):
        p=E/file if file else None
        item=dict(evidence_id='F10-'+c+'-'+suffix,share_code=c,field_group=group,official_url=url,
                  source_type=kind,raw_path=p.relative_to(D).as_posix() if p else '',
                  retained_artifact_sha256=sha(p) if p else '',body_sha256=sha(p) if p and p.suffix in ('.pdf','.body') else 'NOT_EXPOSED_OR_DERIVED_ARTIFACT',
                  exact_locator=locator,observed_value=value,artifact_saved_at=mtime(p) if p else 'NOT_EXPOSED',
                  current_observation_cutoff=cutoff,financial_login=False,security_guard_bypass=False)
        evs.append(item);return item['evidence_id']
    def event(c,date,effective,kind,url,ref,note,current=False):
        listed_only=kind in ('LATEST_LIMIT_NOTICE_BODY_UNREAD','LATER_PROSPECTUS_LISTED_BODY_UNREAD')
        timeline.append(dict(share_code=c,announcement_date='UNVERIFIED' if listed_only else date,
                             directory_display_date=date if listed_only else '',effective_date=effective,event=kind,
                             observed_at=next(x['observed_at'] for x in browser if x['url']==url) if kind=='CURRENT_EXACT_API_SUSPENDED' else owner_notice['codex_read_at'] if kind=='LATEST_LIMIT_NOTICE_OWNER_RENDERED_ORIGINAL_READ' else 'NOT_EXPOSED_SEE_SOURCE_PROVENANCE',
                             official_url=url,source_ref=ref,scope_note=note,current_applicability=current))
    final=copy.deepcopy(baseline)
    for r in final:
        c=r['share_code']
        if c not in inputs:continue
        gf='广发' in r['manager_name'];ht='华泰' in r['manager_name'];by='宝盈' in r['manager_name']
        url=f'https://www.gffunds.com.cn/funds/?fundcode={c}' if gf else f'https://www.huatai-pb.com/products/zhishu/{c}/index.html' if ht else f'http://www.byfunds.com/fundDetail/{c}/index.html'
        r.update(direct_sales_eligibility='PROVEN',direct_sales_qualified='PROVEN',manager_own_direct_eligible='PROVEN',
                 checked_at=cutoff,current_check_cutoff=cutoff,status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_SOURCE',
                 status_as_of_semantics='Current official transaction evidence observed this session; NAVDATE and API cache memtime are not transaction status dates.',
                 source_retrieved_at='SEE_INDIVIDUAL_EVIDENCE_PROVENANCE',absence_rule_used='False',
                 current_official_product_url=url,unresolved_reason='',primary_unresolved_reason='',current_blocker='',
                 explicit_current_positive='False',conflict='False',conflict_resolution_note='',
                 final10_revision=P,final10_source_commit=SOURCE,final10_previous_eligibility=inputs[c]['eligibility'],
                 final10_previous_reason=inputs[c]['unresolved_reason'],final10_review_ref=P+'-accuracy-review.json',
                 final10_required_input_gate='SATISFIED_BY_OWNER_RENDERED_OFFICIAL_ORIGINAL',
                 official_access_paths_exhausted='False',business_status_resolved_this_round='YES',
                 final10_network_scope='BOUNDED_OFFICIAL_TARGET10; NO_EXHAUSTIVE_ALL_SITE_CLAIM',
                 effective_from='UNKNOWN_NOT_PUBLISHED_CURRENT_PAGE',final10_effective_date='UNKNOWN_NOT_PUBLISHED_CURRENT_PAGE',
                 final10_limit_semantics='',final10_potential_minimum_maximum_applicability_issue='False')
        direct=[];status=[];limit=[]
        if gf:
            direct.append(ev(c,'DIRECT',GROUPS[0],GFLEGAL,'GF-prospectus-202606.pdf',
                             'Physicalp54 own online direct sells this fund, personal-only; p60 explicit A/C CNY, F CNY and A/C USDspot subscription rules; p61 all five class/currency definitions; code join via Oct14 exact table.',
                             dict(manager_own_online_direct=True,personal_only=True,exact_code=c,share_class=r['share_class'],currency=r['currency'],proof='CLASS_CURRENCY_RULES_AND_EXACT_NOTICE_CODE_TABLE',legal_effective_date='NOT_PARSED',no_parent_only_inference=True),
                             'REUSED_PRIOR_MANAGER_OFFICIAL_PDF_ORIGINAL'))
            binding=ev(c,'OCT14-EXACT-TABLE',GROUPS[1],GFRMB,'GF-RMB-suspension-20261014.pdf',
                       'Both pages; exact five-code/class/currency table; RMB yes/yes/yes, USD -/-; section2 only RMB suspension.',
                       dict(announcement_date='2026-10-14',effective_date='2026-10-15',exact_code=c,
                            table_suspension_flag='-' if r['currency']=='USD' else '是',usd_dash_is_resumption=False),
                       'REUSED_PRIOR_OFFICIAL_PDF_ORIGINAL_RE_READ_THIS_ROUND')
            status.append(binding)
            event(c,'2026-10-14','2026-10-15','RMB_ONLY_SUSPENSION_USD_NOT_COVERED',GFRMB,binding,'USD dash is not a positive resumption or cancellation of Sep11 USD suspension.',r['currency']=='CNY')
            if r['currency']=='USD':
                payload=read('evidence/'+P+f'/GF-{c}-current-public-baseinfo.json');data=payload['data'][0]
                assert data['FUNDCODE']==c and data['MONEYTYPE']=='USD' and data['INTERNALTYPE']==r['share_class']
                assert data['FUNDSTATUS']=='暂停申购' and all(data[k]=='N' for k in ['BUYOPEN','ISOPEN','WEBISOPEN','FIXOPEN','WEBFIXOPEN'])
                api=f'https://www.gffunds.com.cn/apistore/JsonService?service=BaseInfo&method=Fund&op=queryFundByGFFundcode&fundcode={c}'
                status.append(ev(c,'CURRENT-API',GROUPS[1],api,f'GF-{c}-current-public-baseinfo.ax.txt',
                                 'Current exact official public JSON shown by normal browser: data[0] code/class/currency/status and five purchase flags.',
                                 {k:data[k] for k in ['FUNDCODE','INTERNALTYPE','MONEYTYPE','FUNDSTATUS','BUYOPEN','ISOPEN','WEBISOPEN','FIXOPEN','WEBFIXOPEN']}|dict(http_status='NOT_EXPOSED',cache_memtime_not_status_date=payload['memtime'],navdate_not_status_date=data['NAVDATE']),
                                 'MANAGER_OFFICIAL_PUBLIC_API_BROWSER_RENDERED'))
                status.append(ev(c,'SEPT10',GROUPS[1],GFUSD,'GF-USD-suspension-initial-web-observation.json',
                                 'Initial official web-tool PDF extraction, pages1-2; exact USD A000055/C006480 yes, RMB -; effective Sep11, resumption separately announced.',
                                 dict(announcement_date='2026-09-10',effective_date='2026-09-11',usd_exact_codes=['000055','006480'],raw_pdf_bytes='NOT_EXPOSED_BY_WEB_TOOL',later_attempt_timeout_separate=True),
                                 'RECORDED_OBSERVATION_OF_MANAGER_OFFICIAL_PDF_WEB_TOOL_EXTRACTION'))
                status.append(ev(c,'LATEST-DIRECTORY',GROUPS[1],next(x['url'] for x in browser if x.get('access_result')=='BOUNDED_LATEST_USD_DIRECTORY_READ'),
                                 'GF-current-USD-announcement-index.ax.txt','Bounded manager own current USD directory: latest relevant entry Sep10; current API independently controls.',
                                 dict(latest_relevant_announcement='2026-09-10',later_relevant_entry_identified=False,absence_is_not_positive=True),
                                 'MANAGER_OFFICIAL_RENDERED_ANNOUNCEMENT_DIRECTORY'))
                effective='2026-09-11';suspension='Own USD Sep10 notice effectiveSep11 plus current exact USD API pause flags; not inherited from RMB Oct15.'
                event(c,'2026-09-10',effective,'USD_EXACT_SUSPENSION',GFUSD,status[-2],'USD exact codes; separate chain from RMB.',True)
                event(c,'NOT_PUBLISHED','NOT_PUBLISHED','CURRENT_EXACT_API_SUSPENDED',api,status[1],'Observation timestamp only; cache memtime/NAV date not effective dates.',True)
            else:
                effective='2026-10-15';suspension='RMB Oct14 exact notice effectiveOct15; supersedes Oct13 resumption.'
                prior=ev(c,'OCT13-RESUMPTION',GROUPS[1],GFRESUME,'GF-RMB-resumption-20261012.pdf',
                         'Full three pages. Actual sent/effective date Oct13 despite URL filename containing Oct12; RMB A/C cap10, F cap100; all channels cumulative; each class separate.',
                         dict(actual_sent_date='2026-10-13',effective_date='2026-10-13',historic_cap_cny=100 if c=='021778' else 10,currently_active=False),
                         'REUSED_PRIOR_OFFICIAL_PDF_ORIGINAL_RE_READ_THIS_ROUND')
                status.append(prior)
                status.append(ev(c,'LATEST-DIRECTORY',GROUPS[1],next(x['url'] for x in browser if x.get('access_result')=='BOUNDED_LATEST_DIRECTORY_READ'),
                                 'GF-current-announcement-index.ax.txt','Current manager own directory latest relevant RMB suspension Oct14 after Oct13 resumption.',
                                 dict(latest_relevant_announcement='2026-10-14',later_relevant_resumption_identified=False),
                                 'MANAGER_OFFICIAL_RENDERED_ANNOUNCEMENT_DIRECTORY'))
                event(c,'2026-10-13','2026-10-13','RMB_RESUMPTION_WITH_LIMIT_SUPERSEDED',GFRESUME,prior,'Actual PDF date controls; filename Oct12 is not announcement date.',False)
            r.update(eligibility='TEMPORARY_CURRENT_EXCLUSION',purchase_status='TEMPORARILY_SUSPENDED',dca_status='TEMPORARILY_SUSPENDED',
                     evidence_basis='OFFICIAL_CURRENT_SUSPENSION',effective_from=effective,final10_effective_date=effective,
                     purchase_limit_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',purchase_limit_resolution='RESOLVED',
                     purchase_limit_amount='',purchase_limit_currency=r['currency'],purchase_limit_scope='Full exact-currency suspension; no positive purchase cap claimed.',
                     limit_scope_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',limit_effective_from='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',
                     suspension_reason=suspension,access_revalidation_result='CURRENT_OFFICIAL_EXACT_SUSPENSION_PROVEN',
                     direct_sales_provenance='PRIOR_OFFICIAL_PERSONAL_ONLINE_DIRECT_CLASS_CURRENCY_RULES_PLUS_EXACT_NOTICE_CODE_JOIN',
                     direct_sales_decision_authority='SPECIFIC_OFFICIAL_DIRECT_RULES_AND_EXACT_CLASS_CURRENCY_BINDING',
                     mainland_personal_eligible='PROVEN',final10_limit_semantics='No positive current limit used during complete suspension.')
        elif by:
            overview=(E/f'BY-{c}-overview.ax.txt').read_text('utf-8');sales=(E/f'BY-{c}-sales.ax.txt').read_text('utf-8')
            assert c in overview and r['official_share_name'] in overview and '正常交易' in overview and '起购金额： 1元' in overview
            assert '网上直销' in sales and '宝盈基金网上交易平台' in sales and 'fundcode='+c in sales
            direct.append(ev(c,'DIRECT',GROUPS[0],url,f'BY-{c}-sales.ax.txt',
                             'Exact code/name header and sales tab 网上直销/宝盈基金网上交易平台, exact buy/DCA href code; no login or purchase clicked.',
                             dict(exact_code=c,own_online_direct=True,purchase_href_code=c,share_class=r['share_class'],currency=r['currency']),
                             'MANAGER_OFFICIAL_NORMAL_BROWSER_RENDERED_PAGE'))
            status.append(ev(c,'CURRENT',GROUPS[1],url,f'BY-{c}-overview.ax.txt',
                             'Exact code/class/currency; 基金状态正常交易; 起购1元; exact code immediate-purchase and DCA links.',
                             dict(current_display='正常交易',minimum_cny=1,buy_link_present=True,dca_link_present=True,navdate_not_status_date='2026-10-15',effective_date_not_published=True),
                             'MANAGER_OFFICIAL_NORMAL_BROWSER_RENDERED_PAGE'))
            status.append(ev(c,'LATEST-DIRECTORY',GROUPS[1],url,f'BY-{c}-notices.ax.txt',
                             'Exact-product current notice directory; newest listed related transaction notice Sep24; full rendered original subsequently read from Owner screenshots.',
                             dict(latest_visible_related_notice='2026-09-24',official_pdf_url=BYNOTICE,body_read_via_owner_rendered_original=True,later_suspension_identified=False,scope='BOUNDED_EXACT_PRODUCT_DIRECTORY'),
                             'MANAGER_OFFICIAL_NORMAL_BROWSER_RENDERED_PAGE'))
            for suffix,file in [('P1','BY-owner-notice-20260924-p1.png'),('P1TAIL-P2','BY-owner-notice-20260924-p1tail-p2.png')]:
                limit.append(ev(c,'OWNER-SEPT24-'+suffix,GROUPS[2],BYNOTICE,file,
                                'Owner official PDF renderer screenshots overlap at p1 table/footnotes and together cover the complete two-page original; p1 exact A019736/C019737 table; section2(1) daily account/class cap, section2(2)-(4) conditions and p2 signature.',
                                owner_notice['notice_rules']|dict(exact_code=c,decision_authority='OWNER_EVIDENCE_ADMISSION',codex_direct_fetch_claimed=False,original_pdf_binary_retained=False),
                                'OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE'))
            status.extend(limit)
            r.update(eligibility='CURRENTLY_AVAILABLE',purchase_status='LIMITED_OPEN',dca_status='LIMITED_OPEN',evidence_basis='OFFICIAL_CURRENT_POSITIVE',
                     explicit_current_positive='True',purchase_limit_status='LIMIT_SCOPE_PARTIAL',purchase_limit_resolution='LIMIT_SCOPE_PARTIAL',
                     purchase_limit_amount='10',purchase_limit_currency='CNY',purchase_limit_scope=js(owner_notice['notice_rules']|dict(current_product_minimum_cny=1,channel_specific_additional_rules='NOT_ASSERTED',cross_sales_channel_aggregation='NOT_SEPARATELY_STATED')),
                     limit_scope_status='PARTIAL',limit_effective_from='2026-09-28',limit_status_as_of='2026-09-24',
                     effective_from='2026-09-28',final10_effective_date='2026-09-28',
                     direct_sales_provenance='CURRENT_EXACT_PRODUCT_OWN_ONLINE_DIRECT_TAB_AND_CODED_BUY_LINK',
                     direct_sales_decision_authority='EXACT_CURRENT_OFFICIAL_PRODUCT_RENDERED_PAGE',
                     mainland_personal_eligible='PROVEN',access_revalidation_result='OFFICIAL_CURRENT_EXACT_PAGE_READ_TRANSPORT_FAILURE_SEPARATE',
                     final10_limit_semantics='Owner complete rendered official original: each class, each fund account, single-day cumulative subscription including DCA <=10 CNY; >10 manager may refuse. Cross-sales-channel aggregation and channel-specific extra rules not separately stated. Current exact own-direct page minimum1/current positive independently proved.',
                     execution_constraint='FOLLOW_CORRESPONDING_SALES_INSTITUTION_RULES; NO_TRADE_EXECUTED')
            event(c,'NOT_PUBLISHED','UNKNOWN','EXACT_CURRENT_NORMAL_TRADING_AND_OWN_DIRECT',url,status[0],'Actual current page independently read per code; NAV date is not transaction-status date.',True)
            event(c,'2026-09-24','2026-09-28','LATEST_LIMIT_NOTICE_OWNER_RENDERED_ORIGINAL_READ',BYNOTICE,limit[0],'Official sent/effective dates read from Owner complete original screenshots; includes Sep24 15:00-after cutoff; per class/account daily cumulative <=10 incl DCA, no direct exemption stated.',True)
        else:
            page=f'HT-{c}-current.ax.txt' if (E/f'HT-{c}-current.ax.txt').exists() else f'HT-{c}-overview.ax.txt'
            text=(E/page).read_text('utf-8');assert c in text and '直销起购金额' in text and '10 元' in text
            direct.append(ev(c,'DIRECT-MINIMUM',GROUPS[0],url,page,
                             'Exact code and explicit 直销起购金额10元; product label正常开放. Distinguish displayed minimum from official current maximum.',
                             dict(exact_code=c,direct_sales_eligibility='PROVEN',field='PRODUCT_PAGE_MINIMUM_SUBSCRIPTION_AMOUNT',value_cny=10,first_or_additional='UNSPECIFIED',business_date='NOT_PUBLISHED'),
                             'CURRENT_OR_REUSED_SAME_DAY_EXACT_MANAGER_OFFICIAL_RENDERED_PAGE'))
            limit.append(ev(c,'SEPT22-MAXIMUM',GROUPS[2],HTLIMIT,'HT-current-limit-20260922.pdf',
                            'All three pages; exact A019524/C019525/I022664; section2 single fund account single/day cumulative>5 may reject; A/C/I combined, DCA included.',
                            dict(field='CURRENT_MAXIMUM_PURCHASE_LIMIT',cap_cny=5,threshold_inclusive=True,effective_date='2026-09-22',announcement_date='2026-09-22',single=True,daily_cumulative=True,per_fund_account=True,aggregation='A_C_I_COMBINED',dca_included=True,channel_scope='FUND_GENERAL_NO_DIRECT_EXEMPTION_STATED',minimum_changed_by_this_notice=False,positive_direct_range_proven=False),
                            'REUSED_MANAGER_OFFICIAL_PDF_ORIGINAL'))
            status.append(ev(c,'CURRENT-APPLICABILITY-GAP',GROUPS[1],HTLEGAL,'HT-current-legal-links.json',
                             'Current exact-product legal directory exposes Oct10 prospectus after Sep22 notice; body unavailable. No guessed minimum override, additional-subscription exception or stale/default-channel explanation.',
                             dict(prospectus_directory_date='2026-10-10',body_read=False,minimum_current_channel_scope='UNPROVEN',first_or_additional='UNPROVEN',minimum_waiver_or_override='UNPROVEN',actual_no_executable_amount_claimed=False),
                             'MANAGER_OFFICIAL_RENDERED_LEGAL_DIRECTORY_AND_EXPLICIT_MISSING_BODY'))
            r.update(eligibility='UNRESOLVED',purchase_status='UNRESOLVED',dca_status='UNRESOLVED',
                     evidence_basis='EXACT_DIRECT_QUALIFIED_CURRENT_FEASIBLE_PURCHASE_RANGE_NOT_PROVEN',
                     unresolved_reason='CURRENT_PURCHASE_STATUS_NOT_PROVEN',primary_unresolved_reason='CURRENT_PURCHASE_STATUS_NOT_PROVEN',
                     current_blocker='5元最高限额已证；产品页10元最低起购的当前渠道、首次/追加适用性及豁免/覆盖未证，尚不能证明自营直销存在正数可执行申购范围，也不宣称已证实无金额可下单。',
                     purchase_limit_status='CAP_PROVEN_MINIMUM_CURRENT_APPLICABILITY_UNRESOLVED',purchase_limit_resolution='SCOPE_PROVEN_DIRECT_FEASIBILITY_NOT_PROVEN',
                     purchase_limit_amount='5',purchase_limit_currency='CNY',purchase_limit_scope=js(dict(maximum_cny=5,displayed_direct_minimum_cny=10,minimum_first_or_additional='UNSPECIFIED',minimum_current_channel_applicability='UNPROVEN',single_and_daily=True,per_fund_account=True,aggregation='A_C_I_COMBINED',dca=True)),
                     limit_scope_status='MAXIMUM_SCOPE_PROVEN_MINIMUM_APPLICABILITY_UNRESOLVED',limit_effective_from='2026-09-22',limit_status_as_of='2026-09-22',
                     direct_sales_provenance='EXACT_OFFICIAL_PRODUCT_DIRECT_MINIMUM_RULE',direct_sales_decision_authority='EXACT_PRODUCT_DIRECT_RULE',
                     conflict='False',conflict_resolution_note='Minimum and maximum are different fields. Whether simultaneous current same-channel constraints eliminate every positive amount is unproven; neither override nor actual impossibility asserted.',
                     final10_potential_minimum_maximum_applicability_issue='True',final10_limit_semantics='PRODUCT_PAGE_MINIMUM_SUBSCRIPTION_AMOUNT versus CURRENT_MAXIMUM_PURCHASE_LIMIT; separate semantics, dates and channel applicability retained.',
                     business_status_resolved_this_round='NO',access_revalidation_result='OFFICIAL_EVIDENCE_READ_CURRENT_DIRECT_FEASIBLE_RANGE_UNPROVEN')
            event(c,'2026-09-22','2026-09-22','MAXIMUM5_ACI_COMBINED',HTLIMIT,limit[0],'No minimum override or direct exception stated; fund-level limited-open does not alone prove manager-direct feasible range.',True)
            event(c,'NOT_PUBLISHED','UNVERIFIED','PRODUCT_DISPLAYED_DIRECT_MINIMUM10',url,direct[0],'First/additional and current applicability not established.','UNVERIFIED')
            event(c,'2026-10-10','UNVERIFIED','LATER_PROSPECTUS_LISTED_BODY_UNREAD',HTLEGAL,status[0],'Do not pretend Sep22 notice is later than all current legal evidence.','UNVERIFIED')
            manual.append(dict(share_code=c,official_share_name=r['official_share_name'],manager=r['manager_name'],unresolved_reason=r['unresolved_reason'],
                               exact_official_url=url,status_or_limit_url=HTLIMIT,latest_legal_url=HTLEGAL,
                               PAGE_SECTION_TO_CHECK='直销起购金额；10/10招募说明书申购数额限制、网上直销与首次/追加申购；9/22公告其他提示事项',
                               EXPECTED_TEXT_OR_FIELD='证明同一份额、当前自营直销渠道存在正数申购范围：当前最低金额、首次/追加差异或有效豁免/覆盖规则；不能仅因正常开放或最高5元推断。',
                               current_blocker=r['current_blocker']))
        refs=list(dict.fromkeys(direct+status+limit));r['final10_evidence_refs']=js(refs);r['final10_source_refs']=js(list(dict.fromkeys(e['official_url'] for e in evs if e['share_code']==c)))
        r['source_refs']=r['final10_source_refs'];r['effective_date']=r['final10_effective_date'];r['official_name']=r['official_share_name']
        r['announcement_date']='2026-09-10' if gf and r['currency']=='USD' else '2026-10-14' if gf else '2026-09-22' if ht else '2026-09-24'
        r['suspension_status']='SUSPENDED' if gf else 'CURRENT_PURCHASE_POSITIVE' if by else 'DIRECT_PURCHASE_FEASIBILITY_UNPROVEN'
        r['direct_sales_scope']='MANAGER_OWN_PERSONAL_ONLINE_DIRECT' if gf else 'MANAGER_OWN_ONLINE_DIRECT' if by else 'MANAGER_DIRECT_EXACT_PRODUCT_RULE'
        for key,values in [('direct_sales_evidence_refs',direct),('direct_sales_evidence_ref',direct),('purchase_status_evidence_refs',status),('purchase_status_evidence_ref',status),('purchase_limit_evidence_refs',limit),('evidence_refs',refs)]:add_refs(r,key,values)
        add_refs(r,'current_source_urls',json.loads(r['final10_source_refs']))
    assert all(all(new[k]==v for k,v in old.items()) for old,new in zip(baseline,final) if old['share_code'] not in inputs)
    target=[r for r in final if r['share_code'] in inputs];available=[r for r in final if r['eligibility']=='CURRENTLY_AVAILABLE']
    csvwrite(FULL,final);csvwrite(P+'-results.csv',target);csvwrite(P+'-evidence.csv',evs);csvwrite(P+'-source-timeline.csv',timeline);csvwrite(ELIGIBLE,available);csvwrite(MANUAL,manual)
    owner=[]
    for oid,kind,url,codes,observation in [('OP001','OWNER_PROVIDED_OFFICIAL_URL',GFRMB,[r['share_code'] for r in target if '广发' in r['manager_name']],{}),('OP002','OWNER_PROVIDED_OFFICIAL_URL',HTLIMIT,[r['share_code'] for r in target if '华泰' in r['manager_name']],{}),('OP003','OWNER_PROVIDED_OFFICIAL_URL','http://www.byfunds.com/fundDetail/019736/index.html',['019736'],{}),('OP004','OWNER_PROVIDED_OFFICIAL_URL',BYNOTICE,['019736','019737'],dict(body_provided=False)),('OP005','OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE','http://www.byfunds.com/fundDetail/019736/index.html',['019736'],dict(exact_code='019736',state='正常交易',minimum_cny=1,buy='立即购买',direct='网上直销/宝盈基金网上交易平台/APP/微信公众号',nav_date_not_status_date='2026-10-15',screenshot_attached=False,provided_as='OWNER_TEXTUAL_OBSERVATION_OF_RENDERED_PAGE'))]:
        owner.append(dict(owner_evidence_id=oid,source_type=kind,official_url=url,share_codes=codes,decision_authority='OWNER_EVIDENCE_ADMISSION' if kind.endswith('PAGE') else 'OWNER_URL_DISCOVERY_ONLY_NOT_BUSINESS_STATE_PROOF',observation=observation,source_ref=P+'-owner-instruction.txt',source_sha256=sha(D/(P+'-owner-instruction.txt')),codex_direct_fetch_claimed=False))
    for i,image in enumerate(owner_notice['images'],6):
        owner.append(dict(owner_evidence_id=f'OP{i:03}',source_type='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE',official_url=image['official_url'],share_codes=image['share_codes'],decision_authority='OWNER_EVIDENCE_ADMISSION',observation=image['visible_facts'],source_ref=image['retained_path'],source_sha256=image['sha256'],codex_direct_fetch_claimed=False))
    csvwrite(P+'-owner-provenance.csv',owner)
    contracts={f['code']:f for f in json.loads((ROOT/'backend/pam/market/data/source01-v1.json').read_text('utf-8-sig'))['funds']}
    nav=[]
    for r in available:
        f=contracts.get(r['share_code']);nav.append(dict(parent_code=r['parent_code'],share_code=r['share_code'],manager=r['manager_name'],share_class=r['share_class'],currency=r['currency'],eligibility=r['eligibility'],existing_source01_contract='EXACT_CONTRACT_EXISTS' if f else 'NO_EXACT_CONTRACT',existing_nav_source_url=f['source_url'] if f else '',candidate_nav_source='',nav_source_gap='EXACT_CONTRACT_EXISTS_NO_NEW_ADMISSION' if f else 'MISSING_EXACT_SOURCE01_CONTRACT; adapter/refresh/fail-safe/admission not performed',current_result_ref=FULL+'#share_code='+r['share_code'],business_research_package_gate='RESEARCH_ONLY_NO_PRODUCTION_ADMISSION',production_admitted=False))
    csvwrite(NAV,nav)
    oldmatrix=rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-NASDAQ100-FINAL.csv');matrix=copy.deepcopy(oldmatrix)
    for r in target:
        for group in GROUPS:
            value={k:r[k] for k in (['direct_sales_eligibility','direct_sales_provenance'] if group==GROUPS[0] else ['eligibility','purchase_status','effective_from','current_blocker'] if group==GROUPS[1] else ['purchase_limit_status','purchase_limit_amount','purchase_limit_currency','purchase_limit_scope','limit_scope_status'])}
            matrix.append(dict(parent_code=r['parent_code'],share_code=r['share_code'],manager=r['manager_name'],field_group=group,source_role='FINAL10_OWNER_EVIDENCE_CURRENT_RESEARCH',source_priority='CURRENT_RESEARCH_OVERLAY',source_host=urlsplit(r['current_official_product_url']).hostname,source_url_or_endpoint=r['current_official_product_url'],http_method='SEE_INDIVIDUAL_PROVENANCE',identity_parameters=js({k:r[k] for k in ['share_code','share_class','currency']}),response_format='OFFICIAL_RAW_AND_RENDERED_RESEARCH',parser_or_locator=P+'-evidence.csv',business_date_semantics='Official business effective dates separately recorded; observation/NAV/API memtime not interchangeable.',refresh_cadence='NOT_IMPLEMENTED',freshness_rule='BOUNDED_CURRENT_OFFICIAL_CHECK; OWNER_RENDERED_ORIGINAL_ADMITTED',fallback_source=r['final10_source_refs'],terms_review_status='NOT_ADMITTED',fallback_validation_status='NOT_PRODUCTION_VALIDATED',http_method_basis='Actual retained provenance, not invented direct fetch.',access_status=r['access_revalidation_result'],validation_status='RESEARCH_ONLY_WITH_TRUE_HT_RESIDUALS',evidence_ref=P+'.json#/results/share_code='+r['share_code'],field_value_or_scope=js(value),adapter_contract_status='NOT_ADMITTED_BY_THIS_WORK_UNIT',notes='Historical rows preserved. Only target10 direct/status/limit overlay; SOURCE02 NOT_PASS.',evidence_ids=r['final10_evidence_refs'],current_check_cutoff=cutoff))
    csvwrite(MATRIX+'.csv',matrix)
    oldgaps=rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-NASDAQ100-FINAL.csv');gaps=copy.deepcopy(oldgaps);bycode={r['share_code']:r for r in target}
    for g in gaps:
        if g['share_code'] in inputs and g['field_group'] in GROUPS:
            r=bycode[g['share_code']];g.update(phase_b_gap_status='SEE_FINAL10_CURRENT_RESEARCH_OVERLAY',reason_not_fixed='Current direct/status/limit layers are separated in final10. Original adapter/source/refresh requirements remain unvalidated.',next_validation_needed='Read exact final10 layer and remaining gap before any adapter/admission work.',resolution_ref=P+'.json#/results/share_code='+r['share_code'])
    for r in target:
        for group in GROUPS:
            gap='CURRENT_DIRECT_FEASIBLE_RANGE_NOT_PROVEN' if r['eligibility']=='UNRESOLVED' and group==GROUPS[1] else 'EXPLICIT_CAP_PROVEN_CHANNEL_SPECIFIC_EXTRA_RULES_NOT_ASSERTED' if '宝盈' in r['manager_name'] and group==GROUPS[2] else 'BUSINESS_FACT_RESEARCH_PROVEN_PRODUCTION_NOT_ADMITTED'
            gaps.append(dict(share_code=r['share_code'],field_group=group,missing_requirement='FINAL10_LAYER_AND_SEPARATE_PRODUCTION_VALIDATION',candidate_source=r['current_official_product_url'],reason_not_fixed=gap,next_validation_needed=r['current_blocker'] if r['eligibility']=='UNRESOLVED' and group==GROUPS[1] else 'Retain downstream adapter/refresh/fail-safe/terms/admission gaps; inspect only explicitly unproven rule scope.',phase_b_gap_status=gap,current_operational_identity_blocking='NO',resolution_ref=P+'.json#/results/share_code='+r['share_code']))
    csvwrite(GAPS,gaps)
    write(MATRIX+'.json',dict(matrix_csv=MATRIX+'.csv',gaps_csv=GAPS,original_rows_preserved=len(oldmatrix),overlay_rows=len(matrix)-len(oldmatrix),only_field_groups=list(GROUPS),non_target69_original_rows_inherited=True,SOURCE02_STATUS='NOT_PASS',research_required_input_gate='SATISFIED_OWNER_RENDERED_OFFICIAL_ORIGINAL'))
    (D/(MATRIX+'.md')).write_bytes('当前final10研究overlay仅更新直销资格、申购状态、限额三组。历史来源行保留，不宣称旧endpoint本轮均可访问。原gap保留missing_requirement及非目标字段；当前业务证明与adapter、refresh、fail-safe、terms、production admission分别记录。宝盈9/24官方原公告完整渲染本由Owner截图准入，原件阅读缺项解除；华泰3条真实业务未决保留，SOURCE02保持NOT_PASS。\n'.encode('utf-8'))
    sp=[r for r in final if r['target_index']=='SP500'];ndx=[r for r in final if r['target_index']=='NASDAQ100'];unresolved=[r for r in ndx if r['eligibility']=='UNRESOLVED']
    summary=dict(RESULT='FUND_NASDAQ100_FINAL10_OWNER_EVIDENCE_CLOSURE_COMPLETE',OWNER_REQUESTED_RESULT='FUND_NASDAQ100_FINAL10_OWNER_EVIDENCE_CLOSURE_COMPLETE',
                 SOURCE_SHA=SOURCE,CURRENT_MAIN_SHA=read(P+'-baseline.json')['current_main_sha'],MAIN_DRIFT_CLASSIFICATION='NONE',TARGET_CODES=list(inputs),
                 GUANGFA={r['share_code']:r['eligibility'] for r in target if '广发' in r['manager_name']},HUATAI_PB={r['share_code']:r['eligibility'] for r in target if '华泰' in r['manager_name']},BAOYING={r['share_code']:r['eligibility'] for r in target if '宝盈' in r['manager_name']},
                 FINAL_NASDAQ100=counts(ndx),FINAL_79=counts(final),NASDAQ100_UNRESOLVED_CODES=[r['share_code'] for r in unresolved],NASDAQ100_CURRENT_DIRECT_SALES_SCOPE='PARTIAL' if unresolved else 'CLOSED',ALL_TARGET_DIRECT_SALES_BUSINESS_CLASSIFICATION='PARTIAL_CURRENT_POSITIVE_EVIDENCE_SCOPE',SP500_UNRESOLVED=sum(r['eligibility']=='UNRESOLVED' for r in sp),
                 CURRENT_ELIGIBLE_EXACT_SHARES=len(available),TOTAL_SOURCE01_CONTRACTS=len(contracts),SOURCE01_COVERED=sum(r['share_code'] in contracts for r in available),NEED_NAV_SOURCE=sum(r['share_code'] not in contracts for r in available),NAV_NEXT_INPUT_ROWS=len(nav),
                 THIRD_PARTY_BUSINESS_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',SECURITY_GUARD_BYPASS_USED='NO',SOURCE02_STATUS='NOT_PASS',INDEPENDENT_ACCURACY_REVIEW='SEE_HASH_BOUND_ACCURACY_REVIEW_FILE',
                 REQUIRED_OWNER_ORIGINALS=dict(GUANGFA='READ_REUSED_ORIGINAL_HASH_AND_CURRENT_WEB_TOOL',HUATAI_PB='READ_REUSED_OFFICIAL_ORIGINAL',BAOYING='READ_COMPLETE_OWNER_RENDERED_OFFICIAL_ORIGINAL_NOT_DIRECT_FETCH'),
                 CONSERVATION=dict(ROWS=len(final),UNIQUE_CODES=len({r['share_code'] for r in final}),DUPLICATES=0,MISSING=len(set(original)-{r['share_code'] for r in final}),EXTRA=len({r['share_code'] for r in final}-set(original)),NON_TARGET_ORIGINAL_FIELDS_INHERITED=len(final)-len(inputs)),
                 CURRENT_CHECK_CUTOFF=cutoff,BLOCKERS=['HT3 current minimum/channel/first-additional applicability and positive feasible direct range remain unproven.'],
                 BRANCH='fund-nasdaq100-final-10-owner-closure-20261018',PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',NEXT_ACTION='RETURN_TO_OWNER_WITH_ONLY_TRUE_RESIDUAL_BUSINESS_GAPS',
                 COMPLETION_CLAIMED=True,COMPLETION_SCOPE='BOUNDED_RESEARCH_AND_RESIDUAL_DISCLOSURE; NOT_ALL10_CLOSED',ALL10_CLOSED=False,PRODUCTION_ADMISSION='NOT_PERFORMED')
    artifacts=[P+x for x in ['.md','.json','-results.csv','-evidence.csv','-source-timeline.csv','-owner-provenance.csv','-input.csv','-remaining-gaps.csv','-accuracy-review.json','-accuracy-review.md','-sha256.json']]+[FULL,ELIGIBLE,NAV,MATRIX+'.csv',MATRIX+'.json',MATRIX+'.md',GAPS]
    limitations=['BY exact A/C current pages and direct channels independently proved; complete original notice read via two Owner screenshots. No Codex direct PDF fetch or original binary hash claimed.','BY limit10 per class/fund-account/day including DCA proved. Cross-sales-channel aggregation and channel-specific extra rules not separately stated; LIMIT_SCOPE_PARTIAL does not negate eligibility.','HT product minimum and current maximum are distinct fields. Neither automatic minimum override nor actual universal impossibility is asserted.','GF USD current explicit pause is independently proved; Sep10/Sep11 dates retained as initial official-web-extraction observation, not independent local binary original. RMB notice dash is not an USD resumption.','GF resumption filename includes Oct12; actual original sent/effective date is Oct13.','All other69 original fields, SOURCE01 and production code are inherited unchanged; no NAV adapters started.']
    write(P+'.json',dict(summary=summary,results=target,artifacts=artifacts,limitations=limitations,evidence_ref=P+'-evidence.csv',owner_provenance_ref=P+'-owner-provenance.csv',source_timeline_ref=P+'-source-timeline.csv',full79_ref=FULL))
    report='# Nasdaq100 final10 Owner官方证据复核（7条闭合，3条保留真实未决）\n\n'
    report+='本轮仅重判最新10条；其余69条原字段完整继承。广发5条当前均暂停：人民币270042/006479/021778自10-15暂停；美元000055/006480自09-11暂停，本轮各自官方BaseInfo仍明确暂停且所有购买开关N，未套用人民币状态。精确直销资格由既有官方招募说明书个人网上直销/类别币种申购规则与公告五代码表连接建立。\n\n'
    report+='重要日期纠正：恢复公告URL文件名含20261012，但原件送出与生效日期均为2026-10-13。A/C人民币历史上限10元、F100元，跨渠道累计、按份额独立；已被10-15全暂停覆盖，不作为当前正数额度。\n\n'
    report+='宝盈A019736/C019737各自精确HTTP页面均独立成功渲染，明确正常交易、1元起购、精确购买链接及网上直销。Owner后续提供官方公告完整两页渲染截图与A页面截图，分别哈希保存、单列OWNER_EVIDENCE_ADMISSION，不冒充Codex直接下载PDF，也不拿A代替C。9/24公告送出日期、A/C精确代码、9/28生效（即9/24日15:00之后）、每类份额每基金账户单日累计申购含定投不超过10元、超过10元管理人有权拒绝均已从两图重叠正文读明。两条CURRENTLY_AVAILABLE/LIMITED_OPEN，DCA LIMITED_OPEN。公告未另述跨销售渠道合并或直销豁免；对应销售机构规则仍适用，故限额scope保留PARTIAL。原来的必读公告缺项已解除，历史网络失败仅是访问元数据。\n\n'
    report+='华泰柏瑞3条direct仍PROVEN。产品页10元字段是最低起购，9/22公告5元字段是最高限额，A/C/I合并、单基金账户单笔及单日累计、含定投。缺最低金额当前渠道/首次追加/豁免适用性，未证明正数可执行直销范围。10/10更新招募说明书在当前法律目录中出现但原件未取得，不能声称9/22公告晚于全部法律证据，也不能无依据说最低10已被覆盖或实际所有金额都不可执行。三条CURRENT_PURCHASE_STATUS_NOT_PROVEN。\n\n'
    report+='| share_code | direct_sales_eligibility | purchase_status | purchase_limit_status | eligibility |\n|---|---|---|---|---|\n'
    report+=''.join('| '+' | '.join(r[k] for k in ['share_code','direct_sales_eligibility','purchase_status','purchase_limit_status','eligibility'])+' |\n' for r in target)
    report+='\n```json\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n```\n\nFresh Review单独存档，未自动放行；本轮未开始NAV adapter、未修改SOURCE01、未推送合并。\n'
    (D/(P+'.md')).write_bytes(report.encode('utf-8'))
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':build()
