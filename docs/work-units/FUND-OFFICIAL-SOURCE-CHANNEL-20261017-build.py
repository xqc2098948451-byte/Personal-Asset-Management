"""Offline source-channel research manifest builder. No runtime/registry changes."""
import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from bs4 import BeautifulSoup

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
P = "FUND-OFFICIAL-SOURCE-CHANNEL"
DATE = "20261017"
M = "FUND-FINAL-OTC-TARGET-SHARES-" + DATE
MATRIX = P + "-MATRIX-" + DATE
GAPS = P + "-GAPS-" + DATE
BIND = P + "-BINDINGS-" + DATE
FIXED = "FIXED_WITH_EXISTING_EVIDENCE_NOT_LIVE_RECHECKED"
LIVE = "FIXED_VALIDATED_CURRENTLY_ACCESSIBLE"
CANDIDATE = "CANDIDATE_NEEDS_ADAPTER_VALIDATION"
UNRESOLVED = "UNRESOLVED_SOURCE_CHANNEL"
NA = "NOT_APPLICABLE"
DOMAINS = {
    "大成基金管理有限公司":"www.dcfund.com.cn", "天弘基金管理有限公司":"www.thfund.com.cn",
    "华夏基金管理有限公司":"www.chinaamc.com", "博时基金管理有限公司":"www.bosera.com",
    "南方基金管理股份有限公司":"www.nffund.com", "嘉实基金管理有限公司":"www.jsfund.cn",
    "国泰基金管理有限公司":"www.gtfund.com", "摩根基金管理（中国）有限公司":"www.cifm.com",
    "汇添富基金管理股份有限公司":"www.99fund.com", "万家基金管理有限公司":"www.wjasset.com",
    "华泰柏瑞基金管理有限公司":"www.huatai-pb.com", "招商基金管理有限公司":"www.cmfchina.com",
    "宝盈基金管理有限公司":"www.byfunds.com", "华安基金管理有限公司":"www.huaan.com.cn",
    "易方达基金管理有限公司":"www.efunds.com.cn", "广发基金管理有限公司":"www.gffunds.com.cn",
    "建信基金管理有限责任公司":"www.ccbfund.cn",
}
GROUPS = ["LEGAL_IDENTITY","TARGET_INDEX","TARGET_ETF_RELATION","SHARE_CLASS_CURRENCY",
          "DIRECT_SALES_ELIGIBILITY","PURCHASE_STATUS","PURCHASE_LIMIT","UNIT_NAV","CUMULATIVE_NAV",
          "NAV_DISCLOSURE_RULE","SUBSCRIPTION_FEE","PURCHASE_FEE","REDEMPTION_FEE","SALES_SERVICE_FEE",
          "FUND_SCALE","PORTFOLIO_HOLDINGS","INDEX_REFERENCE","FX_REFERENCE"]
CADENCE = {
    "LEGAL_IDENTITY":"DAILY_INCREMENTAL; WEEKLY_FULL_COMPARE; MATERIAL_NOTICE_TRIGGER",
    "TARGET_INDEX":"DAILY_INCREMENTAL; WEEKLY_FULL_COMPARE; MATERIAL_NOTICE_TRIGGER",
    "TARGET_ETF_RELATION":"DAILY_INCREMENTAL; WEEKLY_FULL_COMPARE; MATERIAL_NOTICE_TRIGGER",
    "SHARE_CLASS_CURRENCY":"DAILY_INCREMENTAL; WEEKLY_FULL_COMPARE; SHARE_CHANGE_NOTICE_TRIGGER",
    "DIRECT_SALES_ELIGIBILITY":"DAILY_INCREMENTAL; WEEKLY_FULL_CHECK; SUSPEND_RESUME_NOTICE_TRIGGER",
    "PURCHASE_STATUS":"DAILY_INCREMENTAL; WEEKLY_FULL_CHECK; SUSPEND_RESUME_NOTICE_TRIGGER",
    "PURCHASE_LIMIT":"DAILY_INCREMENTAL; WEEKLY_FULL_CHECK; LIMIT_NOTICE_TRIGGER",
    "UNIT_NAV":"PER_FUND_LEGAL_DISCLOSURE_CYCLE; NO_INTRADAY_REQUIREMENT",
    "CUMULATIVE_NAV":"PER_FUND_LEGAL_DISCLOSURE_CYCLE; INDEPENDENT_FIELD",
    "NAV_DISCLOSURE_RULE":"LEGAL_DOCUMENT_VERSION_CHANGE_TRIGGER; LOW_FREQUENCY_REVIEW",
    "SUBSCRIPTION_FEE":"LEGAL_SUMMARY_PROSPECTUS_VERSION_CHANGE_TRIGGER; LOW_FREQUENCY_REVIEW",
    "PURCHASE_FEE":"LEGAL_SUMMARY_PROSPECTUS_VERSION_CHANGE_TRIGGER; LOW_FREQUENCY_REVIEW",
    "REDEMPTION_FEE":"LEGAL_SUMMARY_PROSPECTUS_VERSION_CHANGE_TRIGGER; LOW_FREQUENCY_REVIEW",
    "SALES_SERVICE_FEE":"LEGAL_SUMMARY_PROSPECTUS_VERSION_CHANGE_TRIGGER; LOW_FREQUENCY_REVIEW",
    "FUND_SCALE":"QUARTERLY_INTERIM_ANNUAL_REPORT_RELEASE_TRIGGER",
    "PORTFOLIO_HOLDINGS":"QUARTERLY_INTERIM_ANNUAL_REPORT_RELEASE_TRIGGER",
    "INDEX_REFERENCE":"AFTER_US_TRADING_DAY_CLOSE",
    "FX_REFERENCE":"RELEVANT_VALUATION_TRADING_DAYS_IF_NON_CNY_AGGREGATION_NEEDED",
}


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def csvload(name):
    return list(csv.DictReader((D / name).open(encoding="utf-8-sig", newline="")))


