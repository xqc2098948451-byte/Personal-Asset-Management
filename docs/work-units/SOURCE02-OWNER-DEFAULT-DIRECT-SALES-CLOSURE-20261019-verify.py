"""Verify SOURCE02 closure data conservation, policy scope, and provenance.

This is author-side data verification, not independent closure review or runtime.
The original accepted EID CSV strings are the comparison authority.
"""
from __future__ import annotations
import copy
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "docs/work-units"
P = "SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019"
OLD = "SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018"
BASE = "2604d623a891ff062008b7572c6c2a6f05c8cca3"
OWNER_SHA = "4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22"
POLICY_ID = "OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1"
OWNER = P + "-owner-instruction.txt"
DIRECT = "DIRECT_SALES_ELIGIBILITY"
MATRIX = "SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv"
DEFAULTS = "SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CELLS-20261019.csv"
POLICY = "SOURCE02-FINAL-SOURCE-POLICY-COVERAGE-20261019.json"
FROZEN = "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv"
FIELDS = ("LEGAL_IDENTITY", "TARGET_INDEX", "TARGET_ETF_RELATION", "SHARE_CLASS", "CURRENCY",
          "MANAGER_IDENTITY", DIRECT, "PURCHASE_STATUS", "PURCHASE_LIMIT")
EXPECTED_COUNTS = {"total_business_field_cells": 711, "business_field_coverage": 711,
                   "official_eid_field_cells": 690, "owner_policy_default_cells": 21,
                   "source_required_field_groups": 8, "source_required_field_cells": 632,
                   "source_required_covered_cells": 632, "direct_sales_eid_explicit": 58,
                   "direct_sales_owner_default": 21, "exact_share_mappings": 79, "eid_fund_ids": 23}
