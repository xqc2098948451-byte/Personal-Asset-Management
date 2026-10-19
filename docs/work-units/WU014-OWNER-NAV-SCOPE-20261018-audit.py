"""Offline, reproducible Owner applicability addendum; no runtime or network I/O."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "docs/work-units"
BASE = "6f87f131b5e4f9305fbc7781e32bca5b02bbb5cf"
FREEZE = "50a77fb7d42ba7a32cf25a04785de28b6cdc26d8"
POLICY = "FUND-NAV-OWNER-REQUIRED-SCOPE-POLICY-20261018"
SCOPE = "FUND-NAV-REQUIRED-SCOPE-20261018.csv"
RECON = "FUND-EID-NAV-VALIDATION-20261018-owner-scope-reconciliation.json"
INPUTS = {
    "eligible": "FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv",
    "coverage": "FUND-EID-NAV-VALIDATION-20261018-coverage.csv",
    "nav_result": "FUND-EID-NAV-VALIDATION-20261018.json",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def rows(name):
    with (WORK / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def derive():
    eligible = rows(INPUTS["eligible"])
    coverage = rows(INPUTS["coverage"])
    assert len({r["share_code"] for r in eligible}) == len(eligible)
    assert len({r["share_code"] for r in coverage}) == len(coverage)
    observed = {r["share_code"]: r for r in coverage}
    assert set(observed) == {r["share_code"] for r in eligible}
    nav_result = json.loads((WORK / INPUTS["nav_result"]).read_text(encoding="utf-8-sig"))
    scope = []
    for original in eligible:
        assert original["eligibility"] == "CURRENTLY_AVAILABLE"
        eid = observed[original["share_code"]]
        for field in ("parent_code", "share_code", "share_class", "currency", "target_index", "eligibility"):
            assert original[field] == eid[field], (original["share_code"], field)
        currency = original["currency"]
        required = "TRUE" if currency == "CNY" else "FALSE" if currency == "USD" else "UNDECIDED"
        applicability = {
            "CNY": "REQUIRED_BY_OWNER_POLICY",
            "USD": "NOT_REQUIRED_BY_OWNER_POLICY",
        }.get(currency, "OWNER_DECISION_REQUIRED_FOR_OTHER_CURRENCY")
        scope.append({
            **original,
            "NAV_REQUIRED_BY_OWNER_POLICY": required,
            "NAV_APPLICABILITY": applicability,
            "EID_NAV_REQUIRED_FOR_OWNER_SCOPE": required,
            "EID_NAV_OBSERVED_VALIDATED": str(eid["EID_NAV_STATUS"] == "VALIDATED_EXACT_SHARE_NAV").upper(),
            "EID_NAV_OBSERVED_STATUS": eid["EID_NAV_STATUS"],
            "EID_NAV_OBSERVED_GAP_REASON": eid["gap_reason"],
            "OWNER_POLICY_REF": POLICY + ".json",
        })
    required = [r for r in scope if r["NAV_REQUIRED_BY_OWNER_POLICY"] == "TRUE"]
    usd = [r for r in scope if r["currency"] == "USD"]
    unknown = [r for r in scope if r["NAV_REQUIRED_BY_OWNER_POLICY"] == "UNDECIDED"]
    gaps = [r for r in required if r["EID_NAV_OBSERVED_VALIDATED"] != "TRUE"]
    validated = sum(r["EID_NAV_OBSERVED_VALIDATED"] == "TRUE" for r in scope)
    assert validated == nav_result["EID_EXACT_SHARE_NAV_VALIDATED"]
    fallback_codes = set(nav_result["FALLBACK_REQUIRED_CODES"])
    assert fallback_codes <= set(observed)
    fallback_required = sorted(fallback_codes & {r["share_code"] for r in required})
    status = "CLOSED" if not gaps and not unknown else "PARTIAL"
    totals = {
        "TOTAL_CURRENTLY_AVAILABLE_SHARES": len(scope),
        "CURRENCY_COUNTS": dict(sorted(Counter(r["currency"] for r in scope).items())),
        "NAV_REQUIRED_SHARES": len(required),
        "NAV_NOT_REQUIRED_USD_SHARES": len(usd),
        "NAV_REQUIRED_EID_VALIDATED": len(required) - len(gaps),
        "NAV_REQUIRED_GAPS": len(gaps),
        "OTHER_CURRENCY_SHARES": len(unknown),
        "NAV_REQUIRED_SCOPE_STATUS": status,
        "EID_NAV_REQUIRED_SCOPE_COVERAGE": "100_PERCENT" if status == "CLOSED" else "PARTIAL",
        "EID_OBSERVED_VALIDATED_SHARES": validated,
        "EID_OBSERVED_ELIGIBLE_SHARES": len(scope),
        "EID_ALL_ELIGIBLE_SHARE_OBSERVED_COVERAGE": f"{validated}/{len(scope)}",
        "USD_OBSERVED_VALIDATED": sum(r["EID_NAV_OBSERVED_VALIDATED"] == "TRUE" for r in usd),
        "USD_OBSERVED_UNCLOSED": sum(r["EID_NAV_OBSERVED_VALIDATED"] != "TRUE" for r in usd),
        "FALLBACK_REQUIRED_FOR_OWNER_NAV_SCOPE": len(fallback_required),
        "USD_NAV_MANAGER_FALLBACK_REQUIRED": "NO",
    }
    inputs = [{"path": "docs/work-units/" + name, "sha256": sha((WORK / name).read_bytes()),
               "commit": FREEZE if key == "eligible" else BASE} for key, name in INPUTS.items()]
    policy = {
        "policy_id": POLICY,
        "record_type": "SOURCE_NAV_APPLICABILITY_ADDENDUM",
        "decision_authority": "OWNER_ADJUDICATION",
        "owner_decision": "美元份额 NAV 不需要确认。",
        "assessment_date": "2026-10-18",
        "timezone": "Asia/Shanghai",
        "scope": "CURRENTLY_AVAILABLE exact operational shares only",
        "rules": {"CNY": "REQUIRED_BY_OWNER_POLICY", "USD": "NOT_REQUIRED_BY_OWNER_POLICY",
                  "OTHER": "OWNER_DECISION_REQUIRED_FOR_OTHER_CURRENCY; STOP_WU014_ADMISSION_CLOSURE"},
        "official_market_fact_change": False,
        "business_identity_or_status_change": False,
        "observation_change": False,
        "WU013_REOPENED": "NO",
        "WU013_CURRENT_AUTHORITY": "INTEGRATED / COMPLETED; historical plan text explicitly superseded by current status/manifest",
        "authority_refs": ["docs/DEVELOPMENT_STATUS.md", "docs/implementation/README.md", "docs/implementation/IMPLEMENTATION_MANIFEST.md", "docs/implementation/WORK_UNITS.md"],
        "NEW_EID_NAV_REQUESTS": 0,
        "NEW_MANAGER_NAV_REQUESTS": 0,
        "inputs": inputs,
        **totals,
        "USD_CODES": [r["share_code"] for r in usd],
        "NAV_REQUIRED_GAP_CODES": [r["share_code"] for r in gaps],
        "OTHER_CURRENCY_CODES": [r["share_code"] for r in unknown],
        "scope_csv": SCOPE,
        "production_source_admission": "UNCHANGED; NOT_GRANTED_BY_APPLICABILITY_POLICY",
    }
    reconciliation = {
        "record_type": "OWNER_SCOPE_RECONCILIATION; ORIGINAL_OBSERVATIONS_UNCHANGED",
        "inputs": inputs,
        "policy_ref": POLICY + ".json",
        **totals,
        "ORIGINAL_EID_VALIDATION_OUTCOME": nav_result["VALIDATION_OUTCOME"],
        "ORIGINAL_FALLBACK_CODES": sorted(fallback_codes),
        "FALLBACK_REQUIRED_OWNER_SCOPE_CODES": fallback_required,
        "ORIGINAL_SOURCE_USE_TERMS_STATUS": nav_result["SOURCE_USE_TERMS_STATUS"],
        "ORIGINAL_PRODUCTION_ADMITTED": nav_result["PRODUCTION_ADMITTED"],
        "observations": [{key: r[key] for key in ("share_code", "share_class", "currency", "eligibility",
            "NAV_REQUIRED_BY_OWNER_POLICY", "NAV_APPLICABILITY", "EID_NAV_REQUIRED_FOR_OWNER_SCOPE",
            "EID_NAV_OBSERVED_VALIDATED", "EID_NAV_OBSERVED_STATUS", "EID_NAV_OBSERVED_GAP_REASON")} for r in scope],
        "meaning": "不要求覆盖与观测未覆盖独立。USD仍为当前可购份额；不将不要求确认改写为EID验证通过。",
    }
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(scope[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(scope)
    usd_text = ", ".join(policy["USD_CODES"])
    md = f"""# Owner NAV required-scope policy — 2026-10-18

