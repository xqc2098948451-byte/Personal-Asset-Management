"""Offline, append-only research: own-code exchange-only product exclusion."""
import argparse
import collections
import csv
import hashlib
import html
from html.parser import HTMLParser
import io
import json
import pathlib
import re
import subprocess

MAIN = "a949d88ca81d8994a033aa795a80c85876ac7181"
PARENT = "88548124074e036e3425358dd45603a180aa5486"
P4 = "FUND-EXCLUSION-WAVE4-ACTIVE-NONINDEX-20261016"
PREFIX = "FUND-EXCLUSION-WAVE5-EXCHANGE-ONLY-20261016"
DOCS = "docs/work-units/"
BRANCH = "fund-exclusion-wave5-exchange-only-20261016"
CUTOFF = "2026-06-30"
ROOT = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
EXCHANGE, OTC, DUAL, UNKNOWN = ("PROVEN_EXCHANGE_ONLY", "PROVEN_OTC_ACCESSIBLE", "PROVEN_DUAL_CHANNEL", "CHANNEL_STILL_UNKNOWN")
STATES = (EXCHANGE, OTC, DUAL, UNKNOWN)
REASONS = ("PROVEN_OTC_ACCESSIBLE", "PROVEN_DUAL_CHANNEL", "ETF_IDENTITY_INSUFFICIENT", "LOF_CHANNEL_NOT_FULLY_PROVEN", "FOF_OR_WRAPPER", "INDEX_FUND_CHANNEL_UNKNOWN", "STOCK_FUND_CHANNEL_UNKNOWN", "CUTOFF_CHANNEL_CONFLICT", "OFFICIAL_NAME_CONFLICT", "NO_CHANNEL_EVIDENCE", "OTHER")

def norm(s):
    return re.sub(r"\s+", "", s).upper().replace("（", "(").replace("）", ")")

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def packed(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))

def resolve_pointer(document, pointer):
    for part in pointer.split("/")[1:]:
        key = part.replace("~1", "/").replace("~0", "~")
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document

def name_facts(name):
    n = norm(name)
    feeder = "联接" in n
    lof = bool(re.search(r"LOF|上市开放式", n))
    fof = bool(re.search(r"FOF|基金中基金", n))
    token = bool(re.search(r"ETF|交易型开放式", n))
    return {"etf_flag": token and not feeder and not lof and not fof,
            "etf_feeder_flag": feeder, "lof_flag": lof, "fof_flag": fof,
            "explicit_etf_token": token, "index_flag": "指数" in n or "INDEX" in n,
            "stock_flag": "股票" in n,
            "target_flag": bool(re.search(r"S&P|SP500|标普|标准普尔|NASDAQ|纳斯达克|纳指", n))}

def date_iso(s):
    s = norm(s)
    m = re.fullmatch(r"(\d{4})[-年/]?(\d{1,2})[-月/]?(\d{1,2})日?", s)
    if not m:
        return ""
    y, month, day = map(int, m.groups())
    if not (1900 <= y <= 2100 and 1 <= month <= 12 and 1 <= day <= 31):
        return ""
    return f"{y:04d}-{month:02d}-{day:02d}"

def classify(code, names, exchange_rows=(), legal=None):
    legal = legal if legal and legal["primary_code"] == code else None
    rows = [r for r in exchange_rows if r["primary_code"] == code]
    facts = [name_facts(o["name"]) for o in names]
    flags = {k: any(f[k] for f in facts) for k in facts[0]}
    historical_etf = any(o["priority"] <= 1 and name_facts(o["name"])["etf_flag"] for o in names)
    structures = {s for s, key in (("ETF", "etf_flag"), ("FEEDER", "etf_feeder_flag"), ("LOF", "lof_flag"), ("FOF", "fof_flag")) if flags[key]}
    op = norm(legal["operation"]) if legal else ""
    own_listing = legal and bool(legal["exchange"]) and legal["listing_date"] and legal["listing_date"] <= CUTOFF
    legal_etf = legal and "交易型开放式" in op and own_listing and name_facts(legal["name"])["etf_flag"]
    ordinary_open = bool(legal and "开放式" in op and "交易型" not in op)
    legal_dual = ordinary_open and own_listing and ("LOF" in op or "上市" in op)
    # Legal ordinary-open operation is positive subscription-structure evidence.
    # A name or absence of a listing never supplies ordinary-open evidence.
    legal_otc = ordinary_open and not legal["exchange"] and not ("上市" in op or "LOF" in op)
    conflicts = []
    if "ETF" in structures and structures & {"FEEDER", "LOF", "FOF"}:
        conflicts.append("INCOMPATIBLE_OWN_PRODUCT_STRUCTURES")
    if ordinary_open and flags["etf_flag"]:
        conflicts.append("OWN_LEGAL_ORDINARY_OPEN_VS_ETF_NAME")
    if legal and "交易型开放式" in op and structures & {"FEEDER", "LOF", "FOF"}:
        conflicts.append("OWN_LEGAL_ETF_OPERATION_VS_PROTECTED_STRUCTURE")
    post_cutoff = any(r["listing_date"] and r["listing_date"] > CUTOFF for r in rows)
    post_cutoff |= bool(legal and legal["listing_date"] and legal["listing_date"] > CUTOFF)
    positive_b = [r for r in rows if r["product_type"] == "ETF" and r["listing_date"] and r["listing_date"] <= CUTOFF and name_facts(r["official_name"])["etf_flag"]]
    decision, reason, chosen = UNKNOWN, "", []
    if conflicts:
        reason = "CUTOFF_CHANNEL_CONFLICT" if legal or any(o["priority"] <= 1 for o in names) else "OFFICIAL_NAME_CONFLICT"
    elif post_cutoff:
        reason = "CUTOFF_CHANNEL_CONFLICT"
    elif legal_dual:
        decision, reason, chosen = DUAL, DUAL, [{"level": "C", "type": "OWN_LEGAL_LISTED_ORDINARY_OPEN_LOF", "proof": legal}]
    elif legal_otc:
        decision, reason, chosen = OTC, OTC, [{"level": "C", "type": "OWN_LEGAL_ORDINARY_OPEN_OPERATION", "proof": legal}]
    elif flags["etf_feeder_flag"]:
        reason = "OTHER"
    elif flags["lof_flag"]:
        reason = "LOF_CHANNEL_NOT_FULLY_PROVEN"
    elif flags["fof_flag"]:
        reason = "FOF_OR_WRAPPER"
    elif legal_etf:
        decision, reason, chosen = EXCHANGE, "OWN_LEGAL_ETF_AND_OWN_LISTED_SHARE", [{"level": "C", "type": "OWN_LEGAL_ETF_OPERATION_AND_LISTING", "proof": legal}]
    elif positive_b and historical_etf:
        decision, reason, chosen = EXCHANGE, "CUTOFF_ETF_IDENTITY_AND_EXACT_EXCHANGE_ETF_RECORD", [{"level": "B", "type": "OFFICIAL_EXACT_CODE_ETF_LIST_AND_HISTORICAL_ETF_NAME", "proof": r} for r in positive_b]
    elif flags["etf_flag"] or positive_b:
        reason = "ETF_IDENTITY_INSUFFICIENT"
    elif flags["index_flag"]:
        reason = "INDEX_FUND_CHANNEL_UNKNOWN"
    elif flags["stock_flag"]:
        reason = "STOCK_FUND_CHANNEL_UNKNOWN"
    else:
        reason = "NO_CHANNEL_EVIDENCE"
    structure = "ETF_FEEDER" if flags["etf_feeder_flag"] else "LOF" if flags["lof_flag"] else "FOF_OR_WRAPPER" if flags["fof_flag"] else "ETF" if flags["etf_flag"] else "INDEX_FUND" if flags["index_flag"] else "STOCK_FUND" if flags["stock_flag"] else "UNRESOLVED"
    return {"primary_code": code, "channel_decision": decision, "channel_reason": reason,
            "hard_exclusion": decision == EXCHANGE, "product_structure": structure, **flags,
            "conflicts": conflicts, "post_cutoff_listing": post_cutoff, "cutoff_etf_name_present": historical_etf,
            "otc_evidence": [legal] if legal_otc else [], "dual_channel_evidence": [legal] if legal_dual else [],
            "all_exchange_rows": rows, "own_legal_channel_fields": legal, "chosen": chosen,
            "feeder_protection": flags["etf_feeder_flag"], "lof_protection": flags["lof_flag"], "fof_protection": flags["fof_flag"]}

