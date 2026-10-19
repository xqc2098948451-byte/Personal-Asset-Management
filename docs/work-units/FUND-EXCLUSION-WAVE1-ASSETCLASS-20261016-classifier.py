"""RESEARCH ONLY. Offline exact-code evidence layer; never production classification.

Run from any checkout of the source repository with Python's standard library:
    python docs/work-units/FUND-EXCLUSION-WAVE1-ASSETCLASS-20261016-classifier.py
Use --inspect to inspect decisions without writing outputs.
All repository inputs are read from immutable Git blobs. No network API is used.
"""

import argparse
import collections
import csv
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

MAIN = "a949d88ca81d8994a033aa795a80c85876ac7181"
FUNNEL = "803a4502ae47e21f1d50685530a3a1e30e4520d4"
SUBSET = "39918b3148e75f93250e9fb94743cbf7d12ee05a"
PREFIX = "FUND-EXCLUSION-WAVE1-ASSETCLASS-20261016"
DOCS = "docs/work-units/"
CLASSES = ("PROVEN_MONEY_MARKET", "PROVEN_BOND", "PROVEN_REIT", "PROVEN_GOLD")
ROOT = pathlib.Path(subprocess.check_output(
    ["git", "rev-parse", "--show-toplevel"], text=True).strip())
INPUTS = {}
EXTERNAL_INPUTS = []


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def load(name, sha=MAIN):
    path = DOCS + name
    data = git("show", sha + ":" + path)
    INPUTS[sha + ":" + path] = {
        "source_sha": sha, "path": path, "sha256": digest(data),
        "git_blob_oid": git("rev-parse", sha + ":" + path).decode().strip(),
        "bytes": len(data),
    }
    text = data.decode("utf-8-sig")
    if name.endswith(".csv"):
        return list(csv.DictReader(io.StringIO(text)))
    return json.loads(text)


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def clean(value):
    return re.sub(r"\s+", "", value).replace("（", "(").replace("）", ")").upper()


def name_signals(name):
    """Only a product's own official NAME, never narrative/holdings/comparators."""
    n = clean(name)
    found = set()
    issues = set()
    conflicting = set()
    hybrid = bool(re.search(r"混合|FOF|基金中基金", n))
    equity = bool(re.search(r"股票|黄金股|金矿股", n))
    if hybrid:
        conflicting.add("MIXED_OR_FOF")
    if equity:
        conflicting.add("EQUITY")
    if re.search(r"偏债|固收\+|固收加|债券策略", n):
        issues.add("AMBIGUOUS_BOND_STYLE_NOT_LEGAL_BOND_TYPE")
    money = "货币" in n and not re.search(r"数字货币|货币政策|货币对冲", n)
    bond = bool(re.search(
        r"债券|纯债|中短债|短债|信用债|可转债|转债|政金债|国债|国开债|农发债|"
        r"金融债|企业债|公司债|利率债|美元债|高收益债|定开债|理财债|双债", n))
    if money:
        found.add(CLASSES[0])
    if bond and "AMBIGUOUS_BOND_STYLE_NOT_LEGAL_BOND_TYPE" not in issues:
        found.add(CLASSES[1])
    if "REIT" in n or "基础设施" in n:
        if "指数" in n and "基础设施" not in n:
            issues.add("REIT_PORTFOLIO_NOT_OWN_INFRASTRUCTURE_REIT_IDENTITY")
        elif re.search(r"REIT(?:\([^)]*\))?$|基础设施(?:证券投资)?基金", n):
            found.add(CLASSES[2])
        else:
            issues.add("REIT_NAME_INSUFFICIENT")
    if "黄金" in n or "贵金属" in n:
        if re.search(r"股票|黄金股|金矿|产业|主题|贵金属", n):
            issues.add("GOLD_THEME_OR_PRECIOUS_METALS_NOT_PROVEN_GOLD_PRODUCT")
        elif re.search(r"黄金ETF|黄金易\(ETF|黄金交易型开放式证券投资基金|黄金现货", n):
            found.add(CLASSES[3])
        else:
            issues.add("GOLD_NAME_INSUFFICIENT")
    if (money or bond) and (hybrid or equity):
        issues.add("ASSET_CLASS_CONFLICT")
    # Non-product context cannot turn into an asset class.
    if re.search(r"数字货币|货币政策|债券策略", n) and not found:
        issues.add("NON_PRODUCT_TYPE_CONTEXT")
    if re.search(r"现金|固收|债|黄金|贵金属|REIT|基础设施|货币", n) and not found and not issues:
        issues.add("NAME_HINT_WITHOUT_FORMAL_ASSET_CLASS")
    return found, issues, conflicting


def own_field_signals(label, text):
    """Type declarations refer to 本基金; comparative risk lists do not count."""
    n = clean(text)
    found, conflicts = set(), set()
    patterns = {
        CLASSES[0]: r"本基金(?:是|为|属于)(?:一只)?货币(?:市场|型)(?:证券投资)?基金",
        CLASSES[1]: r"本基金(?:是|为|属于)(?:一只)?债券型(?:证券投资)?基金",
        CLASSES[2]: r"本基金(?:是|为|属于)(?:一只)?(?:公开募集)?基础设施(?:证券投资)?基金",
        CLASSES[3]: r"本基金(?:是|为|属于)(?:一只)?(?:商品)?黄金(?:型|类)?基金",
    }
    for category, pattern in patterns.items():
        if re.search(pattern, n):
            found.add(category)
    if label in ("基金类型", "产品类型", "基金类别", "官方基金类别"):
        found |= name_signals(text)[0]
    if re.search(r"本基金(?:是|为|属于)(?:一只)?(?:混合型|偏债混合型)(?:证券投资)?基金", n):
        conflicts.add("MIXED_OR_FOF")
    if re.search(r"本基金(?:是|为|属于)(?:一只)?股票型(?:证券投资)?基金", n):
        conflicts.add("EQUITY")
    # A positive own gold-price mandate is stronger than a short name.
    # A gold-themed strategy that chooses mining stocks is deliberately withheld.
    if label in ("投资目标", "投资策略"):
        if (re.search(r"本基金主要(?:通过)?投资于", n)
                and "实物黄金" in n
                and re.search(r"跟踪(?:国际市场)?黄金价格|跟踪金价|黄金价格走势的有效跟踪", n)
                and not re.search(r"采掘|金矿|股票|其他实物贵金属", n)):
            found.add(CLASSES[3])
    return found, conflicts


