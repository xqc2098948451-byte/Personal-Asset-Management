"""Build a bounded, explicitly scoped source-use candidate from retained evidence."""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

D = Path(__file__).resolve().parent
P = "SOURCE02-CURRENT-USE-ADMISSION-20261018"


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def csvbytes(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(dict.fromkeys(k for row in rows for k in row)), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    return output.getvalue().encode("utf-8")


def binding_scope(records, accepted_members):
    """A parent-scoped row expands only that parent's frozen exact shares."""
    parents, shares = set(), set()
    for row in records:
        parent, share = row.get("parent_code"), row.get("share_code")
        if parent:
            parents.add(parent)
        if share:
            shares.add(share)
            parents.update(m["parent_code"] for m in accepted_members if m["share_code"] == share)
        elif parent:
            shares.update(m["share_code"] for m in accepted_members if m["parent_code"] == parent)
    return {"parents": sorted(parents), "shares": sorted(shares)}


def text_for(row):
    if not row.get("raw_path") or not row["request_id"].startswith("CU"):
        return ""
    raw = (D / row["raw_path"]).read_bytes()
    if raw.startswith(b"%PDF"):
        return ""
    from bs4 import BeautifulSoup
    # HTML's actual UTF-8 meta takes precedence over a conflicting legacy HTTP header.
    meta = re.search(br"charset\s*=\s*['\"]?([A-Za-z0-9_-]+)", raw[:8192], re.I)
    choices = ([meta.group(1).decode("ascii")] if meta else []) + ["utf-8", "gb18030"]
    for encoding in choices:
        try:
            decoded = raw.decode(encoding)
            if decoded.lstrip().startswith(("<?xml", "{", "[")):
                return decoded
            return BeautifulSoup(decoded, "html.parser").get_text("\n", strip=True)
        except (UnicodeError, LookupError):
            continue
    return ""


def derive():
    inventory = load(P + "-source-inventory.json")
    bindings = load(P + "-url-bindings.json")
    contracts = load(P + "-adapter-contracts.json")
    reuse = load(P + "-reuse-index.json")
    with (D / 'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv').open(encoding='utf-8-sig', newline='') as stream:
        accepted_members = list(csv.DictReader(stream))
    adapters = {r["source_id"]: r for r in contracts["source_adapters"]}
    requests = [json.loads(line) for line in (D / (P + "-request-manifest.jsonl")).read_text(encoding="utf-8").splitlines()]
    http = [r for r in requests if r["request_id"].startswith("CU")]
    browser = load("evidence/" + P + "/browser-observations.json")["records"]
    browser_r2 = load("evidence/" + P + "/browser-observations-r2.json")
    browser += browser_r2["records"]
    browser_policy = {urlsplit(r["url"]).hostname:r for r in browser_r2["policy_checks"]}
    browsers = {urlsplit(r["url"]).hostname: r for r in browser}
    text = {r["request_id"]: text_for(r) for r in http}
    terms_rows, matrix = [], []
    source_by_id = {r["source_id"]: r for r in inventory}
    for source in inventory:
        sid, host = source["source_id"], source["official_host"]
        records = [r for r in http if r["source_id"] == sid]
        successful = [r for r in records if r["access_result"] == "ACCESSIBLE_ANONYMOUS_TLS_VERIFIED"]
        role_paths = [r for r in successful if "CAPABILITY" in r["purpose"] and not urlsplit(r["url"]).path.endswith(".js")]
        # A 200 application error is access evidence, never field capability.
        role_paths = [r for r in role_paths if not any(marker in text[r["request_id"]] for marker in ('"error_no":"-', '"error_no": "-', 'ARG_ERR'))]
        observed_browser = browsers.get(host)
        browser_good = observed_browser and observed_browser["access_result"] == "ANONYMOUS_NORMAL_BROWSER_ROLE_LOCATOR_OBSERVED"
        locators = adapters[sid]["locator_evidence"]
        path_good = bool(role_paths or browser_good)
        access_good = bool(successful or browser_good)
        terms = [r for r in successful if "TERMS" in r["purpose"] and r["purpose"] != "CURRENT_OFFICIAL_LANDING_AND_TERMS_LINK_DISCOVERY"]
        checked = terms or [r for r in successful if urlsplit(r["url"]).path != "/robots.txt"]
        excerpts, raw_reproduction_issue, prohibition = [], False, []
        for record in checked:
            content = text[record["request_id"]]
            prohibition += record.get("explicit_automation_prohibition_markers", [])
            for match in re.finditer(r"未经[^。\n]{0,400}(?:商业|公共|公开)用途[^。\n]*[。]?", content):
                quote = match.group(0)
                if any(word in quote for word in ("复制", "储存", "检索")):
                    raw_reproduction_issue = True
                    excerpts.append(dict(request_id=record["request_id"], exact_clause=quote, url=record["url"],
                                         raw_path=record["raw_path"], sha256=record["body_sha256"], checked_at=record["retrieved_at"]))
        active = source["current_role_candidate"]
        if prohibition:
            term_status = "RESTRICTED"
        elif raw_reproduction_issue:
            term_status = "UNRESOLVED_CURRENT_TERMS"
        elif checked:
            term_status = "NO_EXPLICIT_PROHIBITION_FOUND_AFTER_BOUNDED_CHECK"
        elif host in browser_policy:
            term_status = "NO_EXPLICIT_PROHIBITION_FOUND_AFTER_BOUNDED_CHECK"
        else:
            term_status = "UNRESOLVED_CURRENT_TERMS"
        robots = [r for r in records if urlsplit(r["url"]).path == "/robots.txt"]
        robots_status = ("ROBOTS_RULES_OBSERVED" if robots and robots[-1].get("robots_rules_valid")
                         else "ROBOTS_NOT_AVAILABLE" if robots and robots[-1]["status"] == 404
                         else "ROBOTS_REDIRECT_NOT_FOLLOWED" if robots and isinstance(robots[-1]["status"], int) and 300 <= robots[-1]["status"] < 400
                         else "ROBOTS_UNRESOLVED_ACCESS_OR_FORMAT" if robots else "NOT_CHECKED_ARCHIVAL_ONLY")
        crawl_delay = None
        if robots and robots[-1].get("robots_rules_valid"):
            robot = RobotFileParser()
            robot.parse((D / robots[-1]["raw_path"]).read_text(encoding="utf-8-sig", errors="replace").splitlines())
            crawl_delay = robot.crawl_delay("*")
        terms_row = dict(source_id=sid, official_owner=source["official_owner"], official_host=host,
            required_for_current_gate=active, exact_scope=contracts["common_contract"]["exact_use"],
            terms_url=[r["url"] for r in checked]+([browser_policy[host]["url"]] if host in browser_policy else []),
            terms_checked_at=[r["retrieved_at"] for r in checked]+([browser_policy[host]["checked_at"]] if host in browser_policy else []),
            explicit_prohibition_found="YES" if prohibition else "NO", explicit_permission_found="NO",
            terms_status=term_status, robots_status=robots_status, crawl_delay_seconds=crawl_delay,
            exact_relevant_clauses=excerpts, explicit_automation_markers=prohibition,
            browser_bounded_policy_observation=browser_policy.get(host),
            current_raw_provenance_action_issue=("Current clause lists copying/search-system storage before commercial/public-purpose language. Assess this exact private validation/provenance retention action under BCR003; no general private-use ban or explicit-licence requirement inferred." if raw_reproduction_issue else "NONE_IDENTIFIED_IN_BOUNDED_RETAINED_CHECK"),
            check_limit=("Current homepage/robots/available official terms and preserved known-clause URLs only; no claim to exhaust all policies." if active else "ARCHIVAL_PROVENANCE_ONLY; NO_NEW_COLLECTION_OR_REFRESH_ADMISSION_REQUESTED; EXISTING_FROZEN_EVIDENCE_PROTECTIONS_UNCHANGED"),
            permission_semantics="No explicit prohibition finding is not EXPLICITLY_ALLOWED. Missing robots is neither permission nor a blanket ban.",
            evidence_request_ids=[r["request_id"] for r in checked + robots])
        terms_rows.append(terms_row)
        # Judge each business role from its own retained field recipe. Current host
        # access is a separate transport check, never a substitute for a recipe.
        role_assessments = []
        for role_contract in adapters[sid]["role_contracts"]:
            role = role_contract["source_role"]
            role_bindings = [r for r in bindings if r["official_host"] == host and r["source_role"] == role
                             and r["scope"] != "ARCHIVAL_FIXED_UNIVERSE_PROVENANCE_ONLY"]
            field_recipes = role_contract["field_recipes"]
            if role == "MANAGER_DIRECT_STATUS_LIMIT_REFERENCE":
                field_recipes = [recipe for rc in adapters[sid]["role_contracts"]
                    if rc["source_role"] in {"CURRENT_PURCHASE_STATUS", "CURRENT_PURCHASE_LIMIT", "MANAGER_OWN_DIRECT_ELIGIBILITY"}
                    for recipe in rc["field_recipes"]]
            automated_recipes = [r for r in field_recipes if "OWNER_PROVIDED" not in r["acquisition_provenance"]]
            required_scope = binding_scope(role_bindings, accepted_members)
            recipe_scope = binding_scope(automated_recipes, accepted_members)
            recipe_covers_scope = (set(required_scope["parents"]) <= set(recipe_scope["parents"])
                                   and set(required_scope["shares"]) <= set(recipe_scope["shares"]))
            capability = "YES" if path_good and automated_recipes and recipe_covers_scope else "PARTIAL" if access_good else "NO"
            if not active:
                result = "UNRESOLVED_OTHER"
            elif prohibition:
                result = "NOT_ADMITTED_EXPLICIT_RESTRICTION"
            elif not access_good:
                result = "NOT_ADMITTED_ACCESS"
            elif term_status == "UNRESOLVED_CURRENT_TERMS":
                result = "UNRESOLVED_TERMS"
            elif capability != "YES":
                result = "NOT_ADMITTED_CAPABILITY"
            else:
                result = "ADMITTED_FOR_V1"
            matching_receipts = [r for r in reuse if any(r["url"] == recipe["url"] and r["sha256"] == recipe["body_sha256"] for recipe in automated_recipes)]
            role_assessments.append(dict(source_role=role,
                exact_scope=required_scope,
                automated_recipe_scope=recipe_scope,
                automated_recipe_covers_required_scope=recipe_covers_scope,
                automated_field_recipe_count=len(automated_recipes),
                field_recipe_contract_ref=P+"-adapter-contracts.json#"+sid+"/role="+role,
                automated_field_recipe_refs=sorted({r["evidence_ref"] for r in automated_recipes}),
                retained_request_contracts=[{"receipt_file": r["receipt_file"], "request_id": r["record"].get("request_id"),
                    "url": r["url"], "method": r["record"].get("method"), "form_data": r["record"].get("form_data", r["record"].get("form")),
                    "sha256": r["sha256"], "raw_path": str(Path(r["raw_path"]).relative_to(D)),
                    "retrieved_at": r["record"].get("request_finished_at", r["record"].get("retrieved_at"))}
                    for r in matching_receipts],
                recipe_evidence_refs=[r["evidence_ref"] for r in role_bindings],
                automatic_low_frequency_refresh_capable=capability, CURRENT_USE_ADMISSION=result,
                dynamic_render_required="YES" if browser_good or (not automated_recipes and any("OWNER_PROVIDED" in r["acquisition_provenance"] for r in role_bindings)) else "NO",
                capability_gap=("No unattended exact-role field recipe; Owner rendering/another role/root HTTP success cannot substitute." if not automated_recipes else
                                "Retained automatic recipes do not cover this role's complete frozen parent/share scope." if not recipe_covers_scope else
                                "No current tested capability path." if not path_good else None),
                proof_semantics="Retained accepted exact-role recipe/raw plus current safe official capability path and versioned contract; original dates preserved. Same-host transport success alone proves no business field."))
        outcomes = {r["CURRENT_USE_ADMISSION"] for r in role_assessments}
        admission = next((state for state in ["NOT_ADMITTED_EXPLICIT_RESTRICTION", "NOT_ADMITTED_ACCESS", "UNRESOLVED_TERMS", "NOT_ADMITTED_CAPABILITY", "UNRESOLVED_OTHER"] if state in outcomes), "ADMITTED_FOR_V1" if active else "UNRESOLVED_OTHER")
        auto = "YES" if role_assessments and all(r["automatic_low_frequency_refresh_capable"] == "YES" for r in role_assessments) else "PARTIAL" if access_good else "NO"
        effective = [r for r in role_paths] or [r for r in successful if urlsplit(r["url"]).path != "/robots.txt"]
        paths = [r["url"] for r in effective]
        if browser_good:
            paths = [observed_browser["url"]] + paths
        checked_times = [r["finished_at"] for r in records]
        if browser_good:
            checked_times.append(observed_browser["checked_at"])
        matrix.append(dict(source_id=sid, official_owner=source["official_owner"], official_host=host,
            source_role=source["source_roles"], business_fields_covered=source["source_roles"],
            required_for_current_gate=active, exact_scope={"parents": source["parent_codes"], "shares": source["share_codes"], "modes": source["current_scope_modes"]},
            current_access_path=paths[:1], alternate_access_path=paths[1:]+[u for u in source["current_urls"] if u not in paths][:8],
            access_checked_at=max(checked_times, default=None), anonymous_access="YES" if access_good else "NO",
            financial_login_required="NO", captcha_or_access_control_bypass_required="NO",
            current_http_access_status=[{"request_id": r["request_id"], "url": r["url"], "method": r["method"], "status": r["status"], "result": r["access_result"], "error": r.get("error"),
                "retrieved_at":r["retrieved_at"], "raw_path":r.get("raw_path"), "sha256":r.get("sha256")} for r in records],
            browser_path_observation=observed_browser,
            deterministic_locator_available="YES" if locators or browser_good else "NO",
            dynamic_render_required="YES" if any(r["dynamic_render_required"] == "YES" for r in role_assessments) else "NO",
            public_xhr_or_public_endpoint="YES" if any("json" in r.get("content_type", "").lower() and r in role_paths for r in records) else "NA",
            adapter_candidate_id=adapters[sid]["adapter_id"], adapter_candidate_version=adapters[sid]["adapter_version"],
            normalized_output_contract_version="1.0.0-admission", provenance_supported="YES",
            automatic_low_frequency_refresh_capable=auto if active else "NO",
            role_admissions=role_assessments,
            replaceable_adapter_capable="YES", fail_closed_capable="YES", last_valid_snapshot_preservable="YES",
            capability_semantics="Admission-level tested path plus retained exact locator and reviewed normalized/fail-safe contract; no runtime exists. A root-only response/application error/Owner screenshot does not establish unattended field refresh.",
            acquisition_provenance=source["acquisition_provenance"], terms_status=term_status,
            CURRENT_USE_ADMISSION=admission, decision_effectivity="Only this bounded current v1 role and subject to hash-bound fresh independent review; no production activation",
            body_policy="Preserve validation/history/current/previous/fallback pins; no arbitrary TTL/cascade or deletion authority"))
    # Deduplicate access blockers by actual source owner, allowing verified official alternatives.
    active_matrix = [r for r in matrix if r["required_for_current_gate"]]
    owners = defaultdict(list)
    for record in active_matrix:
        owners[record["official_owner"]].append(record)
    blockers = []
    required_gaps=[]
    for owner, sources in owners.items():
        affected=[]
        for record in sources:
            gaps=[]
            for role in record["role_admissions"]:
                if role["CURRENT_USE_ADMISSION"] == "ADMITTED_FOR_V1":
                    continue
                candidates=[s["source_id"] for s in sources for other in s["role_admissions"]
                    if other["CURRENT_USE_ADMISSION"] == "ADMITTED_FOR_V1" and other["source_role"] == role["source_role"]
                    and set(role["exact_scope"]["parents"]) <= set(other["exact_scope"]["parents"])
                    and set(role["exact_scope"]["shares"]) <= set(other["exact_scope"]["shares"])]
                role["verified_alternative_role_scope_source_ids"]=candidates
                if not candidates:
                    gaps.append(role)
                    required_gaps.append({"source_id":record["source_id"], "host":record["official_host"], **role})
            record["uncovered_role_gaps"]=gaps
            if gaps:
                affected.append(record)
        if not affected:
            continue
        blockers.append(dict(blocking_source=[r["official_host"] for r in affected], source_ids=[r["source_id"] for r in affected], official_owner=owner,
            blocking_role=sorted({role["source_role"] for r in affected for role in r["uncovered_role_gaps"]}),
            affected_parent_codes=sorted({code for r in affected for code in r["exact_scope"]["parents"]}),
            affected_share_codes=sorted({code for r in affected for code in r["exact_scope"]["shares"]}),
            blocking_reason=[{"source_id": r["source_id"], "reason": r["CURRENT_USE_ADMISSION"], "automatic_refresh": r["automatic_low_frequency_refresh_capable"], "terms_status": r["terms_status"], "role_gaps":r["uncovered_role_gaps"]} for r in affected],
            exact_evidence={"requests": [x for r in affected for x in r["current_http_access_status"]],
                            "terms": [t for t in terms_rows if t["source_id"] in {r["source_id"] for r in affected}],
                            "browser": [r["browser_path_observation"] for r in affected if r["browser_path_observation"]]},
            owner_action_required=any(r["CURRENT_USE_ADMISSION"] == "UNRESOLVED_TERMS" for r in affected),
            owner_action=("Resolve applicability of the quoted copying/search-storage clause to private raw validation/provenance retention through authoritative official clarification or a separately admissible official alternative. Risk acceptance cannot override explicit prohibition."
                if any(r["CURRENT_USE_ADMISSION"] == "UNRESOLVED_TERMS" for r in affected) else
                "No business re-adjudication or Owner risk waiver required. Before runtime, a normal safe official route must recover or an exact-role unattended recipe/official replacement must be validated; current gate remains closed."),
            alternative_official_path_exists=False,
            alternative_path_assessment="Candidate official URLs are recorded in per-source matrix; no complete currently admitted replacement for these precise uncovered roles/scope was established. This is a bounded finding, not permanent source unavailability.",
            restriction_override="Owner risk acceptance cannot override an authoritative explicit prohibition; no bypass/HTTP downgrade proposed"))
    # This owner grouping is not sufficient for PASS: every precise role is still required.
    not_admitted = [r for r in active_matrix if r["CURRENT_USE_ADMISSION"] != "ADMITTED_FOR_V1"]
    past_rate_deviations = []
    for current in http:
        previous = [r for r in http if r["host"] == current["host"] and r["request_id"] < current["request_id"]]
        prior_robots = [r for r in previous if r.get("robots_rules_valid")]
        if not previous or not prior_robots:
            continue
        robot = RobotFileParser()
        robot.parse((D / prior_robots[-1]["raw_path"]).read_text(encoding="utf-8-sig", errors="replace").splitlines())
        required = max(5.1, float(robot.crawl_delay("*") or 0))
        interval = (datetime.fromisoformat(current["started_at"]) - datetime.fromisoformat(previous[-1]["finished_at"])).total_seconds()
        if interval + 0.05 < required:
            past_rate_deviations.append(dict(request_id=current["request_id"], host=current["host"], observed_interval_seconds=interval, required_seconds=required,
                disposition="PRESERVED_RESEARCH_DEVIATION; collector corrected before followup; do not claim all historical requests compliant or use this as a production transport admission"))
    conservation = load("WU014-SOURCE02-ADMISSION-20261018-evidence.json")
    nav = load("FUND-NAV-OWNER-REQUIRED-SCOPE-POLICY-20261018.json")
    summary = dict(RESULT="WU014_BLOCKED_BY_SOURCE02_CURRENT_USE_ADMISSION", WORK_UNIT="WU-014", NEW_FORMAL_WORK_UNITS=0,
        base_commit="feba59c7b3eb467db8b73e1f36db9e005baff22e", expected_main="f8755c497314995171a86ea1c009ebcef819b83c",
        SOURCE02_EXACT_CURRENT_SCOPE="NOT_PASS", CURRENT_SOURCE_USE_ADMITTED_FOR_V1="NOT_PASS", SOURCE02_STATUS="NOT_PASS",
        SOURCE_COUNT=len(inventory), CURRENT_ROLE_HOSTS=len(active_matrix), ARCHIVAL_ONLY_HOSTS=len(inventory)-len(active_matrix),
        ADMITTED_SOURCES=sum(r["CURRENT_USE_ADMISSION"] == "ADMITTED_FOR_V1" for r in active_matrix), BLOCKED_SOURCES=len(not_admitted),
        CURRENT_ADMISSION_STATUS_COUNTS=dict(Counter(r["CURRENT_USE_ADMISSION"] for r in active_matrix)),
        TERMS_STATUS_COUNTS=dict(Counter(r["terms_status"] for r in terms_rows if r["required_for_current_gate"])),
        COUNT_SCOPE="90 includes archival-only provenance; source admission counts/status counts cover only derived current-role hosts. Per-role fallback and terms applicability require independent review, not owner-name grouping alone.",
        AUTOMATIC_REFRESH_CAPABILITY="FAIL", REPLACEABLE_ADAPTER_CAPABILITY="PASS_CONTRACT_ONLY_PENDING_REVIEW", FAILSAFE_SNAPSHOT_CAPABILITY="PASS_CONTRACT_ONLY_PENDING_REVIEW",
        SOURCE_REVIEW="PENDING_FRESH_INDEPENDENT_REVIEW", MATERIAL_FINDINGS=None,
        BLOCKERS=blockers, REQUIRED_ROLE_ADMISSION_GAPS=required_gaps,
        NETWORK={"explicit_http_attempts":len(http), "browser_top_level_navigations":len(browser), "browser_subrequests":"NOT_OBSERVED", "verified_reused_receipts":len(load(P+'-reuse-index.json')), "rate_deviations":past_rate_deviations,
                 "explicit_http_retry_count":0,"explicit_http_redirects_followed":0,"browser_resource_retries_redirects":"NOT_EXPOSED", "new_nav_requests":0,"new_full_business_universe_requests":0},
        WU014={"IMPLEMENTED":"NO", "TARGET_PARENT_COUNT":conservation['TARGET_PARENT_COUNT'], "EXACT_SHARE_ROWS":conservation['EXACT_SHARE_ROWS'], **conservation['STATES'],
               "SNAPSHOT_VERSION":"NOT_CREATED_GATE_BLOCKED", "MANIFEST_HASH":"NOT_CREATED_GATE_BLOCKED", "PARTIAL_REPLACEMENT_PROTECTION":"NOT_IMPLEMENTED_GATE_BLOCKED", "HISTORY_IMMUTABILITY":"NOT_IMPLEMENTED_GATE_BLOCKED", "OWNER_ADJUDICATION_PROVENANCE":"PRESERVED_IN_ACCEPTED_INPUT; RUNTIME_NOT_IMPLEMENTED", "TARGETED_TESTS":"ADMISSION_ARTIFACT_VALIDATION_ONLY", "FRESH_CODE_REVIEW":"NOT_RUN_NO_RUNTIME", "FRESH_FULL_BACKEND":"NOT_RUN_NO_RUNTIME", "FULL_BACKEND_TEST_COUNT":None},
        OWNER_NAV_SCOPE={"TOTAL_AVAILABLE":nav['TOTAL_CURRENTLY_AVAILABLE_SHARES'], "NAV_REQUIRED_CNY":nav['NAV_REQUIRED_SHARES'], "NAV_NOT_REQUIRED_USD":nav['NAV_NOT_REQUIRED_USD_SHARES'], "NAV_REQUIRED_GAPS":nav['NAV_REQUIRED_GAPS'], "NAV_REQUIRED_SCOPE_STATUS":nav['NAV_REQUIRED_SCOPE_STATUS']},
        WU013_REOPENED="NO",WU016_STARTED="NO",WU020_STARTED="NO",SCHEDULER_ENABLED="NO",REFRESH_JOB_ENABLED="NO",CLEANUP_ENABLED="NO",SOURCE01_MODIFIED="NO",THIRD_PARTY_BUSINESS_SOURCES_USED=0,FINANCIAL_LOGIN_USED="NO",SECURITY_GUARD_BYPASS_USED="NO",
        BRANCH="wu014-source02-current-use-admission-20261018",PUSH="NOT_PERFORMED",MERGE="NOT_PERFORMED",NEXT_ACTION="RETURN_TO_OWNER_WITH_EXACT_SOURCE02_ADMISSION_BLOCKER",
        scope_statement="本任务没有新增正式Work Unit。SOURCE02准入按照BCR-003的CURRENT_SOURCE_USE_ADMITTED_FOR_V1有界当前用途定义执行：不要求永久API或explicit licence，但要求当前安全路径、无明确禁止、可验证provenance、可替换adapter、低频自动刷新能力及fail-safe snapshot。只有该门禁经Fresh Review通过后才继续正式WU-014 runtime实现。")
    source_inventory_csv = [{**s, **{k:v for k,v in m.items() if k not in s}} for s,m in zip(inventory,matrix,strict=True)]
    outputs = {P+'-source-inventory.csv':csvbytes(source_inventory_csv), P+'-terms.csv':csvbytes(terms_rows),
               P+'-capability-matrix.csv':csvbytes(matrix),P+'-assessment-records.json':encoded({"sources":matrix,"terms":terms_rows}),P+'.json':encoded(summary)}
    lines = [f"# SOURCE02 current-use admission — 2026-10-18\n\nRESULT = {summary['RESULT']}。本次为WU-014的source admission，不新增正式WU。Fresh independent review尚待精确候选复核；本记录不授予production runtime。\n",
        f"程序从accepted freeze/evidence提取{len(inventory)}个host，其中{len(active_matrix)}个current-role候选、{len(inventory)-len(active_matrix)}个仅历史fixed-universe出处。原23父/79份额、29/48/2/0和NAV23CNY/6USD/0gap按已接受artifact验证，未重新分类。历史来源不被伪装成新的自动采集准入，也不要求其每个旧locator现存。\n",
        "当前用途：Owner个人私有、非商业、不转售、不公开分发source feed、不提供公开API、仅所需当前目标份额、可配置低频、保留provenance并可停止/替换。没有explicit licence不是自动FAIL，未发现明确禁止不是explicit permission；明确禁止不可用Owner风险接受覆盖。\n",
        "当前正常浏览器证明广发/天弘的公开产品/字段locator可以匿名渲染，HTTP客户端405/WAF不被自动当全source失败。宝盈/华泰柏瑞的正常浏览器仍失败；EID正常TLS和浏览器均失败。未改变TLS、DNS、证书信任、路由、认证或账户状态。浏览器不暴露HTTP状态/全部子请求数，记录不伪装为原HTTP raw或2xx。\n",
        "所有required role的精确source/path/terms/capability结果见CSV与assessment-records JSON。Owner名称去重仅用于展示，不能自动证明跨host许可适用或逐role覆盖；SOURCE02整体PASS仍需要每个required role的具体可用官方路径及独立review。\n",
        f"网络：{len(http)}个显式HTTP尝试、{len(browser)}次浏览器顶层导航（子请求总数未知），复用{summary['NETWORK']['verified_reused_receipts']}个hash验证receipt。robots404单独记ROBOTS_NOT_AVAILABLE。保留{len(past_rate_deviations)}条初始摩根30秒规则间隔偏差，已修正collector，后续遵更严格delay；不能宣称本轮全部历史请求限速合规。没有生产transport准入或后台job。\n",
        "| Blocking source | Uncovered role / reason | Exact evidence | Owner action / official alternative |\n| --- | --- | --- | --- |"]
    for block in blockers:
        clause_receipts=[q for t in block['exact_evidence']['terms'] for q in t['exact_relevant_clauses']]
        errors=[r for r in block['exact_evidence']['requests'] if r['error'] and '/robots.txt' not in r['url']]
        evidence=("; ".join(f"{q['request_id']}: {q['exact_clause']}" for q in clause_receipts) if clause_receipts else
                  "; ".join(f"{r['request_id']}: {r['error']}" for r in errors) if errors else
                  "CU0083：销售机构仍为空容器及ds/etrade模板；GT-017028/017030/160213-OWNER-DIRECT无自动locator，其他角色不能替代。")
        action=("需要：以权威官方澄清或另行准入的官方路径解决私有raw复制/检索存储条款适用。" if block['owner_action_required'] else
                "无需业务重裁或风险豁免；待正常官方路径恢复/逐角色自动recipe验证。")
        lines.append("| "+"; ".join(block['blocking_source'])+" | "+"; ".join(block['blocking_role'])+" / "+"; ".join(x['reason'] for x in block['blocking_reason'])+" | "+evidence.replace('|','\\|')+" | "+action+"当前未证明完整admitted替代。 |")
    lines += ["\n本次只形成admission-level normalized adapter、10类变化检测、refresh-policy兼容与fail-safe合同。失败不替换last accepted complete、不改历史/日期、不把UNKNOWN变AVAILABLE或source failure变INELIGIBLE、不释放validation/pins，未来明示禁止停受影响用途、保留旧snapshot。未实现model/migration/import/runtime、未运行code review/full backend、未启动WU016/020/scheduler/cleanup。\n", summary['scope_statement']+"\n"]
    outputs[P+'.md']='\n'.join(lines).encode('utf-8')
    return outputs, summary


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');args=parser.parse_args()
    outputs,summary=derive()
    for name,raw in outputs.items():
        if args.check:
            assert (D/name).read_bytes()==raw,name
        else:
            (D/name).write_bytes(raw)
    print(json.dumps({k:summary[k] for k in ['RESULT','SOURCE_COUNT','CURRENT_ROLE_HOSTS','ADMITTED_SOURCES','BLOCKED_SOURCES','TERMS_STATUS_COUNTS']},ensure_ascii=True))
    print('OWNER_BLOCKER_GROUPS',len(summary['BLOCKERS']),'RATE_DEVIATIONS',len(summary['NETWORK']['rate_deviations']))


if __name__=='__main__':main()
