"""Admission-level contracts only; creates no domain, DB or job implementation."""
import hashlib
import json
from pathlib import Path

D = Path(__file__).resolve().parent
P = "SOURCE02-CURRENT-USE-ADMISSION-20261018"


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def write(suffix, value):
    (D / (P + suffix)).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main():
    inventory = load(P + "-source-inventory.json")
    bindings = load(P + "-url-bindings.json")
    members = ["parent_code", "share_code", "share_class", "currency", "target_index", "target_relation",
               "manager", "eligibility", "evidence_basis", "purchase_status", "purchase_limit_metadata_ref",
               "source_evidence_refs", "last_positive_evidence_date", "current_check_cutoff",
               "current_source_checked_flags", "explicit_current_positive", "absence_rule_used", "decision_authority"]
    snapshot = ["candidate_id", "snapshot_type", "snapshot_version", "manifest_version", "manifest_hash",
                "scope", "coverage_state", "official_source", "source_id", "adapter_id", "adapter_version",
                "output_contract_version", "publication_version_date", "assessment_cutoff", "fetched_at",
                "candidate_created_at", "validation_result", "provenance", "member_set"]
    common = {
        "contract_id": "S02_NORMALIZED_FUND_UNIVERSE_CANDIDATE",
        "contract_version": "1.0.0-admission",
        "runtime_implementation": "NOT_IMPLEMENTED_SOURCE_GATE_PENDING",
        "spec_refs": ["BCR-003", "MD-09", "WU-014", "ACR-001", "MD-06", "MD-07"],
        "exact_use": {
            "owner_private_personal_asset_management": True, "noncommercial": True, "resale": False,
            "public_raw_feed_redistribution": False, "public_api": False,
            "only_current_required_target_funds_and_exact_shares": True,
            "low_frequency_automatic_refresh": "CONFIGURABLE_CAPABILITY_ONLY; NOT_ACTIVATED",
            "provenance": "RETAIN; SOURCE_VALIDATION_AND_HISTORY_REQUIREMENTS_APPLY",
            "stoppable_and_replaceable": True,
        },
        "input_boundary": "Trusted versioned scope/semantic keys and registry source_id only; caller cannot supply arbitrary URL/schema/cookie/admission boolean.",
        "semantic_keys": ["fixed_official_universe_id", "parent_code", "share_code", "share_class", "currency", "target_index", "source_role"],
        "normalized_snapshot_fields": snapshot, "normalized_member_fields": members,
        "date_semantics": "Official publication/version date, effective date, assessment cutoff, retrieval time, creation time and manifest version are distinct. Unknown publication/timezone stays null plus reason, never replaced by fetch or cutoff.",
        "five_frozen_classification_cases": [
            "CURRENTLY_AVAILABLE / OFFICIAL_CURRENT_POSITIVE",
            "CURRENTLY_AVAILABLE / NO_CURRENT_RESTRICTION_PUBLISHED (all seven frozen prerequisites)",
            "TEMPORARY_CURRENT_EXCLUSION", "INELIGIBLE", "UNRESOLVED",
        ],
        "owner_adjudication": "Preserve authority/ref/scope as OWNER_ADJUDICATION; not official nonexistence/termination. Legal-configured-not-activated forms are references, not invented active members.",
        "source_independence": "Domain consumes only normalized candidate/provenance. EID HTML, manager selectors, PDF URLs/XHR field names and discovery recipes belong only to the source adapter contracts.",
        "error_states": ["SOURCE_UNAVAILABLE", "STALE", "REFRESH_FAILED", "PARTIAL", "CONFLICT", "NOT_EVALUATED"],
        "authentication": "Anonymous public paths only; no financial login, cookies, OTP, CAPTCHA/WAF bypass, TLS guard weakening or HTTP downgrade.",
        "publication_gate": "Stage, validate exact coverage/identity/class/currency/target/provenance and source admission outside a short publication transaction; atomically insert immutable revision/members and swap current pointer only for complete accepted candidates.",
        "restriction_response": "Disable affected source/use on a current authoritative explicit prohibition; retain last valid snapshot/source dates and all required protections. Replacement requires its own current-use/output/security compatibility assessment.",
    }
    adapters = []
    for source in inventory:
        host = source["official_host"]
        records = [r for r in bindings if r["official_host"] == host and r["scope"] != "ARCHIVAL_FIXED_UNIVERSE_PROVENANCE_ONLY"]
        adapters.append({
            "source_id": source["source_id"], "official_owner": source["official_owner"], "official_host": host,
            "source_roles": source["source_roles"], "adapter_id": source["source_id"].lower() + ".official-universe",
            "adapter_version": "1.0.1-admission", "normalized_output_contract_version": common["contract_version"],
            "mode": "CURRENT_ROLE_CANDIDATE_NOT_ADMITTED" if source["current_role_candidate"] else "IMMUTABLE_ARCHIVAL_PROVENANCE_ONLY_NO_REFRESH_ADAPTER",
            "exact_scope": {"parents": source["parent_codes"], "shares": source["share_codes"], "scope_modes": source["current_scope_modes"]},
            "literal_source_path_candidates": source["current_urls"],
            "locator_evidence": [{"url": r["url"], "role": r["source_role"], "locator": r["deterministic_locator"],
                                  "evidence_ref": r["evidence_ref"], "raw_path": r["raw_path"], "body_sha256": r["body_sha256"]}
                                 for r in records if r["deterministic_locator"]],
            "role_contracts": [{
                "source_role": role,
                "input_semantic_keys": common["semantic_keys"],
                "field_recipes": [{"url": r["url"], "locator": r["deterministic_locator"],
                    "parent_code": r["parent_code"], "share_code": r["share_code"],
                    "evidence_ref": r["evidence_ref"], "raw_path": r["raw_path"], "body_sha256": r["body_sha256"],
                    "acquisition_provenance": r["acquisition_provenance"]}
                    for r in records if r["source_role"] == role and r["deterministic_locator"]],
                "missing_recipe_is_capability_gap": True,
                "no_other_role_substitution": True,
                "reference_role_semantics": ("Supporting path reference only; assess through same-source concrete purchase-status/limit/direct-eligibility recipes, not a new business field."
                    if role == "MANAGER_DIRECT_STATUS_LIMIT_REFERENCE" else None),
                "output_contract_version": common["contract_version"],
            } for role in source["source_roles"] if role != "FIXED_UNIVERSE_CLASSIFICATION_ARCHIVE"],
            "source_specific_normalization": "Exact accepted field/locator recipes above. Stable semantic-key binding and source value validation are required; locator drift fails closed. Empty locator evidence is an explicit capability gap, not parser availability.",
            "dynamic_render_rule": "If static/public endpoint cannot provide the role, anonymous deterministic normal rendering may be a separate candidate. Owner screenshots alone never prove unattended refresh. No challenge solving or account login.",
            "replacement_contract": "A compatible adapter supplies the common normalized version, dates, provenance, coverage and error states; validate before replacing. Never rewrite StrategyVersion/Risk/positions/old snapshots.",
            "status": "RESEARCH_ADMISSION_CONTRACT_ONLY; SEE_CAPABILITY_MATRIX_AND_FRESH_REVIEW",
        })
    write("-adapter-contracts.json", {"common_contract": common, "source_adapters": adapters})
    detection = {
        "new_share": "Compare a validated full current official class/code section with accepted identity manifest; stage new revision only with positive identity and current activation evidence.",
        "removed_share": "Require explicit applicable official lifecycle/identity evidence and complete reconciliation. A missing page/code is not termination or INELIGIBLE.",
        "share_identity_class_currency_change": "Exact semantic-key comparison, retain conflicting identities and dates; do not merge same-code different class/currency.",
        "target_relation_change": "Read the applicable legal benchmark/target ETF/feeder relation and version; no name-only inference or automatic strategy substitution.",
        "direct_sales_eligibility_change": "Official exact mainland-personal manager-own direct qualification; third-party/institutional evidence cannot substitute.",
        "purchase_suspension": "Explicit applicable complete suspension yields TEMPORARY_CURRENT_EXCLUSION; keep target identity and strategy.",
        "purchase_resumption": "Applicable official resumption/current positive evidence with current check; do not promote from network recovery alone.",
        "limit_change": "Store amount/currency/inclusive threshold plus account/channel/period/class aggregation and source/effective dates; execution consumes in WU016, not in this work.",
        "source_unavailable": "Record SOURCE_UNAVAILABLE/STALE/REFRESH_FAILED attempt state; keep accepted snapshot and dates, never turn absence into availability/ineligibility.",
        "source_conflict": "Retain both exact official observations/provenance, mark conflict and block complete replacement pending resolution.",
    }
    write("-refresh-capability.json", {
        "contract_version": "1.0.0-admission", "scope": "Current Owner-accepted WU014 operational identity/business scope only; no NAV or full-market re-research",
        "capability_result": "PENDING_SOURCE_PATH_TERMS_AND_INDEPENDENT_REVIEW",
        "configuration_contract": {"source_id": "Versioned registry key", "adapter_version": "Reviewed admitted version",
            "cadence_policy": "Daily incremental / weekly full target-scope reconciliation and material official notice checks, configurable within existing source/host/backoff ceilings",
            "enabled": False, "time_basis": "Explicit source timezone/business/effective dates; cadence does not determine freshness",
            "host_budget": "Use existing reviewed source transport/budget; stricter Retry-After/robots/current source rules prevail",
            "request_input": "Fixed adapter/source plan; no arbitrary caller URL"},
        "change_detection": detection,
        "initial_snapshot": {"accepted_freeze": "50a77fb7d42ba7a32cf25a04785de28b6cdc26d8", "source": "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv", "business_cutoff": "2026-10-18"},
        "archival_scope": "Fixed 14170 classification provenance is immutable input, not a request to refresh all historical providers or enumerate all funds. Preserve references; future current target discovery uses admitted official catalog/legal reconciliation and new versioned evidence.",
        "SCHEDULER_ENABLED": False, "REFRESH_JOB_ENABLED": False, "CLEANUP_ENABLED": False,
    })
    write("-failsafe-contract.json", {
        "contract_version": "1.0.0-admission", "runtime_implementation": "NOT_IMPLEMENTED_SOURCE_GATE_PENDING",
        "last_valid_snapshot_preservable": True, "history_immutable": True,
        "rules": [
            "Partial/failed/conflicting refresh never deletes, updates in place or replaces last accepted complete snapshot/member set/current pointer.",
            "A 78-row subset cannot replace the accepted complete79 baseline merely by claiming complete; scope/manifest conservation must be positively validated.",
            "Source access failure is attempt status, never proof of business INELIGIBLE or CURRENTLY_AVAILABLE. UNKNOWN cannot be coerced to zero/available.",
            "New official facts create immutable snapshot revisions. Original publication/cutoff/fetched dates and Owner adjudication remain bound to their revision.",
            "Current/previous/latest-fallback/history/validation/reference/backup owners retain all required source/evidence/body pins under WU012/ACR001/MD06/MD07. Failure/process exit/body TTL cannot release validation protection.",
            "PRUNED is legal only for evidence/reference roles whose body is not required and all protection/retention checks have passed; it is not missing provenance or permission for cascade deletion.",
            "Current authoritative prohibition disables only affected source/use and new collection, retains last-valid snapshot/real dates/provenance/pins and marks source unavailable/stale. No bypass or silent substitute.",
            "Replacement is staged and reviewed for source identity/current-use/security/normalized contract compatibility before any current pointer change.",
            "Temporary exclusion does not delete target identity, change StrategyVersion, select substitutes, create orders or mutate account facts.",
        ],
        "rollback": "Disable affected adapter/publication, retain accepted data and protected evidence; ordinary forward fix or reviewed restore only. No new cascade delete or cleanup authority.",
        "WU016_STARTED": False, "WU020_STARTED": False,
    })
    print(json.dumps(dict(source_contracts=len(adapters), normalized_snapshot_fields=len(snapshot), normalized_member_fields=len(members), change_cases=len(detection), runtime_implemented=False)))


if __name__ == "__main__":
    main()