PRECEDENCE = ["EXPLICIT_CURRENT_OFFICIAL_NEGATIVE", "EXPLICIT_CURRENT_OFFICIAL_POSITIVE", "OWNER_POLICY_DEFAULT_POSITIVE"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def rows(name):
    with (D / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def fingerprint(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def file_record(path):
    data = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(data), "bytes": len(data)}


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def validate_source_inputs():
    source = load(P + "-source-inputs.json")
    check(source["source_base_sha"] == BASE, "SOURCE_BASE")
    check(source["owner_instruction_sha256"] == OWNER_SHA, "OWNER_HASH_REFERENCE")
    check(source["network_requests_performed_by_closure"] == 0, "NO_NEW_NETWORK")
    records = source["input_artifacts"]
    check(len(records) == len({r["path"] for r in records}), "SOURCE_INPUT_UNIQUENESS")
    for record in records:
        check(file_record(ROOT / record["path"]) == record, "SOURCE_BYTES_CHANGED:" + record["path"])
    current = {r["path"]: r for r in records}
    old_review = load(OLD + "-independent-review.json")
    old_manifest = load(OLD + "-review-inputs.json")
    check(old_review["result"] == "PASS" and old_review["material_finding_count"] == 0, "UPSTREAM_FRESH_REVIEW")
    check(sha((D / (OLD + "-review-inputs.json")).read_bytes()) == old_review["sealed_input_manifest_sha256"], "UPSTREAM_REVIEW_BINDING")
    check(source["upstream_review_input_manifest_sha256"] == old_review["sealed_input_manifest_sha256"], "UPSTREAM_REFERENCE")
    exceptions = source["authorized_non_evidence_attribute_exceptions"]
    check(len(exceptions) <= 1, "ONLY_ATTRIBUTES_EXCEPTION_ALLOWED")
    by_path = {r["path"]: r for r in exceptions}
    for record in old_manifest["input_artifacts"]:
        path = record["path"]
        check(path in current, "OLD_INPUT_OMITTED:" + path)
        if current[path] == record:
            continue
        check(path == "docs/work-units/.gitattributes" and path in by_path, "OLD_EVIDENCE_MODIFIED:" + path)
        exception = by_path[path]
        check(exception["accepted_record"] == record and exception["current_record"] == current[path], "ATTRIBUTE_RECORD_BINDING")
        check(exception["accepted_bytes_verified_from_git_commit"] == BASE, "ATTRIBUTE_BASE")
        accepted = subprocess.run(["git", "show", BASE + ":" + path], cwd=ROOT,
                                  capture_output=True, check=True).stdout
        check(sha(accepted) == record["sha256"] and len(accepted) == record["bytes"], "ATTRIBUTE_OLD_BYTES")
        check((ROOT / path).read_bytes().startswith(accepted), "ATTRIBUTE_APPEND_ONLY")
    check(sha((D / OWNER).read_bytes()) == OWNER_SHA, "OWNER_AUTHORITY_BYTES")
    return source


def authority_codes():
    text = (D / OWNER).read_text(encoding="utf-8-sig")
    section = text.split("3. 当前21个Owner default cells", 1)[1].split("4. 默认规则优先级", 1)[0]
    codes = [s.strip() for s in section.splitlines() if s.strip().isdigit() and len(s.strip()) == 6]
    check(len(codes) == len(set(codes)) == 21, "OWNER_EXACT_CODE_SET")
    return set(codes)


def validate_matrix(matrix, context):
    old, registry, frozen, identities, allowed = context
    check(len(matrix) == 711, "MATRIX_SIZE")
    indexed = {(r["share_code"], r["field_group"]): r for r in matrix}
    check(len(indexed) == 711, "MATRIX_DUPLICATE")
    check(set(indexed) == {(c, f) for c in frozen for f in FIELDS}, "EXACT_CARTESIAN_79_BY_9")
    check({r["parent_code"] for r in matrix} == {r["parent_code"] for r in frozen.values()}, "PARENT_SCOPE")
    defaults, official = [], []
    for key, row in indexed.items():
        code, field = key
        previous = old[key]
        check(row["parent_code"] == frozen[code]["parent_code"] == identities[code]["parent_code"], "PARENT_BINDING:" + code)
        check(row["eid_fund_id"] == identities[code]["eid_fund_id"], "FUND_ID_BINDING:" + code)
        check(row["business_state"] == frozen[code]["eligibility"], "FROZEN_BUSINESS_STATE:" + code)
        check(row["availability_evidence_basis"] == frozen[code]["evidence_basis"], "FROZEN_AVAILABILITY_BASIS:" + code)
        check(row["business_field_covered"] == "true" and row["schema_version"] == "1", "BUSINESS_FIELD_CONTRACT")
        check(row["source_required"] == str(field != DIRECT).lower(), "REQUIRED_SOURCE_SCOPE")
        check(row["upstream_eid_coverage_row_sha256"] == fingerprint(previous), "UPSTREAM_COVERAGE_BINDING")
        check(row["upstream_missing_reason"] == previous["missing_reason"], "OLD_GAP_AUDIT")
        if previous["status"] == "FORMAL_V1":
            official.append(row)
            for column, value in previous.items():
                check(row[column] == value, "OFFICIAL_COVERAGE_CHANGED:" + code + ":" + field + ":" + column)
            reg = registry[key]
            for column, value in reg.items():
                check(row[column] == value, "OFFICIAL_REGISTRY_CHANGED:" + code + ":" + field + ":" + column)
            check(row["upstream_eid_registry_row_sha256"] == fingerprint(reg), "UPSTREAM_REGISTRY_BINDING")
            check(row["evidence_basis"] == "CSRC_EID_FORMAL" and row["source"] == "CSRC_EID", "OFFICIAL_BASIS")
            check(row["official_source_claim"] == "true" and row["owner_policy_provenance"] == "false", "OFFICIAL_CLAIM")
            check(row["owner_policy_authority"] == "null" and row["policy_id"] == row["policy_effective_date"] == "", "OFFICIAL_NOT_DEFAULT")
            if field == DIRECT:
                check(row["value"] == json.loads(previous["normalized_output"])["direct_sales_eligibility"], "OFFICIAL_DIRECT_VALUE")
                check(row["direct_sales_evidence_basis"] == "CSRC_EID_FORMAL", "OFFICIAL_DIRECT_BASIS")
            else:
                check(row["value"] == row["direct_sales_evidence_basis"] == "", "DIRECT_ONLY_COLUMNS")
        else:
            defaults.append(row)
            check(code in allowed and field == DIRECT and key not in registry, "DEFAULT_EXACT_SCOPE")
            check(row["status"] == "OWNER_POLICY_DEFAULT_POSITIVE" and row["value"] == "YES", "DEFAULT_VALUE")
            check(json.loads(row["normalized_output"]) == {"direct_sales_eligibility": "YES"}, "DEFAULT_NORMALIZED_VALUE")
            check(row["evidence_basis"] == row["direct_sales_evidence_basis"] == "OWNER_POLICY_DEFAULT", "DEFAULT_BASIS")
            check(row["policy_id"] == POLICY_ID and row["policy_effective_date"] == "2026-10-19", "DEFAULT_POLICY")
            check(row["official_source_claim"] == "false" and row["owner_policy_provenance"] == "true", "DEFAULT_NOT_OFFICIAL")
            check(row["source_id"] == "NOT_APPLICABLE", "DEFAULT_SOURCE_ID")
            for column in ("source", "source_platform", "formal_status", "eid_path_type"):
                check(row[column] == "NOT_APPLICABLE_OWNER_POLICY_DEFAULT", "DEFAULT_SOURCE_SENTINEL")
            for column in ("canonical_url", "document_instance_id", "document_date", "effective_date", "effective_version",
                           "disclosure_issuer", "body_hash", "retrieved_at", "upstream_eid_registry_row_sha256", "missing_reason"):
                check(row[column] == "", "DEFAULT_HAS_NO_OFFICIAL_LOCATOR:" + column)
            check(row["provenance"] == row["body_hashes"] == "[]", "DEFAULT_HAS_NO_OFFICIAL_PROOF")
            check(row["parser_recipe_id"] == "OWNER_DIRECT_POLICY_DEFAULT_V1" and row["parser_version"] == "1.0.0", "DEFAULT_DERIVATION_RECIPE")
            authority = json.loads(row["owner_policy_authority"])
            check(authority == {"provenance_type": "OWNER_POLICY_DEFAULT", "policy_id": POLICY_ID,
                                 "policy_effective_date": "2026-10-19", "share_code": code, "field_group": DIRECT,
                                 "owner_instruction_path": "docs/work-units/" + OWNER, "owner_instruction_sha256": OWNER_SHA,
                                 "official_source_claim": False, "owner_policy_provenance": True}, "OWNER_AUTHORITY_EXACT")
    check(len(official) == 690 and len(defaults) == 21, "SOURCE_POLICY_SPLIT")
    check({r["share_code"] for r in defaults} == allowed, "DEFAULT_EXACT_LIST")
    check(sum(r["field_group"] == DIRECT for r in official) == 58, "OFFICIAL_DIRECT_58")
    check(sum(r["source_required"] == "true" and r["official_source_claim"] == "true" for r in matrix) == 632, "SOURCE_REQUIRED_632")
    check(all(indexed[(code, DIRECT)]["business_state"] == "INELIGIBLE" for code in ("040047", "040048")), "INELIGIBLE_NOT_RECLASSIFIED")
    # These four old gaps remain policy defaults, never global official negatives.
    check(all(indexed[(code, DIRECT)]["evidence_basis"] == "OWNER_POLICY_DEFAULT" for code in ("003722", "012871", "040047", "040048")), "SUBCHANNEL_NEGATIVES_NOT_PROMOTED")
    return defaults


def verify():
    source = validate_source_inputs()
    old_rows = rows(OLD + "-field-coverage.csv")
    old = {(r["share_code"], r["field_group"]): r for r in old_rows}
    registry = {(r["share_code"], r["field_group"]): r for r in rows(OLD + "-field-registry.csv")}
    frozen = {r["share_code"]: r for r in rows(FROZEN)}
    identities = {r["share_code"]: r for r in rows(OLD + "-identity-map.csv")}
    codes = authority_codes()
    check(len(frozen) == len(identities) == 79 and len(old) == 711 and len(registry) == 690, "INPUT_COUNTS")
    check(len({r["parent_code"] for r in frozen.values()}) == 23, "PARENTS_23")
    check(Counter(r["eligibility"] for r in frozen.values()) == {"CURRENTLY_AVAILABLE": 29, "TEMPORARY_CURRENT_EXCLUSION": 48, "INELIGIBLE": 2}, "FROZEN_29_48_2_0")
    check(len({r["eid_fund_id"] for r in identities.values()}) == 23, "FUND_IDS_23")
    check(all(r["mapping_status"] == "EXACT" and "rnd=" not in r["canonical_eid_detail_url"] for r in identities.values()), "EXACT_CANONICAL_IDENTITY")
    gaps = rows(OLD + "-gaps.csv")
    check(len(gaps) == 21 and {r["share_code"] for r in gaps} == codes and all(r["field_group"] == DIRECT for r in gaps), "OWNER_MATCHES_OLD_21_GAPS")
    context = (old, registry, frozen, identities, codes)
    matrix = rows(MATRIX)
    defaults = validate_matrix(matrix, context)
    check(rows(DEFAULTS) == defaults, "DEFAULT_CSV_IS_EXACT_MATRIX_SUBSET")
    policy = load(POLICY)
    check(policy["coverage"] == EXPECTED_COUNTS, "PROGRAM_COUNTS")
    check(policy["business_field_groups"] == list(FIELDS) and policy["source_required_field_groups"] == [f for f in FIELDS if f != DIRECT], "FIELD_GROUPS")
    for field in FIELDS:
        check(policy["field_groups"][field] == {"business": 79, "official_eid": 58 if field == DIRECT else 79,
                                               "owner_default": 21 if field == DIRECT else 0, "official_source_required": field != DIRECT}, "FIELD_GROUP_COUNTS")
    check(policy["policy_scope"] == {"field_group": DIRECT, "exact_share_codes": sorted(codes)}, "POLICY_EXACT_SCOPE")
    check(policy["precedence"] == PRECEDENCE, "NEGATIVE_POSITIVE_DEFAULT_PRECEDENCE")
    check(policy["precedence_scope"] == "EXACT_SHARE_CURRENT_OFFICIAL_DIRECT_SALES_ONLY", "PRECEDENCE_SCOPE")
    check(policy["subchannel_negative_rule"] == "SUBCHANNEL_OR_AMBIGUOUS_NEGATIVE_IS_NOT_AN_ALL_MANAGER_DIRECT_NEGATIVE", "SUBCHANNEL_SCOPE")
    check(policy["manager_production_dependency"] == "NO" and policy["primary_formal_fund_source"] == "CSRC_EID", "NO_MANAGER_DEPENDENCY")
    check(policy["manager_historical_evidence_retained"] is True and policy["business_state_reclassification"] is False, "HISTORICAL_EVIDENCE_AND_BUSINESS_FREEZE")
    check(policy["csv_contract"]["columns"] == list(matrix[0]) and len(matrix[0]) == 40, "CSV_SCHEMA")
    check(policy["scope_limits"] == {"nav_is_not_a_wu014_source02_field": True, "business_availability_basis_is_separate": True,
                                     "official_eid_coverage_is_not_711": True, "new_network_requests": 0, "runtime_implemented": False}, "TASK_SCOPE")
    policy_cells = {r["share_code"]: r for r in policy["owner_policy_cells"]}
    check(len(policy_cells) == 21 and set(policy_cells) == codes, "POLICY_JSON_SCOPE")
    for row in defaults:
        p = policy_cells[row["share_code"]]
        check(p["source_id"] is p["source_url"] is p["document_locator"] is None, "POLICY_JSON_NO_OFFICIAL_SOURCE")
        check(p["official_source_claim"] is False and p["owner_policy_provenance"] is True, "POLICY_JSON_CLAIM")
        for column in ("share_code", "parent_code", "field_group", "value", "evidence_basis", "policy_id", "policy_effective_date", "source", "business_state", "availability_evidence_basis"):
            check(p[column] == row[column], "POLICY_JSON_ROW_MATCH:" + column)
        check(p["normalized_output"] == json.loads(row["normalized_output"]) and p["owner_policy_authority"] == json.loads(row["owner_policy_authority"]), "POLICY_JSON_PROVENANCE")
    report = load(P + ".json")
    check(report["COVERAGE"] == EXPECTED_COUNTS and report["FIELD_GROUP_COVERAGE"] == policy["field_groups"], "REPORT_DERIVED_COUNTS")
    check(report["BUSINESS_FACTS_CHANGED"] == report["EID_SOURCE_OUTPUTS_CHANGED"] == "NO", "REPORT_CONSERVATION")
    check(report["OWNER_DEFAULT_EXACT_CODES"] == sorted(codes) and report["PRECEDENCE"] == PRECEDENCE, "REPORT_POLICY")
    check(report["DEFAULT_SOURCE_CLAIM_IS_OFFICIAL"] is False, "REPORT_NO_FALSE_OFFICIAL_CLAIM")
    check(report["SOURCE_INPUT_MANIFEST_SHA256"] == sha((D / (P + "-source-inputs.json")).read_bytes()), "REPORT_SOURCE_INPUT_BINDING")
    if report["SOURCE_CLOSURE_REVIEW"] == "PENDING":
        check(report["CURRENT_SOURCE_USE_ADMITTED_FOR_V1"] == report["SOURCE02_STATUS"] == "NOT_PASS", "PENDING_GATE_CLOSED")
        check(report["SOURCE_CLOSURE_REVIEW_RECEIPT"] is report["SOURCE_CLOSURE_REVIEW_SHA256"] is None, "PENDING_NO_FAKE_REVIEW")
    else:
        check(report["SOURCE_CLOSURE_REVIEW"] == "PASS", "REVIEW_STATUS")
        receipt_path = ROOT / report["SOURCE_CLOSURE_REVIEW_RECEIPT"]
        check(sha(receipt_path.read_bytes()) == report["SOURCE_CLOSURE_REVIEW_SHA256"], "FRESH_REVIEW_RECEIPT_HASH")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
        check(receipt["result"] == "PASS" and receipt["material_finding_count"] == 0, "FRESH_REVIEW_PASS_ZERO")
        check(receipt["sealed_input_manifest_sha256"] == sha((D / (P + "-review-inputs.json")).read_bytes()), "FRESH_REVIEW_IMMUTABLE_BINDING")
        check(report["CURRENT_SOURCE_USE_ADMITTED_FOR_V1"] == "PASS" and report["SOURCE02_STATUS"] == "PASS_FOR_WU014_V1_SCOPE", "REVIEWED_GATE")
    negative_controls = []
    mutation_specs = [
        ("DEFAULT_FALSE_OFFICIAL_CLAIM", (defaults[0]["share_code"], DIRECT), "official_source_claim", "true"),
        ("DEFAULT_FAKE_EID_URL", (defaults[0]["share_code"], DIRECT), "canonical_url", "https://eid.csrc.gov.cn/fake"),
        ("DEFAULT_BUSINESS_RECLASSIFICATION", ("040047", DIRECT), "business_state", "CURRENTLY_AVAILABLE"),
        ("OFFICIAL_NORMALIZED_CHANGE", ("019524", "SHARE_CLASS"), "normalized_output", '{"share_class":"C"}'),
        ("OFFICIAL_PROVENANCE_LOSS", ("014978", DIRECT), "provenance", "[]"),
    ]
    for name, key, column, value in mutation_specs:
        mutated = copy.deepcopy(matrix)
        row = next(r for r in mutated if (r["share_code"], r["field_group"]) == key)
        row[column] = value
        try:
            validate_matrix(mutated, context)
        except AssertionError as error:
            negative_controls.append({"case": name, "result": "REJECTED", "reason": str(error)})
        else:
            raise AssertionError("NEGATIVE_CONTROL_ACCEPTED:" + name)
    result = {"schema_version": 1, "result": "VERIFIED", "verification_type": "AUTHOR_DATA_CONSERVATION_NOT_INDEPENDENT_REVIEW",
              "coverage": EXPECTED_COUNTS, "immutable_old_source_inputs": len(load(OLD + "-review-inputs.json")["input_artifacts"]),
              "source_input_records": len(source["input_artifacts"]), "official_rows_compared_losslessly": 690,
              "official_direct_rows_preserved": 58, "owner_default_rows_checked": 21,
              "frozen_business_counts": dict(Counter(r["eligibility"] for r in frozen.values())),
              "negative_controls": negative_controls, "data_artifacts": [file_record(D / name) for name in (MATRIX, DEFAULTS, POLICY)],
              "owner_instruction_sha256": OWNER_SHA, "source_input_manifest_sha256": report["SOURCE_INPUT_MANIFEST_SHA256"],
              "independent_closure_review_status": report["SOURCE_CLOSURE_REVIEW"], "network_requests": 0,
              "runtime_tests_performed": False, "gate_admitted_by_this_verifier": False}
    (D / (P + "-verification.json")).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"result": "VERIFIED", "official_preserved": 690, "owner_defaults": 21,
                      "negative_controls_rejected": len(negative_controls), "closure_review": report["SOURCE_CLOSURE_REVIEW"]}, ensure_ascii=False))


if __name__ == "__main__":
    verify()
