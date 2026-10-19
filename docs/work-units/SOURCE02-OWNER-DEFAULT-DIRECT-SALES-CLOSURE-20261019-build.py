"""Build the bounded SOURCE02 Owner-policy closure candidate; no network/runtime.

The existing EID cell strings and their source metadata are copied unchanged.
Only the 21 explicit Owner-authorized direct-sales gaps receive policy values.
This author never admits the SOURCE02 gate or self-reviews the candidate.
"""
from __future__ import annotations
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
FREEZE_SHA = "50a77fb7d42ba7a32cf25a04785de28b6cdc26d8"
POLICY_ID = "OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1"
POLICY_DATE = "2026-10-19"
OWNER_SHA = "4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22"
DIRECT = "DIRECT_SALES_ELIGIBILITY"
FIELDS = ("LEGAL_IDENTITY", "TARGET_INDEX", "TARGET_ETF_RELATION", "SHARE_CLASS",
          "CURRENCY", "MANAGER_IDENTITY", DIRECT, "PURCHASE_STATUS", "PURCHASE_LIMIT")
PRECEDENCE = ("EXPLICIT_CURRENT_OFFICIAL_NEGATIVE", "EXPLICIT_CURRENT_OFFICIAL_POSITIVE", "OWNER_POLICY_DEFAULT_POSITIVE")
MATRIX = "SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv"
DEFAULTS = "SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CELLS-20261019.csv"
POLICY = "SOURCE02-FINAL-SOURCE-POLICY-COVERAGE-20261019.json"
OWNER = P + "-owner-instruction.txt"
FROZEN = "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def fingerprint(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def rows(name):
    with (D / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def save(name, value):
    (D / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def file_record(path):
    data = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(data), "bytes": len(data)}


def authority_codes():
    data = (D / OWNER).read_bytes()
    assert sha(data) == OWNER_SHA, "OWNER_AUTHORITY_BYTES_CHANGED"
    text = data.decode("utf-8-sig")
    section = text.split("3. 当前21个Owner default cells", 1)[1].split("4. 默认规则优先级", 1)[0]
    codes = [line.strip() for line in section.splitlines() if line.strip().isdigit() and len(line.strip()) == 6]
    assert len(codes) == len(set(codes)) == 21
    return set(codes)


def seal_source_inputs():
    """Bind accepted old bytes and the new Owner authority before deriving data."""
    review = load(OLD + "-independent-review.json")
    assert review["result"] == "PASS" and review["material_finding_count"] == 0
    old_input_path = D / (OLD + "-review-inputs.json")
    assert sha(old_input_path.read_bytes()) == review["sealed_input_manifest_sha256"]
    records, exceptions = {}, []
    for r in load(OLD + "-review-inputs.json")["input_artifacts"]:
        actual = file_record(ROOT / r["path"])
        if r["path"] == "docs/work-units/.gitattributes" and actual != r:
            accepted = subprocess.run(["git", "show", BASE + ":" + r["path"]], cwd=ROOT,
                                      check=True, capture_output=True).stdout
            assert sha(accepted) == r["sha256"] and len(accepted) == r["bytes"]
            assert (ROOT / r["path"]).read_bytes().startswith(accepted), "ATTRIBUTES_MUST_BE_APPEND_ONLY"
            exceptions.append({"path": r["path"], "reason": "AUTHORIZED_APPEND_ONLY_NEW_ARTIFACT_BYTE_PRESERVATION",
                               "accepted_record": r, "current_record": actual,
                               "accepted_bytes_verified_from_git_commit": BASE})
        else:
            assert actual == r, ("ACCEPTED_OLD_INPUT_CHANGED", r["path"])
        records[r["path"]] = actual
    # Review/presentation/final business scope are also inputs to this closure.
    extra = [OLD + ".json", OLD + "-independent-review.json", OLD + "-review-inputs.json",
             OLD + "-sha256.json", FROZEN, OWNER]
    for name in extra:
        r = file_record(D / name)
        records[r["path"]] = r
    result = {"schema_version": 1, "source_base_sha": BASE, "business_freeze_sha": FREEZE_SHA,
              "owner_instruction_sha256": OWNER_SHA, "upstream_accuracy_review": "PASS",
              "upstream_review_material_findings": 0,
              "upstream_review_input_manifest_sha256": review["sealed_input_manifest_sha256"],
              "authorized_non_evidence_attribute_exceptions": exceptions,
              "input_artifacts": [records[k] for k in sorted(records)],
              "network_requests_performed_by_closure": 0}
    save(P + "-source-inputs.json", result)
    return result


def write_csv(name, data, columns):
    with (D / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def build():
    authorized = authority_codes()
    source_inputs = seal_source_inputs()
    frozen = {r["share_code"]: r for r in rows(FROZEN)}
    identities = {r["share_code"]: r for r in rows(OLD + "-identity-map.csv")}
    coverage = rows(OLD + "-field-coverage.csv")
    registry = {(r["share_code"], r["field_group"]): r for r in rows(OLD + "-field-registry.csv")}
    gaps = rows(OLD + "-gaps.csv")
    assert len(frozen) == len(identities) == 79
    assert len({r["parent_code"] for r in frozen.values()}) == 23
    assert all(r["mapping_status"] == "EXACT" for r in identities.values())
    assert {r["share_code"] for r in gaps} == authorized and all(r["field_group"] == DIRECT for r in gaps)
    assert len(coverage) == 711 and len(registry) == 690
    assert len({(r["share_code"], r["field_group"]) for r in coverage}) == 711
    assert Counter(r["eligibility"] for r in frozen.values()) == {
        "CURRENTLY_AVAILABLE": 29, "TEMPORARY_CURRENT_EXCLUSION": 48, "INELIGIBLE": 2}
    assert {r["share_code"] for r in coverage if r["status"] != "FORMAL_V1"} == authorized
    assert all(r["field_group"] == DIRECT for r in coverage if r["status"] != "FORMAL_V1")
    old_columns = list(coverage[0])
    source_columns = [c for c in registry[next(iter(registry))] if c not in old_columns]
    added_columns = ["schema_version", "value", "evidence_basis", "direct_sales_evidence_basis",
                     "business_state", "availability_evidence_basis", "official_source_claim",
                     "owner_policy_provenance", "policy_id", "policy_effective_date", "source",
                     "owner_policy_authority", "upstream_eid_coverage_row_sha256",
                     "upstream_eid_registry_row_sha256", "upstream_missing_reason",
                     "source_required", "business_field_covered"]
    columns = old_columns + source_columns + added_columns
    final, defaults = [], []
    for upstream in coverage:
        code, field = upstream["share_code"], upstream["field_group"]
        assert code in frozen and field in FIELDS
        assert upstream["parent_code"] == frozen[code]["parent_code"] == identities[code]["parent_code"]
        assert upstream["eid_fund_id"] == identities[code]["eid_fund_id"]
        row = dict(upstream)
        row.update({c: "" for c in source_columns + added_columns})
        row.update(schema_version="1", business_state=frozen[code]["eligibility"],
                   availability_evidence_basis=frozen[code]["evidence_basis"],
                   upstream_eid_coverage_row_sha256=fingerprint(upstream),
                   upstream_missing_reason=upstream["missing_reason"],
                   source_required=str(field != DIRECT).lower(), business_field_covered="true")
        if upstream["status"] == "FORMAL_V1":
            reg = registry[(code, field)]
            assert reg["normalized_output"] == upstream["normalized_output"]
            assert reg["provenance"] == upstream["provenance"]
            assert reg["source_id"] == "CSRC_EID"
            row.update({c: reg[c] for c in source_columns})
            # These old field strings are deliberately not reparsed/reserialized.
            row.update(evidence_basis="CSRC_EID_FORMAL", official_source_claim="true",
                       owner_policy_provenance="false", source="CSRC_EID",
                       owner_policy_authority="null", upstream_eid_registry_row_sha256=fingerprint(reg))
            if field == DIRECT:
                row["value"] = str(json.loads(upstream["normalized_output"])["direct_sales_eligibility"])
                row["direct_sales_evidence_basis"] = row["evidence_basis"]
        else:
            assert code in authorized and field == DIRECT and (code, field) not in registry
            authority = {"provenance_type": "OWNER_POLICY_DEFAULT", "policy_id": POLICY_ID,
                         "policy_effective_date": POLICY_DATE, "share_code": code, "field_group": DIRECT,
                         "owner_instruction_path": (D / OWNER).relative_to(ROOT).as_posix(),
                         "owner_instruction_sha256": OWNER_SHA,
                         "official_source_claim": False, "owner_policy_provenance": True}
            row.update(status="OWNER_POLICY_DEFAULT_POSITIVE", normalized_output=compact({"direct_sales_eligibility": "YES"}),
                       missing_reason="", provenance="[]", parser_recipe_id="OWNER_DIRECT_POLICY_DEFAULT_V1", parser_version="1.0.0",
                       source_id="NOT_APPLICABLE", source_platform="NOT_APPLICABLE_OWNER_POLICY_DEFAULT",
                       formal_status="NOT_APPLICABLE_OWNER_POLICY_DEFAULT", eid_path_type="NOT_APPLICABLE_OWNER_POLICY_DEFAULT",
                       body_hashes="[]", value="YES", evidence_basis="OWNER_POLICY_DEFAULT",
                       direct_sales_evidence_basis="OWNER_POLICY_DEFAULT", official_source_claim="false",
                       owner_policy_provenance="true", policy_id=POLICY_ID, policy_effective_date=POLICY_DATE,
                       source="NOT_APPLICABLE_OWNER_POLICY_DEFAULT", owner_policy_authority=compact(authority))
            defaults.append(row)
        final.append(row)
    order = lambda r: (r["share_code"], FIELDS.index(r["field_group"]))
    final.sort(key=order)
    defaults.sort(key=order)
    write_csv(MATRIX, final, columns)
    write_csv(DEFAULTS, defaults, columns)
    groups = {f: {"business": sum(r["field_group"] == f for r in final),
                  "official_eid": sum(r["field_group"] == f and r["evidence_basis"] == "CSRC_EID_FORMAL" for r in final),
                  "owner_default": sum(r["field_group"] == f and r["evidence_basis"] == "OWNER_POLICY_DEFAULT" for r in final),
                  "official_source_required": f != DIRECT} for f in FIELDS}
    counts = {"total_business_field_cells": len(final), "business_field_coverage": sum(r["business_field_covered"] == "true" for r in final),
              "official_eid_field_cells": sum(r["evidence_basis"] == "CSRC_EID_FORMAL" for r in final),
              "owner_policy_default_cells": len(defaults),
              "source_required_field_groups": sum(f != DIRECT for f in FIELDS),
              "source_required_field_cells": sum(r["source_required"] == "true" for r in final),
              "source_required_covered_cells": sum(r["source_required"] == "true" and r["official_source_claim"] == "true" for r in final),
              "direct_sales_eid_explicit": groups[DIRECT]["official_eid"], "direct_sales_owner_default": groups[DIRECT]["owner_default"],
              "exact_share_mappings": len(identities), "eid_fund_ids": len({r["eid_fund_id"] for r in identities.values()})}
    assert counts == {"total_business_field_cells": 711, "business_field_coverage": 711, "official_eid_field_cells": 690,
                      "owner_policy_default_cells": 21, "source_required_field_groups": 8, "source_required_field_cells": 632,
                      "source_required_covered_cells": 632, "direct_sales_eid_explicit": 58, "direct_sales_owner_default": 21,
                      "exact_share_mappings": 79, "eid_fund_ids": 23}
    business_counts = dict(Counter(r["eligibility"] for r in frozen.values()))
    policy_cells = [{"share_code": r["share_code"], "parent_code": r["parent_code"], "field_group": DIRECT,
                     "value": "YES", "normalized_output": json.loads(r["normalized_output"]),
                     "evidence_basis": "OWNER_POLICY_DEFAULT", "policy_id": POLICY_ID, "policy_effective_date": POLICY_DATE,
                     "source_id": None, "source": "NOT_APPLICABLE_OWNER_POLICY_DEFAULT", "source_url": None,
                     "document_locator": None, "official_source_claim": False, "owner_policy_provenance": True,
                     "owner_policy_authority": json.loads(r["owner_policy_authority"]),
                     "business_state": r["business_state"], "availability_evidence_basis": r["availability_evidence_basis"]} for r in defaults]
    policy = {"schema_version": 1, "source_base_sha": BASE, "business_freeze_sha": FREEZE_SHA,
              "primary_formal_fund_source": "CSRC_EID", "manager_production_dependency": "NO",
              "manager_historical_evidence_retained": True, "business_field_groups": list(FIELDS),
              "source_required_field_groups": [f for f in FIELDS if f != DIRECT], "coverage": counts, "field_groups": groups,
              "direct_sales_contract": "SOURCE_PREFERRED_OWNER_DEFAULT_ALLOWED", "policy_id": POLICY_ID,
              "policy_effective_date": POLICY_DATE, "policy_scope": {"field_group": DIRECT, "exact_share_codes": sorted(authorized)},
              "precedence": list(PRECEDENCE), "precedence_scope": "EXACT_SHARE_CURRENT_OFFICIAL_DIRECT_SALES_ONLY",
              "subchannel_negative_rule": "SUBCHANNEL_OR_AMBIGUOUS_NEGATIVE_IS_NOT_AN_ALL_MANAGER_DIRECT_NEGATIVE",
              "business_state_counts": business_counts, "business_state_reclassification": False,
              "scope_limits": {"nav_is_not_a_wu014_source02_field": True, "business_availability_basis_is_separate": True,
                               "official_eid_coverage_is_not_711": True, "new_network_requests": 0, "runtime_implemented": False},
              "owner_policy_cells": policy_cells,
              "csv_contract": {"path": "docs/work-units/" + MATRIX, "columns": columns,
                               "authoritative_value": "normalized_output JSON; original 690 EID strings preserved",
                               "value_column": "DIRECT only: original official enum or Owner YES; empty for other groups",
                               "provenance_column": "JSON official EID proofs; [] for Owner policy cells",
                               "source_id_null_encoding_in_csv": "NOT_APPLICABLE",
                               "eid_fund_id_on_policy_rows": "IDENTITY_JOIN_ONLY_NOT_FIELD_SOURCE_OR_FIELD_LOCATOR",
                               "basis_namespace": "evidence_basis is cell-level; direct_sales_evidence_basis is DIRECT-only; availability_evidence_basis is immutable freeze evidence_basis",
                               "owner_authority_column": "JSON real Owner instruction artifact/hash; no official URL or document locator",
                               "status_column": "FORMAL_V1 for original EID facts; OWNER_POLICY_DEFAULT_POSITIVE for defaults"}}
    save(POLICY, policy)
    artifacts = [MATRIX, DEFAULTS, POLICY, OWNER, P + "-source-inputs.json", P + "-build.py", P + "-verify.py", P + "-seal.py"]
    report = {"schema_version": 1, "RESULT": "SOURCE02_OWNER_DEFAULT_CLOSURE_CANDIDATE_PENDING_REVIEW",
              "EID_SOURCE_SHA": BASE, "BUSINESS_FREEZE_SHA": FREEZE_SHA,
              "PRIMARY_FORMAL_FUND_SOURCE": "CSRC_EID", "MANAGER_PRODUCTION_DEPENDENCY": "NO",
              "MANAGER_HISTORICAL_EVIDENCE_RETAINED": "YES", "OWNER_POLICY_ID": POLICY_ID,
              "POLICY_EFFECTIVE_DATE": POLICY_DATE, "COVERAGE": counts, "FIELD_GROUP_COVERAGE": groups,
              "BUSINESS_FREEZE": {"TARGET_PARENTS": 23, "EXACT_SHARES": 79, **business_counts, "UNRESOLVED": 0},
              "BUSINESS_FACTS_CHANGED": "NO", "EID_SOURCE_OUTPUTS_CHANGED": "NO", "DEFAULT_SOURCE_CLAIM_IS_OFFICIAL": False,
              "SOURCE_CLOSURE_REVIEW": "PENDING", "SOURCE_CLOSURE_MATERIAL_FINDINGS": None,
              "CURRENT_SOURCE_USE_ADMITTED_FOR_V1": "NOT_PASS", "SOURCE02_STATUS": "NOT_PASS",
              "SOURCE_CLOSURE_REVIEW_RECEIPT": None, "SOURCE_CLOSURE_REVIEW_SHA256": None,
              "REVIEW_INPUT_MANIFEST": "docs/work-units/" + P + "-review-inputs.json",
              "PRECEDENCE": list(PRECEDENCE), "OWNER_DEFAULT_EXACT_CODES": sorted(authorized),
              "AVAILABILITY_BASIS_SEPARATION": "DIRECT cell policy never replaces frozen business_state or availability_evidence_basis",
              "OWNER_INSTRUCTION_SHA256": OWNER_SHA,
              "SOURCE_INPUT_MANIFEST_SHA256": sha((D / (P + "-source-inputs.json")).read_bytes()),
              "ARTIFACTS": ["docs/work-units/" + n for n in artifacts],
              "WORK_BOUNDARY": {"runtime_implemented_by_this_author": False, "backend_changed_by_this_author": False,
                                "governance_text_changed_by_this_author": False, "network_requests": 0,
                                "WU016_STARTED": "NO", "WU020_STARTED": "NO", "SCHEDULER_ENABLED": "NO", "CLEANUP_ENABLED": "NO"},
              "NEXT_ACTION": "FRESH_INDEPENDENT_SOURCE02_CLOSURE_REVIEW_OF_SEALED_IMMUTABLE_INPUTS"}
    save(P + ".json", report)
    md = f"""# SOURCE02 Owner 默认直销策略闭合候选

状态：PENDING。独立 closure review 尚未执行，CURRENT_SOURCE_USE_ADMITTED_FOR_V1=NOT_PASS，SOURCE02_STATUS=NOT_PASS。

基于 `{BASE}` 已独立审查的 690 格 EID 字段及 21 个 exact-share 缺口生成；本次未联网，未改旧 artifact、治理正文或 runtime。

业务字段覆盖 {counts['business_field_coverage']}/{counts['total_business_field_cells']}：690 格保留 CSRC EID 正式输出和 provenance，21 格为 Owner 策略默认。**官方 EID 覆盖仍为 690/711，绝不表述为 711/711 官方覆盖。** 八个 source-required 字段组为 632/632；DIRECT 为 58 格 EID + 21 格 Owner default。

Owner default 仅作用于 DIRECT_SALES_ELIGIBILITY。`evidence_basis` 是 cell 级来源，`direct_sales_evidence_basis` 是 DIRECT 专用来源；`business_state` 和 `availability_evidence_basis` 来自冻结 79 行，分别保留最终业务分类和其原 `evidence_basis`，不以 Owner default 充当 29 个当前可购结论的证据。23 parents、79 shares、29/48/2/0 保持；040047/040048 仍为 INELIGIBLE。

策略 `{POLICY_ID}`，生效日 {POLICY_DATE}。仅以下 21 个代码的 DIRECT 值为 YES，basis=OWNER_POLICY_DEFAULT，official_source_claim=false，owner_policy_provenance=true：

{', '.join(sorted(authorized))}

默认格 source_id 在 CSV 为 NOT_APPLICABLE、JSON 为 null；source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT；URL、document locator、source body hash、retrieved_at 均为空，官方 proof 数组为 []。Owner authority 只引用真实 `{OWNER}` 及 SHA256 `{OWNER_SHA}`，不复制 EID/manager URL。默认格 eid_fund_id 仅为 identity join，不是该字段的官方来源。

优先级：明确当前官方 negative > 明确当前官方 positive > Owner default positive。该规则限定 exact share 的整体 manager-own direct-sales 语义；003722/012871/040047/040048 既有子渠道/范围含混排除不提升为全渠道 negative。默认不覆盖任何明确当前官方反证，也不重分类现有业务状态。

统一输入为 `{MATRIX}`，711 行；`{DEFAULTS}` 是同 schema 的 21 行子集。`normalized_output` 为权威 JSON 值，690 EID 原字符串逐格不变；58 个 EID DIRECT 值保留 ELIGIBLE 等原枚举，21 个 Owner 值为 YES。所有旧 registry 独有 source 字段也逐列保留。完整列名和语义见 `{POLICY}` 的 csv_contract。

source inputs 在构建数据前封存，candidate data 与脚本另由 `{P}-seal.py` 封存至 review-inputs。报告、verification、review receipt、sha index 是独立的 review 展示元数据，不进入不可变 review 输入集合；后续只有父 agent 在独立 review PASS/0 material 后可更新 gate 元数据。构建器不会自行宣告 closure PASS。

验证：运行 `python -X utf8 docs/work-units/{P}-verify.py`。重建：运行 build.py 后重新 seal；重建会回到 PENDING/NOT_PASS，不继承审查结论。
"""
    (D / (P + ".md")).write_text(md, encoding="utf-8", newline="\n")
    print(compact({"result": "CANDIDATE_BUILT_PENDING_REVIEW", "coverage": counts,
                   "source_inputs": len(source_inputs["input_artifacts"]), "csv_columns": len(columns)}))


if __name__ == "__main__":
    build()