本记录是 WU-013/source-validation 的 Owner applicability addendum，不是新正式 WU，不修改官方市场事实或任何份额业务身份/状态。Owner 决定：美元份额 NAV 不需要确认。CNY 必须确认，USD 不要求，其他币种须返回 Owner 决定。

所有计数由同名离线 audit 脚本从冻结 eligible CSV 和原 EID coverage 精确 code/class/currency join 生成，未进行新 EID/管理人 NAV 请求。

| 字段 | 程序计算值 |
| --- | ---: |
| TOTAL_CURRENTLY_AVAILABLE_SHARES | {len(scope)} |
| NAV_REQUIRED_SHARES (CNY) | {len(required)} |
| NAV_NOT_REQUIRED_USD_SHARES | {len(usd)} |
| NAV_REQUIRED_EID_VALIDATED | {len(required)-len(gaps)} |
| NAV_REQUIRED_GAPS | {len(gaps)} |
| OTHER_CURRENCY_SHARES | {len(unknown)} |
| NAV_REQUIRED_SCOPE_STATUS | {status} |
| EID_NAV_REQUIRED_SCOPE_COVERAGE | {totals['EID_NAV_REQUIRED_SCOPE_COVERAGE']} |
| 原始全可购观测覆盖 | {validated}/{len(scope)} |
| FALLBACK_REQUIRED_FOR_OWNER_NAV_SCOPE | {len(fallback_required)} |