def dump(name, data):
    (D / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def writecsv(name, rows):
    with (D / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k:json.dumps(v, ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()} for row in rows)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def official(url, domain):
    host = urlsplit(url).hostname or ""
    base = domain.removeprefix("www.")
    return host == base or host.endswith("." + base)


def raw_ok(r):
    p = r.get("path")
    return bool(p and Path(p).is_file() and sha(p) == r.get("sha256"))


def inspect_product(record, code, parent):
    if not record["local_bytes_verified"]:
        return "LOCAL_BYTES_NOT_VERIFIED"
    if record.get("capture_kind") == "BROWSER_RENDERED_DOM_NOT_HTTP_RAW":
        return "EXACT_RENDERED_STATUS_ROW" if record.get("exact_row", {}).get("share_code") == code else "NO_EXACT_RENDERED_ROW"
    data = Path(record["path"]).read_bytes()
    try:
        obj = json.loads(data)
    except (ValueError, UnicodeError):
        soup = BeautifulSoup(data, "html.parser")
        if record["url"] == "https://www.dcfund.com.cn/main/home/index.shtml" and parent == "000834":
            banner = soup.find("li", attrs={"data-value-fund_code":parent})
            if banner and "A/C各限额100元" in banner.get_text(" ",strip=True):
                return "EXACT_PARENT_A_C_BANNER_WITH_RETAINED_LEGAL_SHARE_BINDING"
        # URL parameters alone do not prove a hydrated exact identity/status response.
        text = soup.get_text(" ", strip=True)
        if code not in text and parent not in text:
            return "UNHYDRATED_OR_NO_EXACT_IDENTITY_TEXT"
        return "RETAINED_IDENTITY_CONTEXT_REQUIRES_FIELD_PROOF"
    if isinstance(obj, dict) and "ERROR" in obj and not obj.get("data"):
        return "APPLICATION_ERROR_ONLY"
    # This provider uses errorno=20000 together with Success! for valid data;
    # a non-zero numeric field is not by itself an application error.
    return "STRUCTURED_RESPONSE_REQUIRES_EXACT_FIELD_PROOF"


def product_url(raw, code, domain):
    # Only use URLs actually present in retained accepted observations. Never synthesize siblings.
    candidates = [r for r in raw if official(r.get("url", ""), domain)
                  and code in r.get("url", "") and not re.search(r"\.(pdf|docx?)(?:$|\?)|download|notice|announce|lawfile|xiaoshou|fundseat|fundSalesOrg", r.get("url", ""), re.I)]
    if domain == "www.wjasset.com":
        candidates += [r for r in raw if r.get("url") == "https://www.wjasset.com/common/index.html.js"]
    if domain == "www.dcfund.com.cn":
        candidates += [r for r in raw if r.get("url") == "https://www.dcfund.com.cn/main/home/index.shtml"]
    # Prefer a retained public limit/detail service over an HTML shell, while keeping candidate semantics.
    return sorted(candidates, key=lambda r: (r.get("capture_kind") != "BROWSER_RENDERED_DOM_NOT_HTTP_RAW", not any(t in r["url"] for t in ("fund-person-limit", "/api/fund/detail")), r["url"]))


def exact_manager_label(products, code):
    for record in products:
        if not record["local_bytes_verified"]:
            continue
        data = Path(record["path"]).read_bytes()
        if "queryFundByGFFundcode" in record["url"]:
            obj = json.loads(data)
            def find(value):
                if isinstance(value, dict):
                    if value.get("FUNDCODE") == code and value.get("FUNDNAME"):
                        return value["FUNDNAME"]
                    for child in value.values():
                        result = find(child)
                        if result:
                            return result
                elif isinstance(value, list):
                    for child in value:
                        result = find(child)
                        if result:
                            return result
                return ""
            label = find(obj)
            if label:
                return label, dict(source=record, locator="JSON exact FUNDCODE=" + code + ", sibling FUNDNAME")
        if "/api/fund/detail" in record["url"]:
            obj = json.loads(data)
            fund = obj.get("data", {}).get("detail", {}).get("fund", {})
            if fund.get("fundCode") == code and fund.get("fundShortName"):
                return fund["fundShortName"], dict(source=record, locator="JSON /data/detail/fund: exact fundCode=" + code + ", fundShortName")
        if "/fund/" in record["url"] and ("bosera.com" in record["url"] or "chinaamc.com" in record["url"]):
            soup = BeautifulSoup(data, "html.parser")
            title = soup.title.get_text(strip=True) if soup.title else ""
            if "bosera.com" in record["url"] and title.startswith("博时基金-"):
                return title.removeprefix("博时基金-"), dict(source=record, locator="Exact-code official /fund/" + code + ".html; title after literal 博时基金-; meta keywords also bind code")
            if "chinaamc.com" in record["url"] and "基金行情_优势_走势_评级 - 华夏基金" in title:
                return title.split("基金行情_优势_走势_评级 - 华夏基金")[0], dict(source=record, locator="Exact-code official /fund/" + code + "/index.shtml; title literal product label before 基金行情_优势_走势_评级")
    return "", None


def response_shape(data):
    try:
        obj = json.loads(data)
        return dict(format="JSON", top_level=type(obj).__name__, top_keys=list(obj)[:35] if isinstance(obj,dict) else [],
                    first_item_keys=list(obj[0])[:35] if isinstance(obj,list) and obj and isinstance(obj[0],dict) else [])
    except (ValueError,UnicodeError):
        return dict(format="HTML_OR_JS_OR_BINARY_NOT_YET_PARSED", shape="UNRESOLVED; do not infer field schema from URL")


def main():
    review = load("FUND-OWNER-ADJUDICATION-20261017-independent-review.json")
    assert review["result"] == "PASS"
    assert all(sha(ROOT / p) == h for p,h in review["reviewed_artifact_sha256"].items())
    universe = {x["primary_code"]:x for x in csvload("FUND-FINAL-UNIVERSE-20260630-R2.csv") if x["is_otc_target"] == "true"}
    assert len(universe) == 23
    seeds_package = load("FUND-TARGET-CLOSURE-20261016-share-current-seeds.json")
    seeds = [s for s in seeds_package["known_share_rows"] if s["fund_primary_code"] in universe]
    assert len(seeds) == len({s["share_code"] for s in seeds}) == 78
    graph = load("FUND-TARGET-CLOSURE-20261016-relation-graph.json")["graph"]
    paths = {p["primary_code"]:p for p in graph["target_paths"]}
    controls = {r["primary_code"]:r for r in load("FUND-EID-WAVE3-20261016-control-relations.json")["known39"]}
    v10 = load("SOURCE02-direct-sales-assessment-20261014-v10.json")
    rows_v10 = {r["code"]:(i,r) for i,r in enumerate(v10["rows"])}
    south_deltas = {r["share_code"]:r for r in seeds_package["known_current"].get("south_three_not_rechecked", [])}
    south_path = Path("D:/Asset Manage/business-first-evidence-20261015/fund-south/south-current-evidence.json")
    south_pkg = json.loads(south_path.read_text(encoding="utf-8"))
    assert {r["share_code"] for r in south_pkg["rows"]} == set(south_deltas)
    browser_record = south_pkg["browser_tool_records"]
    assert sha(browser_record["path"]) == browser_record["sha256"]
    browser = json.loads(Path(browser_record["path"]).read_text(encoding="utf-8"))
    table_capture = next(r for r in browser["records"] if r["trace_line"] == 1795)
    table_text = "\n".join(b.get("text", "") for b in table_capture["payload"]["output"])
    south_rows = {}
    for match in re.finditer(r"cells:\s*\[\s*'(\d+)',\s*'(\d{6})',\s*'([^']+)',\s*'([^']+)',(.*?)\]\s*,\s*html:", table_text, re.S):
        ordinal, code, label, status, rest = match.groups()
        limit = re.search(r"限额调整为(\d+)元", rest)
        if code in south_deltas:
            assert limit
            south_rows[code] = dict(share_code=code, row_ordinal=int(ordinal), official_share_name=label,
                official_status=status, limit_CNY=int(limit[1]), raw_row_text=match.group(0))
    assert set(south_rows) == set(south_deltas)
    for code, delta in south_deltas.items():
        assert south_rows[code]["limit_CNY"] == delta["positive_limit_CNY"]
        assert south_rows[code]["official_status"] == delta["official_status"]
        assert south_rows[code]["row_ordinal"] == delta["source_row_number"]
    source01 = json.loads((ROOT / "backend/pam/market/data/source01-v1.json").read_text(encoding="utf-8"))
    nav_contracts = {r["code"]:r for r in source01["funds"]}
    assert set(nav_contracts) == {"016452","000307","020602","021707","019172","017641"}
    network = load("FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json")
    live_records = {r["role"]:r for r in network["records"]}
    morgan_record = live_records["MORGAN_EXISTING_NAV_XML"]
    morgan = ET.fromstring((ROOT / morgan_record["body_path"]).read_bytes())
    morgan_rows = {}
    for fund in morgan.iter("Fund"):
        code = fund.get("FundCode")
        if code and re.fullmatch(r"\d{4}-\d{2}-\d{2}", fund.get("FundDate", "")):
            if code not in morgan_rows or fund.get("FundDate") > morgan_rows[code]["FundDate"]:
                morgan_rows[code] = dict(fund.attrib)
    extracted = {}
    for code, u in sorted(universe.items()):
        c = controls[code]
        p = Path(c["raw_binding"]["path"])
        assert sha(p) == c["raw_binding"]["sha256"]
        s = BeautifulSoup(p.read_bytes(), "html.parser")
        anchor = s.find("a", attrs={"name":"tabItem1_fundIntro"})
        table = anchor.find_next("table")
        own_rows = []
        for tr in table.find_all("tr"):
            if tr.find("table"):
                continue
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td","th"], recursive=False)]
            if cells:
                own_rows.append(cells)
        labels = {r[0]:r[1:] for r in own_rows if len(r) > 1}
        assert labels["基金主代码"] == [code]
        names = next((v for k,v in labels.items() if k.startswith("下属") and k.endswith("的基金简称")), None)
        codes = next((v for k,v in labels.items() if k.startswith("下属") and k.endswith("的交易代码")), None)
        shares = dict(zip(codes,names)) if codes and names and len(codes) == len(names) else {code:labels["基金简称"][0]}
        extracted[code] = dict(source_url=c["source_url"], raw_binding=c["raw_binding"],
            parent_name=labels["基金名称"][0], manager=labels["基金管理人"][0], share_names=shares,
            own_rows=own_rows, report_period="2026_INTERIM", as_of_date="2026-06-30",
            locator="a[name=tabItem1_fundIntro], own leaf rows, exact main code and aligned subordinate-name/code columns",
            scale_anchors=sorted({a["name"] for a in s.find_all("a", attrs={"name":True}) if a["name"] == "tabItem2_mainFinance"}),
            holding_anchors=sorted({a["name"] for a in s.find_all("a", attrs={"name":True}) if a["name"] in ("tabItem7_topTenStockDetal","tabItem7_topFiveBondDetail","tabItem7_investAssembledReportJJTZMX","tabItem7_investAssembledReportTopTenStock")}),
            target_path=paths[code])
    cards = {}
    manifest = []
    for i, seed in enumerate(seeds):
        code, parent = seed["share_code"], seed["fund_primary_code"]
        e = extracted[parent]
        assert e["manager"] == seed["manager"]
        domain = DOMAINS[e["manager"]]
        vi, v = rows_v10.get(code, (None, {}))
        raw = [r for r in (v.get("raw_provenance") or []) if official(r.get("url", ""), domain)]
        delta = south_deltas.get(code)
        if delta:
            assert sha(south_path) == seed["current_evidence_package_sha256"]
            raw.insert(0, dict(path=browser_record["path"], sha256=browser_record["sha256"],
                url=delta["current_evidence_url"], captured_at=delta["current_evidence_capture_utc"],
                source_date=None, locator=delta["locator"], capture_kind="BROWSER_RENDERED_DOM_NOT_HTTP_RAW",
                hash_role="TOOL_RECORD_BYTES_NOT_HTTP_RAW", exact_row=south_rows[code]))
        for r in raw:
            r["local_bytes_verified"] = raw_ok(r)
        possible_products = product_url(raw, code, domain)
        if delta:
            possible_products.insert(0, raw[0])
        for r in possible_products:
            r["semantic_source_status"] = inspect_product(r, code, parent)
        products = [r for r in possible_products if r["semantic_source_status"] not in ("APPLICATION_ERROR_ONLY","UNHYDRATED_OR_NO_EXACT_IDENTITY_TEXT","NO_EXACT_RENDERED_ROW","LOCAL_BYTES_NOT_VERIFIED")]
        rejected = [r for r in possible_products if r not in products]
        nav_products = [r for r in products if not any(t in r["url"] for t in ("fund-person-limit", "product-status-and-limits", "/main/home/index.shtml")) and r.get("capture_kind") != "BROWSER_RENDERED_DOM_NOT_HTTP_RAW"]
        legal = [r for r in raw if re.search(r"\.(pdf|docx?)(?:$|\?)|download", r.get("url", ""), re.I)]
        current_proof = (v.get("seven_prerequisites") or {}).get("prior_mainland_individual_manager_own_direct", {})
        # Status/current eligibility is never promoted from an old dated assessment to today's fact.
        inherited = seed["availability"]
        curr = next((r for r in seeds_package["known_current"]["rows"] if r["share_code"] == code), {})
        iso = "USD" if seed["currency"].startswith("USD") else seed["currency"]
        form = seed.get("currency_form", "UNRESOLVED")
        official_name = e["share_names"].get(code, "")
        name_ref = f"{BIND}.json#/parents/{parent}/share_names/{code}" if official_name else ""
        manager_label_proof = None
        if not official_name:
            official_name, manager_label_proof = exact_manager_label(products, code)
            if official_name:
                name_ref = f"{BIND}.json#/shares/{code}/manager_exact_label_proof"
        if code in morgan_rows and domain == "www.cifm.com":
            official_name = morgan_rows[code]["FundName"]
            name_ref = "FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json#MORGAN_EXISTING_NAV_XML; Fund[@FundCode='" + code + "']/@FundName"
        target = seed.get("target_etf_code", "")
        path = paths[parent]["node_path"]
        assert not target or (len(path) == 3 and target == path[1])
        if len(path) == 3:
            target = path[1]
        name = e["parent_name"]
        form_product = "LOF_OTC_SIDE" if "LOF" in name else "ETF_FEEDER" if len(path) == 3 else "QDII_FOF_WRAPPER" if "FOF" in name else "PLAIN_OTC_INDEX"
        vref = f"SOURCE02-direct-sales-assessment-20261014-v10.json#/rows/{vi}" if vi is not None else ""
        bindref = f"{BIND}.json#/shares/{code}"
        cards[code] = dict(seed=seed, seed_ref=f"FUND-TARGET-CLOSURE-20261016-share-current-seeds.json#/known_share_rows/{seeds_package['known_share_rows'].index(seed)}",
            v10_ref=vref, v10_seven_prerequisites=v.get("seven_prerequisites", {}),
            raw_provenance=raw, product_candidates=products, nav_product_candidates=nav_products, rejected_product_observations=rejected, legal_document_candidates=legal,
            inherited_limits=dict(amount=delta["positive_limit_CNY"], currency="CNY", effective_date=delta["limit_applies_from"], limit_scope=delta["limit_scope"]) if delta else v.get("limits"),
            inherited_subscription_status=dict(value=delta["official_status"], normalized="LIMITED_OPEN", status_as_of=delta["current_evidence_capture_utc"]) if delta else v.get("subscription_status"),
            accepted_current_delta=delta,
            accepted_current_delta_evidence=dict(package_path=str(south_path),package_sha256=sha(south_path),browser_record=browser_record,trace_line=1795, exact_row=south_rows[code], limitations=delta["limitations"]) if delta else None,
            inherited_current_scope=seed["current_scope"], inherited_current_check_cutoff=curr.get("current_check_cutoff", "UNRESOLVED"),
            prior_own_direct_proof=current_proof,
            report_omission_is_not_termination=code not in e["share_names"],
            manager_domain_evidence="Retained exact manager-owned URL hosts; for managers without a share page, existing manager closure manager catalog/domain evidence only. Domain is not an exact product channel.",
            official_share_name_ref=name_ref,
            manager_exact_label_proof=manager_label_proof,
            live_nav_candidate=morgan_rows.get(code) if domain == "www.cifm.com" else None,
        )
        manifest.append(dict(
            parent_primary_code=parent, share_code=code, official_parent_name=name,
            official_share_name=official_name, target_index=universe[parent]["final_index_identity"],
            share_class=seed["share_class"], currency=iso, currency_form=form,
            product_form=form_product, target_etf_code=target, manager_name=e["manager"], manager_domain=domain,
            direct_sales_status="UNRESOLVED", direct_sales_eligible="UNRESOLVED",
            direct_sales_channel=products[0]["url"] if products else "",
            current_purchase_status="UNRESOLVED", status_as_of="UNRESOLVED_NO_FRESH_DIRECT_SALES_CHECK",
            purchase_limit="UNRESOLVED_CURRENT_LIMIT_NOT_RECHECKED",
            inherited_direct_sales_classification=inherited,
            inherited_purchase_status=json.dumps(cards[code]["inherited_subscription_status"],ensure_ascii=False) if v or delta else "NOT_PREVIOUSLY_CHECKED",
            inherited_purchase_limit=json.dumps(cards[code]["inherited_limits"],ensure_ascii=False) if v or delta else "NOT_PREVIOUSLY_CHECKED",
            inherited_status_as_of=curr.get("current_check_cutoff", "UNRESOLVED"),
            nav_source_status=LIVE if code in nav_contracts else CANDIDATE if (code in morgan_rows and domain == "www.cifm.com") or nav_products else UNRESOLVED,
            existing_exact_nav_contract="TRUE" if code in nav_contracts else "FALSE",
            share_vector_status="UNRESOLVED",
            share_vector_scope="KNOWN_LEGALLY_REPORTED_SHARE_UNION; COMPLETE_CURRENT_CLASS_CHANGE_HISTORY_NOT_PROVEN",
            exact_name_status="EXPLICIT_OFFICIAL_LABEL" if official_name else "UNRESOLVED_EXACT_SHARE_NAME",
            identity_evidence_ref=f"{BIND}.json#/parents/{parent}",
            share_evidence_ref=seed["identity_evidence"] + "; " + bindref,
            target_evidence_ref=f"{BIND}.json#/parents/{parent}/target_path",
            direct_sales_evidence_ref=(vref + "/seven_prerequisites/prior_mainland_individual_manager_own_direct") if vref else "UNRESOLVED",
            official_share_name_evidence_ref=name_ref,
            class_currency_rule="Preserve explicit legal fact; unlettered USD labels and unresolved currency forms are not mapped to A/C. Report accounting currency is not used as share currency.",
        ))
    matrix = []
    gaps = []
    for share in manifest:
        code, parent = share["share_code"], share["parent_primary_code"]
        card, e = cards[code], extracted[parent]
        raw = card["raw_provenance"]
        products, legal = card["product_candidates"], card["legal_document_candidates"]
        primary_product = products[0] if products else None
        nav_product = card["nav_product_candidates"][0] if card["nav_product_candidates"] else None
        retained_product = next((r for r in products if r["local_bytes_verified"]), None)
        retained_legal = next((r for r in legal if r["local_bytes_verified"]), None)
        binding = dict(parent_primary_code=parent, share_code=code, share_class=share["share_class"], currency=share["currency"], currency_form=share["currency_form"])
        bref = f"{BIND}.json#/shares/{code}"
        vref = card["v10_ref"]
        for field in GROUPS:
            url, fmt, locator, fallback, role, state = "", "UNRESOLVED", "UNRESOLVED", "", "PRIMARY", UNRESOLVED
            field_value, time_semantics = "UNRESOLVED", "Explicit source effective/report/business date; fetched_at is not business_date"
            evidence = bref
            missing = []
            if field in ("LEGAL_IDENTITY", "TARGET_INDEX", "TARGET_ETF_RELATION", "FUND_SCALE", "PORTFOLIO_HOLDINGS"):
                url, fmt, state = e["source_url"], "text/html; EID_XBRL_RENDERED_OFFICIAL_PERIODIC_REPORT", FIXED
                fallback = "Manager official same-fund legal document/report; exact current URL not fixed unless present in bindings"
                locator = e["locator"] if field == "LEGAL_IDENTITY" else "Own product investment objective/strategy and accepted code-resolved target path; exclude performance-benchmark-only inference" if field in ("TARGET_INDEX","TARGET_ETF_RELATION") else "Own report exact parent section; report_period=2026_INTERIM, as_of_date=2026-06-30; parent portfolio assets, not real-time or automatic per-currency share scale"
                evidence = f"{BIND}.json#/parents/{parent}"
                if field == "LEGAL_IDENTITY":
                    field_value = dict(legal_name=e["parent_name"], primary_code=parent, manager=e["manager"])
                elif field == "TARGET_INDEX":
                    field_value = share["target_index"]
                elif field == "TARGET_ETF_RELATION":
                    field_value = dict(target_etf_code=share["target_etf_code"], product_form=share["product_form"])
                    if not share["target_etf_code"]:
                        state, url, fmt, locator, role = NA, "", "", "No single target ETF legally specified for direct-index/wrapper product; no ETF sibling manufactured", "NOT_APPLICABLE_SINGLE_TARGET_ETF"
                else:
                    time_semantics = "Parent-fund periodic report: report_period=2026_INTERIM; as_of_date=2026-06-30; new report releases must carry their own period/date; historical report is never real-time"
                    anchors = e["scale_anchors"] if field == "FUND_SCALE" else e["holding_anchors"]
                    locator += "; observed anchors: " + ", ".join("a[name=" + a + "]" for a in anchors)
                if state != NA:
                    missing.append("Latest legal/report version discovery and recurring refresh adapter not validated; retained dated report establishes channel role, not latest-version completeness")
            elif field == "SHARE_CLASS_CURRENCY":
                role = "PRIMARY_OFFICIAL_MANAGER_LEGAL_DOCUMENT; EID_CROSS_CHECK"
                if code in nav_contracts:
                    proof = nav_contracts[code]["metadata"]["field_provenance"]["fund_type"][0]
                    url, fmt, locator, state = proof["source_target"], "OFFICIAL_MANAGER_PRODUCT_SUMMARY_PDF", proof["locator"], FIXED
                    evidence = "backend/pam/market/data/source01-v1.json#code=" + code + "; " + bref
                elif retained_legal and vref:
                    url, fmt, locator, state = retained_legal["url"], "OFFICIAL_LEGAL_DOCUMENT_CANDIDATE", "Retained exact-share legal proofs in " + vref + "/seven_prerequisites/share_class and /currency; select precise same-document page before adapter admission", CANDIDATE
                fallback = e["source_url"] + "; exact accepted share row: " + card["seed_ref"]
                field_value = {k:share[k] for k in ("share_class","currency","currency_form")}
                missing.append("Manager-primary legal document/code/class/currency locator and complete effective/terminated share history require validation; retained values are inherited legal facts")
            elif field in ("DIRECT_SALES_ELIGIBILITY", "PURCHASE_STATUS", "PURCHASE_LIMIT"):
                role = "PRIMARY_ONLY_OFFICIAL_MANAGER_OWN_DIRECT" if field == "DIRECT_SALES_ELIGIBILITY" else "PRIMARY_MANAGER_CURRENT_PRODUCT_STATUS; FALLBACK_FORMAL_MANAGER_NOTICE"
                if primary_product:
                    url, fmt, locator, state = primary_product["url"], "PUBLIC_MANAGER_PAGE_OR_STRUCTURED_RESPONSE", "Select exact code object/row and its own-direct channel, investor/currency restriction, effective date and status; bind v10 exact proof, never rely on generic sales links", CANDIDATE
                    prior = card["prior_own_direct_proof"]
                    if retained_product and prior.get("value") is True and share["inherited_direct_sales_classification"] in ("CURRENTLY_AVAILABLE","TEMPORARY_CURRENT_EXCLUSION"):
                        state, url = FIXED, retained_product["url"]
                    if card["accepted_current_delta"]:
                        locator = card["accepted_current_delta"]["locator"] + "; BROWSER_RENDERED_DOM_NOT_HTTP_RAW; historical exact own-direct grant independently retained in v10; snapshot only"
                        fmt = "BROWSER_RENDERED_DOM_AND_SERIALIZED_ROW; NOT_HTTP_RAW"
                    if code in ("000834","008971") and state == FIXED:
                        locator = "li[data-value-fund_code='000834'] p.p1 literal A/C各限额100元，支持日定投; v10 exact A000834/C008971 legal mapping and own-direct notice provide applicability; retained snapshot only"
                    if code == "006480":
                        # Valid BaseInfo proves code and suspended product state, but
                        # does not supply an exact own-direct limit contract. Keep all
                        # three source-role contracts candidate pending field validation.
                        state = CANDIDATE
                        locator = "JSON data object FUNDCODE=006480; FUNDSTATUS=暂停申购; prior exact own-direct proof retained separately. No purchase amount or recurring direct-channel contract inferred."
                        missing.append("Rejected retained fund-person-limit response is ERROR=查无信息; valid same-code BaseInfo is a candidate, not a fixed own-direct/limit contract")
                fallback = "Manager formal suspension/resumption/limit announcement in binding card; a general notice alone is not own-direct eligibility proof" if field != "DIRECT_SALES_ELIGIBILITY" else "NONE_OUTSIDE_MANAGER_OWN_DIRECT; dated own-direct legal grant must be cross-checked with current own-direct status"
                field_value = dict(current="UNRESOLVED_NOT_RECHECKED", inherited=share["inherited_direct_sales_classification"], inherited_status_as_of=share["inherited_status_as_of"], inherited_status=card["inherited_subscription_status"], inherited_limit=card["inherited_limits"])
                time_semantics = "Current value not asserted; retain original inherited_status_as_of and effective_date separately; no inference from missing restriction notice"
                if card["accepted_current_delta"]:
                    time_semantics += "; inherited capture=" + card["accepted_current_delta"]["current_evidence_capture_utc"] + "; effective=" + card["accepted_current_delta"]["limit_applies_from"]
                evidence = bref + "; " + vref
                missing += ["No fresh exact-share current own-direct eligibility/purchase/limit check this Work Unit", "Recurring exact-source parser, notice precedence and fail-safe validation remain outstanding"]
            elif field in ("UNIT_NAV", "CUMULATIVE_NAV"):
                role = "PRIMARY_EXACT_SHARE_OFFICIAL_MANAGER_NAV"
                fallback = "Custodian or CSRC EID official disclosure for same share/class/currency AND same NAV date only; no automatic date substitution"
                locator = "Exact share_code/share_class/currency, explicit nav_date; UNIT_NAV separate from CUMULATIVE_NAV; no ETF price/estimated NAV"
                if code in nav_contracts:
                    contract = nav_contracts[code]
                    url, state, fmt = contract["source_url"], LIVE, "BIFF8 (.xls bytes)" if code == "016452" else "text/xml"
                    locator = contract["metadata"]["nav_field_locator"] + "; SOURCE01-WU013-v1 exact identity binding; XML values are attributes @FundCode/@FundDate/@NetValue/@TotalNetValue; BIFF8 UNIT_NAV=份额净值, CUMULATIVE_NAV=份额累计净值"
                    evidence = "backend/pam/market/data/source01-v1.json#code=" + code + "; FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json"
                    field_value = "Live body structure checked; no production observation inserted"
                    missing.append("SOURCE01 calendar remains NOT_ADMITTED; per-fund deadline map/current revision chain still required for freshness")
                elif share["manager_domain"] == "www.cifm.com" and code in morgan_rows:
                    url, state, fmt = morgan_record["url"], CANDIDATE, "text/xml"
                    locator = "Fund[@FundCode='" + code + "']/@FundDate/@FundName/@NetValue/@TotalNetValue; multiple dated nodes per code: validate duplicates/revisions, choose business date explicitly"
                    field_value = morgan_rows[code]
                    evidence = bref + "; FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json#MORGAN_EXISTING_NAV_XML"
                    missing.append("Public shared XML candidate observed for exact code; no new exact identity/parser/refresh/fail-safe admission for this share")
                elif nav_product:
                    url, state, fmt = nav_product["url"], CANDIDATE, "PUBLIC_MANAGER_PRODUCT_PAGE_CANDIDATE"
                    missing.append("Candidate product page not yet validated as recurring exact-share UNIT_NAV/CUMULATIVE_NAV source with explicit business date")
                else:
                    missing.append("No exact-share official manager NAV endpoint/page fixed from accepted evidence; manager domain/report cannot substitute")
                time_semantics = "nav_date is valuation date from source; share currency amount per share. Fetched timestamp/publication timestamp/US close/ETF price are not nav_date"
            elif field == "NAV_DISCLOSURE_RULE":
                role = "PRIMARY_FUND_CONTRACT_PROSPECTUS_SUMMARY"
                if code in nav_contracts:
                    contract = nav_contracts[code]
                    rule = contract["metadata"]["disclosure_cycle"]
                    legal_url = rule.get("contract_source_url") or next((r["url"] for r in legal if r.get("sha256") == rule.get("prospectus_sha256")), "")
                    if legal_url:
                        url, state, fmt = legal_url, FIXED, "OFFICIAL_LEGAL_PDF"
                    field_value = dict(selected_legal_disclosure_rule=rule, valuation_day_definition=rule.get("workday", "See selected contract definitions; no calendar admitted"), publication_cycle=rule["rule"], QDII_lag_rule=rule["rule"], calendar_dependency="PER_FUND_REVIEWED_CALENDAR_NOT_ADMITTED")
                    locator = "SOURCE01 selected legal rule and its own page locator; preserve workday vs valuation-day and half/year-end exceptions"
                    evidence = "backend/pam/market/data/source01-v1.json#code=" + code + "; " + bref
                elif retained_legal:
                    url, state, fmt = retained_legal["url"], CANDIDATE, "OFFICIAL_LEGAL_DOCUMENT_CANDIDATE"
                    locator = "Locate own valuation-day definition, publication cycle, QDII lag, holiday/exception clause; not yet extracted"
                fallback = e["source_url"] + "; EID legal catalog for exact fund, latest version discovery unresolved"
                missing.append("Fund-specific complete current legal revision chain and valuation/calendar deadlines not validated; no uniform QDII T+1/T+2 assumption")
            elif field in ("SUBSCRIPTION_FEE", "PURCHASE_FEE", "REDEMPTION_FEE", "SALES_SERVICE_FEE"):
                role = "PRIMARY_MANAGER_CURRENT_SUMMARY_PROSPECTUS; OWN_DIRECT_DISCOUNT_SEPARATE"
                if retained_legal:
                    url, fmt, state = retained_legal["url"], "OFFICIAL_MANAGER_DOCUMENT_CANDIDATE", CANDIDATE
                    locator = "Validate exact legal document type and version first; then exact share fee table/brackets, holding-period conditions, fee_effective_date and fee_basis; no rate extracted here"
                fallback = "Manager latest official product summary/prospectus; current own-direct fee offer page only if actual discount needed"
                missing.append("Precise current summary/prospectus fee section and effective version not fixed; retained manager PDF may be a notice rather than fee document, so candidate only")
                time_semantics = "fee_effective_date/document version plus class/channel/bracket/holding-period basis; not third-party distributor discount"
            elif field == "INDEX_REFERENCE":
                role = "PRIMARY_INDEX_OWNER_T2_REFERENCE_ONLY"
                sp = share["target_index"] == "SP500"
                rec = live_records["SP500_REFERENCE" if sp else "NASDAQ100_REFERENCE"]
                url, fmt = rec["url"], "text/html"
                locator = "S&P 500 own index identity; explicitly select Price Return vs Total Return vs Net Total Return before ingesting any value" if sp else "Nasdaq-100 identity NDX; own NDX panel, never Nasdaq Composite; select explicit index date/return variant"
                state = CANDIDATE
                field_value = dict(index_identifier="SP500" if sp else "NDX", reference_role="T2_INDEX_REFERENCE_ONLY", return_variant="UNRESOLVED_MUST_BIND_BEFORE_VALUE_USE")
                evidence = "FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json#" + rec["role"]
                missing.append("S&P direct transport returned 403; official web-tool page readable but deterministic date/return-variant value locator and recurring access not validated" if sp else "NDX official page identity/access verified, dated price-series locator/variant and adapter not validated; no login or licensing inferred")
                time_semantics = "Official US index business date and explicit return variant; retain America/New_York close semantics; do not replace index with NAV/ETF price"
            elif field == "FX_REFERENCE":
                role = "PRIMARY_CFETS_RMB_CENTRAL_PARITY; FALLBACK_PBOC_SAME_BASIS"
                if share["currency"] == "CNY":
                    state, fmt, locator, role = NA, "", "CNY-denominated NAV to CNY aggregation requires no FX; foreign assets in a CNY fund do not create a USD-share conversion requirement", "NOT_APPLICABLE_CNY_SHARE"
                    field_value = "NOT_APPLICABLE"
                else:
                    url, fmt, state = live_records["FX_REFERENCE"]["url"], "text/html; dynamic data locator not fixed", CANDIDATE
                    locator = "Official RMB central parity; bind currency_pair=USD/CNY, rate_type=CENTRAL_PARITY, quote unit and as_of_date before valuation"
                    field_value = dict(currency_pair="USD/CNY", rate_type="CFETS_RMB_CENTRAL_PARITY", use_condition="ONLY_ACTUAL_NON_CNY_VALUATION_OR_AGGREGATION", default_rate="FORBIDDEN")
                    fallback = "PBOC same-date/same-basis official disclosure; exact fallback URL not fixed, unresolved"
                    evidence = "FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json#FX_REFERENCE"
                    missing.append("CFETS official direction/page verified; dated machine-readable pair/quote-unit parser and exact PBOC fallback not validated")
                time_semantics = "Actual valuation context only; choose rate date no later than applicable NAV/valuation date, retain date vector; central parity not executable exchange price"
            params = {**binding, "literal_url_query":parse_qs(urlsplit(url).query, keep_blank_values=True) if url else {}}
            if state == NA:
                missing = []
            if not url and state != NA:
                state = UNRESOLVED
            fallback_state = NA if state == NA or field == "DIRECT_SALES_ELIGIBILITY" else UNRESOLVED
            if field == "SHARE_CLASS_CURRENCY":
                fallback_state = FIXED if code in e["share_names"] else CANDIDATE
            if fallback_state == UNRESOLVED:
                missing.append("Exact fallback same-field source/locator not fixed; generic official fallback responsibility is recorded separately from an executable source contract")
            row = dict(parent_code=parent, share_code=code, manager=share["manager_name"], field_group=field,
                source_role=role, source_priority="PRIMARY" if state != NA else "NOT_APPLICABLE",
                source_host=urlsplit(url).hostname or "", source_url_or_endpoint=url, http_method="GET" if url else "",
                identity_parameters=params, response_format=fmt, parser_or_locator=locator,
                business_date_semantics=time_semantics, refresh_cadence=CADENCE[field],
                freshness_rule="CADENCE_IS_NOT_FRESHNESS: " + ("Requires reviewed per-fund valuation/publication deadline calendar; retain last dated official NAV as stale/unknown if unproved" if field in ("UNIT_NAV","CUMULATIVE_NAV","NAV_DISCLOSURE_RULE") else "Check exact source effective/business/report date, current applicable revision and conflicting notices; successful fetch does not establish freshness"),
                fallback_source=fallback, terms_review_status="EXISTING_SOURCE01_BOUNDED_PRIVATE_USE_TERMS_ONLY" if code in nav_contracts and field in ("UNIT_NAV","CUMULATIVE_NAV") else "RECURRING_USE_AND_AUTOMATION_TERMS_NOT_REVIEWED_OR_ADMITTED",
                fallback_validation_status=fallback_state,
                http_method_basis="CANDIDATE_GET_CONFIGURATION; inherited HTTP method not revalidated" if any(t in url for t in ("/api/","/apistore/",".html.js")) else "LIVE_CAPTURE_GET" if state == LIVE else "LITERAL_PUBLIC_PAGE_GET_CANDIDATE_OR_INHERITED_CONTRACT; no execution admission inferred",
                access_status="LIVE_200_STRUCTURE_CHECKED" if state == LIVE else "NOT_APPLICABLE" if state == NA else "NOT_LIVE_RECHECKED_THIS_WORK_UNIT" if state == FIXED else "HTTP_403_DIRECT_NO_BYPASS" if field == "INDEX_REFERENCE" and share["target_index"] == "SP500" else "CANDIDATE_OR_UNRESOLVED",
                validation_status=state, evidence_ref=evidence, field_value_or_scope=field_value,
                adapter_contract_status="EXISTING_SOURCE01_EXACT_CONTRACT" if code in nav_contracts and field in ("UNIT_NAV","CUMULATIVE_NAV") else "NOT_APPLICABLE" if state == NA else "NOT_ADMITTED_BY_THIS_WORK_UNIT",
                notes="Channel fixation status is separate from production admission and current value. Share identity cannot be inferred from a sibling. " + " | ".join(missing))
            matrix.append(row)
            for requirement in missing:
                gaps.append(dict(share_code=code, field_group=field, missing_requirement=requirement,
                    candidate_source=url or "Manager official exact-share product/legal source not yet located",
                    reason_not_fixed="FIXED_HISTORICAL_CHANNEL_WITH_DOWNSTREAM_GAP" if state in (FIXED,LIVE) else state,
                    next_validation_needed="Exact identity/field/date extraction; applicable official document/version; bounded refresh/error/conflict/fail-safe review; independent validation before any production admission"))
        gaps.append(dict(share_code=code, field_group="SHARE_VECTOR_COMPLETENESS", missing_requirement="Complete current effective/terminated exact OTC share vector for parent " + parent,
            candidate_source="Manager official share-change legal notices with CSRC EID cross-check",
            reason_not_fixed="Accepted known78 union is not a complete current share-history export; omitted/zero-balance currency shares are retained, not deleted",
            next_validation_needed="Audit all effective additions, conversions, currency-form changes and terminations through explicit as-of date; do not invent unobserved siblings"))
        if not share["official_share_name"]:
            gaps.append(dict(share_code=code, field_group="EXACT_SHARE_NAME", missing_requirement="Exact official share label not yet transcribed for this known legal code", candidate_source="Manager exact-share legal summary/notice; EID own-share note", reason_not_fixed="Parent legal name not copied into share name and no synthetic class/currency suffix", next_validation_needed="Transcribe exact official label and bind code and page/locator"))
        if "UNRESOLVED" in share["currency_form"] or "UNLABELLED" in share["share_class"]:
            gaps.append(dict(share_code=code, field_group="SHARE_CLASS_CURRENCY", missing_requirement="Resolve retained class/currency-form ambiguity", candidate_source="Manager exact-share legal document", reason_not_fixed="Inherited uncertainty preserved verbatim", next_validation_needed="Exact code/class/currency-form mapping; no A/C inference from currency label"))
    stats = {}
    for field in GROUPS:
        counts = Counter(r["validation_status"] for r in matrix if r["field_group"] == field)
        stats[field] = dict(FIXED=counts[FIXED]+counts[LIVE], CANDIDATE=counts[CANDIDATE], UNRESOLVED=counts[UNRESOLVED], NOT_APPLICABLE=counts[NA], detailed=dict(counts))
        assert sum(stats[field][k] for k in ("FIXED","CANDIDATE","UNRESOLVED","NOT_APPLICABLE")) == 78
    family = []
    for manager in sorted(DOMAINS):
        relevant = [r for r in matrix if r["manager"] == manager]
        def sources(fields):
            return sorted({r["source_url_or_endpoint"] for r in relevant if r["field_group"] in fields and r["source_url_or_endpoint"]})
        family.append(dict(manager_name=manager, official_domain=DOMAINS[manager],
            parent_codes=sorted({r["parent_code"] for r in relevant}), share_codes=sorted({r["share_code"] for r in relevant}),
            legal_document_source_family=dict(primary="CSRC EID exact legal disclosures", fallback_manager_urls=sources(["SHARE_CLASS_CURRENCY","NAV_DISCLOSURE_RULE"])),
            direct_sales_status_source_family=sources(["DIRECT_SALES_ELIGIBILITY","PURCHASE_STATUS","PURCHASE_LIMIT"]),
            nav_source_family=sources(["UNIT_NAV"]), fee_source_family=sources(["PURCHASE_FEE"]),
            missing_family_policy="Empty URL list means UNRESOLVED_SOURCE_CHANNEL, not manager homepage substituted for an exact channel",
            identity_binding="Only enumerated exact shares and literal URL/parameters; shared family does not permit caller-chosen URL/code", production_admission="NOT_GRANTED"))
    summary = dict(target_parent_funds=23, sp500_parent_otc=6, nasdaq100_parent_otc=17,
        exact_otc_shares_known=78, exact_otc_shares_complete_count=None, share_vector_status="UNRESOLVED",
        complete_current_share_vectors_proven=0, unique_managers=len(family),
        share_vector_limitation="Final parent target universe is closed (23). The accepted known78 union does not prove exhaustive effective additions/conversions/currency forms/terminations through 2026-10-17; complete current share count remains unknown. Historical seed limitation is preserved separately in bindings, not reused as a current parent-universe blocker.",
        existing_source01_exact_nav_contracts=6, target_shares_already_covered_by_source01=3,
        existing_target_nav_codes=sorted(set(nav_contracts) & {s['share_code'] for s in manifest}),
        target_shares_missing_nav_contract=75, missing_contract_denominator="KNOWN_78_ONLY; additional shares possible while vector is unresolved",
        field_group_counts=stats, matrix_rows=len(matrix), gap_rows=len(gaps),
        shares_with_fixed_nav_channel=stats["UNIT_NAV"]["FIXED"], shares_without_fixed_nav_channel=78-stats["UNIT_NAV"]["FIXED"],
        shares_with_fixed_direct_sales_channel=stats["DIRECT_SALES_ELIGIBILITY"]["FIXED"], shares_without_fixed_direct_sales_channel=78-stats["DIRECT_SALES_ELIGIBILITY"]["FIXED"],
        shares_with_fixed_limit_status_channel=sum(all(any(r['share_code']==s['share_code'] and r['field_group']==f and r['validation_status'] in (FIXED,LIVE) for r in matrix) for f in ('PURCHASE_LIMIT','PURCHASE_STATUS')) for s in manifest),
        source02_status="NOT_PASS", work_scope="CHANNEL_CONTRACT_CANDIDATES_WITH_EXPLICIT_GAPS; NOT_PRODUCTION_SOURCE_ADMISSION",
        SP500_index_reference_fixed=False, NASDAQ100_index_reference_fixed=False, FX_reference_channel_fixed_if_needed=False,
        index_fx_note="Official source owner/pages fixed as candidates; dated return-variant/pair/quote-unit adapters not validated. No substitution by NAV/ETF price/Composite.",
        network_requests=dict(direct_http_requests=network["transport_requests"], official_web_tool_operations=network["web_tool_operations"], underlying_web_http_requests="NOT_EXPOSED"),
        third_party_sources_used=0, financial_login_used=False, scheduler_implemented=False,
        push="NOT_PERFORMED", merge="NOT_PERFORMED", phase_a_review="PASS",
        blockers=["Complete current exact-share vector remains unresolved", "Current exact-share own-direct status/limits not refreshed", "75 known shares lack admitted exact SOURCE01 NAV contract", "Recurring access/terms/adapter/refresh/fail-safe validation remains open"],
        next_action="RETURN_TO_OWNER_FOR_SOURCE_CHANNEL_REVIEW_AND_IMPLEMENTATION_DECISION")
    summary["shares_without_fixed_limit_status_channel"] = 78 - summary["shares_with_fixed_limit_status_channel"]
    writecsv(M + ".csv", manifest)
    dump(M + ".json", dict(summary=summary, records=manifest))
    writecsv(MATRIX + ".csv", matrix)
    dump(MATRIX + ".json", dict(summary=summary, records=matrix, source_role_policy={
        "legal_identity_target_relation":"CSRC EID primary; manager official contract/prospectus/summary fallback; benchmark is not tracking identity",
        "share_class_currency":"Manager official legal document primary; EID cross-check; exact class/currency/form binding",
        "direct_sales":"Manager own official direct channel only; no bank/broker/Alipay/third-party links as proof",
        "purchase_status_limit":"Manager current status/limit page primary, formal notice fallback; positive limit remains eligible, full suspension temporarily excluded while target identity retained",
        "unit_nav":"Exact-share manager official UNIT_NAV primary; same-share same-date custodian/EID fallback; cumulative NAV independent",
        "nav_disclosure":"Per-fund legal rule, never uniform QDII T+n; cadence != freshness rule",
        "fees":"Manager current summary/prospectus; direct discount page separate; no distributor rates",
        "scale_holdings":"Manager or EID official periodic report, report period/as-of date mandatory, never real-time",
        "index":"S&P DJI S&P500 / Nasdaq NDX official owner pages; explicit return variant; T2 reference only",
        "fx":"CFETS/ChinaMoney central parity only when actual non-CNY valuation needed; PBOC same basis fallback; no default 1",
    }))
    writecsv(GAPS + ".csv", gaps)
    dump(BIND + ".json", dict(parents=extracted, shares=cards, known_share_scope=seeds_package["share_scope"],
        input_sha256={p:sha(D/p) for p in ["FUND-TARGET-CLOSURE-20261016-share-current-seeds.json", "FUND-TARGET-CLOSURE-20261016-relation-graph.json", "FUND-EID-WAVE3-20261016-control-relations.json", "SOURCE02-direct-sales-assessment-20261014-v10.json", "FUND-FINAL-UNIVERSE-20260630-R2.csv"]},
        source01_sha256=sha(ROOT/"backend/pam/market/data/source01-v1.json"),
        accepted_later_current_evidence=dict(package_path=str(south_path),package_sha256=sha(south_path),browser_record=browser_record)))
    dump(P + "-MANAGER-FAMILIES-" + DATE + ".json", family)
    writecsv(P + "-MANAGER-FAMILIES-" + DATE + ".csv", family)
    dump(P + "-SUMMARY-" + DATE + ".json", summary)
    api_records = {}
    for share in manifest:
        code = share["share_code"]
        for record in cards[code]["raw_provenance"]:
            url = record["url"]
            if not any(t in url for t in ("/api/", "/apistore/", ".xml", ".html.js")):
                continue
            parsed = urlsplit(url)
            key = parsed.hostname + parsed.path
            item = api_records.setdefault(key, dict(method="GET_CANDIDATE_VERIFY_ORIGINAL_REQUEST_METHOD_BEFORE_ADMISSION",
                host=parsed.hostname, path_pattern=parsed.path, observed_literal_urls=[], exact_share_allowlist=[],
                required_parameters={}, content_type="NOT_RETAINED_IN_V10_RAW_PROVENANCE; no MIME invented",
                response_shape=[], evidence_refs=[], validation_status=CANDIDATE,
                rate_behavior="Inherited captures only; provider rate limits not established; no concurrency/load probe or retry inference",
                runtime_admission="NOT_GRANTED; caller cannot choose arbitrary URL/share"))
            if url not in item["observed_literal_urls"]:
                item["observed_literal_urls"].append(url)
            query = parse_qs(parsed.query,keep_blank_values=True)
            exact_query = any(code in vals for key,vals in query.items() if key.lower() in ("fundcode", "fund_code", "code"))
            exact_static = not query and ".html.js" in url
            if (exact_query or exact_static) and code not in item["exact_share_allowlist"]:
                item["exact_share_allowlist"].append(code)
            for key,values in query.items():
                item["required_parameters"].setdefault(key, [])
                item["required_parameters"][key] = sorted(set(item["required_parameters"][key]) | set(values))
            if record["local_bytes_verified"]:
                shape = response_shape(Path(record["path"]).read_bytes())
                if shape not in item["response_shape"]:
                    item["response_shape"].append(shape)
            item["evidence_refs"].append(dict(share_code=code, source=record, binding_role="EXACT_QUERY_OR_STATIC_CODE_OBJECT_CANDIDATE" if exact_query or exact_static else "PARENT_OR_SIBLING_CONTEXT_ONLY_NOT_EXACT_REQUEST_BINDING"))
    for role in ("SOUTH_016452_EXISTING_NAV", "MORGAN_EXISTING_NAV_XML"):
        record = live_records[role]
        parsed = urlsplit(record["url"])
        codes = ["016452"] if role.startswith("SOUTH") else sorted({s["share_code"] for s in manifest if s["manager_domain"] == "www.cifm.com"})
        api_records[parsed.hostname+parsed.path] = dict(method="GET", host=parsed.hostname, path_pattern=parsed.path,
            observed_literal_urls=[record["url"]], exact_share_allowlist=codes,
            required_parameters=dict(fundCode="016452",startDate="",endDate="") if role.startswith("SOUTH") else {"FundCode":"Exact code selector inside XML, not a request URL parameter"},
            content_type=record["content_type"], response_shape=dict(format="BIFF8", sheet=0, columns=["截止时间","份额净值(元)","份额累计净值(元)","日涨跌幅(%)"]) if role.startswith("SOUTH") else dict(format="XML", root="Root", elements="Fund", attributes=["FundCode","FundDate","FundName","NetValue","TotalNetValue","FundState"], multiplicity="Multiple dated Fund nodes per exact code"),
            evidence_refs=[record], validation_status="EXISTING_SOURCE01_ONLY_FOR_016452_019172_017641; OTHER_EXACT_SHARES_CANDIDATE",
            rate_behavior="One new stateless GET for each family; no observed 429; provider limit UNKNOWN; existing local SOURCE01 min interval 5s south/30s morgan is local contract policy, not provider license",
            runtime_admission="Only existing three exact SOURCE01 target contracts; shared family does not extend allowlist")
    dump(P + "-API-CANDIDATES-" + DATE + ".json", list(api_records.values()))
    description = """# Official source channel contract candidates

本轮是官方渠道职责和候选合同冻结，不是生产准入。Phase A独立审查PASS之后才开始本阶段。SOURCE-02保持NOT_PASS；没有修改runtime、source registry、adapter、scheduler或既有6个SOURCE-01合同。

## 份额与日期边界

最终23个父基金（SP500 6 / Nasdaq100 17）与R2完全一致。已接受证据的已知78个精确场外代码全部保留，跨17个管理人；完整当前份额数未知，所有父基金SHARE_VECTOR_STATUS=UNRESOLVED。报告表缺少的美元/零余额份额不能删除。无新增猜测份额，未把上市ETF制造为A/C sibling。

精确份额名称仅抄录官方同列代码/简称、经理官网精确代码title/结构化产品名或摩根公开XML的FundName；尚无精确label者留空并入gaps。继承的USD_SPOT标准化为currency=USD，但currency_form仍原样保留，不能借此擅自解决原有不确定性；无字母美元类别保留原标签。class/currency的事实来源与Manager-primary渠道是否固定是两回事。

当前直销资格、申购状态和限额没有在本轮重新检查，current字段统一UNRESOLVED；既有正面/暂停/不合资格等事实单列原时点和引用。旧状态不能用于宣称2026-10-17可申购。FIXED_WITH_EXISTING_EVIDENCE_NOT_LIVE_RECHECKED只表示既有精确渠道证据保留，不等于当日可买或生产准入。

已接受的南方2026-10-15公开状态表按016452/016453/021000分别继承开放申购及10/10/200 CNY历史限额，生效日分别为2026-07-09/07-09/07-21；原始浏览器tool records哈希与精确行一起绑定，明确是DOM/序列化记录而非HTTP raw。不会复用更早I1000或A/C50限额。006480的“查无信息”响应与南方无精确身份的空动态模板保留为拒绝记录，不能固定来源；006480同代码有效BaseInfo仅列候选。

## 固定来源职责

EID负责法律身份、目标指数和ETF法律关系；Manager法律文件为fallback。精确class/currency以Manager官方法律文件为primary、EID交叉检查。官方直销资格仅可来自Manager自身直销；当前状态/限额由Manager当前页主责、正式公告fallback。正限额不排除；完全暂停暂时退出当前直销池但不删除目标身份。

UNIT_NAV逐份额代码/class/currency/nav_date绑定，累计净值独立。来源合同仅继承016452、019172、017641三个目标合同；其余75个已知份额均没有既有精确NAV合同。共享XML即使含同代码，也只列候选，不扩展运行时allowlist。所有来源禁止caller任意URL或任意code。

NAV cadence按每基金自身法律周期；freshness还必须匹配基金自己的估值日/工作日/开放日、境内外日历和法律例外。继承SOURCE-01三只规则保持差异（包括摩根标普500半年/年末估值日），不统一硬编码T+1/T+2。日历仍未准入。

费率使用Manager当前概要/招募；当前直销优惠单独证明。规模/持仓使用带report_period/as_of_date的官方定期报告，不冒充实时。EID report源是已存的2026中期报告，最新版本发现/定期更新能力另列缺口。

[S&P DJI S&P500官方页](https://www.spglobal.com/spdji/en/indices/equity/sp-500/)与[Nasdaq NDX官方页](https://indexes.nasdaq.com/Index/Overview/NDX)仅作T2指数参考，分别强制区分Price/Total/Net Total Return和NDX/Composite。本轮Nasdaq页面可直连，S&P直接HTTP403；未绕过。两者日期/return variant数值adapter尚未验证，均为候选。

[中国货币网官方人民币汇率中间价](https://www.chinamoney.com.cn/chinese/bkccpr/)仅在实际非CNY估值/汇总需要时使用；人民币份额不因底层外币资产而自动加FX。USD/CNY、CENTRAL_PARITY、报价单位和日期须精确绑定，不默认为1。CFETS页面说明可读，但数据locator和PBOC同口径fallback精确URL未固定。

## 验证与缺口

6次串行直接HTTP请求记录与body哈希见network.json；3次web open与3次find仅访问上述3个官方URL，底层HTTP/缓存次数不可见，未伪造精确总数。无第三方来源、账户登录、OTP、账户Cookie/token、CAPTCHA绕过、私有App或付费数据。请求工具不跟随redirect、不重试；无provider rate limit结论。

已识别的公开API/XML/结构化JS见API-CANDIDATES.json，逐family记录method/host/path/parameters/content type/response shape/rate behavior。旧证据未保留HTTP方法/MIME者明确未知、待验证；不根据URL补造。所有候选均无新生产准入。

每个share×field_group都明确状态。FIXED、CANDIDATE、UNRESOLVED和NOT_APPLICABLE分别统计；固定历史渠道仍可能带下游refresh/最新版本等gap。gaps逐项列出，不以一个PASS词替代字段状态。完整性、当前资格、法律版本、费率locator、指数/FX数值parser、adapter/refresh/fail-safe、recurring-use条款和独立准入仍未齐备。

以下数字均以已知78份额为分母，不能当作完整当前份额全集。

"""
    lines = ["| field_group | FIXED | CANDIDATE | UNRESOLVED | N/A |", "| --- | ---: | ---: | ---: | ---: |"]
    for field, count in stats.items():
        lines.append("| " + field + " | " + " | ".join(str(count[k]) for k in ("FIXED","CANDIDATE","UNRESOLVED","NOT_APPLICABLE")) + " |")
    (D / (MATRIX + ".md")).write_text(description + "\n".join(lines) + "\n\n完整机器统计见同名JSON及SUMMARY。Manager source families与逐份额bindings分别提供所有实际观察URL、原始证据路径/hash/locator；未定位的source family显式留空。\n", encoding="utf-8", newline="\n")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("field_group_counts","share_vector_limitation")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