class Rows(HTMLParser):
    """Leaf-table rows; retain anchor and occurrence to isolate OWN introduction."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchor, self.occ, self.skip = None, -1, 0
        self.counts, self.stack, self.rows, self.texts = collections.Counter(), [], [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "a" and attrs.get("name"):
            self.anchor = attrs["name"]
            self.occ = self.counts[self.anchor]
            self.counts[self.anchor] += 1
        if tag == "table":
            for row in self.stack:
                if row["current"] is not None:
                    row["nested"] = True
        if tag == "tr":
            self.stack.append({"anchor": self.anchor, "occurrence_0": self.occ, "cells": [], "current": None, "nested": False})
        if tag in ("td", "th") and self.stack:
            self.stack[-1]["current"] = []

    def handle_data(self, s):
        if not self.skip:
            self.texts.append(s)
            for row in self.stack:
                if row["current"] is not None:
                    row["current"].append(s)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("td", "th") and self.stack:
            row = self.stack[-1]
            if row["current"] is not None:
                row["cells"].append(re.sub(r"\s+", " ", " ".join(row["current"])).strip())
                row["current"] = None
        if tag == "tr" and self.stack:
            row = self.stack.pop()
            if not row["nested"] and row["cells"]:
                self.rows.append({"anchor": row["anchor"], "occurrence_0": row["occurrence_0"], "global_leaf_row_ordinal_0": len(self.rows), "label": row["cells"][0], "value": " ".join(row["cells"][1:])})

def load_inputs():
    assert git("rev-parse", "origin/main").decode().strip() == MAIN, "BLOCKED_BY_MAIN_DRIFT"
    script_path = DOCS + P4 + "-classifier.py"
    script = git("show", PARENT + ":" + script_path)
    w4 = {"__name__": "fixed_wave4_readonly_validator"}
    exec(compile(script, script_path, "exec"), w4)
    _, observations, _, targets, _, _, helper, extras, _, _ = w4["load_inputs"]()
    source = helper["read"](P4 + "-remaining.csv", PARENT)
    meta = helper["read"](P4 + ".json", PARENT)
    review = helper["read"](P4 + "-accuracy-review.json", PARENT)
    assert meta["result"] == "FUND_EXCLUSION_WAVE4_ACTIVE_NONINDEX_COMPLETE"
    assert review["status"] == meta["independent_accuracy_review"] == "PASS"
    assert review["reviewed_stable_artifact_bindings"] == meta["stable_artifact_bindings"]
    for binding in meta["stable_artifact_bindings"]:
        b = git("show", PARENT + ":" + binding["path"])
        assert sha(b) == binding["sha256"] and len(b) == binding["bytes"]
    I = {r["primary_code"] for r in source}
    assert len(source) == len(I) == 1715 and len(source[0]) == 36
    assert all(r["wave4_hard_exclusion"] == "FALSE" for r in source)
    assert not I & set(targets) and "160140" not in I
    manifest = helper["read"]("FUND-BULK-PATH-20261016-raw-manifest.json")
    sse_csv = helper["read"]("FUND-BULK-PATH-20261016-sse-index-relations.csv")
    receipts = {r["id"]: r for r in manifest["other_official_receipts"] if r.get("http_status") == 200 and r.get("path")}
    def local(binding, role):
        b = pathlib.Path(binding["path"]).read_bytes()
        assert sha(b) == binding["sha256"] and len(b) == binding["bytes"]
        helper["LOCAL"][binding["path"]] = {**binding, "role": role}
        return b
    def capture(key):
        r = receipts[key]
        assert r["url"].startswith(("https://query.sse.com.cn/", "https://www.sse.com.cn/", "https://fund.szse.cn/"))
        return r, local({k: r[k] for k in ("path", "sha256", "bytes")}, "EXISTING_OFFICIAL_EXCHANGE_CAPTURE")
    js_receipt, js_bytes = capture("sse-fund-js")
    js = js_bytes.decode("utf-8-sig")
    # Official route distinguishes fundType=00 ETF/monetary; subClass33 is ETF.
    route = js.split("getPageUrl: function", 1)[1].split('// Reits', 1)[0]
    assert 'case "00":' in route and "ETF && 交易型货币基金" in route
    assert 'subClass == "05"' in route and 'subClass == "07"' in route
    assert re.search(r'else\s*\{\s*squrl = "/assortment/fund/list/etfinfo/basic/index.shtml\?FUNDID=";', route)
    assert re.search(r'value="33"[^>]*>跨境ETF</button>', js)
    sr, sb = capture("sse-crossborder33-full")
    sse = json.loads(sb)["result"]
    assert len(sse) == len({r["fundCode"] for r in sse}) == 128
    exchange = collections.defaultdict(list)
    csvmap = {r["fund_code"]: r for r in sse_csv}
    assert set(csvmap) == {r["fundCode"] for r in sse}
    for i, r in enumerate(sse):
        c = r["fundCode"]
        assert r["secNameFull"] == csvmap[c]["current_fund_name"]
        assert r["listingDate"] == csvmap[c]["listing_date_source_string"]
        assert r["fundType"] == "00" and r["subClass"] == "33"
        exchange[c].append({"primary_code": c, "exchange": "SSE", "product_type": "ETF", "official_name": r["secNameFull"], "listing_date": date_iso(r["listingDate"]), "raw_listing_date": r["listingDate"], "ref": sr["path"] + "#/result/" + str(i), "source_url": sr["url"], "capture_utc": sr["started_at_utc"], "raw_sha256": sr["sha256"], "type_mapping_ref": js_receipt["path"] + "#getPageUrl:fundType00/subClass33", "current_record": True})
    zr, zb = capture("szse-fund-report-first")
    ztabs = json.loads(zb)
    for ti, tab in enumerate(ztabs):
        for i, r in enumerate(tab["data"]):
            codes = re.findall(r"(?:code=|<u>)(\d{6})", html.unescape(r["sys_key"]))
            assert len(codes) == 2 and codes[0] == codes[1]
            c = codes[0]
            name = html.unescape(re.sub(r"<[^>]*>", "", r["jjjcurl"]))
            exchange[c].append({"primary_code": c, "exchange": "SZSE", "product_type": r["jjlb"], "official_name": name, "listing_date": date_iso(r["ssrq"]), "raw_listing_date": r["ssrq"], "ref": zr["path"] + f"#/{ti}/data/{i}", "source_url": zr["url"], "capture_utc": zr["started_at_utc"], "raw_sha256": zr["sha256"], "current_record": True})
    graph_document = helper["read"]("FUND-TARGET-CLOSURE-20261016-relation-graph.json")
    graph = graph_document["graph"]
    expected_exchange = {e["from"].removeprefix("FUND_PRIMARY:") for e in graph["edges"] if e["type"] == "ETF_TRACKS_INDEX"}
    assert len(expected_exchange) == 16 and expected_exchange <= set(targets) and len(set(targets) - expected_exchange) == 23
    cases_document = helper["read"]("FUND-CANDIDATE264-20261016-cases.json")
    cases = cases_document["rows"]
    identity_documents = {DOCS + "FUND-TARGET-CLOSURE-20261016-relation-graph.json": graph_document,
                          DOCS + "FUND-CANDIDATE264-20261016-cases.json": cases_document}
    # Controls are discovered by legal own names, never by primary-code prefixes.
    control_cases = [r for r in cases if re.search(r"LOF|联接", r["legal_name_at_cutoff"])]
    control_codes = set(targets) | {r["primary_code"] for r in control_cases} | {"160140"}
    needed = I | control_codes
    observations = {c: observations.get(c, []) for c in needed}
    documents = {}
    for ni, node in enumerate(graph["nodes"]):
        if node.get("code") in targets and node["type"] == "FUND_PRIMARY":
            documents[node["code"]] = (node["legal_name_evidence"]["raw"], node["legal_name"], DOCS + "FUND-TARGET-CLOSURE-20261016-relation-graph.json#/graph/nodes/" + str(ni), "legal_name")
    assert set(documents) == set(targets)
    for i, r in enumerate(cases):
        if r["primary_code"] in needed:
            documents[r["primary_code"]] = (r["raw"], r["legal_name_at_cutoff"], DOCS + "FUND-CANDIDATE264-20261016-cases.json#/rows/" + str(i), "legal_name_at_cutoff")
    legal = {}
    for code, (binding, expected_name, ref, name_key) in sorted(documents.items()):
        b = local(binding, "OWN_CUTOFF_LEGAL_CHANNEL_REPORT")
        parser = Rows()
        parser.feed(b.decode("utf-8-sig"))
        text = norm(" ".join(parser.texts))
        assert re.search(r"(?:2026|二[〇零0]二六)年?(?:中期|半年度)报告", text) and re.search(r"2026(?:年|-)0?6(?:月|-)30日?", text), (code, text[:350])
        intro, name_count = [], 0
        for r in parser.rows:
            if r["anchor"] != "tabItem1_fundIntro" or r["occurrence_0"] != 0:
                continue
            if norm(r["label"]) == "基金名称":
                name_count += 1
                if name_count > 1:
                    break
            intro.append(r)
        def field(label):
            return next((r["value"] for r in intro if norm(r["label"]) == label), "")
        assert norm(field("基金主代码")) == code, (code, field("基金主代码"))
        assert norm(field("基金名称")) == norm(expected_name), (code, expected_name, field("基金名称"))
        channel_fields = [r for r in intro if re.search(r"名称|主代码|运作方式|上市|场内简称|下属.*交易代码", r["label"])]
        legal[code] = {"primary_code": code, "name": field("基金名称"), "operation": field("基金运作方式"), "exchange": field("基金份额上市的证券交易所"), "listing_date": date_iso(field("上市日期")), "raw_listing_date": field("上市日期"), "ref": ref, "raw": binding, "fields": channel_fields, "period_basis": "OWN_2026_INTERIM_AT_2026-06-30_REPARSED_FROM_HASH_BOUND_RAW"}
        name_source, base_pointer = ref.split("#", 1)
        name_pointer = base_pointer + "/" + name_key
        # Validate the persisted field locator, not only the value read from raw.
        assert resolve_pointer(identity_documents[name_source], name_pointer) == expected_name
        observations[code].append({"name": expected_name, "priority": 0, "name_source": name_source, "source_ref": name_pointer, "raw_sha256": binding["sha256"]})
    extras.append({"source_sha": PARENT, "path": script_path, "sha256": sha(script), "bytes": len(script), "git_blob_oid": git("rev-parse", PARENT + ":" + script_path).decode().strip()})
    assert all(observations[c] for c in needed)
    return source, observations, exchange, legal, targets, expected_exchange, control_codes, helper, extras

def safeguards():
    def names(n, priority=1):
        return [{"name": n, "priority": priority, "name_source": "TEST_ONLY", "source_ref": "own_name"}]
    b = {"primary_code": "000000", "exchange": "SSE", "product_type": "ETF", "listing_date": "2020-01-01", "official_name": "某ETF", "ref": "test-own-row"}
    def test(n, rows=(), legal=None, priority=1):
        return classify("000000", names(n, priority), rows, legal)
    assert test("某ETF")["channel_decision"] == UNKNOWN
    assert test("某ETF", [b])["channel_decision"] == EXCHANGE
    assert test("某ETF联接", [b])["channel_decision"] != EXCHANGE
    assert test("某ETF发起式联接", [b])["channel_decision"] != EXCHANGE
    assert test("某交易型开放式指数证券投资基金联接基金", [b])["channel_decision"] != EXCHANGE
    assert test("某LOF", [b])["channel_decision"] != EXCHANGE
    assert test("某混合FOF", [b])["channel_decision"] != EXCHANGE
    assert test("某ETF", [dict(b, primary_code="159999")])["channel_decision"] == UNKNOWN
    assert test("某ETF", [dict(b, product_type="LOF")])["channel_decision"] == UNKNOWN
    assert test("某ETF", [dict(b, listing_date="2026-07-01")])["channel_reason"] == "CUTOFF_CHANNEL_CONFLICT"
    assert test("某ETF", [dict(b, listing_date="")])["channel_decision"] == UNKNOWN
    assert test("某ETF", [b], priority=2)["channel_decision"] == UNKNOWN
    assert test("港红利", [b])["channel_decision"] == UNKNOWN
    assert test("某标普500ETF", [b])["channel_decision"] == EXCHANGE
    assert test("某纳斯达克100ETF", [b])["channel_decision"] == EXCHANGE
    assert test("某纳斯达克100ETF联接", [b])["channel_decision"] != EXCHANGE
    for n in ("某指数", "某指数增强", "某股票", "某QDII", "某基金"):
        assert test(n)["channel_decision"] == UNKNOWN
    c = {"primary_code": "000000", "name": "某交易型开放式指数证券投资基金", "operation": "交易型开放式", "exchange": "深圳证券交易所", "listing_date": "2020-01-01", "ref": "own-interim-intro", "fields": []}
    assert test(c["name"], legal=c)["channel_decision"] == EXCHANGE
    assert test(c["name"], legal=dict(c, primary_code="159999"))["channel_decision"] == UNKNOWN
    assert test("某ETF", legal=dict(c, operation="契约型开放式"))["channel_decision"] == UNKNOWN
    assert test("某指数LOF", legal=dict(c, name="某指数LOF", operation="契约型、上市开放式(LOF)"))["channel_decision"] == DUAL
    assert test("某指数LOF", [dict(b, product_type="LOF")])["channel_decision"] == UNKNOWN
    assert test("某ETF联接", legal=dict(c, name="某ETF联接", operation="契约型开放式", exchange="", listing_date=""))["channel_decision"] == OTC
    assert classify("000000", names("某ETF") + names("某ETF联接", 2), [b])["channel_decision"] == UNKNOWN
    assert test("某ETF", [dict(b, listing_date="2026-06-30")])["channel_decision"] == EXCHANGE
    print("OWN_CODE_CHANNEL_CUTOFF_AND_WRAPPER_SAFEGUARDS=PASS")

def write_json(name, value):
    (ROOT / DOCS / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

def write_csv(name, rows, columns):
    with (ROOT / DOCS / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: packed(v) if isinstance(v, (dict, list)) else "TRUE" if v is True else "FALSE" if v is False else v for k, v in row.items()})

def saved_csv(name):
    with (ROOT / DOCS / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def lineage_sets(helper, excluded, remaining):
    initial = helper["read"]("FUND-CHANNEL-UNKNOWN-13822-20261016.csv", "39918b3148e75f93250e9fb94743cbf7d12ee05a")
    start = {r["primary_code"] for r in initial}
    assert len(initial) == len(start) == 13822
    ancestors = [
        ("WAVE1", "c3e6e75887e987e9228bcc4b27f16d12bb84bebf", "FUND-EXCLUSION-WAVE1-ASSETCLASS-20261016", 3993),
        ("WAVE2_R2", "2791666ca2c0c268bd3d6a656e92f9f4b6e37b47", "FUND-EXCLUSION-WAVE2-R2-20261016", 2377),
        ("WAVE3", "0b18c77f5b9bdba0c12883cccb2d0d089dda08ae", "FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016", 533),
        ("WAVE4", PARENT, P4, 5204)]
    union, counts = set(), {}
    for label, revision, prefix, count in ancestors:
        rows = helper["read"](prefix + "-excluded.csv", revision)
        codes = {r["primary_code"] for r in rows}
        assert len(rows) == len(codes) == count and not union & codes and codes <= start
        union |= codes
        counts[label + "_EXCLUDED"] = count
    assert start - union == excluded | remaining and len(union) == 12107
    assert not union & excluded and not union & remaining and not excluded & remaining
    union |= excluded
    assert start - union == remaining
    return {"START": len(start), **counts, "WAVE5_EXCLUDED": len(excluded), "TOTAL_EXCLUDED": len(union), "REMAINING": len(remaining), "actual_code_sets_pairwise_disjoint": True, "actual_final_remainder_equals_initial_minus_union": True}

def run(diagnose_only=False):
    source, observations, exchange, legal, targets, expected_exchange, control_codes, helper, extras = load_inputs()
    I = {r["primary_code"] for r in source}
    decisions = {c: classify(c, names, exchange.get(c, []), legal.get(c)) for c, names in observations.items()}
    # These are discovery/availability counts computed over the entire input,
    # before selecting any hard-exclusion output.
    counts = {
        "EXPLICIT_ETF_NAME": sum(decisions[c]["etf_flag"] for c in I),
        "ETF_FEEDER_NAME": sum(decisions[c]["etf_feeder_flag"] for c in I),
        "LOF_NAME": sum(decisions[c]["lof_flag"] for c in I),
        "FOF_NAME": sum(decisions[c]["fof_flag"] for c in I),
        "PLAIN_INDEX_FUND": sum(decisions[c]["index_flag"] and not any(decisions[c][k] for k in ("etf_flag", "etf_feeder_flag", "lof_flag", "fof_flag")) for c in I),
        "SSE_SZSE_EXACT_MATCH": sum(bool(exchange.get(c)) for c in I),
        "OTC_EVIDENCE_PRESENT": sum(bool(decisions[c]["otc_evidence"]) for c in I),
        "DUAL_EVIDENCE_PRESENT": sum(bool(decisions[c]["dual_channel_evidence"]) for c in I),
        "CHANNEL_NO_EVIDENCE": sum(not exchange.get(c) and not legal.get(c) for c in I)}
    diagnostic = {"stage": "FULL_1715_BEFORE_EXCLUSION_OUTPUT", "fixed_cutoff": CUTOFF, "counts": counts,
                  "definitions": {"EXPLICIT_ETF_NAME": "Any own official name affirmatively encodes ETF after feeder/LOF/FOF token precedence; candidate only, not exclusion",
                                  "CHANNEL_NO_EVIDENCE": "No own exact exchange product row and no own legal operation/listing report; official identity names alone do not prove a channel",
                                  "plain_index": "Own name has 指数/INDEX with no ETF/feeder/LOF/FOF structure; index identity never excludes here",
                                  "otc_positive": "Reparsed own legal ordinary-open operation; unknown purchase availability is not positive evidence",
                                  "diagnostic_overlap": "Name buckets may overlap; final four channel states are exclusive"},
                  "raw_etf_token_input_count": sum(decisions[c]["explicit_etf_token"] for c in I),
                  "all_code_diagnostics": [{"primary_code": r["primary_code"], **{k: decisions[r["primary_code"]][k] for k in ("etf_flag", "etf_feeder_flag", "lof_flag", "fof_flag", "index_flag", "stock_flag", "target_flag", "cutoff_etf_name_present", "post_cutoff_listing", "conflicts")}, "exact_exchange_match": bool(exchange.get(r["primary_code"])), "own_legal_channel_report": bool(legal.get(r["primary_code"]))} for r in source]}
    write_json(PREFIX + "-diagnostic.json", diagnostic)
    if diagnose_only:
        print(packed({"input_rows": len(source), "diagnostic_counts": counts}))
        return
    E = {c for c in I if decisions[c]["hard_exclusion"]}
    R = I - E
    expected_otc = set(targets) - expected_exchange
    assert all(decisions[c]["channel_decision"] == EXCHANGE for c in expected_exchange)
    assert all(decisions[c]["channel_decision"] in (OTC, DUAL) for c in expected_otc)
    dual_controls = {c for c in control_codes if decisions[c]["lof_flag"]}
    feeder_controls = {c for c in control_codes if decisions[c]["etf_feeder_flag"]}
    assert dual_controls and feeder_controls and not any(decisions[c]["hard_exclusion"] for c in dual_controls | feeder_controls)
    assert not decisions["160140"]["hard_exclusion"] and "160140" not in I
    def record(c):
        d = decisions[c]
        names = sorted(observations[c], key=lambda o: (o["priority"], o["name_source"], o["source_ref"]))
        cutoff_names = [o for o in names if o["priority"] <= 1]
        own_name = cutoff_names[0]["name"] if cutoff_names else ""
        refs = [x["proof"]["ref"] for x in d["chosen"]]
        name_refs = [o["name_source"] + "#" + o["source_ref"] for o in cutoff_names if name_facts(o["name"])["etf_flag"]]
        if d["channel_decision"] == EXCHANGE:
            refs += name_refs
        chosen_exchange = sorted({x["proof"]["exchange"] for x in d["chosen"] if x["proof"].get("exchange")})
        all_exchange = chosen_exchange or sorted({r["exchange"] for r in d["all_exchange_rows"]} | ({legal[c]["exchange"]} if c in legal and legal[c]["exchange"] else set()))
        listing_dates = [r["listing_date"] for r in d["all_exchange_rows"] if r["listing_date"]]
        if c in legal and legal[c]["listing_date"]:
            listing_dates.append(legal[c]["listing_date"])
        return {"primary_code": c, "official_name_at_cutoff": own_name, "all_official_names": sorted({o["name"] for o in names}),
                "channel_decision": d["channel_decision"], "channel_reason": d["channel_reason"], "exchange": all_exchange,
                "listing_status": "POST_CUTOFF_OR_CONFLICT" if d["post_cutoff_listing"] else "OWN_LEGAL_LISTED_AT_CUTOFF" if c in legal and legal[c]["exchange"] and legal[c]["listing_date"] else "CURRENT_RECORD_WITH_PRE_CUTOFF_LISTING_DATE" if listing_dates and min(listing_dates) <= CUTOFF else "NOT_PROVEN",
                "listing_dates": sorted(set(listing_dates)), "product_structure": d["product_structure"],
                **{k: d[k] for k in ("etf_flag", "etf_feeder_flag", "lof_flag", "fof_flag")},
                "otc_evidence": d["otc_evidence"], "dual_channel_evidence": d["dual_channel_evidence"], "index_target_signal": d["target_flag"],
                "evidence_level": sorted({x["level"] for x in d["chosen"]}), "evidence_type": sorted({x["type"] for x in d["chosen"]}),
                "evidence_source": sorted({ref.split("#", 1)[0] for ref in refs}), "evidence_ref": refs,
                "hard_exclusion": d["hard_exclusion"], "final_scope_reason": "EXCHANGE_ONLY_NOT_OTC_FUND" if d["hard_exclusion"] else "RETAIN_OTC_DUAL_OR_UNPROVEN_CHANNEL",
                "cutoff_etf_name_present": d["cutoff_etf_name_present"], "channel_conflicts": d["conflicts"],
                "feeder_protection": d["feeder_protection"], "lof_protection": d["lof_protection"], "fof_protection": d["fof_protection"],
                "chosen_channel_proofs": d["chosen"], "all_exact_exchange_rows": d["all_exchange_rows"], "own_legal_channel_report": legal.get(c),
                "all_name_provenance": names, "current_primary_code": c, "target_etf_code_used_as_own_identity": False,
                "decision_scope": "WAVE5_FIXED_INPUT" if c in I else "NOT_APPLICABLE_NOT_IN_INPUT",
                "notes": "FEEDER_PROTECTED_CHANNEL_SUBTYPE_UNPROVEN" if d["etf_feeder_flag"] and d["channel_decision"] == UNKNOWN else "CHANNEL_ONLY_NO_INDEX_CLASSIFICATION_CHANGE"}
    records = [record(r["primary_code"]) for r in source]
    columns = list(records[0])
    write_csv(PREFIX + "-excluded.csv", [r for r in records if r["hard_exclusion"]], columns)
    write_csv(PREFIX + "-ambiguous.csv", [r for r in records if not r["hard_exclusion"]], columns)
    write_csv(PREFIX + "-evidence.csv", records, columns)
    remain = [dict(r, wave5_research_class=decisions[r["primary_code"]]["channel_decision"], wave5_hard_exclusion=False, wave5_ambiguity_reason=decisions[r["primary_code"]]["channel_reason"]) for r in source if r["primary_code"] in R]
    write_csv(PREFIX + "-remaining.csv", remain, list(source[0]) + ["wave5_research_class", "wave5_hard_exclusion", "wave5_ambiguity_reason"])
    controls = []
    for c in sorted(control_codes):
        r = record(c)
        r["classifier_hard_exclusion"] = r.pop("hard_exclusion")
        r["classifier_decision"] = "HARD_EXCLUDE" if decisions[c]["hard_exclusion"] else "KEEP"
        r["input_decision"] = "HARD_EXCLUDE" if c in E else "KEEP" if c in R else "NOT_APPLICABLE_NOT_IN_INPUT"
        r["in_wave5_input"] = c in I
        r["control_role"] = "KNOWN39_EXPECTED_EXCHANGE" if c in expected_exchange else "KNOWN39_EXPECTED_OTC_OR_DUAL" if c in targets else "SENTINEL_160140" if c == "160140" else "OFFICIAL_LOF_DUAL_CONTROL" if c in dual_controls else "OFFICIAL_FEEDER_CONTROL"
        controls.append(r)
    write_csv(PREFIX + "-controls.csv", controls, list(controls[0]))
    er, rr, ar, vr, cr = [saved_csv(PREFIX + suffix) for suffix in ("-excluded.csv", "-remaining.csv", "-ambiguous.csv", "-evidence.csv", "-controls.csv")]
    ES, RS = {r["primary_code"] for r in er}, {r["primary_code"] for r in rr}
    assert ES == E and RS == R and len(er) == len(ES) and len(rr) == len(RS) and not ES & RS and ES | RS == I
    assert len(vr) == len(I) and {r["primary_code"] for r in vr} == I
    assert len(ar) == len(R) and {r["primary_code"] for r in ar} == R
    assert len(cr) == len(control_codes) and {r["primary_code"] for r in cr} == control_codes
    originals = {r["primary_code"]: r for r in source}
    assert all(all(row[k] == originals[row["primary_code"]][k] for k in source[0]) for row in rr)
    assert [r["primary_code"] for r in rr] == [r["primary_code"] for r in source if r["primary_code"] not in E]
    assert all(r["channel_decision"] == EXCHANGE and r["hard_exclusion"] == "TRUE" and all(r[k] == "FALSE" for k in ("etf_feeder_flag", "lof_flag", "fof_flag", "target_etf_code_used_as_own_identity")) and json.loads(r["evidence_ref"]) and not json.loads(r["channel_conflicts"]) for r in er)
    assert all(r["decision_scope"] == "NOT_APPLICABLE_NOT_IN_INPUT" and r["input_decision"] == "NOT_APPLICABLE_NOT_IN_INPUT" for r in cr if r["in_wave5_input"] == "FALSE")
    cumulative = lineage_sets(helper, E, R)
    states = {state: sum(decisions[c]["channel_decision"] == state for c in I) for state in STATES}
    assert sum(states.values()) == 1715 and states[EXCHANGE] == len(E)
    reasons = collections.Counter(r["channel_reason"] for r in ar)
    assert not set(reasons) - set(REASONS)
    known = {"TOTAL": 39, "EXPECTED_EXCHANGE_ONLY": len(expected_exchange), "EXPECTED_OTC_OR_DUAL": len(expected_otc),
             "CORRECT_EXCHANGE_EXCLUSIONS": sum(decisions[c]["hard_exclusion"] for c in expected_exchange), "OTC_TARGET_RECALL": sum(not decisions[c]["hard_exclusion"] for c in expected_otc),
             "UNEXPECTED_OTC_TARGET_EXCLUSIONS": sorted(c for c in expected_otc if decisions[c]["hard_exclusion"]),
             "expected_exchange_codes": sorted(expected_exchange), "expected_otc_or_dual_codes": sorted(expected_otc),
             "in_wave5_input_count": len(set(targets) & I), "count_scope": "CONTROL_CLASSIFIER_RESULTS_SEPARATE_FROM_ACTUAL_1715_INPUT_EXCLUSIONS",
             "reconstruction": "Accepted official relation graph ETF_TRACKS_INDEX own ETF nodes form 16 expectations; accepted Known39 minus those nodes forms23; all actual channel results independently reparse own legal reports, no expectation lookup in classifier"}
    stable_names = [PREFIX + suffix for suffix in ("-classifier.py", "-diagnostic.json", "-excluded.csv", "-remaining.csv", "-ambiguous.csv", "-evidence.csv", "-controls.csv")]
    stable = [{"path": DOCS + n, "sha256": sha((ROOT / DOCS / n).read_bytes()), "bytes": (ROOT / DOCS / n).stat().st_size} for n in stable_names]
    review_path = ROOT / DOCS / (PREFIX + "-accuracy-review.json")
    receipt = json.loads(review_path.read_text("utf-8-sig")) if review_path.exists() else None
    if receipt:
        assert receipt["status"] == "PASS" and receipt["reviewed_stable_artifact_bindings"] == stable, "Independent review stale or failed"
        for b in stable:
            raw = git("show", receipt["reviewed_author_candidate_commit"] + ":" + b["path"])
            assert sha(raw) == b["sha256"] and len(raw) == b["bytes"]
    summary = {"result": "FUND_EXCLUSION_WAVE5_EXCHANGE_ONLY_COMPLETE" if receipt else "AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW",
               "source_main_sha": MAIN, "wave4_sha": PARENT, "fixed_cutoff": CUTOFF, "input_rows": len(source), "input_unique_codes": len(I),
               "diagnostic_counts": counts, "channel_state_counts": states, "wave5_excluded": len(E), "wave5_remaining": len(R), "ambiguous_wave5": len(ar),
               "remaining_reason_counts": {reason: reasons[reason] for reason in REASONS}, "known39_channel_control": known,
               "known_dual_channel_false_exclusions": sum(decisions[c]["hard_exclusion"] for c in dual_controls), "known_dual_channel_control_count": len(dual_controls),
               "known_etf_feeder_false_exclusions": sum(decisions[c]["hard_exclusion"] for c in feeder_controls), "known_etf_feeder_control_count": len(feeder_controls),
               "sentinel_160140": {"in_input": "160140" in I, "decision_scope": "NOT_APPLICABLE_NOT_IN_INPUT", "input_decision": "NOT_APPLICABLE_NOT_IN_INPUT", "classifier_channel_decision": decisions["160140"]["channel_decision"], "classifier_exclusion": decisions["160140"]["hard_exclusion"]},
               "cumulative": cumulative,
               "conservation": {"excluded_plus_remaining": len(er) + len(rr), "intersection": len(ES & RS), "missing": len(I - ES - RS), "extra": len((ES | RS) - I), "duplicates": len(er) + len(rr) - len(ES | RS), "ambiguous_subset_of_remaining": True, "inherited_fields_preserved": len(source[0]), "ordered_input_minus_excluded": True, "control_leakage": 0},
               "new_external_requests": 0, "authorized_git_fetch_origin_performed": True, "classification_history_changed": False,
               "target_index_protection_veto_applied": False, "code_prefix_used_as_channel_evidence": False, "absence_of_otc_used_as_exchange_proof": False,
               "evidence_policy": {"exchange_B": "Own exact official ETF row + listingDate<=cutoff + independently bound own ETF name at cutoff; official SSE JavaScript maps type00/subclass33 to crossborder ETF; monetary and LOF types never qualify",
                                   "exchange_C": "Own interim legal main code, ETF legal name, trading-open operation, named listing exchange and date<=cutoff, no own feeder/LOF/FOF/ordinary-open conflict",
                                   "OTC": "Positive own ordinary-open legal operation denotes legal OTC subscription structure, not a current purchase availability promise; names alone remain UNKNOWN",
                                   "DUAL": "Positive own listed ordinary-open LOF operation plus own listing facts; LOF name/listing alone remain candidates",
                                   "time": "Current ETF rows never independently establish cutoff product type; historical ETF name or own cutoff legal operation also required; post-cutoff listing or conflicting structure retains",
                                   "identity": "All joins require own six-digit primary_code; underlying target ETF and portfolio mentions never supply own-code evidence",
                                   "conflicts": "Only channel/product-structure conflicts gate this wave; inherited index-name disagreements stay in inherited fields and do not reclassify index identity",
                                   "known39": "16 expected exchange classifier controls and23 OTC/dual controls are outside input; control exclusions are not counted in Wave5 actual exclusions"},
               "retained_exact_exchange_candidates": [{"primary_code": c, "reason": decisions[c]["channel_reason"], "cutoff_etf_name_present": decisions[c]["cutoff_etf_name_present"]} for c in sorted(I) if exchange.get(c) and c not in E],
               "source_input_bindings": list(helper["INPUTS"].values()) + extras, "retained_local_official_evidence_bindings": list(helper["LOCAL"].values()),
               "stable_artifact_bindings": stable, "independent_accuracy_review": "PASS" if receipt else "PENDING", "accuracy_review_receipt": DOCS + review_path.name if receipt else None,
               "reviewed_author_candidate_commit": receipt.get("reviewed_author_candidate_commit") if receipt else None,
               "branch": BRANCH, "branch_base": PARENT, "push": "NOT_PERFORMED", "merge": "NOT_PERFORMED", "next_action": "RETURN_TO_OWNER_FOR_FINAL_REMAINDER_CLASSIFICATION"}
    write_json(PREFIX + ".json", summary)
    report = f"""# Fund Exclusion Wave 5 — Exchange-only（2026-10-16）

