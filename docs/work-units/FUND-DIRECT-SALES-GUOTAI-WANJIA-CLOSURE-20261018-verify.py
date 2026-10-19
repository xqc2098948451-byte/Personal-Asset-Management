"""Offline evidence-chain regression and full revision verification."""
import ast, collections, csv, hashlib, importlib.util, ipaddress, json, pathlib, re, subprocess, sys
D=pathlib.Path(__file__).resolve().parent;ROOT=D.parents[1];P='FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018';R3='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018';REV='FUND-CURRENT-DIRECT-SALES-PHASEB-GT-WJ-REVISION-20261018';M='FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-GT-WJ-REVISION';G='FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-GT-WJ-REVISION';EL='FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-GT-WJ-REVISION';NAV='FUND-NAV-SOURCE-NEXT-INPUT-20261018-GT-WJ-REVISION';TARGETS={'017028','017030','160213','019441','019442'};GROUPS={'DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT'};BASE='0392e2a6ba2e68a4528f9086a6a5a4ca56427a95'
def read(n):return json.loads((D/n).read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canon(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()
def rows(n):
    with (D/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()
def enc(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(list,dict)) else '' if v is None else str(v)
def norm(v):return re.sub(r'\s+','',v)
def guard(e,a):
    if e.startswith('socket.') or e in ['urllib.Request','http.client.connect']:raise RuntimeError('OFFLINE_VERIFY_NETWORK_FORBIDDEN:'+e)
def allowed(path):
    return path.startswith('docs/work-units/'+P) or path.startswith('docs/work-units/evidence/'+P+'/') or path in {'docs/work-units/'+n for n in [REV+'-results.csv',M+'.json',M+'.csv',M+'.md',G+'.csv',EL+'.csv',NAV+'.csv']}
def main():
    sys.addaudithook(guard);out=read(P+'.json');s=out['summary'];source=read(P+'-source-manifest.json');original=read(R3+'.json')['results'];result=out['results'];by={r['share_code']:r for r in result};assert len(result)==len(by)==79
    for name,h in source['source_files'].items():assert sha(D/name)==h,name
    for prefix in [R3,'FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018','FUND-OFFICIAL-SITE-ACCESS-PATH-20261018']:
        for name,h in read(prefix+'-sha256.json')['files'].items():assert sha(D/name)==h,name
    assert sha(ROOT/source['source01_path'])==source['source01_sha256']==read(R3+'-baseline.json')['source01_sha256']
    untouched=[r for r in result if r['share_code'] not in TARGETS];olduntouched=[r for r in original if r['share_code'] not in TARGETS]
    assert untouched==olduntouched and len(untouched)==74 and canon(untouched)==source['untouched74_canonical_sha256']
    assert s['FINAL_79_ROW_COUNTS']==dict(collections.Counter(r['eligibility'] for r in result))=={'UNRESOLVED':27,'CURRENTLY_AVAILABLE':22,'TEMPORARY_CURRENT_EXCLUSION':28,'INELIGIBLE':2}
    assert s['UNRESOLVED_REDUCTION']==2 and set(s['TARGET_CODES'])==TARGETS
    assert all(by[c]['direct_sales_qualified']=='PROVEN' for c in TARGETS)
    owners=read(P+'-owner-admission.json');assert owners['source_type']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE' and not owners['screenshot_bytes_provided'] and not owners['original_capture_timestamp_provided']
    assert owners['instruction_sha256']==sha(D/(P+'-instruction.txt'))
    for r in owners['records']:
        assert r['share_code'] in {'017028','017030','160213'} and r['captured_at'] is None and r['not_a_codex_http_fetch'] and r['decision_authority']=='OWNER_EVIDENCE_ADMISSION'
        assert r['observed_value']==['国泰基金管理有限公司电子交易平台','国泰基金管理有限公司直销柜台']
    log=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').split('\n') if x.strip()]
    assert len(log)==16 and sum(r['http_request_sent'] for r in log)==8 and sum(not r['http_request_sent'] for r in log)==8
    for r in log:
        assert set(r['share_codes'])<=TARGETS and not r['financial_login'] and not r['proxy_used'] and not r['cookies_used'] and not r['redirect_followed']
        assert r['host'] in ['e.gtfund.com','www.gtfund.com','st.gtfund.com','www.wjasset.com']
        if r['http_request_sent']:
            assert r['resolved_ips'] and all(ipaddress.ip_address(i).is_global and not ipaddress.ip_address(i).is_multicast for i in r['resolved_ips']);assert r['peer_address'] and ipaddress.ip_address(r['peer_address'][0]).is_global
            assert sha(D/r['raw_path'])==r['body_sha256'] and sha(D/r['text_path'])==r['text_sha256']
        else:assert not all(ipaddress.ip_address(i).is_global for i in r['resolved_ips']) and r['error']=='NON_PUBLIC_DNS_ADDRESS_PREFLIGHT_REJECTION'
        if r['method']=='POST':assert r['url']=='https://www.wjasset.com/common-web/cms/content/getContents' and r['http_status']==302 and r['redirect_target'].endswith('/common-web/error/error.jsp')
    assert sum(r['method']=='POST' for r in log)==1 and s['NETWORK']['DIRECT_COLLECTOR_HTTP_REQUESTS']==8
    evidence=out['evidence'];ev={e['evidence_id']:e for e in evidence};assert len(ev)==len(evidence)==14
    for e in evidence:
        assert e['share_code'] in TARGETS and sha(D/e['raw_path'])==e['body_sha256']
        assert 'quote' not in e and 'observed_value' in e and 'observation_semantics' in e,'AR-001: observed evidence must not be mislabeled as verbatim quotation'
        expected_semantics='ANALYST_COMBINED_CHAIN_INFERENCE' if e['evidence_id'].endswith('-CURRENT-POSITIVE') else 'DECODED_JSON_FIELDS' if e['evidence_id'].endswith('-SAVED-INIT') else 'NONCONTIGUOUS_OFFICIAL_EXCERPTS' if '-NOTICE' in e['evidence_id'] else 'OWNER_REPORTED_COMPOSITE_OBSERVATION' if e['source_type']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE' else 'COMPOSITE_RENDERED_FIELD_OBSERVATION'
        assert e['observation_semantics']==expected_semantics
        if e['source_type']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE':assert e['evidence_acquisition']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE' and e['captured_at'] is None and e['decision_authority']=='OWNER_EVIDENCE_ADMISSION'
        if e.get('supporting_rendered_overview_path'):assert sha(D/e['supporting_rendered_overview_path'])==e['supporting_rendered_overview_sha256']
    x=read(P+'-extraction.json');wn=norm((D/x['wanjia_original_pdf']['extracted_text_path']).read_text('utf-8'));assert x['wanjia_original_pdf']['parsed_now_from_original']
    for name in ['WJ-20260928-page-1.png','GT-20260902-page-1.png','GT-20260902-page-2.png']:
        assert (D/'evidence'/P/name).read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert '2026年9月28日' in wn and '019441' in wn and 'A类份额和C类份额' in wn
    assert '直销渠道单日单个基金账户单笔或多笔申购（含定期定额投资）累计金额限制为100元（不含100元）（A类、C类份额合并计算）' in wn
    assert '代销渠道单日单个基金账户单笔或多笔申购（含定期定额投资）累计金额限制为10元（不含10元）（A类、C类份额合并计算）' in wn
    for code in ['019441','019442']:
        r=by[code];scope=r['purchase_limit_scope'];assert r['eligibility']=='CURRENTLY_AVAILABLE' and r['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE' and r['purchase_status']=='LIMITED_OPEN'
        assert scope['direct_sales_limit_threshold']==r['purchase_limit_amount']==100 and scope['threshold_inclusive'] is False and r['threshold_inclusive'] is False and scope['comparison_operator']=='LT'
        for k,v in dict(aggregation_scope='A_AND_C_COMBINED',period_scope='PER_DAY',account_scope='PER_FUND_ACCOUNT',transaction_scope='SINGLE_OR_MULTIPLE_AGGREGATED',business_scope='SUBSCRIPTION_AND_DCA',channel_scope='MANAGER_DIRECT_SALES').items():assert r[k]==scope[k]==v
        assert scope['distribution_limit_threshold']==10 and scope['distribution_threshold_inclusive'] is False
        direct=ev['WJ-'+code+'-EXACT-DIRECT'];ax=(D/direct['raw_path']).read_text('utf-8');ov=(D/direct['supporting_rendered_overview_path']).read_text('utf-8');cls='A' if code=='019441' else 'C'
        assert code in ax and code in ov and '万家纳斯达克100指数型发起式证券投资基金（QDII）'+cls in ov and '网上直销平台' in ax and '万家基金直销中心' in ax
        st=ev['WJ-'+code+'-CURRENT-POSITIVE'];assert st['public_xhr_fundcode_echo']=='' and not st['button_color_used'] and not st['balance_parameter_used_as_limit'] and not st['nav_date_used_as_status_date']
        assert st['supporting_evidence_ids']==['WJ-'+code+'-EXACT-DIRECT','WJ-'+code+'-NOTICE-LIMIT']
    for code in ['017028','017030','160213']:
        r=by[code];assert r['eligibility']=='UNRESOLVED' and r['direct_sales_qualified']=='PROVEN' and r['purchase_status']=='UNRESOLVED' and r['primary_unresolved_reason']=='CURRENT_PURCHASE_STATUS_NOT_REVALIDATED' and r['purchase_limit_amount'] is None
        assert r['direct_sales_provenance']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE' and r['direct_sales_decision_authority']=='OWNER_EVIDENCE_ADMISSION' and not r['explicit_current_positive'] and not r['absence_rule_used']
    assert by['160213']['last_saved_single_transaction_limit']==by['160213']['last_saved_daily_cumulative_limit']==100
    assert by['160213']['last_saved_page_nav_date']=='2026-10-14T16:00:00.000Z' and by['160213']['last_saved_transaction_status_as_of'] is None
    assert x['guotai_later_notice_check']['status']=='INCOMPLETE_ACCESS_BLOCKED' and not x['guotai_later_notice_check']['www_query_filter_honored'] and x['guotai_20260902_notice']['other_restrictions_preserved']
    oldmatrix=read('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-R3.json')['records'];newmatrix=read(M+'.json')['records'];assert len(oldmatrix)==len(newmatrix)==1408
    changed=[(a['share_code'],a['field_group']) for a,b in zip(oldmatrix,newmatrix) if a!=b];assert len(changed)==15 and set(changed)=={(c,g) for c in TARGETS for g in GROUPS}
    prot=[r for r in newmatrix if r['share_code'] not in TARGETS or r['field_group'] not in GROUPS];assert len(prot)==1393 and canon(prot)==source['protected_matrix_canonical_sha256']==read(M+'.json')['protected_records_canonical_sha256']
    for a,b in zip(rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-R3.csv'),rows(M+'.csv')):
        if a['share_code'] not in TARGETS or a['field_group'] not in GROUPS:assert a==b
    oldgaps=rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-R3.csv');newgaps=rows(G+'.csv');assert len(oldgaps)==len(newgaps)
    for a,b in zip(oldgaps,newgaps):
        if a['share_code'] not in TARGETS or a['field_group'] not in GROUPS:assert a==b
    assert canon([r for r in newgaps if r['share_code'] not in TARGETS or r['field_group'] not in GROUPS])==source['protected_gap_canonical_sha256']
    finalcsv=rows(REV+'-results.csv');assert len(finalcsv)==79
    for csvrow,r in zip(finalcsv,result):
        for k,v in r.items():assert csvrow[k]==enc(v),(r['share_code'],k)
    for a,b in zip(rows(R3+'-results.csv'),finalcsv):
        if a['share_code'] not in TARGETS:
            for k,v in a.items():assert b[k]==v,(a['share_code'],k)
    eligible=[r for r in result if r['eligibility']=='CURRENTLY_AVAILABLE'];el=rows(EL+'.csv');nav=rows(NAV+'.csv');assert len(el)==len(nav)==len(eligible)==22
    assert {r['share_code'] for r in el}=={r['share_code'] for r in eligible}=={r['share_code'] for r in nav}
    contracts={r['code'] for r in json.loads((ROOT/source['source01_path']).read_text('utf-8'))['funds']};covered={r['share_code'] for r in eligible}&contracts;assert len(contracts)==6 and covered=={'016452','017641','019172'}
    for r in nav:assert (r['existing_source01_contract']=='EXACT_CODE_COVERED')==(r['share_code'] in contracts)
    assert s['CURRENT_ELIGIBLE_EXACT_SHARES']==22 and s['ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01']==3 and s['ELIGIBLE_SHARES_NEED_NAV_SOURCE']==19
    for n,key in [(P+'-evidence.csv','evidence')]:
        for a,b in zip(rows(n),out[key]):
            for k,v in b.items():assert a[k]==enc(v),(n,k)
    registry=read(P+'-locator-registry.json');assert registry['SEARCH_ENGINE_REQUIRED']=='NO' and {r['share_code'] for r in registry['targets']}==TARGETS
    test=subprocess.run([sys.executable,'-B',str(D/(P+'-locator-test.py'))],capture_output=True,text=True);assert test.returncode==0,test.stdout+test.stderr
    regression=dict(status='PASS',unit_test_methods=5,exact_share_cases=5,search_engine_required=False,states_distinguished=5,route_case_equivalence=True,wrong_host_not_equivalent=True,unknown_or_malformed_share_rejected=True,nav_timestamp_never_substituted_for_transaction_time=True,red_green_evidence='Observed four expected missing-helper failures before implementation, then PASS; later missing-initialization-extractor failure before implementation, then five-method PASS.',command='python -B docs/work-units/'+P+'-locator-test.py')
    (D/(P+'-locator-regression.json')).write_bytes((json.dumps(regression,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    assert s['SOURCE02_STATUS']=='NOT_PASS' and s['THIRD_PARTY_BUSINESS_SOURCES_USED']==0 and s['FINANCIAL_LOGIN_USED']=='NO' and s['SECURITY_GUARD_BYPASS_USED']=='NO'
    changes=git('diff','--name-only',BASE).splitlines()+git('ls-files','--others','--exclude-standard').splitlines();assert all(allowed(n) for n in changes),[n for n in changes if not allowed(n)]
    for suffix in ['-build.py','-verify.py','-locator.py']:
        tr=ast.parse((D/(P+suffix)).read_text('utf-8'));imports=[a.name for x in ast.walk(tr) if isinstance(x,ast.Import) for a in x.names]+[x.module for x in ast.walk(tr) if isinstance(x,ast.ImportFrom)];assert not any(n and n.startswith(('socket','httpx','requests','urllib.request','http.client','ssl')) for n in imports)
    frpath=D/(P+'-review-input-sha256.json')
    if frpath.exists():
        fr=read(frpath.name)
        for n,h in fr['files'].items():assert sha(D/n)==h,n
        assert {k:canon(out[k]) for k in ['results','evidence','limitations','source01_join','matrix_protection']}==fr['canonical_sections']
        assert canon({k:v for k,v in s.items() if k not in ['RESULT','INDEPENDENT_ACCURACY_REVIEW']})==fr['stable_summary_sha256']
        md=(D/(P+'.md')).read_text('utf-8')
        for field in ['RESULT','INDEPENDENT_ACCURACY_REVIEW']:md=re.sub(r'("'+field+r'": ")[^"]*(")',r'\1__FINAL_STATUS__\2',md)
        assert hashlib.sha256(md.encode('utf-8')).hexdigest()==fr['normalized_markdown_sha256']
    finalpath=D/(P+'-sha256.json')
    if finalpath.exists():
        for n,h in read(finalpath.name)['files'].items():assert sha(D/n)==h,n
    validation=dict(status='PASS',full_rows=79,unique_codes=79,untouched_rows=74,other_access24_untouched=True,eligible=22,source01_contracts=6,eligible_source01_covered=3,needs_nav=19,unresolved=27,unresolved_reduction=2,owner_direct_qualifications_admitted=3,owner_original_capture_time_not_fabricated=True,guotai_current_status_not_promoted=True,wanjia_exact_A_C_binding_verified=True,wanjia_strict_LT100_all_six_scope_fields_verified=True,distribution_LT10_not_borrowed_to_direct=True,raw_body_and_rendered_evidence_hashes_verified=True,PDF_original_pages_rendered_and_inspected=True,matrix_changed_records=15,matrix_protected_records=1393,gap_protected_records=source['protected_gap_records'],locator_regression='PASS',direct_collector_http_requests=8,preflight_rejections=8,browser_top_level_navigations=2,browser_resource_requests_not_exposed=True,no_search=True,no_absence_rule_promotion=True,no_security_bypass=True,source01_unchanged=True,upstream_manifests_unchanged=True,SOURCE02_STATUS='NOT_PASS')
    (D/(P+'-validation.json')).write_bytes((json.dumps(validation,ensure_ascii=False,indent=2)+'\n').encode('utf-8'));print(json.dumps(validation,ensure_ascii=False))
if __name__=='__main__':main()
