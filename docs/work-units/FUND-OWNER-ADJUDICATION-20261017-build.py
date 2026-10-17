"""Offline additive research artifact builder, not production code."""
import csv
import hashlib
import json
from pathlib import Path

D = Path(__file__).resolve().parent
BASE = "b29507da402488a2297561e69cfb624709fb34fa"
MAIN = "a949d88ca81d8994a033aa795a80c85876ac7181"
P = "FUND-OWNER-ADJUDICATION-20261017"
U = "FUND-FINAL-UNIVERSE-20260630-R2"
CODES = {"027125", "027506", "023234", "159193", "000824"}


def dump(name, data):
    (D / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def csvwrite(name, rows):
    with (D / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    source = D / "FUND-FINAL-UNIVERSE-20260630.csv"
    old = list(csv.DictReader(source.open(encoding="utf-8-sig", newline="")))
    assert len(old) == len({x["primary_code"] for x in old}) == 14170
    assert {x["primary_code"] for x in old if x["final_business_status"] == "OFFICIAL_PUBLIC_DATA_UNRESOLVED"} == CODES
    decisions = []
    revision = []
    for original in old:
        r = dict(original)
        owner = r["primary_code"] in CODES
        r.update(
            prior_business_status=original["final_business_status"],
            prior_decision_source_stage=original["decision_source_stage"],
            evidence_closure_status="OWNER_ADJUDICATED_AFTER_OFFICIAL_DATA_GAP" if owner else "INHERITED_ACCEPTED_OFFICIAL_EVIDENCE_CLOSED",
            official_public_data_status="UNRESOLVED_AT_MANAGER_PASS" if owner else "INHERITED_ACCEPTED_CLOSED_NOT_LIVE_RECHECKED",
            official_evidence_closure="FALSE" if owner else "TRUE",
            business_classification_closed="TRUE",
            owner_adjudication="NON_TARGET" if owner else "",
            owner_decision_ref=f"{P}.csv#primary_code={r['primary_code']}" if owner else "",
        )
        if owner:
            r["final_business_status"] = "NON_TARGET"
            r["decision_source_stage"] = "OWNER_ADJUDICATION"
            decisions.append(dict(
                primary_code=r["primary_code"],
                prior_status=original["final_business_status"],
                prior_unresolved_reason=original["final_unresolved_reason"],
                owner_decision="NON_TARGET",
                owner_decision_scope="S&P500_AND_NASDAQ100",
                owner_decision_date="2026-10-17",
                official_evidence_closed="FALSE",
                business_classification_closed="TRUE",
                decision_authority="OWNER_ADJUDICATION",
                evidence_closure_status="OWNER_ADJUDICATED_AFTER_OFFICIAL_DATA_GAP",
                official_public_data_status="UNRESOLVED_AT_MANAGER_PASS",
                decision_source="CURRENT_OWNER_WORK_UNIT_INSTRUCTION_20261017",
                notes="Owner明确裁定不属于完整S&P500或Nasdaq-100指数目标；无新增官方证明。原始未决原因与原有证据字段保留，不为Owner决定捏造URL、官方文件、哈希或法律依据。",
            ))
        revision.append(r)
    index_counts = {k:sum(x[flag] == "true" for x in revision) for k, flag in [("SP500", "is_sp500"), ("NASDAQ100", "is_nasdaq100")]}
    otc_counts = {k:sum(x[flag] == "true" and x["is_otc_target"] == "true" for x in revision) for k, flag in [("SP500", "is_sp500"), ("NASDAQ100", "is_nasdaq100")]}
    non_target = sum(x["final_business_status"] in ("NON_TARGET", "NON_TARGET_PROVEN") for x in revision)
    unresolved = sum("UNRESOLVED" in x["final_business_status"] for x in revision)
    assert index_counts == {"SP500":10,"NASDAQ100":29}
    assert otc_counts == {"SP500":6,"NASDAQ100":17}
    assert non_target == 14131 and unresolved == 0
    assert sum(index_counts.values()) + non_target == 14170
    oldmeta = json.loads((D / "FUND-MANAGER-SITE-CLOSURE-20261017.json").read_text(encoding="utf-8"))
    meta = dict(
        source_main_sha=MAIN, manager_closure_sha=BASE,
        revision="R2_OWNER_ADJUDICATION_CANDIDATE",
        fixed_universe=14170, index_identity_targets_all_channels=index_counts,
        final_otc_parent_targets=otc_counts, final_non_target=non_target,
        final_business_unresolved=unresolved,
        official_public_data_directly_closed=14165, owner_adjudicated=5,
        business_classification_closed=14170, official_public_data_unresolved_before_owner=5,
        evidence_count_basis="Inherited accepted official-evidence chain plus five explicit Owner decisions; no new official-data closure or live revalidation asserted.",
        temporal_policy=oldmeta["temporal_policy"],
        inherited_evidence_limit=oldmeta["inherited_evidence_limit"],
        source_csv="FUND-FINAL-UNIVERSE-20260630.csv",
        source_csv_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        old_evidence_field_semantics="Original evidence_source/url/hash/ref and final_unresolved_reason remain historical official-pass evidence, including the five gaps. Owner authority is only in the appended adjudication fields and changed decision_source_stage.",
        source02_status="NOT_PASS", production_admission="NOT_GRANTED",
    )
    csvwrite(P + ".csv", decisions)
    dump(P + ".json", {"authority":"OWNER_ADJUDICATION", "date":"2026-10-17", "decisions":decisions})
    csvwrite(U + ".csv", revision)
    dump(U + ".json", {**meta, "records":revision})
    text = "14170只业务分类已闭合；其中14165只由既有官方公开证据链闭合，5只由Owner在官方数据缺口基础上作最终非目标裁定。"
    (D / (P + ".md")).write_text("# Owner adjudication layer\n\n" + text + "\n\n裁定代码：000824、023234、027125、027506、159193。日期：2026-10-17。范围：完整S&P500与Nasdaq-100目标身份。权威：本次Owner指令。\n\n五只均为NON_TARGET；official_evidence_closed=FALSE，business_classification_closed=TRUE。Manager Site原有5个技术失败和5个官方未决历史保留。此层不提供新的官方文件，不声称官方证据直接闭合。\n", encoding="utf-8", newline="\n")
    (D / (U + ".md")).write_text("# R2 fixed universe business closure candidate\n\n" + text + "\n\n守恒：10 + 29 + 14131 = 14170。场外6 + 17 = 23是39个指数目标的子集，不再加总。旧全集与Manager Site artifacts保持原样。\n\n固定名单基准日2026-06-30，继承已接受的后续生效变更；本轮Owner裁定日期2026-10-17。本版本不是所有基金均在当日重新核验的快照。SOURCE-02仍NOT_PASS。\n\n```json\n" + json.dumps(meta, ensure_ascii=False, indent=2) + "\n```\n", encoding="utf-8", newline="\n")
    dump(P + "-validation.json", meta)
    print(json.dumps({k:v for k,v in meta.items() if isinstance(v,(int,dict)) and k != "temporal_policy"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