RESULT = {summary['result']}
INDEPENDENT_ACCURACY_REVIEW = {summary['independent_accuracy_review']}

固定父输入为 Wave4 `{PARENT}` 的 remaining.csv，1,715 行/唯一 primary_code、36个继承字段。main `{MAIN}` 已核对；本轮只追加研究产物，不改 Wave1～Wave4 与指数分类历史。

诊断：`{packed(counts)}`。ETF 诊断在联接/LOF/FOF 优先解析后计数，原始 ETF/交易型开放式词命中 {diagnostic['raw_etf_token_input_count']} 码；名称桶可重叠，四渠道状态互斥：`{packed(states)}`。未发现自身渠道字段的 {counts['CHANNEL_NO_EVIDENCE']} 码保留；未知不当作场外证明或场内证明。

本轮按场内独占身份排除 {len(E)}，剩余 {len(R)}，ambiguous={len(ar)}（覆盖全部保留行的研究路由，不宣称其均为场外可买）。保留原因：`{packed(summary['remaining_reason_counts'])}`。继承旧 channel_class 字符串仅为来源历史，新分类写在 wave5_research_class 与 evidence.csv。

## 自身身份、时间与保护

排除需合取：截止日自有代码的 ETF 身份＋该同一代码的官方交易所 ETF 产品行及上市日期不晚于2026-06-30，或自有官方中期报告的 ETF 运作方式＋同代码上市事实。ETF 申赎篮子不等于场外普通开放式申购。SSE fundType00 还包括交易型货币基金，故另外校验官方 JavaScript 的 subclass33 跨境 ETF 语义与每行结构；不把所有00或挂牌产品泛化为ETF。已有 SZSE 清单仅第一页20行，不能声称深圳全量覆盖。

