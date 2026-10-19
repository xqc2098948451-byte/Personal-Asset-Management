"""Read-only data/provenance verification for this research candidate."""
import csv
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
import xlrd

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
BASE = "b29507da402488a2297561e69cfb624709fb34fa"
FIXED = {"FIXED_WITH_EXISTING_EVIDENCE_NOT_LIVE_RECHECKED","FIXED_VALIDATED_CURRENTLY_ACCESSIBLE"}


def load(name):
    return json.loads((D/name).read_text(encoding="utf-8"))


def rows(name):
    return list(csv.DictReader((D/name).open(encoding="utf-8-sig",newline="")))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    checks = []
    review = load("FUND-OWNER-ADJUDICATION-20261017-independent-review.json")
    assert review["result"] == "PASS"
    assert all(digest(ROOT/p) == h for p,h in review["reviewed_artifact_sha256"].items())
    checks.append("Phase A PASS and all 8 reviewed byte hashes still match")
    shares = rows("FUND-FINAL-OTC-TARGET-SHARES-20261017.csv")
    share_json = load("FUND-FINAL-OTC-TARGET-SHARES-20261017.json")
    matrix = load("FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017.json")
    matrix_csv = rows("FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017.csv")
    gaps = rows("FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261017.csv")
    summary = load("FUND-OFFICIAL-SOURCE-CHANNEL-SUMMARY-20261017.json")
    # CSV is a string-cell serialization; compare every nested cell explicitly.
    for actual,expected in ((shares,share_json["records"]),(matrix_csv,matrix["records"])):
        assert len(actual) == len(expected)
        for a,e in zip(actual,expected):
            assert set(a) == set(e)
            for k,value in e.items():
                expected_cell = json.dumps(value,ensure_ascii=False) if isinstance(value,(dict,list)) else str(value)
                assert a[k] == expected_cell, (a.get("share_code"),k)
    assert share_json["summary"] == matrix["summary"] == summary
    codes = {s["share_code"] for s in shares}
    parents = {s["parent_primary_code"] for s in shares}
    universe = {r["primary_code"]:r for r in rows("FUND-FINAL-UNIVERSE-20260630-R2.csv") if r["is_otc_target"] == "true"}
    seeds = load("FUND-TARGET-CLOSURE-20261016-share-current-seeds.json")["known_share_rows"]
    assert len(codes) == len(shares) == 78 and parents == set(universe) and len(parents) == 23
    assert {(s["fund_primary_code"],s["share_code"]) for s in seeds} == {(s["parent_primary_code"],s["share_code"]) for s in shares}
    parent_indices = Counter(universe[p]["final_index_identity"] for p in parents)
    assert parent_indices == {"SP500":6,"NASDAQ100":17}
    assert len({s["manager_name"] for s in shares}) == 17
    assert all(s["share_vector_status"] == "UNRESOLVED" for s in shares)
    assert summary["exact_otc_shares_complete_count"] is None and summary["source02_status"] == "NOT_PASS"
    assert all(s["current_purchase_status"] == s["direct_sales_status"] == s["direct_sales_eligible"] == "UNRESOLVED" for s in shares)
    checks.append("23 parents 6/17, known78 exact identity union, 17 managers, vector/current uncertainty retained")
    groups = set(summary["field_group_counts"])
    assert len(groups) == 18 and len(matrix_csv) == 78*18 == 1404
    assert {(r['share_code'],r['field_group']) for r in matrix_csv} == {(c,g) for c in codes for g in groups}
    assert len({(r['share_code'],r['field_group']) for r in matrix_csv}) == 1404
    assert set(r["validation_status"] for r in matrix_csv) <= FIXED | {"CANDIDATE_NEEDS_ADAPTER_VALIDATION","UNRESOLVED_SOURCE_CHANNEL","NOT_APPLICABLE"}
    gap_keys = {(g["share_code"],g["field_group"]) for g in gaps}
    for r in matrix_csv:
        if r["validation_status"] not in FIXED | {"NOT_APPLICABLE"}:
            assert (r["share_code"],r["field_group"]) in gap_keys
        assert "CADENCE_IS_NOT_FRESHNESS" in r["freshness_rule"]
        if r["validation_status"] != "NOT_APPLICABLE":
            assert r["source_role"] and r["identity_parameters"] and r["evidence_ref"]
        p = json.loads(r["identity_parameters"])
        assert p["share_code"] == r["share_code"] and p["parent_primary_code"] == r["parent_code"]
        assert r["fallback_validation_status"] in FIXED | {"CANDIDATE_NEEDS_ADAPTER_VALIDATION","UNRESOLVED_SOURCE_CHANNEL","NOT_APPLICABLE"}
    for field,count in summary["field_group_counts"].items():
        c = Counter(r["validation_status"] for r in matrix_csv if r["field_group"] == field)
        assert dict(c) == count["detailed"]
        assert count["FIXED"] == sum(c[s] for s in FIXED)
        assert sum(count[k] for k in ("FIXED","CANDIDATE","UNRESOLVED","NOT_APPLICABLE")) == 78
    assert len(gaps) == summary["gap_rows"]
    assert all((c,"SHARE_VECTOR_COMPLETENESS") in gap_keys for c in codes)
    checks.append("Complete 78x18 matrix, allowed status enums, every unfixed source/known vector has explicit gap")
    bindings = load("FUND-OFFICIAL-SOURCE-CHANNEL-BINDINGS-20261017.json")
    for r in matrix_csv:
        if r['field_group'] not in ('DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT') or r['validation_status'] not in FIXED:
            continue
        card = bindings['shares'][r['share_code']]
        matching = [p for p in card['product_candidates'] if p['url'] == r['source_url_or_endpoint']]
        assert matching and all(p['local_bytes_verified'] for p in matching)
        for p in matching:
            assert p['semantic_source_status'] not in ('APPLICATION_ERROR_ONLY','UNHYDRATED_OR_NO_EXACT_IDENTITY_TEXT','NO_EXACT_RENDERED_ROW','LOCAL_BYTES_NOT_VERIFIED')
            assert digest(p['path']) == p['sha256']
    bad = bindings['shares']['006480']
    assert any(p['semantic_source_status']=='APPLICATION_ERROR_ONLY' for p in bad['rejected_product_observations'])
    for r in matrix_csv:
        if r['share_code']=='006480' and r['field_group'] in ('DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT','UNIT_NAV','CUMULATIVE_NAV'):
            assert 'queryFundByGFFundcode' in r['source_url_or_endpoint']
            assert r['validation_status']=='CANDIDATE_NEEDS_ADAPTER_VALIDATION'
        if r['field_group'] in ('UNIT_NAV','CUMULATIVE_NAV'):
            assert not any(t in r['source_url_or_endpoint'] for t in ('fund-person-limit','product-status-and-limits','/main/home/index.shtml'))
    for code,amount in (('016452',10),('016453',10),('021000',200)):
        card = bindings['shares'][code]
        delta = card['accepted_current_delta_evidence']
        assert digest(delta['package_path']) == delta['package_sha256']
        assert digest(delta['browser_record']['path']) == delta['browser_record']['sha256']
        assert delta['exact_row']['limit_CNY'] == card['inherited_limits']['amount'] == amount
        assert card['inherited_current_check_cutoff']=='2026-10-15T10:58:32.612Z'
        for r in matrix_csv:
            if r['share_code']==code and r['field_group'] in ('DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT'):
                assert r['source_url_or_endpoint']=='https://www.nffund.com/new/transaction-guide/product-status-and-limits.html'
                assert r['validation_status'] in FIXED and 'NOT_HTTP_RAW' in r['response_format']
        s = next(s for s in shares if s['share_code']==code)
        assert json.loads(s['inherited_purchase_limit'])['amount']==amount
        assert json.loads(s['inherited_purchase_status'])['value']=='开放申购'
    checks.append("Review regressions: no error-only/empty template fixed; exact006480 alternative stays candidate; South accepted 10/10/200 current-delta provenance retained as rendered DOM")
    allowed = {"eid.csrc.gov.cn","www.spglobal.com","indexes.nasdaq.com","www.chinamoney.com.cn","st.gtfund.com"} | {s['manager_domain'] for s in shares}
    for r in matrix_csv:
        if r['source_url_or_endpoint']:
            assert urlsplit(r['source_url_or_endpoint']).hostname in allowed
        if r['field_group'] == 'DIRECT_SALES_ELIGIBILITY' and r['source_host']:
            s = next(s for s in shares if s['share_code'] == r['share_code'])
            assert r['source_host'] == s['manager_domain']
        if r['field_group'] == 'FX_REFERENCE':
            s = next(s for s in shares if s['share_code'] == r['share_code'])
            assert (r['validation_status']=='NOT_APPLICABLE') == (s['currency']=='CNY')
    checks.append("All primary URLs official allowlisted; own-direct manager-only; FX conditional on non-CNY share")
    nav = json.loads((ROOT/'backend/pam/market/data/source01-v1.json').read_text(encoding='utf-8'))
    navcodes = {n['code'] for n in nav['funds']}
    assert navcodes == {'016452','000307','020602','021707','019172','017641'}
    assert navcodes & codes == {'016452','019172','017641'}
    assert summary['target_shares_missing_nav_contract'] == len(codes-navcodes) == 75
    assert {r['share_code'] for r in matrix_csv if r['field_group']=='UNIT_NAV' and r['validation_status'] in FIXED} == navcodes & codes
    for path in ('backend/pam/market/data/source01-v1.json','backend/pam/market/funds.py','backend/pam/market/adapters/fund_nav.py'):
        original = subprocess.check_output(['git','show',BASE+':'+path],cwd=ROOT)
        assert (ROOT/path).read_bytes().replace(b'\r\n',b'\n') == original.replace(b'\r\n',b'\n')
    assert not subprocess.check_output(['git','diff',BASE,'--name-only','--','backend','.gpt-codex'],cwd=ROOT).strip()
    checks.append("All 6 SOURCE01 contracts and runtime unchanged; exact target overlap3/missing75")
    net = load('FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json')
    assert net['transport_requests'] == len(net['records']) == 6
    for r in net['records']:
        assert urlsplit(r['url']).hostname in allowed and r['account_state']=='NONE' and r['retries']==0
        if r.get('body_path'):
            assert digest(ROOT/r['body_path']) == r['sha256']
    live = {r['role']:r for r in net['records']}
    assert live['SP500_REFERENCE']['status_code'] == 403
    biff = xlrd.open_workbook(file_contents=(ROOT/live['SOUTH_016452_EXISTING_NAV']['body_path']).read_bytes()).sheet_by_index(0)
    assert biff.row_values(0)[:3] == ['截止时间','份额净值(元)','份额累计净值(元)']
    assert str(biff.cell_value(1,0)) == '20261015' and float(biff.cell_value(1,1)) > 0
    xml = ET.fromstring((ROOT/live['MORGAN_EXISTING_NAV_XML']['body_path']).read_bytes())
    for code in ('019172','017641'):
        matched = [f for f in xml.iter('Fund') if f.get('FundCode') == code]
        assert matched and all(f.get('FundDate') and float(f.get('NetValue'))>0 and float(f.get('TotalNetValue'))>0 for f in matched)
    checks.append("Six bounded official captures hash-verified; two existing NAV family formats/date fields parsed; S&P403 retained")
    out = dict(result='PASS', checks=checks, target_parent_funds=23, exact_shares_known=78,
        complete_current_share_count=None, share_vector_status='UNRESOLVED', matrix_rows=1404, gap_rows=len(gaps),
        source02_status='NOT_PASS', independent_review='SEPARATE_REQUIRED', verification_scope='Offline data contracts only; no production tests or network performed by this verifier')
    (D/'FUND-OFFICIAL-SOURCE-CHANNEL-20261017-validation.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(out,ensure_ascii=False))


if __name__ == '__main__':
    main()
