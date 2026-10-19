"""Read-only offline verification of scope, business layers, provenance and conservation."""
import argparse
import collections
import csv
import hashlib
import importlib.util
import io
import json
import pathlib
import subprocess
from urllib.parse import urlsplit

D = pathlib.Path(__file__).resolve().parent
P = 'FUND-NASDAQ100-DIRECT-SALES-FINAL-20261018'
spec = importlib.util.spec_from_file_location('nasdaq_build', D / (P + '-build.py'))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=b.ROOT)


def package_paths():
    selected = list(D.glob(P + '*')) + list((D / 'evidence' / P).rglob('*'))
    selected += [D / n for n in [b.FULL, b.ELIGIBLE, b.NAV, b.MANUAL, b.GAPS, '.gitattributes']]
    selected += list(D.glob(b.MATRIX + '.*'))
    return sorted({p for p in selected if p.is_file()})


def verify(require_review=False, require_seal=False, check_index=False):
    checks = []

    def check(name, condition):
        assert condition, name
        checks.append(name)

    blob = git('show', b.SOURCE + ':docs/work-units/' + b.BASE)
    original = list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'), newline='')))
    old = {r['share_code']: r for r in original}
    selected = {r['share_code'] for r in original if r['target_index'] == 'NASDAQ100' and r['eligibility'] == 'UNRESOLVED'}
    check('source_local_bytes_equal_source_commit', blob == (D / b.BASE).read_bytes())
    check('input_exact_programmatic_filter_13', selected == {r['share_code'] for r in b.rows(P + '-input.csv')} and len(selected) == 13)
    complete = b.rows(b.FULL)
    full = {r['share_code']: r for r in complete}
    check('79_unique_no_missing_extra', len(complete) == len(full) == 79 and set(old) == set(full))
    check('non_target66_all_original_fields_unchanged', all(all(full[c][k] == v for k, v in old[c].items()) for c in set(old)-selected))
    check('all_targets_nasdaq_previously_unresolved', all(old[c]['target_index'] == 'NASDAQ100' and old[c]['eligibility'] == 'UNRESOLVED' for c in selected))
    target = b.rows(P + '-results.csv')
    check('target13_equals_complete_subset', len(target) == 13 and all(r == full[r['share_code']] for r in target) and {r['share_code'] for r in target} == selected)
    check('valid_business_terminal_enums', all(r['eligibility'] in b.STATES for r in complete))
    summary = b.read(P + '.json')['summary']
    check('summary_counts_recomputed', summary['FINAL_79'] == b.counts(complete) and summary['FINAL_NASDAQ100'] == b.counts([r for r in complete if r['target_index'] == 'NASDAQ100']))
    reasons = {'DIRECT_SALES_ELIGIBILITY_NOT_PROVEN', 'CURRENT_PURCHASE_STATUS_NOT_PROVEN', 'STATUS_BINDING_INSUFFICIENT', 'WAF_OR_ANTI_BOT', 'HTTP_SECURITY_POLICY_BLOCK', 'TLS_OR_TRANSPORT_FAILURE', 'OFFICIAL_PAGE_ACCESSIBLE_BUT_CONTENT_INSUFFICIENT', 'OFFICIAL_SOURCE_CONFLICT', 'OTHER_EXPLICIT'}
    unresolved = [r for r in target if r['eligibility'] == 'UNRESOLVED']
    check('remaining_reasons_enum_and_blocker', all(r['unresolved_reason'] in reasons and r['current_blocker'] for r in unresolved))
    check('reason_counts_recomputed', summary['UNRESOLVED_REASON_COUNTS'] == dict(collections.Counter(r['unresolved_reason'] for r in unresolved)))
    check('scope_gate_matches_remaining_gaps', summary['NASDAQ100_CURRENT_DIRECT_SALES_SCOPE'] == ('PARTIAL' if unresolved else 'CLOSED'))
    check('sp500_closed_inherited', summary['SP500_UNRESOLVED'] == 0 and all(full[c] == {**old[c], **{k: full[c][k] for k in full[c] if k not in old[c]}} for c in old if old[c]['target_index'] == 'SP500'))
    check('no_absence_as_current_positive', all(r['absence_rule_used'] == 'False' for r in target))
    available = b.rows(b.ELIGIBLE)
    expected_available = {c for c, r in full.items() if r['eligibility'] == 'CURRENTLY_AVAILABLE'}
    check('eligible_exact_full_available_rows', len(available) == len(expected_available) and all(r == full[r['share_code']] for r in available))
    nav = b.rows(b.NAV)
    source01blob = git('show', b.SOURCE + ':backend/pam/market/data/source01-v1.json')
    source01path = 'backend/pam/market/data/source01-v1.json'
    check('source01_git_blob_unmodified', git('hash-object', source01path).strip() == git('rev-parse', b.SOURCE + ':' + source01path).strip() and json.loads(source01blob.decode('utf-8-sig')) == json.loads((b.ROOT / source01path).read_text('utf-8-sig')))
    contracts = {r['code']: r for r in json.loads(source01blob.decode('utf-8-sig'))['funds']}
    check('nav_available_only_exact_join', len(nav) == len(expected_available) and {r['share_code'] for r in nav} == expected_available and all(r['eligibility'] == 'CURRENTLY_AVAILABLE' and r['currency'] == full[r['share_code']]['currency'] and r['share_class'] == full[r['share_code']]['share_class'] for r in nav))
    check('nav_existing_exact_url_and_counts', all(r['existing_nav_source_url'] == contracts.get(r['share_code'], {}).get('source_url', '') for r in nav) and summary['TOTAL_SOURCE01_CONTRACTS'] == len(contracts) == 6 and summary['SOURCE01_COVERED'] == len(expected_available & set(contracts)) and summary['NEED_NAV_SOURCE'] == len(expected_available-set(contracts)))
    check('nav_references_complete79_not_target13_subset', all(r['current_result_ref'] == b.FULL + '#share_code=' + r['share_code'] for r in nav))
    manual = b.rows(b.MANUAL)
    manual_codes = {r['share_code'] for r in manual}
    official = set(b.read(P + '-baseline.json')['target_official_hosts'])
    check('manual_all_and_only_unresolved', manual_codes == {r['share_code'] for r in unresolved} and len(manual) == len(manual_codes))
    check('manual_exact_urls_fields_and_official_hosts', all(r['exact_official_url'] == full[r['share_code']]['current_official_product_url'] and urlsplit(r['exact_official_url']).hostname in official and all(r[k] for k in ['DIRECT_SALES_ELIGIBILITY', 'CURRENT_PURCHASE_STATUS', 'PURCHASE_LIMIT', 'PAGE_SECTION_TO_CHECK', 'EXPECTED_TEXT_OR_FIELD']) and all(urlsplit(u).hostname in official for u in json.loads(r['known_status_or_announcement_urls'])) for r in manual))
    evidence = b.rows(P + '-evidence.csv')
    ev = {r['evidence_id']: r for r in evidence}
    check('evidence_unique_target_only_official', len(evidence) == len(ev) and all(r['share_code'] in selected and urlsplit(r['official_url']).hostname in official for r in evidence))
    check('evidence_raw_hashes', all(not r['raw_path'] or b.sha(D / r['raw_path']) == r['source_sha256'] for r in evidence))
    check('all_current_refs_resolve', all(set(json.loads(r['final_evidence_refs'])) <= set(ev) for r in target))
    check('independent_3_layer_columns', all(r['direct_sales_eligibility'] and r['purchase_status'] and r['purchase_limit_status'] and r['limit_scope_status'] for r in target))
    check('available_has_exact_direct_and_positive_status', all(r['direct_sales_eligibility'] == 'PROVEN' and r['purchase_status'] == 'LIMITED_OPEN' and r['evidence_basis'] == 'OFFICIAL_CURRENT_POSITIVE' and r['explicit_current_positive'] == 'True' for r in target if r['eligibility'] == 'CURRENTLY_AVAILABLE'))
    check('th_exact_ac_suspend_d_positive_partial', all(full[c]['direct_sales_eligibility'] == 'PROVEN' and full[c]['purchase_status'] == 'TEMPORARILY_SUSPENDED' and full[c]['effective_from'] == '2026-09-21' for c in ['018043', '018044']) and full['022525']['eligibility'] == 'CURRENTLY_AVAILABLE' and full['022525']['limit_scope_status'] == 'PARTIAL' and 'AMBIGUOUS' in full['022525']['threshold_inclusive'])
    check('ht_conflict_not_forced_available_ineligible', all(full[c]['direct_sales_eligibility'] == 'PROVEN' and full[c]['eligibility'] == 'UNRESOLVED' and full[c]['unresolved_reason'] == 'OFFICIAL_SOURCE_CONFLICT' and full[c]['purchase_limit_amount'] == '5' and full[c]['final_current_direct_minimum'] == '10 CNY' for c in ['019524', '019525', '022664']))
    requests = [json.loads(s) for s in (D / (P + '-request-manifest.jsonl')).read_text('utf-8').splitlines()]
    check('request_ids_unique_and_scope_only13', len({r['request_id'] for r in requests}) == len(requests) and all(set(r.get('share_codes', [])) <= selected and urlsplit(r['url']).hostname in official for r in requests))
    check('no_financial_login_or_bypass', all(r['financial_login'] is False and r['security_guard_bypass'] is False for r in requests))
    http = [r for r in requests if r['request_id'].startswith('AR')]
    check('http_actual_hashes_and_no_retries', len(http) == summary['NETWORK_REQUESTS']['instrumented_http_attempts'] == 7 and all(r['retry_count'] == 0 and (not r['raw_path'] or b.sha(D / r['raw_path']) == r['body_sha256']) for r in http))
    check('http_no_same_url_duplicate_download', len({r['url'] for r in http}) == len(http))
    check('current_dns_public_all6_admitted', len(b.rows(P + '-hosts.csv')) == 6 and all(r['HOST_HTTP_ADMISSION'] == 'YES' and all(x['classification'] == 'PUBLIC_GLOBAL' for x in json.loads(r['classification'])) for r in b.rows(P + '-hosts.csv')))
    new_matrix = b.rows(b.MATRIX + '.csv')
    old_matrix = b.rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-ACCESS-RECOVERY.csv')
    check('matrix_historical_rows_unchanged_new39_scope_only', new_matrix[:len(old_matrix)] == old_matrix and len(new_matrix)-len(old_matrix) == len(selected)*3 and all(r['share_code'] in selected and r['field_group'] in b.GROUPS for r in new_matrix[len(old_matrix):]))
    old_gaps = b.rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-ACCESS-RECOVERY.csv')
    new_gaps = b.rows(b.GAPS)
    check('gaps_other_groups_and_other66_unchanged', len(new_gaps) == len(old_gaps)+len(selected)*3 and all(new == old for old, new in zip(old_gaps, new_gaps) if old['share_code'] not in selected or old['field_group'] not in b.GROUPS))
    check('gaps_original_missing_requirement_preserved', all(new['missing_requirement'] == old['missing_requirement'] for old, new in zip(old_gaps, new_gaps)))
    check('source02_not_pass_and_nonproduction', summary['SOURCE02_STATUS'] == 'NOT_PASS' and summary['THIRD_PARTY_BUSINESS_SOURCES_USED'] == 0 and all(r['adapter_contract_status'] == 'NOT_ADMITTED_BY_THIS_WORK_UNIT' for r in new_matrix[len(old_matrix):]))
    check('expected_git_branch', git('branch', '--show-current').decode().strip() == summary['BRANCH'])
    changed = git('diff', '--name-only', b.SOURCE).decode().splitlines()
    check('no_tracked_production_changes', all(n.startswith('docs/work-units/') for n in changed))
    if require_review:
        review = b.read(P + '-accuracy-review.json')
        check('fresh_review_pass', review.get('verdict', review.get('INDEPENDENT_ACCURACY_REVIEW')) == 'PASS')
        candidate = b.read(P + '-review-candidate.json')
        check('reviewed_candidate_immutable', all(b.sha(D / x['path']) == x['sha256'] for x in candidate['files']))
    if require_seal:
        seal = b.read(P + '-sha256.json')
        check('sha256_seal_all_files_match', all(b.sha(D / x['path']) == x['sha256'] for x in seal['files']))
    if check_index:
        seal = b.read(P + '-sha256.json')
        check('staged_index_blobs_match_seal', all(hashlib.sha256(git('show', ':docs/work-units/' + x['path'])).hexdigest() == x['sha256'] for x in seal['files']))
    return dict(verdict='PASS', checks_passed=len(checks), checks=checks, full79=b.counts(complete), nasdaq100=summary['FINAL_NASDAQ100'], unresolved_codes=summary['UNRESOLVED_CODES'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--require-review', action='store_true')
    ap.add_argument('--require-seal', action='store_true')
    ap.add_argument('--check-index', action='store_true')
    args = ap.parse_args()
    print(json.dumps(verify(args.require_review, args.require_seal, args.check_index), ensure_ascii=False, indent=2))
