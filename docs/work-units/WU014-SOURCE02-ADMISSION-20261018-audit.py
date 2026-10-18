"""Reproduce admission evidence offline. This script never grants source admission."""
import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "docs/work-units"
BASE = "6f87f131b5e4f9305fbc7781e32bca5b02bbb5cf"
FREEZE = "50a77fb7d42ba7a32cf25a04785de28b6cdc26d8"
OUTPUT = "WU014-SOURCE02-ADMISSION-20261018-evidence.json"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(name):
    return json.loads((WORK / name).read_text(encoding="utf-8-sig"))


def rows(name):
    with (WORK / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def derive():
    final_name = "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv"
    final = rows(final_name)
    freeze_name = "FUND-CURRENT-DIRECT-SALES-BUSINESS-FREEZE-20261018.json"
    freeze = load(freeze_name)
    eligible = rows("FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv")
    r5 = load("FUND-CURRENT-SHARE-VECTOR-R5-20261017.json")
    vector = {r["share_code"]: r for r in r5["current_operational_share_vector"]}
    assert len({r["share_code"] for r in final}) == len(final)
    assert set(vector) == {r["share_code"] for r in final}
    for row in final:
        for key in ("parent_code", "share_code", "share_class", "currency", "official_share_name"):
            assert row[key] == vector[row["share_code"]][key], (row["share_code"], key)
        assert row["target_index"] == r5["parents"][row["parent_code"]]["target_index"]
        assert row["evidence_basis"] and row["identity_evidence_ref"]
        assert row["current_check_cutoff"] and row["source_retrieved_at"]
        assert row["eligibility"] in {
            "CURRENTLY_AVAILABLE", "TEMPORARY_CURRENT_EXCLUSION", "INELIGIBLE", "UNRESOLVED"
        }
    assert eligible == [r for r in final if r["eligibility"] == "CURRENTLY_AVAILABLE"]
    counts = dict(sorted(Counter(r["eligibility"] for r in final).items()))
    for key, value in freeze["FINAL_79"].items():
        assert counts.get(key, 0) == value
    assert freeze["INDEPENDENT_ACCURACY_REVIEW"] == "PASS"
    review = load(freeze["review_ref"])
    assert review["verdict"] == "PASS" and not review["findings"] and not review["required_changes"]
    assert sha((WORK / freeze["review_ref"]).read_bytes()) == freeze["review_sha256"]
    hash_records = []
    for item in freeze["bound_artifacts"]:
        raw = (WORK / item["path"]).read_bytes()
        assert sha(raw) == item["sha256"], item["path"]
        assert raw == git("show", FREEZE + ":docs/work-units/" + item["path"])
        hash_records.append({"path": "docs/work-units/" + item["path"], "sha256": sha(raw), "commit": FREEZE})
    manifests = []
    for name, commit, prefix in (
        ("FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-sha256.json", FREEZE, "docs/work-units/"),
        ("FUND-EID-NAV-VALIDATION-20261018-sha256.json", BASE, ""),
    ):
        manifest = load(name)
        for item in manifest["files"]:
            raw = git("show", commit + ":" + prefix + item["path"])
            assert sha(raw) == item["sha256"], (commit, item["path"])
        manifests.append({"path": "docs/work-units/" + name, "sha256": sha((WORK / name).read_bytes()),
                          "commit": commit, "verified_entries": len(manifest["files"]),
                          "verification_scope": "Exact historical Git blobs; later .gitattributes revisions are not core evidence corruption"})
    owner_scope = rows("FUND-NAV-REQUIRED-SCOPE-20261018.csv")
    assert len(owner_scope) == len(eligible)
    for old, new in zip(eligible, owner_scope, strict=True):
        assert all(new[k] == v for k, v in old.items()), old["share_code"]
    matrix_name = "FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-CLOSED.csv"
    matrix = rows(matrix_name)
    relevant_groups = ("LEGAL_IDENTITY", "TARGET_INDEX", "TARGET_ETF_RELATION", "SHARE_CLASS_CURRENCY",
                       "DIRECT_SALES_ELIGIBILITY", "PURCHASE_STATUS", "PURCHASE_LIMIT")
    terms = {}
    for group in relevant_groups:
        group_rows = [r for r in matrix if r["field_group"] == group]
        terms[group] = {
            "rows": len(group_rows),
            "terms_review_status": dict(sorted(Counter(r["terms_review_status"] for r in group_rows).items())),
            "adapter_contract_status": dict(sorted(Counter(r["adapter_contract_status"] for r in group_rows).items())),
        }
    by_index = {}
    for index in sorted({r["target_index"] for r in final}):
        subset = [r for r in final if r["target_index"] == index]
        by_index[index] = {
            "parent_count": len({r["parent_code"] for r in subset}), "share_count": len(subset),
            "states": {key: sum(r["eligibility"] == key for r in subset) for key in freeze["FINAL_79"]},
        }
    assert set(by_index) == {"SP500", "NASDAQ100"}
    assert not any(r["eligibility"] == "UNRESOLVED" for r in final)
    assert not any(r["conflict"].lower() == "true" for r in final)
    sentinel = r5["sentinel_017028"]
    assert sentinel["DECISION_AUTHORITY"] == "OWNER_ADJUDICATION"
    assert {r["share_code"] for r in final if r["parent_code"] == "017028"} == set(sentinel["CURRENT_OPERATIONAL_SHARES"])
    return {
        "audit_scope": "Accepted 2026-10-18 operational scope only; not absolute legal nonexistence or future completeness",
        "source_commits": {"direct_sales_freeze": FREEZE, "eid_validation": BASE},
        "TARGET_PARENT_COUNT": len({r["parent_code"] for r in final}),
        "EXACT_SHARE_ROWS": len(final), "UNIQUE_CODES": len({r["share_code"] for r in final}),
        "DUPLICATES": len(final) - len({r["share_code"] for r in final}),
        "STATES": {key: counts.get(key, 0) for key in freeze["FINAL_79"]}, "BY_INDEX": by_index,
        "EVIDENCE_BASIS_COUNTS": dict(sorted(Counter(r["evidence_basis"] for r in final).items())),
        "CURRENT_AVAILABLE_CURRENCY_COUNTS": dict(sorted(Counter(r["currency"] for r in eligible).items())),
        "ELIGIBLE_IS_EXACT_FULL_ROW_FILTER": True, "OWNER_NAV_SCOPE_ORIGINAL_BUSINESS_FIELDS_UNCHANGED": True,
        "IDENTITY_CONSERVATION_AGAINST_REVIEWED_R5": True, "OWNER_ADJUDICATION_PROVENANCE_PRESERVED": True,
        "owner_policy_017028": sentinel,
        "coverage_semantics": "Complete accepted operational identity/business classification; source-use admission remains separate",
        "assessment_cutoff": freeze["business_cutoff"],
        "assessment_cutoff_timezone": freeze["business_cutoff_timezone"],
        "last_target3_capture_saved_at": freeze["last_target3_check_capture_saved_at"],
        "date_policy": "Per-source publication/effective/retrieval and per-row current_check_cutoff retained verbatim; unpublished dates remain unknown; captured-at is not publication/status date",
        "BUSINESS_ACCURACY_REVIEW": "PASS; does not grant source admission",
        "SOURCE02_INHERITED_STATUS": freeze["SOURCE02_STATUS"],
        "source_use_matrix_observations": terms,
        "source_use_matrix_sha256": sha((WORK / matrix_name).read_bytes()),
        "source_use_policy_ref": "docs/architecture/05-market-data-architecture.md#md-09",
        "source_use_assessment_rule": "Historical NOT_ADMITTED labels alone do not decide reassessment; requires current-use reviewer judgement against retained evidence. WU014 implementation and WU020 activation are not admission prerequisites.",
        "business_freeze_manifest_sha256": sha((WORK / freeze_name).read_bytes()),
        "final_member_csv_sha256": sha((WORK / final_name).read_bytes()),
        "verified_bound_artifacts": hash_records, "verified_source_manifests": manifests,
        "SOURCE_HASH_ASSERTIONS": len(hash_records) + sum(m["verified_entries"] for m in manifests),
        "backend_tree": git("rev-parse", BASE + ":backend").decode().strip(),
        "NEW_EXTERNAL_REQUESTS": 0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = derive()
    content = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if args.check:
        assert (WORK / OUTPUT).read_bytes() == content
    else:
        (WORK / OUTPUT).write_bytes(content)
    print(json.dumps({"mode": "CHECK" if args.check else "BUILD", **{k: result[k] for k in
        ("TARGET_PARENT_COUNT", "EXACT_SHARE_ROWS", "UNIQUE_CODES", "DUPLICATES", "STATES", "BY_INDEX", "SOURCE_HASH_ASSERTIONS")}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
