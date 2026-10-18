"""Offline evidence/conservation checks; review PASS does not clear true residuals."""
import argparse, collections, csv, hashlib, importlib.util, io, json, pathlib, subprocess
from urllib.parse import urlsplit
D=pathlib.Path(__file__).resolve().parent
P='FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018'
spec=importlib.util.spec_from_file_location('final10',D/(P+'-build.py'));b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def git(*args):return subprocess.check_output(['git',*args],cwd=b.ROOT)
def package_paths():
    paths=list(D.glob(P+'*'))+list((D/'evidence'/P).rglob('*'))+list(D.glob(b.MATRIX+'.*'))
    paths += [D/n for n in [b.FULL,b.ELIGIBLE,b.NAV,b.MANUAL,b.GAPS,'.gitattributes']]
    return sorted({p for p in paths if p.is_file()})
def verify(require_review=False,require_seal=False,check_index=False):
    checks=[]
    def ck(name,condition):
        assert condition,name;checks.append(name)
    blob=git('show',b.SOURCE+':docs/work-units/'+b.BASE)
    oldrows=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'),newline='')));old={r['share_code']:r for r in oldrows}
    ck('source_commit_artifact_bytes',blob==(D/b.BASE).read_bytes())
    selected={c for c,r in old.items() if r['target_index']=='NASDAQ100' and r['eligibility']=='UNRESOLVED'}
    inputrows=b.rows(P+'-input.csv');ck('input10_programmatically_from_committed_source',len(selected)==len(inputrows)==10 and {r['share_code'] for r in inputrows}==selected and all(r==old[r['share_code']] for r in inputrows))
    complete=b.rows(b.FULL);full={r['share_code']:r for r in complete};target=b.rows(P+'-results.csv');doc=b.read(P+'.json');s=doc['summary']
    ck('79_unique_no_missing_extra',len(complete)==len(full)==79 and set(full)==set(old))
    ck('non_target69_every_original_field_inherited',all(all(full[c][k]==v for k,v in old[c].items()) for c in set(old)-selected))
    ck('target10_csv_equals_full79_subset_and_json',len(target)==10 and {r['share_code'] for r in target}==selected and all(r==full[r['share_code']] for r in target) and target==doc['results'])
    identity=['share_code','parent_code','official_share_name','share_class','currency','currency_form','manager_name','target_index']
    ck('all_identity_fields_inherited',all(all(full[c][k]==old[c][k] for k in identity) for c in full))
    ck('valid_final_terminal_classifications',all(r['eligibility'] in b.STATES for r in complete))
    ck('summary_recomputed_full79_nasdaq',s['FINAL_79']==b.counts(complete) and s['FINAL_NASDAQ100']==b.counts([r for r in complete if r['target_index']=='NASDAQ100']))
    ck('sp500_original_fields_and_zero_unresolved',s['SP500_UNRESOLVED']==0 and all(all(full[c][k]==v for k,v in old[c].items()) for c in old if old[c]['target_index']=='SP500'))
    ck('target10_required_layer_and_provenance_columns',all(all(r[k] for k in ['direct_sales_eligibility','purchase_status','purchase_limit_status','eligibility','evidence_basis','status_as_of','effective_date','source_refs']) for r in target))
    ck('no_absence_rule_as_positive',all(r['absence_rule_used']=='False' for r in target))
    gf=[r for r in target if '广发' in r['manager_name']];by=[r for r in target if '宝盈' in r['manager_name']];ht=[r for r in target if '华泰' in r['manager_name']]
    ck('gf5_direct_qualification_and_current_pause',len(gf)==5 and all(r['direct_sales_eligibility']=='PROVEN' and r['purchase_status']=='TEMPORARILY_SUSPENDED' and r['eligibility']=='TEMPORARY_CURRENT_EXCLUSION' for r in gf))
    ck('gf_currency_dates_independent_no_dash_resumption',all(r['effective_date']==('2026-09-11' if r['currency']=='USD' else '2026-10-15') for r in gf))
    for r in gf:
        if r['currency']=='USD':
            api=b.read('evidence/'+P+f'/GF-{r["share_code"]}-current-public-baseinfo.json')['data'][0]
            ck('usd_exact_current_api_'+r['share_code'],api['FUNDCODE']==r['share_code'] and api['MONEYTYPE']=='USD' and api['INTERNALTYPE']==r['share_class'] and api['FUNDSTATUS']=='暂停申购' and all(api[k]=='N' for k in ['BUYOPEN','ISOPEN','WEBISOPEN','FIXOPEN','WEBFIXOPEN']))
    timeline=b.rows(P+'-source-timeline.csv')
    observations=b.read('evidence/'+P+'/browser-observations.json')
    ck('timeline_observation_not_effective_date',all(r['effective_date']=='NOT_PUBLISHED' and r['observed_at']==next(x['observed_at'] for x in observations if x['url']==r['official_url']) for r in timeline if r['event']=='CURRENT_EXACT_API_SUSPENDED'))
    ck('timeline_unknown_applicability_not_false',all(r['current_applicability']=='UNVERIFIED' for r in timeline if r['event'] in ['LATEST_LIMIT_NOTICE_BODY_UNREAD','PRODUCT_DISPLAYED_DIRECT_MINIMUM10','LATER_PROSPECTUS_LISTED_BODY_UNREAD']))
    ck('unread_notice_directory_date_not_pdf_announcement_date',all(r['announcement_date']=='UNVERIFIED' and r['directory_display_date'] in ['2026-09-24','2026-10-10'] for r in timeline if r['event'] in ['LATEST_LIMIT_NOTICE_BODY_UNREAD','LATER_PROSPECTUS_LISTED_BODY_UNREAD']))
    ck('gf_resumption_actual_pdf_date_oct13_not_filename',all(r['announcement_date']==r['effective_date']=='2026-10-13' for r in timeline if r['event']=='RMB_RESUMPTION_WITH_LIMIT_SUPERSEDED') and sum(r['event']=='RMB_RESUMPTION_WITH_LIMIT_SUPERSEDED' for r in timeline)==3)
    ck('prior_official_raw_binding_hashes',all(b.sha(D/x['raw_path'])==x['sha256'] for x in b.read(P+'-prior-official-raw-bindings.json')))
    for r in by:
        c=r['share_code'];page=(b.E/f'BY-{c}-overview.ax.txt').read_text('utf-8');sales=(b.E/f'BY-{c}-sales.ax.txt').read_text('utf-8')
        ck('by_independent_exact_current_positive_'+c,c in page and r['official_share_name'] in page and '正常交易' in page and '起购金额： 1元' in page and '网上直销' in sales and '宝盈基金网上交易平台' in sales and 'fundcode='+c in sales)
    ck('by_direct_proven_current_positive_limited_open10',len(by)==2 and all(r['direct_sales_eligibility']=='PROVEN' and r['eligibility']=='CURRENTLY_AVAILABLE' and r['purchase_status']=='LIMITED_OPEN' and r['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE' and r['limit_scope_status']=='PARTIAL' and r['purchase_limit_amount']=='10' and r['dca_status']=='LIMITED_OPEN' and r['effective_date']=='2026-09-28' for r in by))
    ck('by_transport_failure_not_business_negative',all(r['unresolved_reason']=='' and 'TLS' not in r['current_blocker'] for r in by))
    rendered_notice=b.read('evidence/'+P+'/BY-owner-rendered-evidence.json')
    ck('required_by_original_read_via_owner_rendering_not_direct_fetch',b.read('evidence/'+P+'/BY-original-access-attempts.json')['body_read'] is False and rendered_notice['complete_two_page_original_rendered_body_read'] is True and rendered_notice['original_pdf_binary_retained'] is False and rendered_notice['codex_direct_fetch_claimed'] is False and s['REQUIRED_OWNER_ORIGINALS']['BAOYING']=='READ_COMPLETE_OWNER_RENDERED_OFFICIAL_ORIGINAL_NOT_DIRECT_FETCH')
    ck('owner_original_screenshots_exact_retained_bytes',len(rendered_notice['images'])==3 and all(b.sha(D/x['retained_path'])==x['sha256'] and b.sha(pathlib.Path(x['original_attachment_path']))==x['sha256'] for x in rendered_notice['images']))
    ck('by_stated_limit_semantics_no_channel_invention',all((lambda v:v['amount_cny']==10 and v['threshold_inclusive'] is True and v['daily_cumulative'] is True and v['per_fund_account'] is True and v['dca_included'] is True and v['class_aggregation']=='EACH_CLASS_SEPARATELY' and v['cross_sales_channel_aggregation']=='NOT_SEPARATELY_STATED' and v['direct_exemption']=='NONE_STATED')(json.loads(r['purchase_limit_scope'])) for r in by))
    ck('by_announcement_dates_read_from_original_rendering',sum(r['event']=='LATEST_LIMIT_NOTICE_OWNER_RENDERED_ORIGINAL_READ' for r in timeline)==2 and all(r['announcement_date']=='2026-09-24' and r['effective_date']=='2026-09-28' and r['current_applicability']=='True' for r in timeline if r['event']=='LATEST_LIMIT_NOTICE_OWNER_RENDERED_ORIGINAL_READ'))
    owner=b.rows(P+'-owner-provenance.csv');rendered=[r for r in owner if r['source_type']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE']
    ck('owner_text_and_screenshot_provenance_separate',len(rendered)==4 and json.loads(rendered[0]['share_codes'])==['019736'] and json.loads(rendered[0]['observation'])['screenshot_attached'] is False and all(r['decision_authority']=='OWNER_EVIDENCE_ADMISSION' for r in rendered) and all(r['codex_direct_fetch_claimed']=='False' for r in owner) and {r['source_ref'] for r in rendered[1:]}=={x['retained_path'] for x in rendered_notice['images']})
    ck('ht3_direct_stays_proven_unresolved_feasibility',len(ht)==3 and all(r['direct_sales_eligibility']=='PROVEN' and r['eligibility']=='UNRESOLVED' and r['unresolved_reason']=='CURRENT_PURCHASE_STATUS_NOT_PROVEN' for r in ht))
    ck('ht_minimum_and_maximum_separate_no_automatic_conflict',all(r['conflict']=='False' and r['final10_potential_minimum_maximum_applicability_issue']=='True' and r['purchase_limit_amount']=='5' and json.loads(r['purchase_limit_scope'])['minimum_current_channel_applicability']=='UNPROVEN' for r in ht))
    ev=b.rows(P+'-evidence.csv');evmap={e['evidence_id']:e for e in ev};hosts={'www.gffunds.com.cn','www.huatai-pb.com','www.byfunds.com'}
    ck('unique_exact_official_evidence_only',len(ev)==len(evmap) and all(e['share_code'] in selected and urlsplit(e['official_url']).hostname in hosts and e['field_group'] in b.GROUPS for e in ev))
    ck('all_retained_evidence_hashes',all(not e['raw_path'] or b.sha(D/e['raw_path'])==e['retained_artifact_sha256'] for e in ev))
    ck('current_refs_all_resolve',all(set(json.loads(r['final10_evidence_refs']))<=set(evmap) for r in target))
    available=b.rows(b.ELIGIBLE);expected={c for c,r in full.items() if r['eligibility']=='CURRENTLY_AVAILABLE'}
    ck('eligible_rebuilt_exactly_from_full79',len(available)==len(expected) and {r['share_code'] for r in available}==expected and all(r==full[r['share_code']] for r in available))
    sourcepath='backend/pam/market/data/source01-v1.json';sourceblob=git('show',b.SOURCE+':'+sourcepath);contracts={r['code']:r for r in json.loads(sourceblob.decode('utf-8-sig'))['funds']}
    ck('source01_contract_git_blob_unchanged',git('hash-object',sourcepath).strip()==git('rev-parse',b.SOURCE+':'+sourcepath).strip())
    nav=b.rows(b.NAV)
    ck('nav_available_only_exact_identity_join',len(nav)==len(expected) and {r['share_code'] for r in nav}==expected and all(r['eligibility']=='CURRENTLY_AVAILABLE' and r['share_class']==full[r['share_code']]['share_class'] and r['currency']==full[r['share_code']]['currency'] and r['existing_nav_source_url']==contracts.get(r['share_code'],{}).get('source_url','') for r in nav))
    ck('nav_references_full79_and_no_admission',all(r['current_result_ref']==b.FULL+'#share_code='+r['share_code'] and r['production_admitted']=='False' for r in nav))
    ck('nav_counts_recomputed',s['CURRENT_ELIGIBLE_EXACT_SHARES']==s['NAV_NEXT_INPUT_ROWS']==len(expected) and s['TOTAL_SOURCE01_CONTRACTS']==len(contracts)==6 and s['SOURCE01_COVERED']==len(expected&set(contracts)) and s['NEED_NAV_SOURCE']==len(expected-set(contracts)))
    oldmatrix=b.rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-NASDAQ100-FINAL.csv');matrix=b.rows(b.MATRIX+'.csv')
    ck('matrix_historical_rows_inherited_new30_scope',matrix[:len(oldmatrix)]==oldmatrix and len(matrix)==len(oldmatrix)+30 and all(r['share_code'] in selected and r['field_group'] in b.GROUPS for r in matrix[len(oldmatrix):]))
    oldgaps=b.rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-NASDAQ100-FINAL.csv');gaps=b.rows(b.GAPS)
    ck('gaps_protected_groups_and_other69_unchanged',len(gaps)==len(oldgaps)+30 and all(a==z for a,z in zip(oldgaps,gaps) if a['share_code'] not in selected or a['field_group'] not in b.GROUPS))
    ck('original_gap_requirement_preserved',all(a['missing_requirement']==z['missing_requirement'] for a,z in zip(oldgaps,gaps)))
    req=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
    ck('instrumented_requests_official_scope_no_bypass_no_retries',all(set(r['share_codes'])<=selected and urlsplit(r['url']).hostname in hosts and r['financial_login'] is False and r['security_guard_bypass'] is False and r['retry_count']==0 for r in req))
    ck('instrumented_raw_hashes_and_unique_urls',len({r['url'] for r in req})==len(req) and all(not r.get('raw_path') or b.sha(D/r['raw_path'])==r['body_sha256'] for r in req))
    ck('fresh_dns_3_hosts_public_admitted',len(b.rows(P+'-hosts.csv'))==3 and all(r['HOST_HTTP_ADMISSION']=='YES' and all(c['classification']=='PUBLIC_GLOBAL' for c in json.loads(r['classification'])) for r in b.rows(P+'-hosts.csv')))
    ck('scope_gate_matches_3_true_residuals',s['NASDAQ100_CURRENT_DIRECT_SALES_SCOPE']=='PARTIAL' and set(s['NASDAQ100_UNRESOLVED_CODES'])=={r['share_code'] for r in ht})
    ck('research_completion_not_all10_closure',s['RESULT']=='FUND_NASDAQ100_FINAL10_OWNER_EVIDENCE_CLOSURE_COMPLETE' and s['COMPLETION_CLAIMED'] is True and s['ALL10_CLOSED'] is False and len(s['BLOCKERS'])==1 and s['BLOCKERS'][0].startswith('HT3 '))
    ck('source02_not_pass_and_no_production_admission',s['SOURCE02_STATUS']=='NOT_PASS' and s['THIRD_PARTY_BUSINESS_SOURCES_USED']==0 and s['FINANCIAL_LOGIN_USED']==s['SECURITY_GUARD_BYPASS_USED']=='NO')
    ck('branch_and_only_research_tracked_changes',git('branch','--show-current').decode().strip()==s['BRANCH'] and all(x.startswith('docs/work-units/') for x in git('diff','--name-only',b.SOURCE).decode().splitlines()))
    if require_review:
        review=b.read(P+'-accuracy-review.json');candidate=b.read(P+'-review-candidate.json')
        ck('fresh_review_accepts_research_and_discloses_true_residuals',review['verdict']=='PASS' and s['ALL10_CLOSED'] is False)
        ck('frozen_review_candidate_hashes',review['candidate_manifest']['sha256']==b.sha(D/(P+'-review-candidate.json')) and all(b.sha(D/x['path'])==x['sha256'] for x in candidate['files']))
    if require_seal:
        seal=b.read(P+'-sha256.json');ck('seal_hashes_match',all(b.sha(D/x['path'])==x['sha256'] for x in seal['files']))
    if check_index:
        seal=b.read(P+'-sha256.json');ck('index_blobs_match_seal',all(hashlib.sha256(git('show',':docs/work-units/'+x['path'])).hexdigest()==x['sha256'] for x in seal['files']))
    return dict(artifact_integrity_verdict='PASS',research_required_input_gate='SATISFIED_OWNER_RENDERED_ORIGINAL',business_scope='PARTIAL_WITH_3_TRUE_RESIDUALS',checks_passed=len(checks),checks=checks,final79=s['FINAL_79'],nasdaq100=s['FINAL_NASDAQ100'],unresolved=s['NASDAQ100_UNRESOLVED_CODES'])
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--require-review',action='store_true');ap.add_argument('--require-seal',action='store_true');ap.add_argument('--check-index',action='store_true');a=ap.parse_args()
    print(json.dumps(verify(a.require_review,a.require_seal,a.check_index),ensure_ascii=False,indent=2))