先保护 ETF联接/发起式联接，再检查 LOF、FOF/wrapper；目标 ETF、持仓和前缀不能替代当前主代码。名称中的 ETF 单独不排；LOF 名称或上市事实单独不证明双渠道。本轮普通场外和双渠道阳性仅来自自身中期报告明确普通开放式/上市开放式运作方式与上市字段，表示法律申赎结构，不是当日申购开放、额度或销售机构可用性承诺。

当前 SSE/SZSE 记录独立保留 current_record 标记；历史上市日也不能单独把当前ETF类型回填截止日。输入的51个exact命中中，50个有截止日ETF名称合证；520890截止日名称只有“港红利”，虽当前目录/交易所为ETF且历史上市日期较早，缺少截止日ETF身份字段，保留 ETF_IDENTITY_INSUFFICIENT。本轮未读取新官网，没有新增官方请求。先前指数名称冲突保留在继承字段；它们不自动等同渠道变化，本轮不修改指数判断。

## 控制范围与 Known39

从已接受官方 relation graph 的16个 ETF_TRACKS_INDEX 自身节点重建 expected_exchange，Known39减去它们为23个预期场外/双渠道；预期集合不进入分类函数。实际结果重新核对官方原件SHA256/bytes，解析 OWN introduction 第一组基金名称/主代码/运作方式/上市字段，隔离目标ETF介绍和下属份额。控制16/16正确场内排除、23/23场外目标保留，非预期场外误排为空。Known39均不在1715输入中，以上是控制分类器结果，不是本轮输入新增16个排除。

