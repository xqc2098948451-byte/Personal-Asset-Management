"""Offline artifact validation; zero business gaps does not imply production PASS."""
import argparse,csv,hashlib,importlib.util,io,json,pathlib
D=pathlib.Path(__file__).resolve().parent
P='FUND-HUATAI-PB-FINAL3-CLOSURE-20261018'
spec=importlib.util.spec_from_file_location('ht3',D/(P+'-build.py'));b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def package_paths():
    paths=list(D.glob(P+'*'))+list(b.E.rglob('*'))+list(D.glob(b.MATRIX+'.*'))+list(D.glob(b.FREEZE+'.*'))
    paths += [D/x for x in [b.FULL,b.ELIGIBLE,b.NAV,b.GAPS,b.BGAPS,'.gitattributes']]
    return sorted({x for x in paths if x.is_file()})
def verify(require_review=False,require_freeze=False,require_seal=False,check_index=False):
    checks=[]
    def ck(name,condition):
        assert condition,name;checks.append(name)
    blob=b.git('show',b.SOURCE+':docs/work-units/'+b.BASE)
    original=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'),newline='')));old={r['share_code']:r for r in original}
    selected={c for c,r in old.items() if r['eligibility']=='UNRESOLVED'};inputs=b.rows(P+'-input.csv')
    ck('source_artifact_is_exact_committed_blob',blob==(D/b.BASE).read_bytes())
    ck('three_inputs_programmatically_selected_from_source',len(selected)==len(inputs)==3 and {r['share_code'] for r in inputs}==selected and all(r==old[r['share_code']] for r in inputs))
    final=b.rows(b.FULL);full={r['share_code']:r for r in final};target=b.rows(P+'-results.csv');doc=b.read(P+'.json');summary=doc['summary']
    ck('79_unique_no_duplicates_missing_extra',len(final)==len(full)==79 and set(full)==set(old))
    ck('other76_every_original_field_inherited',all(all(full[c][k]==v for k,v in old[c].items()) for c in set(old)-selected))
    ck('target3_results_equal_full79_subset_and_json',len(target)==3 and {r['share_code'] for r in target}==selected and all(r==full[r['share_code']] for r in target) and target==doc['results'])
    identity=['share_code','parent_code','official_share_name','share_class','currency','currency_form','target_index','manager_name']
    ck('all79_identity_fields_unchanged',all(all(r[k]==old[r['share_code']][k] for k in identity) for r in final))
    ck('valid_states_and_all_recomputed_counts',all(r['eligibility'] in b.STATES for r in final) and summary['FINAL_79']==b.counts(final) and summary['FINAL_SP500']==b.counts([r for r in final if r['target_index']=='SP500']) and summary['FINAL_NASDAQ100']==b.counts([r for r in final if r['target_index']=='NASDAQ100']))
    ck('only_target3_terminal_classifications_change',{r['share_code'] for r in final if r['eligibility']!=old[r['share_code']]['eligibility']}==selected)
    ck('direct_eligibility_never_regresses',all(r['direct_sales_eligibility']==old[r['share_code']]['direct_sales_eligibility']=='PROVEN' for r in target))
    ck('target3_current_positive_limited_open_scope_partial',all(r['eligibility']=='CURRENTLY_AVAILABLE' and r['purchase_status']==r['dca_status']=='LIMITED_OPEN' and r['evidence_basis']=='OFFICIAL_CURRENT_POSITIVE' and r['explicit_current_positive']=='True' and r['absence_rule_used']=='False' and r['limit_scope_status']=='PARTIAL' for r in target))
    ck('historical_and_latest_upstream_reasons_separate',all(r['latest_upstream_unresolved_reason']==old[r['share_code']]['unresolved_reason']=='CURRENT_PURCHASE_STATUS_NOT_PROVEN' and r['previous_unresolved_reason']==old[r['share_code']]['final10_previous_reason']=='OFFICIAL_SOURCE_CONFLICT' and r['previous_conflict_resolution']=='RESOLVED_SEMANTIC_FIELD_MISMATCH' for r in target))
    ck('no_current_unresolved_blocker_or_mechanical_conflict',all(r['unresolved_reason']==r['primary_unresolved_reason']==r['current_blocker']=='' and r['conflict']=='False' and r['final3_no_executable_interval_proven']=='False' for r in target))
    ck('no_default_stale_or_minimum_waiver_invention',all(r['final3_product_display_stale_or_default_proven']==r['final3_minimum_waiver_proven']=='False' for r in target))
    raw=b.read(P+'-reused-evidence.json')
    ck('reused_evidence_bound_to_source_git_blobs',all(b.sha(D/x['retained_path'])==x['sha256']==hashlib.sha256(b.git('show',b.SOURCE+':'+x['source_path'])).hexdigest() for x in raw))
    ck('specified_official_pdf_binary_hash',b.sha(b.E/'HT-current-limit-20260922.pdf')=='ede9632ecde50e640e2bb1a459ef91c284d69b0ae29e9a6da9e46936247c19a6')
    semantics=b.rows(P+'-field-semantics.csv')
    ck('three_distinct_semantic_fields_per_share',len(semantics)==9 and all({s['field_kind'] for s in semantics if s['share_code']==c}=={'PRODUCT_PAGE_MINIMUM','HISTORICAL_MAXIMUM','CURRENT_MAXIMUM'} for c in selected))
    ck('product_minimum_not_notice_old_maximum',all(s['field_semantics']=='DIRECT_SALES_MINIMUM_DISPLAY_FIELD' and s['value_cny']=='10' and s['current_same_order_applicability']=='UNVERIFIED' and s['upstream_exact_fetch_time']=='NOT_RETAINED_IN_UPSTREAM_EVIDENCE_ROW' and s['current_page_capture_saved_at'] for s in semantics if s['field_kind']=='PRODUCT_PAGE_MINIMUM'))
    ck('notice_historical10_and_current5_separate',all(s['value_cny']=='10' and s['field_semantics']=='PRIOR_LARGE_SUBSCRIPTION_MAXIMUM' for s in semantics if s['field_kind']=='HISTORICAL_MAXIMUM') and all(s['value_cny']=='5' and s['field_semantics']=='MAXIMUM_SINGLE_AND_ACCOUNT_DAILY_CUMULATIVE_SUBSCRIPTION' for s in semantics if s['field_kind']=='CURRENT_MAXIMUM'))
    ck('five_cny_scope_exactly_preserved',all((lambda s:s['limit_amount']==5 and s['currency']=='CNY' and s['account_scope']=='SINGLE_FUND_ACCOUNT' and s['period_scope']=='SINGLE_DAY' and s['aggregation_scope']=='A_C_I_COMBINED' and s['threshold_inclusive'] is True and 'INCLUDING_DCA' in s['transaction_scope'] and s['cross_channel_aggregation']=='NOT_SEPARATELY_STATED' and s['first_or_additional']=='NOT_SEPARATELY_STATED' and s['minimum_override_or_waiver_proven'] is False and s['all_positive_amounts_up_to_cap_guaranteed_executable'] is False)(json.loads(r['purchase_limit_scope'])) for r in target))
    observations=b.read('evidence/'+P+'/browser-observations.json')
    ck('only_target3_current_bounded_browser_checks',len(observations)==9 and {x['share_code'] for x in observations}==selected and all(x['url']==f'https://www.huatai-pb.com/products/zhishu/{x["share_code"]}/index.html' and x['capture_time_semantics'].startswith('LOCAL_ARTIFACT_SAVE_TIME') for x in observations))
    for c in sorted(selected):
        page=(b.E/f'HT-{c}-current-overview.ax.txt').read_text('utf-8-sig')
        ck('exact_current_page_'+c,c in page and '正常开放' in page and '直销起购金额' in page and '10 元' in page and '立即购买' in page)
        notices=b.read('evidence/'+P+f'/HT-{c}-current-notice-links.json')
        ck('latest_dated_transaction_notice_'+c,notices[0]['url']==b.NOTICE and '2026-09-22' in notices[0]['text'])
    timeline=b.rows(P+'-source-timeline.csv')
    ck('timeline_dates_and_undated_minimum_separate',all(r['announcement_date']==r['effective_date']=='2026-09-22' for r in timeline if r['event']=='SPECIFIC_CAP_CHANGE') and all(r['announcement_date']==r['effective_date']=='NOT_PUBLISHED' for r in timeline if r['event']=='CURRENT_EXACT_PAGE_DISPLAY_AND_OPEN_STATE'))
    ck('later_legal_body_unread_honestly_preserved',sum(r['event']=='LATER_LEGAL_DOCUMENT_LISTED_ONLY' for r in timeline)==3 and all(r['current_applicability']=='UNVERIFIED_BODY_NOT_READ' and r['source_url']==b.LEGAL for r in timeline if r['event']=='LATER_LEGAL_DOCUMENT_LISTED_ONLY'))
    evidence=b.rows(P+'-evidence.csv');evmap={x['evidence_id']:x for x in evidence}
    ck('new_business_sources_only_target_manager_official',len(evidence)==len(evmap) and all(x['share_code'] in selected and x['source_url'].startswith('https://www.huatai-pb.com/') and x['financial_login']==x['security_guard_bypass']=='False' for x in evidence))
    ck('all_retained_evidence_hashes_match',all(b.sha(D/x['raw_path'])==x['retained_artifact_sha256'] for x in evidence))
    ck('new_target_evidence_refs_resolve',all(set(json.loads(r['final3_evidence_refs']))<=set(evmap) for r in target))
    eligible=b.rows(b.ELIGIBLE);expected=[r for r in final if r['eligibility']=='CURRENTLY_AVAILABLE']
    ck('eligible_is_exact_full_row_filter_from79',eligible==expected)
    contracts={r['code']:r for r in json.loads(b.git('show',b.SOURCE+':backend/pam/market/data/source01-v1.json').decode('utf-8-sig'))['funds']}
    ck('source01_contract_git_blob_unchanged',b.git('hash-object','backend/pam/market/data/source01-v1.json').strip()==b.git('rev-parse',b.SOURCE+':backend/pam/market/data/source01-v1.json').strip())
    nav=b.rows(b.NAV);expectmap={r['share_code']:r for r in expected}
    ck('nav_input_matches_eligible_exact_identities',len(nav)==len(expectmap) and {r['share_code'] for r in nav}==set(expectmap) and all(r['share_class']==expectmap[r['share_code']]['share_class'] and r['currency']==expectmap[r['share_code']]['currency'] for r in nav))
    covered={c for c in expectmap if c in contracts and (expectmap[c]['share_class'],expectmap[c]['currency'])==(contracts[c]['share_class'],contracts[c]['currency'])}
    ck('nav_exact_contract_urls_and_no_admission',all(r['existing_nav_source_url']==contracts.get(r['share_code'],{}).get('source_url','') and r['existing_source01_contract']==('EXACT_CONTRACT_EXISTS' if r['share_code'] in covered else 'NO_EXACT_CONTRACT') and r['production_admitted']=='False' for r in nav))
    ck('nav_counts_recomputed_not_inherited',summary['CURRENT_ELIGIBLE_EXACT_SHARES']==summary['NAV_NEXT_INPUT_ROWS']==len(expected) and summary['TOTAL_SOURCE01_CONTRACTS']==len(contracts)==6 and summary['SOURCE01_COVERED']==len(covered) and summary['NEED_NAV_SOURCE']==len(expectmap)-len(covered))
    oldmatrix=b.rows(b.OLDMATRIX);matrix=b.rows(b.MATRIX+'.csv')
    ck('matrix_history_preserved_only9_target_layers',matrix[:len(oldmatrix)]==oldmatrix and len(matrix)==len(oldmatrix)+len(selected)*len(b.GROUPS) and all(r['share_code'] in selected and r['field_group'] in b.GROUPS for r in matrix[len(oldmatrix):]))
    oldgaps=b.rows(b.OLDGAPS);gaps=b.rows(b.GAPS)
    ck('all_source_gap_requirements_retained',len(gaps)==len(oldgaps) and all(a['missing_requirement']==z['missing_requirement'] for a,z in zip(oldgaps,gaps)))
    ck('protected_gaps_and_other76_original_fields_unchanged',all(all(z[k]==v for k,v in a.items()) for a,z in zip(oldgaps,gaps) if a['share_code'] not in selected or a['field_group'] not in b.GROUPS))
    ck('business_classification_gaps_explicitly_closed_separate_from_source_gaps',all(r.get('business_classification_gap_status')=='CLOSED' and r['source_or_execution_production_requirement_status']=='RETAINED_NOT_ADMITTED' for r in gaps if r['share_code'] in full and r['field_group'] in b.GROUPS))
    ck('authoritative_business_gaps_recomputed_zero',b.rows(b.BGAPS)==[] and summary['DIRECT_SALES_BUSINESS_GAPS_REMAINING']==sum(r['eligibility']=='UNRESOLVED' for r in final)==0)
    ck('scope_closed_source02_still_not_pass',summary['CURRENT_DIRECT_SALES_BUSINESS_SCOPE']=='CLOSED' and summary['SOURCE02_STATUS']=='NOT_PASS' and summary['THIRD_PARTY_BUSINESS_SOURCES_USED']==0 and summary['FINANCIAL_LOGIN_USED']==summary['SECURITY_GUARD_BYPASS_USED']=='NO')
    ck('branch_and_tracked_paths_only_authorized_research',b.git('branch','--show-current').decode().strip()==summary['BRANCH'] and all(x.startswith('docs/work-units/') for x in b.git('diff','--name-only',b.SOURCE).decode().splitlines()))
    if require_review:
        review=b.read(P+'-accuracy-review.json');candidate=b.read(P+'-review-candidate.json')
        ck('fresh_review_pass_and16_items',review['verdict']=='PASS' and len(review['checks'])==16)
        ck('fresh_review_binds_frozen_candidate',review['candidate_manifest']['sha256']==b.sha(D/(P+'-review-candidate.json')) and all(b.sha(D/x['path'])==x['sha256'] for x in candidate['files']))
    if require_freeze:
        freeze=b.read(b.FREEZE+'.json')
        ck('freeze_gate_review_and_zero_unresolved',freeze['INDEPENDENT_ACCURACY_REVIEW']=='PASS' and freeze['CANDIDATE_APPROVAL_STATUS']=='APPROVED_DIRECT_SALES_BUSINESS_FREEZE' and freeze['UNRESOLVED']==0 and freeze['CURRENT_DIRECT_SALES_BUSINESS_SCOPE']=='CLOSED')
        ck('freeze_binds_review_and79_eligible_nav',freeze['review_sha256']==b.sha(D/(P+'-accuracy-review.json')) and all(b.sha(D/x['path'])==x['sha256'] for x in freeze['bound_artifacts']))
        ck('freeze_counts_cutoff_and_source02_correct',freeze['CURRENT_SHARE_INPUT']==len(final) and freeze['FINAL_79']==b.counts(final) and freeze['business_cutoff']=='2026-10-18' and freeze['SOURCE02_STATUS']=='NOT_PASS' and len(freeze['classification_definitions'])==3)
    if require_seal:
        seal=b.read(P+'-sha256.json');ck('sealed_files_and_byte_hashes',all(b.sha(D/x['path'])==x['sha256'] for x in seal['files']))
    if check_index:
        seal=b.read(P+'-sha256.json');ck('staged_blobs_match_seal',all(hashlib.sha256(b.git('show',':docs/work-units/'+x['path'])).hexdigest()==x['sha256'] for x in seal['files']))
    return dict(artifact_integrity_verdict='PASS',checks_passed=len(checks),checks=checks,FINAL_79=summary['FINAL_79'],DIRECT_SALES_BUSINESS_GAPS_REMAINING=summary['DIRECT_SALES_BUSINESS_GAPS_REMAINING'],EXECUTION_SCOPE_STATUS=summary['EXECUTION_SCOPE_STATUS'],SOURCE02_STATUS='NOT_PASS')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for flag in ['require-review','require-freeze','require-seal','check-index']:parser.add_argument('--'+flag,action='store_true')
    a=parser.parse_args();print(json.dumps(verify(a.require_review,a.require_freeze,a.require_seal,a.check_index),ensure_ascii=False,indent=2))