USD 六份额（由输入计算）：{usd_text}。其中 {totals['USD_OBSERVED_VALIDATED']} 条已验证、{totals['USD_OBSERVED_UNCLOSED']} 条未闭合。017642/017643 的 EID exact identity/NAV 未闭合观测保持，不写成验证通过；六份额均保留 CURRENTLY_AVAILABLE、原直销状态、class 和 USD 币种。

提示中的 27 required / 2 USD 不是实算结果。当前适用范围闭合不表示所有29份额 EID 全覆盖，也不赋予来源或生产准入。原 fallback 两码均不要求确认，USD manager NAV discovery 不再安排。

WU-013 当前已集成状态保持。Implementation README 明确旧计划状态为历史，当前状态优先；.gpt-codex 是已暂停治理的历史材料，不新建授权对象。此记录不重开 WU-013，不改 SOURCE01、冻结计划/架构正文、SOURCE02 gate 或既有 NAV 原件。

输入的不可变 commit/path/SHA256、逐份额原业务字段和独立 NAV observation/applicability 字段见同名 JSON、[{SCOPE}]({SCOPE}) 及 [{RECON}]({RECON})。原始文件不改写。
"""
    return {POLICY + ".json": encode(policy), POLICY + ".md": md.encode("utf-8"),
            SCOPE: buffer.getvalue().encode("utf-8"), RECON: encode(reconciliation)}, totals


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    artifacts, totals = derive()
    for name, content in artifacts.items():
        if args.check:
            assert (WORK / name).read_bytes() == content, name
        else:
            (WORK / name).write_bytes(content)
    print(json.dumps({"mode": "CHECK" if args.check else "BUILD", "artifacts": len(artifacts), **totals}, ensure_ascii=False))


if __name__ == "__main__":
    main()