独立LOF/dual控制 {len(dual_controls)} 码、联接控制 {len(feeder_controls)} 码，误排均0。160140不在输入，decision_scope=NOT_APPLICABLE_NOT_IN_INPUT，input_decision同值；只验证其分类器保护逻辑，不报告input-level KEEP。Wave4历史artifact未改。

## 守恒、来源与独立审查

五CSV落盘重读：{len(E)}+{len(R)}=1715；交集、丢码、额外、重复、控制泄漏均0；36个继承字段逐字符串保持，remaining顺序等于输入减排除集合，ambiguous⊆remaining。上游逐码实际集合两两互斥：13822−3993−2377−533−5204−{len(E)}={len(R)}，累计排除 {cumulative['TOTAL_EXCLUDED']}。没有把历史rejected revision1加入累计链。

Git来源SHA、blobOID、SHA256、bytes见JSON source_input_bindings；现有官方原件的路径/哈希/字节数见 retained_local_official_evidence_bindings；各行同时保存名称来源、exact交易所行或自有法律字段及定位。依赖的旧分类器仅调用只读load_inputs作绑定验证，本轮cohort只取固定Wave4 remaining。

复跑 `python {DOCS}{PREFIX}-classifier.py --self-test` 验证边界；`--diagnose`只写输入诊断，默认写本轮包。独立review须绑定作者commit及7个稳定产物，任何变化令回执失效。最终状态 {summary['independent_accuracy_review']}，作者提交 `{summary['reviewed_author_candidate_commit']}`。本地提交，无push/merge，停止并交owner最终剩余集合分类。
"""
    (ROOT / DOCS / (PREFIX + ".md")).write_text(report, encoding="utf-8", newline="\n")
    names = stable_names + [PREFIX + ".json", PREFIX + ".md"] + ([review_path.name] if receipt else [])
    manifest = "".join(sha((ROOT / DOCS / name).read_bytes()) + "  " + DOCS + name + "\n" for name in sorted(names))
    (ROOT / DOCS / (PREFIX + ".sha256")).write_text(manifest, encoding="utf-8", newline="\n")
    print(packed({k: summary[k] for k in ("result", "diagnostic_counts", "channel_state_counts", "wave5_excluded", "wave5_remaining", "known39_channel_control", "cumulative", "conservation", "independent_accuracy_review")}))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--diagnose", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        safeguards()
    else:
        safeguards()
        run(args.diagnose)