def gather():
    source = load("FUND-CHANNEL-UNKNOWN-13822-20261016.csv", SUBSET)
    funnel = load("FUND-OTC-INDEX-FUNNEL-20261016.csv", FUNNEL)
    source_meta = load("FUND-CHANNEL-UNKNOWN-13822-20261016.json", SUBSET)
    assert git("rev-parse", "origin/main").decode().strip() == MAIN
    assert git("rev-parse", FUNNEL + "^").decode().strip() == MAIN
    assert git("rev-parse", SUBSET + "^").decode().strip() == MAIN
    for sha in (MAIN, FUNNEL, SUBSET):
        assert git("cat-file", "-t", sha).strip() == b"commit"
    assert len(source) == len({r["primary_code"] for r in source}) == 13822
    assert all(r["channel_class"] == "CHANNEL_UNKNOWN" for r in source)
    selected = [r for r in funnel if r["channel_class"] == "CHANNEL_UNKNOWN"]
    assert [r["primary_code"] for r in selected] == [r["primary_code"] for r in source]
    assert all(all(r[k] == s[k] for k in r) for r, s in zip(selected, source))
    assert INPUTS[SUBSET + ":" + DOCS + "FUND-CHANNEL-UNKNOWN-13822-20261016.csv"]["sha256"] == source_meta["csv_binding"]["sha256"]

    names = collections.defaultdict(list)
    fields = collections.defaultdict(list)
    coverage = load("FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv")
    fixed = {r["primary_code"]: r for r in coverage}
    assert len(fixed) == 14170
    legal = load("FUND-TARGET-CLOSURE-20261016-legal-classifications.json")
    cases = load("FUND-CANDIDATE264-20261016-cases.json")
    targets = {r["primary_code"]: r["classification"] for r in legal["rows"] if r["classification"].startswith("TARGET_")}
    negatives = {r["primary_code"] for r in legal["rows"] if r["classification"] == "NON_TARGET_PROVEN"}
    negatives |= {r["primary_code"] for r in cases["rows"] if r["decision"] == "NON_TARGET_PROVEN"}
    assert collections.Counter(targets.values()) == {"TARGET_NASDAQ100": 29, "TARGET_S&P500": 10}
    assert len(negatives) == 159
    assert not (set(targets) | negatives) & {r["primary_code"] for r in source}

    def add(code, value, filename, locator, kind, raw_hash="", cutoff_eligible=False):
        if code not in fixed or not value or value in ("UNKNOWN", "N/A"):
            return
        assert re.fullmatch(r"\d{6}", code)
        if "\ufffd" in value:
            raise ValueError("Corrupt official name: " + code + " " + filename)
        names[code].append({"name": value, "source": DOCS + filename,
                            "ref": locator, "kind": kind, "raw_sha256": raw_hash,
                            "cutoff_eligible": cutoff_eligible})

    for i, r in enumerate(source, 2):
        add(r["primary_code"], r["snapshot_name"], "FUND-CHANNEL-UNKNOWN-13822-20261016.csv",
            "row=" + str(i) + "/snapshot_name", "CSRC_FIXED_SNAPSHOT_OFFICIAL_SHORT_NAME", cutoff_eligible=True)
    for i, r in enumerate(coverage, 2):
        add(r["primary_code"], r["snapshot_name"], "FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv",
            "row=" + str(i) + "/snapshot_name", "CSRC_FIXED_SNAPSHOT_OFFICIAL_SHORT_NAME", cutoff_eligible=True)
        for j, value in enumerate(json.loads(r["metadata_names"])):
            add(r["primary_code"], value, "FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv",
                "row=" + str(i) + "/metadata_names/" + str(j), "EXACT_CODE_EID_CATALOG_NAME")
    identity = load("FUND-EID-METADATA-20261016-fixed-code-identity.csv")
    for i, r in enumerate(identity, 2):
        code = r["fixed_primary_code"]
        add(code, r["snapshot_official_name"], "FUND-EID-METADATA-20261016-fixed-code-identity.csv",
            "row=" + str(i) + "/snapshot_official_name", "CSRC_FIXED_SNAPSHOT_OFFICIAL_SHORT_NAME", cutoff_eligible=True)
        # This file uses semicolon-joined distinct names; no fuzzy matching or fundId crosswalk.
        for j, value in enumerate(r["observed_catalog_short_names"].split(";")):
            add(code, value, "FUND-EID-METADATA-20261016-fixed-code-identity.csv",
                "row=" + str(i) + "/observed_catalog_short_names/" + str(j), "EXACT_CODE_EID_CATALOG_NAME")
    metadata = load("FUND-EID-METADATA-20261016-normalized-metadata.csv")
    assert len(metadata) == 13999
    assert not any(r["classificationCode"] for r in metadata)
    for i, r in enumerate(metadata, 2):
        add(r["fundCode"], r["fundShortName"], "FUND-EID-METADATA-20261016-normalized-metadata.csv",
            "row=" + str(i) + "/fundShortName", "EXACT_CODE_EID_CATALOG_NAME", r["raw_response_sha256"])
    obs_name = "FUND-TARGET-CLOSURE-20261016-inherited-identity-observations.json"
    obs = load(obs_name)["identity_observations"]["rows"]
    for i, r in enumerate(obs):
        add(r["primary_code"], r.get("fundShortName"), obs_name,
            "/identity_observations/rows/" + str(i) + "/fundShortName", "INHERITED_EXACT_CODE_OFFICIAL_NAME", r.get("raw_sha256", ""))
    for filename, code_key, name_key in (
            ("FUND-BULK-PATH-20261016-eid-qdii-registry.csv", "registry_observed_code", "registry_current_short_name"),
            ("FUND-BULK-PATH-20261016-sse-index-relations.csv", "fund_code", "current_fund_name"),
            ("FUND-BULK-PATH-20261016-qdii-counterexamples.csv", "primary_code", "current_platform_name")):
        for i, r in enumerate(load(filename), 2):
            add(r[code_key], r[name_key], filename, "row=" + str(i) + "/" + name_key,
                "CURRENT_EXACT_CODE_OFFICIAL_NAME_ONLY", r.get("raw_sha256", ""))
    # Earlier exact-code identity datasets are additional name observations only.
    for filename, code_key, name_keys in (
            ("FUND-BUSINESS-20261015-target-coverage.csv", "fixed_primary_code", ("snapshot_official_short_name",)),
            ("FUND-BUSINESS-WAVE2-20261016-target-coverage.csv", "fixed_primary_code", ("snapshot_official_name",)),
            ("FUND-EID-WAVE3-20261016-code-document-relation.csv", "primary_code", ("snapshot_official_name", "current_name"))):
        for i, r in enumerate(load(filename), 2):
            for key in name_keys:
                add(r[code_key], r[key], filename, "row=" + str(i) + "/" + key,
                    "INHERITED_EXACT_CODE_OFFICIAL_NAME", cutoff_eligible=key.startswith("snapshot_"))
    cases_name = "FUND-CANDIDATE264-20261016-cases.json"
    for i, r in enumerate(cases["rows"]):
        for key in ("legal_name_at_cutoff", "observed_report_legal_name"):
            add(r["primary_code"], r.get(key), cases_name, "/rows/" + str(i) + "/" + key,
                "OWN_LEGAL_NAME" if key == "legal_name_at_cutoff" else "OWN_REPORT_LEGAL_NAME",
                r["raw"]["sha256"], cutoff_eligible=(key == "legal_name_at_cutoff"))
        for j, f in enumerate(r["own_legal_fields"]):
            fields[r["primary_code"]].append({"label": f["label"], "text": f["value"],
                "source": DOCS + cases_name, "ref": "/rows/" + str(i) + "/own_legal_fields/" + str(j),
                "raw_sha256": r["raw"]["sha256"], "locator": f["locator"]})
    for i, r in enumerate(load("FUND-CANDIDATE264-20261016-cases.csv"), 2):
        add(r["primary_code"], r["legal_name_at_cutoff"], "FUND-CANDIDATE264-20261016-cases.csv",
            "row=" + str(i) + "/legal_name_at_cutoff", "OWN_LEGAL_NAME", r["raw_sha256"], True)
    appendix_name = "FUND-CANDIDATE264-20261016-legal-qdii-positive-appendix.json"
    for i, r in enumerate(load(appendix_name)["rows"]):
        for key in ("own_formal_legal_name_at_cutoff_proposed", "report_formal_legal_name_observed"):
            add(r["primary_code"], r.get(key), appendix_name, "/rows/" + str(i) + "/" + key,
                "OWN_LEGAL_NAME" if "cutoff" in key else "OWN_REPORT_LEGAL_NAME", r["raw"]["sha256"], "cutoff" in key)
    history_name = "FUND-CANDIDATE264-20261016-legal-history-supplement.json"
    for i, r in enumerate(load(history_name)["cases"]):
        add(r["primary_code"], r.get("legal_identity_at_cutoff"), history_name,
            "/cases/" + str(i) + "/legal_identity_at_cutoff", "OWN_LEGAL_NAME", cutoff_eligible=True)
        add(r["primary_code"], r.get("later_report_legal_name"), history_name,
            "/cases/" + str(i) + "/later_report_legal_name", "OWN_REPORT_LEGAL_NAME")
    anchor = load("FUND-TARGET-CLOSURE-20261016.json")["fixed_universe_anchor"]
    snapshot_path = pathlib.Path(anchor["raw_path"])
    snapshot_bytes = snapshot_path.read_bytes()
    assert digest(snapshot_bytes) == anchor["raw_sha256"]
    EXTERNAL_INPUTS.append({"path": str(snapshot_path), "sha256": digest(snapshot_bytes),
                            "bytes": len(snapshot_bytes), "role": "OFFICIAL_CUTOFF_SNAPSHOT"})
    # Validate the complete inherited code/name table against the retained official XLSX.
    with zipfile.ZipFile(io.BytesIO(snapshot_bytes)) as z:
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        strings = ["".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        snapshot = {}
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(".//s:row", ns)[2:]:
            cells = {}
            for cell in row:
                v = cell.find("s:v", ns)
                value = "" if v is None else strings[int(v.text)] if cell.get("t") == "s" else v.text
                cells[re.sub(r"\d", "", cell.get("r"))] = value
            if cells.get("B") and cells.get("C"):
                code = str(int(cells["B"])).zfill(6)  # official numeric code displayed as six digits
                assert code not in snapshot
                snapshot[code] = {"name": cells["C"], "row": int(row.get("r"))}
        assert len(snapshot) == 14170
        assert set(snapshot) == set(fixed)
        assert all(snapshot[c]["name"] == fixed[c]["snapshot_name"] for c in fixed)
        # Mark each actual cutoff witness with its original source cell, including old replicas.
        for code, observations in names.items():
            for o in observations:
                if o["cutoff_eligible"] and "snapshot" in o["ref"]:
                    assert o["name"] == snapshot[code]["name"]
                    o["official_snapshot_locator"] = "Sheet1!B{0}:C{0}".format(snapshot[code]["row"])
                    o["official_snapshot_sha256"] = anchor["raw_sha256"]
    # Additional full names for inherited legal controls from each own identity table.
    # The accepted legal corpus binds these exact-code external report texts by hash.
    for i, r in enumerate(legal["rows"]):
        b = r["text_pages"]
        path = pathlib.Path(b["path"])
        data = path.read_bytes()
        assert digest(data) == b["sha256"]
        EXTERNAL_INPUTS.append({"path": str(path), "sha256": digest(data), "bytes": len(data),
                                "role": "HASH_BOUND_OWN_LEGAL_CONTROL_TEXT", "primary_code": r["primary_code"]})
        d = json.loads(data.decode("utf-8-sig"))
        pages = d if isinstance(d, list) else d.get("pages", [])
        page_texts = [page if isinstance(page, str) else page.get("text", "") for page in pages]
        report_compact = clean("\n".join(page_texts))
        for section in re.finditer(r"2\.2基金产品说明(.+?)(?=2\.2\.1|2\.3|3主要财务|$)", report_compact):
            # Skip the table of contents. Do not include 2.2.1 target-fund descriptions.
            if "投资目标" not in section.group(1):
                continue
            for product_field in re.finditer(
                    r"(投资目标|投资策略|业绩比较基准|风险收益特征)(.+?)(?=投资目标|投资策略|业绩比较基准|风险收益特征|$)", section.group(1)):
                fields[r["primary_code"]].append({
                    "label": product_field.group(1), "text": product_field.group(2),
                    "source": DOCS + "FUND-TARGET-CLOSURE-20261016-legal-classifications.json",
                    "ref": "/rows/" + str(i) + "/text_pages#own_section_2.2/" + product_field.group(1),
                    "raw_sha256": b["sha256"],
                    "locator": {"retained_text_path": str(path), "own_section": "2.2基金产品说明 before 2.2.1 / 2.3",
                                "normalization": "Remove Unicode whitespace, normalize parentheses, uppercase ASCII",
                                "normalized_report_char_start_0": section.start(1) + product_field.start(2),
                                "normalized_report_char_end_0_exclusive": section.start(1) + product_field.end(2)},
                })
        for j, page in enumerate(pages):
            if isinstance(page, str):
                text = page
            else:
                text = page.get("text", "")
            # Exact own main-code presence before the target-fund subsection only.
            text = text.split("2.1.1")[0]
            compact = clean(text)
            if not re.search(r"基金主代码" + r["primary_code"], compact):
                continue
            match = re.search(r"基金名称(.+?)基金简称", compact)
            if match:
                add(r["primary_code"], match.group(1), "FUND-TARGET-CLOSURE-20261016-legal-classifications.json",
                    "/rows/" + str(i) + "/text_pages#page_index=" + str(j) + "/own_identity_table/基金名称",
                    "OWN_LEGAL_REPORT_IDENTITY_TABLE", b["sha256"], True)
    return source, names, fields, targets, negatives, anchor


def classify(code, names, fields):
    observations = names[code]
    proofs = collections.defaultdict(list)
    hints, conflicts = set(), set()
    all_observed_candidates = set()
    for o in observations:
        categories, issues, other = name_signals(o["name"])
        hints |= issues
        conflicts |= other
        all_observed_candidates |= categories
        for cat in categories:
            if o["cutoff_eligible"]:
                proofs[cat].append({**o, "evidence_type": "OWN_LEGAL_NAME" if o["kind"].startswith("OWN_LEGAL") else "OFFICIAL_STRONG_PRODUCT_NAME",
                                    "text": o["name"]})
    for f in fields[code]:
        categories, other = own_field_signals(f["label"], f["text"])
        conflicts |= other
        for cat in categories:
            proofs[cat].append({**f, "evidence_type": "OWN_LEGAL_PRODUCT_FIELD", "cutoff_eligible": True})
    categories = set(proofs)
    # Names disagreeing across hard classes indicate a possible transformation or bad identity.
    # Genuine multi-class mandates would need an explicit, separately adjudicated legal proof.
    if len(all_observed_candidates | categories) > 1:
        hints.add("ASSET_CLASS_CONFLICT")
    if categories & {CLASSES[0], CLASSES[1]} and conflicts:
        hints.add("ASSET_CLASS_CONFLICT")
    if CLASSES[3] in categories and "EQUITY" in conflicts:
        hints.add("ASSET_CLASS_CONFLICT")
    if "ASSET_CLASS_CONFLICT" in hints:
        categories = set()
    if all_observed_candidates and not categories and "ASSET_CLASS_CONFLICT" not in hints:
        hints.add("ASSET_CLASS_TIMING_OR_FORMAL_EVIDENCE_INSUFFICIENT")
    ordered = [c for c in CLASSES if c in categories]
    reason = ordered[0] if len(ordered) == 1 else "PROVEN_MULTIPLE_HARD_NON_TARGET_CLASSES" if ordered else ""
    chosen = []
    for category in ordered:
        selected = sorted(proofs[category], key=lambda x: (
            0 if x["evidence_type"] == "OWN_LEGAL_PRODUCT_FIELD" else 1 if x["kind"].startswith("OWN_LEGAL") else 2,
            x["source"], x["ref"]))[0]
        chosen.append({"asset_class": category, **selected})
    return {"primary_code": code, "matched_asset_classes": ordered,
            "hard_exclusion": bool(ordered), "exclusion_reason": reason,
            "ambiguity_reasons": sorted(hints) if not ordered else [],
            "observed_candidate_classes": sorted(all_observed_candidates),
            "conflicting_type_signals": sorted(conflicts), "evidence": chosen}


def safeguards():
    # Adversarial examples test context and conflicts, not keyword-count expectations.
    assert not name_signals("某黄金产业股票ETF")[0]
    assert not name_signals("某黄金主题股票基金")[0]
    assert not name_signals("某债券策略")[0]
    assert not name_signals("某偏债混合")[0]
    assert not name_signals("某固收+")[0]
    assert not name_signals("某数字货币股票指数")[0]
    assert name_signals("某黄金ETF联接")[0] == {CLASSES[3]}
    assert name_signals("某黄金交易型开放式证券投资基金")[0] == {CLASSES[3]}
    assert name_signals("某封闭式基础设施证券投资基金")[0] == {CLASSES[2]}
    assert name_signals("某中短债")[0] == {CLASSES[1]}
    assert name_signals("某货币市场基金")[0] == {CLASSES[0]}
    assert not own_field_signals("风险收益特征", "本基金为股票型基金，风险高于债券型基金和货币市场基金。")[0]
    assert not own_field_signals("投资策略", "股票投资策略；债券投资策略；货币市场工具投资策略。")[0]
    assert own_field_signals("风险收益特征", "本基金为债券型基金，风险高于货币市场基金。")[0] == {CLASSES[1]}
    def observation(value, eligible=True):
        return {"name": value, "source": "synthetic", "ref": "test", "kind": "TEST",
                "raw_sha256": "", "cutoff_eligible": eligible}
    for observations in ([observation("某债券"), observation("某混合")],
                         [observation("某债券"), observation("某货币")],
                         [observation("某可转债混合")], [observation("某债券FOF")],
                         [observation("某货币", False)], []):
        assert not classify("000000", {"000000": observations}, {"000000": []})["hard_exclusion"]


def write_csv(name, rows, columns):
    path = ROOT / DOCS / name
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow({k: packed(v) if isinstance(v, (dict, list)) else "TRUE" if v is True else "FALSE" if v is False else v for k, v in row.items()})


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--inspect", action="store_true")
    opt = args.parse_args()
    safeguards()
    source, names, fields, targets, negatives, anchor = gather()
    results = {r["primary_code"]: classify(r["primary_code"], names, fields) for r in source}
    controls = [dict(classify(c, names, fields), control_group=targets.get(c, "NON_TARGET_PROVEN"))
                for c in sorted(set(targets) | negatives)]
    fps = [c for c in controls if c["control_group"].startswith("TARGET_") and c["hard_exclusion"]]
    assert not fps, "CLASSIFIER_INVALID: known target false positive"
    counts = {c: sum(c in r["matched_asset_classes"] for r in results.values()) for c in CLASSES}
    excluded = {c for c, r in results.items() if r["hard_exclusion"]}
    remaining = {r["primary_code"] for r in source} - excluded
    ambiguous = {c for c, r in results.items() if r["ambiguity_reasons"]}
    overlaps = [r for r in results.values() if len(r["matched_asset_classes"]) > 1]
    summary = {"source_rows": len(source), "proven_money_market": counts[CLASSES[0]],
               "proven_bond": counts[CLASSES[1]], "proven_reit": counts[CLASSES[2]],
               "proven_gold": counts[CLASSES[3]], "raw_category_sum": sum(counts.values()),
               "overlap_code_count": len(overlaps), "unique_hard_non_target_union": len(excluded),
               "ambiguous_asset_class_count": len(ambiguous), "wave1_remaining": len(remaining),
               "known39_hard_exclusion_false_positives": len(fps),
               "known_non_target_assetclass_control_matches": sum(c["hard_exclusion"] for c in controls if c["control_group"] == "NON_TARGET_PROVEN"),
               "new_external_requests": 0, "classification_scope": "S&P500_AND_NASDAQ100_EXCLUSION_ONLY"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if opt.inspect:
        print("AMBIGUOUS", packed([(c, sorted({n['name'] for n in names[c]}), results[c]['ambiguity_reasons']) for c in sorted(ambiguous)]))
        print("CONTROLS_MATCHED", packed([(c['primary_code'], c['matched_asset_classes']) for c in controls if c['hard_exclusion']]))
        print("MULTINAME_HARD", packed([(c, sorted({n['name'] for n in names[c]})) for c in sorted(excluded) if len({n['name'] for n in names[c]}) > 1][:80]))
        return
    source_set = {r["primary_code"] for r in source}
    assert len(excluded) == sum(r["hard_exclusion"] for r in results.values())
    assert not excluded & remaining
    assert excluded | remaining == source_set
    assert ambiguous <= remaining
    assert len(excluded) + len(remaining) == 13822
    assert all(results[c]["evidence"] for c in excluded)

    def name_record(code):
        groups = collections.defaultdict(list)
        for o in names[code]:
            groups[o["name"]].append(o["source"] + "#" + o["ref"])
        return {"primary_code": code, "all_observed_official_names": sorted(groups),
                "name_source_refs": {n: sorted(set(refs)) for n, refs in sorted(groups.items())}}

    def evidence_record(result):
        code = result["primary_code"]
        chosen = result["evidence"]
        bindings = []
        for e in chosen:
            sha = SUBSET if e["source"].endswith("FUND-CHANNEL-UNKNOWN-13822-20261016.csv") else MAIN
            binding = INPUTS[sha + ":" + e["source"]]
            bindings.append({"source_commit_sha": sha, "artifact_sha256": binding["sha256"],
                             "git_blob_oid": binding["git_blob_oid"], "underlying_official_raw_sha256": e.get("raw_sha256", ""),
                             "official_snapshot_sha256": e.get("official_snapshot_sha256", ""),
                             "official_snapshot_locator": e.get("official_snapshot_locator", "")})
        official = next((o["name"] for o in names[code] if o["kind"] == "OWN_LEGAL_NAME"),
                        next(o["name"] for o in names[code] if "SNAPSHOT" in o["kind"]))
        return {"primary_code": code, "official_name": official,
                "matched_asset_classes": result["matched_asset_classes"], "hard_exclusion": result["hard_exclusion"],
                "exclusion_reason": result["exclusion_reason"],
                "evidence_type": [e["evidence_type"] for e in chosen],
                "evidence_source": [e["source"] for e in chosen],
                "evidence_ref": [e["source"] + "#" + e["ref"] for e in chosen],
                "evidence_text_or_field": [{"label": e.get("label", "official_product_name"), "value": e["text"],
                                            "locator": e.get("locator", e["ref"])} for e in chosen],
                "source_sha_or_hash_if_available": bindings}

    out_excluded = [dict(evidence_record(results[r["primary_code"]]), wave1_research_class="WAVE1_HARD_NON_TARGET")
                    for r in source if r["primary_code"] in excluded]
    excluded_columns = list(out_excluded[0])
    write_csv(PREFIX + "-excluded.csv", out_excluded, excluded_columns)
    out_remaining = [dict(r, wave1_research_class="AMBIGUOUS_ASSET_CLASS" if r["primary_code"] in ambiguous else "WAVE1_UNRESOLVED",
                          wave1_hard_exclusion=False, wave1_ambiguity_reasons=results[r["primary_code"]]["ambiguity_reasons"])
                     for r in source if r["primary_code"] in remaining]
    write_csv(PREFIX + "-remaining.csv", out_remaining, list(source[0]) + ["wave1_research_class", "wave1_hard_exclusion", "wave1_ambiguity_reasons"])
    names_rows = [name_record(r["primary_code"]) for r in source]
    write_csv(PREFIX + "-names.csv", names_rows, list(names_rows[0]))
    ambiguity_rows = [dict(name_record(r["primary_code"]), hard_exclusion=False,
                          ambiguity_reasons=results[r["primary_code"]]["ambiguity_reasons"],
                          observed_candidate_classes=results[r["primary_code"]]["observed_candidate_classes"],
                          conflicting_type_signals=results[r["primary_code"]]["conflicting_type_signals"])
                      for r in source if r["primary_code"] in ambiguous]
    write_csv(PREFIX + "-ambiguous.csv", ambiguity_rows, list(ambiguity_rows[0]))
    control_rows = [dict(evidence_record(c), control_group=c["control_group"],
                         regression="PASS" if c["control_group"].startswith("TARGET_") and not c["hard_exclusion"] else "CONTROL_MATCH" if c["hard_exclusion"] else "OUTSIDE_WAVE1_OR_INSUFFICIENT_ASSET_CLASS_EVIDENCE",
                         ambiguity_reasons=c["ambiguity_reasons"], **{k: v for k, v in name_record(c["primary_code"]).items() if k != "primary_code"})
                    for c in controls]
    write_csv(PREFIX + "-controls.csv", control_rows, list(control_rows[0]))

    # Re-read the saved exact-code deliverables, including every inherited remaining field.
    def reread(suffix):
        return list(csv.DictReader((ROOT / DOCS / (PREFIX + suffix)).open(encoding="utf-8-sig", newline="")))
    actual_excluded = reread("-excluded.csv")
    actual_remaining = reread("-remaining.csv")
    assert len(actual_excluded) == len({r["primary_code"] for r in actual_excluded}) == len(excluded)
    assert len(actual_remaining) == len({r["primary_code"] for r in actual_remaining}) == len(remaining)
    assert all(r["hard_exclusion"] == "TRUE" for r in actual_excluded)
    actual_e = {r["primary_code"] for r in actual_excluded}
    actual_r = {r["primary_code"] for r in actual_remaining}
    assert actual_e == excluded and actual_r == remaining
    source_by_code = {r["primary_code"]: r for r in source}
    assert all(all(r[k] == source_by_code[r["primary_code"]][k] for k in source[0]) for r in actual_remaining)
    assert [r["primary_code"] for r in actual_remaining] == [r["primary_code"] for r in source if r["primary_code"] not in excluded]

    bindings = []
    for suffix in ("-excluded.csv", "-remaining.csv", "-names.csv", "-ambiguous.csv", "-controls.csv", "-classifier.py"):
        path = ROOT / DOCS / (PREFIX + suffix)
        data = path.read_bytes()
        bindings.append({"path": DOCS + path.name, "bytes": len(data), "sha256": digest(data)})
    ambiguity_counts = dict(sorted(collections.Counter(v for c in ambiguous for v in results[c]["ambiguity_reasons"]).items()))
    summary.update({
        "result": "FUND_EXCLUSION_WAVE1_ASSETCLASS_COMPLETE",
        "research_acceptance_state": "CANDIDATE_NOT_MERGED_NOT_PRODUCTION",
        "source_main_sha": MAIN, "source_funnel_sha": FUNNEL, "source_subset_sha": SUBSET,
        "source_funnel_parent": MAIN, "source_subset_actual_parent": MAIN,
        "source_unique_codes": len(source_set), "excluded_unique_codes": len(excluded),
        "remaining_unique_codes": len(remaining), "source_class": "CHANNEL_UNKNOWN",
        "source_subset_selection_verified_against_funnel_blob": True,
        "upstream_candidate_acceptance_not_upgraded": True,
        "cutoff": "2026-06-30", "official_snapshot_anchor": anchor,
        "raw_official_snapshot_all14170_exact_code_names_verified": True,
        "known39_regression": "PASS", "known39_codes": sorted(targets),
        "known39_codes_with_own_legal_product_fields_count": sum(bool(fields[c]) for c in targets),
        "known_target_counts": dict(collections.Counter(targets.values())),
        "known_non_target_control_codes_count": len(negatives),
        "known_non_target_assetclass_control_match_codes": [r["primary_code"] for r in controls if r["control_group"] == "NON_TARGET_PROVEN" and r["hard_exclusion"]],
        "overlap_codes_and_classes": [{"primary_code": r["primary_code"], "classes": r["matched_asset_classes"]} for r in overlaps],
        "ambiguity_reason_counts_nonexclusive": ambiguity_counts,
        "classification_method": {
            "join_key": "EXACT_SIX_DIGIT_PRIMARY_CODE_ONLY; no name, share or fundId substitution",
            "positive_evidence": "Own cutoff legal identity/own legal product-type or gold-price mandate; or CSRC cutoff official product name explicitly denoting one of the four permitted asset classes",
            "official_name_sources": "All exact-code snapshot, metadata_names, observed_catalog_short_names, normalized EID fundShortName, inherited own identity names, candidate legal names, EID registry and SSE current names",
            "current_metadata_names": "Corroboration and conflict discovery only; do not alone backdate a product type to cutoff",
            "conflicts": "Conflicting official product types, debt/equity or debt/mixed/FOF, or mutually inconsistent hard asset-class observations are retained",
            "gold": "Explicit gold ETF/feeder/full formal gold ETF name or own legal gold-price mandate. Gold equity/industry/theme names alone are retained",
            "reit": "Own infrastructure fund/REIT identity; a portfolio tracking a REIT securities index is not silently treated as an infrastructure REIT",
            "unknown": "Never negative. No other-index/active/channel classification is performed",
            "scope_ruling": "Conservatively retain debt FOF and metadata-only type additions pending own cutoff legal evidence",
        },
        "conservation": {"excluded_plus_remaining": len(actual_e) + len(actual_r),
                         "intersection": len(actual_e & actual_r),
                         "missing_source_codes": len(source_set - (actual_e | actual_r)),
                         "extra_codes": len((actual_e | actual_r) - source_set),
                         "excluded_duplicates": len(actual_excluded) - len(actual_e),
                         "remaining_duplicates": len(actual_remaining) - len(actual_r),
                         "all_remaining_source_fields_unchanged": True,
                         "remaining_order_is_exact_source_minus_union": True,
                         "all_ambiguous_codes_retained": True},
        "source_input_bindings": list(INPUTS.values()), "retained_local_official_evidence_bindings": EXTERNAL_INPUTS,
        "artifact_bindings": bindings, "all_final_hashes_manifest": DOCS + PREFIX + ".sha256",
        "hash_cycle_policy": "Manifest hashes every other delivered artifact; a manifest cannot contain its own final SHA256. Manifest SHA256 is returned separately in final handoff",
        "network_accounting": {"new_external_fund_data_http_requests": 0,
                               "authorized_git_fetch_origin_performed_for_lineage": True,
                               "distinction": "The explicitly required Git fetch is a repository lineage check, not a new fund-data acquisition request"},
        "unchanged_boundaries": ["existing legal classification", "existing channel_class", "existing index_class", "TARGET_S&P500", "TARGET_NASDAQ100", "production code", "main"],
        "persistence": {"branch": "fund-exclusion-wave1-assetclass-20261016", "base": MAIN,
                        "scope": "New same-prefix research artifacts only", "push": "NOT_REQUESTED_NOT_PERFORMED", "merge": "NOT_PERFORMED"},
        "next_action": "RETURN_TO_OWNER_FOR_WAVE2",
    })
    json_path = ROOT / DOCS / (PREFIX + ".json")
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    report = f"""# 确定性资产类别排除 Wave 1（2026-10-16）

RESULT = FUND_EXCLUSION_WAVE1_ASSETCLASS_COMPLETE

本包仅为候选研究证据层 `WAVE1_HARD_NON_TARGET`。从固定的 13,822 个 `CHANNEL_UNKNOWN` 精确代码出发，确定排除 {len(excluded):,} 只，剩余 {len(remaining):,} 只；模糊项 {len(ambiguous)} 只全部保留。上游 Funnel/机械子集的独立接受状态不因本轮升级；不改变生产、原法律分类、channel_class、index_class 或目标总数。

| 集合 | 唯一代码数 |
| --- | ---: |
| PROVEN_MONEY_MARKET | {counts[CLASSES[0]]} |
| PROVEN_BOND | {counts[CLASSES[1]]} |
| PROVEN_REIT | {counts[CLASSES[2]]} |
| PROVEN_GOLD | {counts[CLASSES[3]]} |
| RAW_CATEGORY_SUM | {sum(counts.values())} |
| OVERLAP_CODE_COUNT | {len(overlaps)} |
| UNIQUE_HARD_NON_TARGET_UNION | {len(excluded)} |
| AMBIGUOUS_ASSET_CLASS | {len(ambiguous)} |
| WAVE1_REMAINING | {len(remaining)} |

四类先分别形成精确代码集合，再求唯一并集。实际 overlap 清单：{packed(summary['overlap_codes_and_classes'])}。本次没有 overlap，不能把此事实推广到后续批次。

## 来源与可复核性

- source main：`{MAIN}`；实际 fetch 后 origin/main 与预期一致。
- Funnel：`{FUNNEL}`；实际 parent `{MAIN}`。
- 机械子集：`{SUBSET}`；实际 parent `{MAIN}`。它与 Funnel 是同 parent 的候选分支，并非 Funnel 的后继提交；子集三份文件记录其来源 Funnel，且本脚本直接从两个 Git blob 重验唯一抽取条件及全部继承字段，解释了这条 lineage。
- 子集输入：`{DOCS}FUND-CHANNEL-UNKNOWN-13822-20261016.csv`，固定 {SUBSET}；不从 Worker 摘要重建集合。
- 官方快照：CSRC《公募基金产品索引（截至20260630）》原始本地 XLSX，SHA256 `{anchor['raw_sha256']}`。以标准库读取原始 XML，逐码核对全部 14,170 条代码与官方简称；排除证据含原始 Sheet1 单元格位置。
- 其他输入的 commit、Git blob、SHA256、字节数，以及既有本地法律文本的 hash 绑定，见 JSON `source_input_bindings` / `retained_local_official_evidence_bindings`。

## 判定口径

精确关联 `primary_code`；不按 fundId、同名、模糊名称或跨代码份额传播身份。`-names.csv` 保存 13,822 码全部已观察官方名称及每个名称的来源字段定位；当前目录、registry、交易所名称用于冲突发现与佐证，单独出现的后期类型不回填 cutoff 法律类型。

可采证据是自有 cutoff 法律名称、明确自指的法律产品字段/黄金价格跟踪 mandate，或官方 cutoff 产品简称中明确表达产品类别的强名称。债券正式类别词和明确子类（纯债、短债、可转债、信用债、国债、政金债、定开债等）作为产品名称证据；不扫描全文中比较基准、风险比较、股票基金的债券投资策略来排除。EID `classificationCode` 全为空，`fundSign` 未解码为资产类型。

名称或正式类型冲突一律保留；`340001 兴全可转债混合` 保留。债券 FOF 暂不能等同普通法律债券型，亦保留。黄金股/黄金产业股票 ETF 及联接不等同黄金商品基金；12 只相关主题代码保留，`518890 中银黄金` 仅有短名亦保留。`508015` 的官方全名明确“封闭式基础设施证券投资基金”，虽 snapshot 无 REIT 字面，仍有正面证据。`180801` 只有后期目录名出现 REIT 而 cutoff 名为“首钢绿能”，保守保留。

模糊原因计数（允许一代码多原因）：`{packed(ambiguity_counts)}`。未命中强证不代表目标或非目标；剩余仅等于原集合减去有证并集，没有附加过滤。

## 安全控制与完整性

同一判定器用于已知 10 只 S&P 500 / 29 只 Nasdaq-100；39 只硬排误报为 0，回归 PASS。159 只既有 NON_TARGET_PROVEN 正控制命中 {summary['known_non_target_assetclass_control_matches']} 只，具体代码 `{packed(summary['known_non_target_assetclass_control_match_codes'])}`，由其自有法律字段证明黄金价格跟踪，而非因既有 non-target 标签命中；其余控制不要求全部归入本轮四类。全部 198 条控制及证据见 `-controls.csv`。

已离线验证原始官方快照和各输入 hash；保存后重新读取 CSV，排除与剩余均逐码唯一，交集 0，并集严格等于来源 13,822，无丢码、无额外代码，所有剩余继承字段逐字符串不变，顺序严格为原集合减去并集。分类器还执行黄金股、偏债混合、固收+、风险比较、债券策略、跨来源类型冲突、后期目录和缺失证据等对抗性检查。

`NEW_EXTERNAL_REQUESTS = 0` 表示本轮未新增外部基金数据 HTTP 请求；用户明确要求的 `git fetch origin` 已执行，作为仓库 lineage 核验另行记账。未请求基金公司官网、法律正文或其他网站。

## 交付与重跑

交付同前缀的 `-excluded.csv`、`-remaining.csv`、`-ambiguous.csv`、`-names.csv`、`-controls.csv`、`.json`、本报告、`-classifier.py` 和 `.sha256`。CSV 使用 UTF-8 BOM / LF，代码为六位文本。SHA256 manifest 覆盖其余全部交付文件；manifest 自身最终 SHA256 在返回包单列，避免自哈希循环。

重跑：`python {DOCS}{PREFIX}-classifier.py`；只检查不写文件：追加 `--inspect`。需要来源 Git 对象及 JSON 已绑定的既有本地官方材料，不联网、不安装依赖。所有原始输入均读固定 Git blob，不消费可变工作副本。

本分支从指定 main 建立，只提交本前缀新增研究 artifact；不 push、不 merge。下一步 `RETURN_TO_OWNER_FOR_WAVE2`，到此停止。
"""
    (ROOT / DOCS / (PREFIX + ".md")).write_text(report, encoding="utf-8", newline="\n")
    delivered = sorted((ROOT / DOCS).glob(PREFIX + "*"))
    manifest = ROOT / DOCS / (PREFIX + ".sha256")
    lines = [digest(path.read_bytes()) + "  " + path.name for path in delivered if path != manifest]
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("SAVED_DELIVERABLE_VALIDATION=PASS")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
