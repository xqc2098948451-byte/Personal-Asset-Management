"""Offline exact-code reconciliation. Applies immutable accepted policy functions.

No new product/index exclusion rule; only partition checks, inherited evidence,
conservative conflict retention and research routing. Never calls source writers.
"""
import argparse
import collections
import csv
import hashlib
import io
import itertools
import json
import pathlib
import re
import subprocess
csv.field_size_limit(16 * 1024 * 1024)

MAIN = "a949d88ca81d8994a033aa795a80c85876ac7181"
FUNNEL = "803a4502ae47e21f1d50685530a3a1e30e4520d4"
SUBSET = "39918b3148e75f93250e9fb94743cbf7d12ee05a"
R1 = "36d7ecc230d47851b7fcace8df7161a0015da8c7"
PARENT = "02d24b7125fc294bf04a5c945954f8075ec377d1"
DOCS = "docs/work-units/"
PREFIX = "FUND-FINAL-RECONCILIATION-20261016"
FINAL = "FUND-FINAL-IDENTIFICATION-INPUT-20261016.csv"
TERMINAL = "FUND-FINAL-TERMINAL-EXCLUSIONS-20261016.csv"
BRANCH = "fund-final-reconciliation-20261016"
ROOT = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
WAVES = (
    ("WAVE1", "c3e6e75887e987e9228bcc4b27f16d12bb84bebf", "FUND-EXCLUSION-WAVE1-ASSETCLASS-20261016", 3993, 9829),
    ("WAVE2_R2", "2791666ca2c0c268bd3d6a656e92f9f4b6e37b47", "FUND-EXCLUSION-WAVE2-R2-20261016", 2377, 7452),
    ("WAVE3", "0b18c77f5b9bdba0c12883cccb2d0d089dda08ae", "FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016", 533, 6919),
    ("WAVE4", "88548124074e036e3425358dd45603a180aa5486", "FUND-EXCLUSION-WAVE4-ACTIVE-NONINDEX-20261016", 5204, 1715),
    ("WAVE5", PARENT, "FUND-EXCLUSION-WAVE5-EXCHANGE-ONLY-20261016", 50, 1665))
ROUTES = ("A_EXPLICIT_SP500_OR_NDX100_SIGNAL", "B_ETF_FEEDER_OR_INDEX_FUND", "C_FOF_OR_TARGET_ETF_WRAPPER", "D_INDEX_OR_PASSIVE_RELATION_UNRESOLVED", "E_CHANNEL_UNRESOLVED", "F_NAME_OR_CUTOFF_CONFLICT", "G_NO_SUFFICIENT_CLASSIFICATION")
EXCLUDE = "EARLY_BRANCH_TERMINAL_EXCLUDE"
REQUIRED = "EARLY_BRANCH_FINAL_IDENTIFICATION_REQUIRED"
CONFLICT = "EARLY_BRANCH_CONFLICT"

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

def norm(text):
    return re.sub(r"\s+", "", text).upper().replace("（", "(").replace("）", ")").replace("－", "-").replace("–", "-")

def codes(rows):
    result = [r["primary_code"] for r in rows]
    assert len(result) == len(set(result)) and all(re.fullmatch(r"\d{6}", c) for c in result), "DUPLICATE_OR_INVALID_PRIMARY_CODE"
    return set(result)

def partition(previous, excluded, remaining, prior_excluded=()):
    duplicate = set(prior_excluded) & excluded
    if duplicate:
        raise ValueError("RECONCILIATION_FAIL_DUPLICATE_EXCLUSION:" + packed(sorted(duplicate)))
    if excluded & remaining or excluded | remaining != previous:
        raise ValueError("RECONCILIATION_FAIL_WAVE_PARTITION:" + packed({"intersection": sorted(excluded & remaining), "missing": sorted(previous - excluded - remaining), "extra": sorted((excluded | remaining) - previous)}))
    return set(prior_excluded) | excluded

def choose_early(old, policy_results, extra_conflicts):
    conflicts = list(extra_conflicts)
    for i, result in enumerate(policy_results, 1):
        if result.get("cutoff_conflict") or result.get("conflicts") or "ASSET_CLASS_CONFLICT" in result.get("ambiguity_reasons", []):
            conflicts.append({"type": "CURRENT_ACCEPTED_POLICY_CONFLICT", "policy": WAVES[i - 1][0], "details": result.get("conflicts", result.get("ambiguity_reasons", []))})
    active = policy_results[3]
    if old["index_class"] == "NON_INDEX_ACTIVE" and active.get("passive_protection"):
        conflicts.append({"type": "LEGACY_ACTIVE_VS_CURRENT_PASSIVE_PROTECTION"})
    if old["index_class"] in ("STRICT_PASSIVE_INDEX", "ETF_FEEDER") and active["hard_exclusion"]:
        conflicts.append({"type": "LEGACY_PASSIVE_VS_CURRENT_ACTIVE_RESULT"})
    positives = [WAVES[i][0] for i, result in enumerate(policy_results) if result["hard_exclusion"]]
    if conflicts:
        return {"status": CONFLICT, "terminal_stage": "", "positive_policy_stages": positives, "conflicts": conflicts, "reason": "EARLY_CLASSIFICATION_OR_CURRENT_EVIDENCE_CONFLICT_REQUIRES_IDENTIFICATION"}
    # A positive current asset/other-index/active proof can resolve an older
    # UNKNOWN label. UNKNOWN itself is never exclusion evidence.
    for i in (4, 0, 1, 2, 3):
        if policy_results[i]["hard_exclusion"]:
            return {"status": EXCLUDE, "terminal_stage": WAVES[i][0], "positive_policy_stages": positives, "conflicts": [], "reason": "REVALIDATED_" + WAVES[i][0] + "_POSITIVE_EVIDENCE"}
    if old["index_class"] == "NON_INDEX_ACTIVE" or old["channel_class"] == "EXCHANGE_ONLY":
        return {"status": CONFLICT, "terminal_stage": "", "positive_policy_stages": [], "conflicts": [{"type": "LEGACY_TERMINAL_CLAIM_NOT_REPROVEN_UNDER_CURRENT_POLICY"}], "reason": "LEGACY_TERMINAL_CLAIM_NOT_REPROVEN"}
    return {"status": REQUIRED, "terminal_stage": "", "positive_policy_stages": [], "conflicts": [], "reason": "PASSIVE_FEEDER_WRAPPER_OR_INSUFFICIENT_POSITIVE_TERMINAL_EVIDENCE"}

class Reader:
    def __init__(self):
        self.bindings, self.local, self.cache = {}, {}, {}

    def raw(self, path, revision=MAIN):
        path = path if path.startswith(DOCS) else DOCS + path
        key = revision + ":" + path
        raw = git("show", key)
        self.bindings[key] = {"source_sha": revision, "path": path, "sha256": sha(raw), "bytes": len(raw), "git_blob_oid": git("rev-parse", key).decode().strip()}
        return raw

    def read(self, path, revision=MAIN):
        path = path if path.startswith(DOCS) else DOCS + path
        key = revision + ":" + path
        if key not in self.cache:
            raw = self.raw(path, revision)
            self.cache[key] = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))) if path.endswith(".csv") else json.loads(raw)
        return self.cache[key]

    def verify_git(self, binding):
        key = binding["source_sha"] + ":" + binding["path"]
        if key not in self.bindings:
            self.raw(binding["path"], binding["source_sha"])
        actual = self.bindings[key]
        assert actual["sha256"] == binding["sha256"]
        if "bytes" in binding:
            assert actual["bytes"] == binding["bytes"]
        if "git_blob_oid" in binding:
            assert actual["git_blob_oid"] == binding["git_blob_oid"]

    def local_bytes(self, binding, role):
        path = binding.get("path", binding.get("raw_path"))
        digest = binding.get("sha256", binding.get("raw_sha256"))
        raw = pathlib.Path(path).read_bytes()
        assert sha(raw) == digest, path
        if "bytes" in binding:
            assert len(raw) == binding["bytes"]
        self.local[path] = {"path": path, "sha256": digest, "bytes": len(raw), "role": role}
        return raw

def fixed_modules(reader):
    modules = []
    for _, revision, prefix, _, _ in WAVES:
        path = DOCS + prefix + "-classifier.py"
        namespace = {"__name__": "immutable_policy_readonly"}
        exec(compile(reader.raw(path, revision), path, "exec"), namespace)
        modules.append(namespace)
    return modules

def load_partition(reader):
    assert git("rev-parse", "origin/main").decode().strip() == MAIN, "BLOCKED_BY_MAIN_DRIFT"
    for revision in (MAIN, FUNNEL, SUBSET, R1, *(r[1] for r in WAVES)):
        assert git("cat-file", "-t", revision).strip() == b"commit", "BLOCKED_BY_MISSING_LINEAGE_OBJECT"
    fixed_rows = reader.read("FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv")
    all_fixed = codes(fixed_rows)
    legal = reader.read("FUND-TARGET-CLOSURE-20261016-legal-classifications.json")["rows"]
    cases = reader.read("FUND-CANDIDATE264-20261016-cases.json")["rows"]
    targets = {r["primary_code"]: r["classification"] for r in legal if r["classification"].startswith("TARGET_")}
    old_negative = {r["primary_code"] for r in legal if r["classification"] == "NON_TARGET_PROVEN"}
    added_negative = {r["primary_code"] for r in cases if r["decision"] == "NON_TARGET_PROVEN"}
    assert len(all_fixed) == 14170 and len(old_negative) == 45 and len(added_negative) == 114 and not old_negative & added_negative
    negatives = old_negative | added_negative
    assert collections.Counter(targets.values()) == {"TARGET_S&P500": 10, "TARGET_NASDAQ100": 29}
    assert not set(targets) & negatives and set(targets) | negatives <= all_fixed
    U = all_fixed - set(targets) - negatives
    funnel = reader.read("FUND-OTC-INDEX-FUNNEL-20261016.csv", FUNNEL)
    assert codes(funnel) == U and len(funnel) == len(U) == 13972
    fixed_map = {r["primary_code"]: r for r in fixed_rows}
    assert all(r["snapshot_name"] == fixed_map[r["primary_code"]]["snapshot_name"] for r in funnel)
    channel_counts = collections.Counter(r["channel_class"] for r in funnel)
    assert channel_counts == {"OTC_ONLY": 123, "EXCHANGE_ONLY": 9, "DUAL_CHANNEL": 18, "CHANNEL_UNKNOWN": 13822}
    early = [r for r in funnel if r["channel_class"] != "CHANNEL_UNKNOWN"]
    unknown = reader.read("FUND-CHANNEL-UNKNOWN-13822-20261016.csv", SUBSET)
    K, X = codes(early), codes(unknown)
    if K & X or K | X != U:
        raise ValueError("RECONCILIATION_FAIL_FUNNEL_PARTITION")
    assert len(K) == 150 and len(X) == 13822
    fmap = {r["primary_code"]: r for r in funnel}
    assert all(all(r[k] == fmap[r["primary_code"]][k] for k in funnel[0]) for r in unknown)
    assert [r["primary_code"] for r in unknown] == [r["primary_code"] for r in funnel if r["channel_class"] == "CHANNEL_UNKNOWN"]
    old_141_index = collections.Counter(r["index_class"] for r in early if r["channel_class"] in ("OTC_ONLY", "DUAL_CHANNEL"))
    assert sum(old_141_index.values()) == 141
    pipeline, union, previous = [], set(), X
    for label, revision, prefix, excluded_count, remaining_count in WAVES:
        meta = reader.read(prefix + ".json", revision)
        assert meta["result"].endswith("_COMPLETE")
        for binding in meta.get("artifact_bindings", meta.get("stable_artifact_bindings", [])):
            raw = reader.raw(binding["path"], revision)
            assert sha(raw) == binding["sha256"] and len(raw) == binding["bytes"]
        if "stable_artifact_bindings" in meta:
            review = reader.read(prefix + "-accuracy-review.json", revision)
            assert review["status"] == meta["independent_accuracy_review"] == "PASS" and review["reviewed_stable_artifact_bindings"] == meta["stable_artifact_bindings"]
        for binding in meta.get("source_input_bindings", []):
            reader.verify_git(binding)
        for binding in meta.get("retained_local_official_evidence_bindings", []):
            if binding.get("path") not in reader.local:
                reader.local_bytes(binding, "INHERITED_OFFICIAL_EVIDENCE_BINDING")
        excluded = reader.read(prefix + "-excluded.csv", revision)
        remaining = reader.read(prefix + "-remaining.csv", revision)
        E, R = codes(excluded), codes(remaining)
        assert len(E) == excluded_count and len(R) == remaining_count
        union = partition(previous, E, R, union)
        assert all(r["hard_exclusion"].upper() == "TRUE" for r in excluded)
        pipeline.append({"stage": label, "revision": revision, "prefix": prefix, "input_codes": previous, "excluded": excluded, "remaining": remaining, "E": E, "R": R})
        previous = R
    assert len(union) == 12157 and len(previous) == 1665 and union | previous == X
    for a, b in itertools.combinations(pipeline, 2):
        assert not a["E"] & b["E"]
    return fixed_rows, targets, negatives, U, funnel, early, unknown, pipeline, dict(channel_counts), dict(old_141_index)

def revalidate_early(reader, modules, early, raw_names, own_fields):
    w1, w2, w3, w4, w5 = modules
    K = codes(early)
    bindings = {b["path"]: b for b in w1["INPUTS"].values()}
    observations = {c: [w2["validate_reference"](c, o["name"], o["source"] + "#" + o["ref"], bindings) for o in raw_names[c]] for c in K}
    structured = collections.defaultdict(list)
    for c in K:
        for f in own_fields[c]:
            structured[c].append({"label": f["label"], "text": f["text"], "evidence_level": "C", "evidence_ref": f["source"] + "#" + f["ref"], "raw_sha256": f["raw_sha256"], "current_only": False})
    # Preserve the original Wave4 load_inputs preparation, including legal QDII
    # membership. It decorates proven activity and never creates activity alone.
    appendix_name = "FUND-CANDIDATE264-20261016-legal-qdii-positive-appendix.json"
    for i, row in enumerate(reader.read(appendix_name)["rows"]):
        c = row["primary_code"]
        if c not in K or not row["accepted"]:
            continue
        assert row["own_main_code_verified"] and row["own_identity_table"]["fund_main_code"] == c
        reader.local_bytes(row["raw"], "ACCEPTED_OWN_LEGAL_QDII_MEMBERSHIP")
        structured[c].append({"role": "QDII_LEGAL_MEMBERSHIP", "evidence_level": "C", "text": row["basis_kind"], "evidence_ref": DOCS + appendix_name + "#/rows/" + str(i), "raw_sha256": row["raw"]["sha256"]})
    for i, r in enumerate(reader.read("FUND-BULK-PATH-20261016-sse-index-relations.csv"), 2):
        if r["fund_code"] in K:
            structured[r["fund_code"]].append({"index_name": r["index_name"], "index_code": r["index_code"], "evidence_level": "B", "evidence_ref": DOCS + "FUND-BULK-PATH-20261016-sse-index-relations.csv#row=" + str(i), "current_only": True, "raw_sha256": r["raw_sha256"]})
    metadata = reader.read("FUND-EID-METADATA-20261016-normalized-metadata.csv")
    organs = {w4["norm"](r["organName"]) for r in metadata if r["fundCode"] in K and r["organName"]}
    organs |= {re.sub(r"基金(?:管理.*)?$", "", x) for x in organs}
    w4["MANAGERS"] = sorted(set(w4["MANAGERS"]) | set(w3["ISSUERS"]) | organs, key=len, reverse=True)
    cases = {r["primary_code"]: (i, r) for i, r in enumerate(reader.read("FUND-CANDIDATE264-20261016-cases.json")["rows"])}
    old_evidence = reader.read("FUND-OTC-INDEX-FUNNEL-20261016.json", FUNNEL)["evidence_records"]
    assert K <= set(cases)
    result = {}
    for old in early:
        c = old["primary_code"]
        i, case = cases[c]
        assert case["raw"] == old_evidence[c]["raw"]
        raw = reader.local_bytes(case["raw"], "EARLY_BRANCH_OWN_OFFICIAL_INTERIM_REPORT")
        parser = w5["Rows"]()
        parser.feed(raw.decode("utf-8-sig"))
        report_text = norm(" ".join(parser.texts))
        assert re.search(r"(?:2026|二[〇零0]二六)年?(?:中期|半年度)报告", report_text) and re.search(r"2026(?:年|-)0?6(?:月|-)30日?", report_text), c
        intro, name_count = [], 0
        for row in parser.rows:
            if row["anchor"] != "tabItem1_fundIntro" or row["occurrence_0"] != 0:
                continue
            if norm(row["label"]) == "基金名称":
                name_count += 1
                if name_count > 1:
                    break
            intro.append(row)
        def field(label):
            return next((r["value"] for r in intro if norm(r["label"]) == label), "")
        assert norm(field("基金主代码")) == c
        assert norm(field("基金名称")) == norm(case["observed_report_legal_name"])
        assert case["cutoff"] == "2026-06-30"
        for original in old_evidence[c]["channel"]:
            assert original in intro, (c, original)
        ref = DOCS + "FUND-CANDIDATE264-20261016-cases.json#/rows/" + str(i)
        legal = {"primary_code": c, "name": field("基金名称"), "operation": field("基金运作方式"), "exchange": field("基金份额上市的证券交易所"), "listing_date": w5["date_iso"](field("上市日期")), "raw_listing_date": field("上市日期"), "ref": ref, "fields": intro, "raw": case["raw"]}
        d1 = w1["classify"](c, raw_names, own_fields)
        d2 = w2["classify"](c, observations, structured)
        prior2 = {c: {"cutoff_conflict": "TRUE" if d2["cutoff_conflict"] else "FALSE", "conflict_detail": packed(d2["conflicts"]), "ambiguity_reason": d2["ambiguity_reasons"][0] if d2["ambiguity_reasons"] else ""}}
        d3 = w3["classify"](c, observations, structured, prior2)
        prior3 = {c: {"cutoff_conflict": "TRUE" if d3["cutoff_conflict"] else "FALSE", "conflict_detail": packed(d3["conflicts"]), "ambiguity_reason": d3["ambiguity_reason"]}}
        d4 = w4["classify"](c, observations, structured, prior3, organs)
        d5 = w5["classify"](c, observations[c], [], legal)
        extra = []
        if norm(legal["name"]) != norm(case["legal_name_at_cutoff"]):
            extra.append({"type": "OWN_LATER_REPORT_VS_ACCEPTED_CUTOFF_LEGAL_NAME", "cutoff_name": case["legal_name_at_cutoff"], "report_name": legal["name"]})
        expected_channel = {"OTC_ONLY": (w5["OTC"], w5["DUAL"]), "DUAL_CHANNEL": (w5["DUAL"],), "EXCHANGE_ONLY": (w5["EXCHANGE"],)}[old["channel_class"]]
        if d5["channel_decision"] not in expected_channel:
            extra.append({"type": "LEGACY_CHANNEL_NOT_FULLY_REVALIDATED", "old": old["channel_class"], "current": d5["channel_decision"]})
        policy = [d1, d2, d3, d4, d5]
        decision = choose_early(old, policy, extra)
        result[c] = {**decision, "policy_results": policy, "own_legal_channel_report": legal, "observations": observations[c], "structured": structured[c], "old_channel_class": old["channel_class"], "old_index_class": old["index_class"]}
    for b in w1["INPUTS"].values():
        reader.verify_git(b)
    for b in w1["EXTERNAL_INPUTS"]:
        reader.local_bytes(b, "ORIGINAL_OFFICIAL_SNAPSHOT_OR_LEGAL_CONTROL_TEXT")
    for b in w2["INPUTS"].values():
        reader.verify_git(b)
    for b in w2["LOCAL"].values():
        reader.local_bytes(b, "VALIDATED_OFFICIAL_NAME_REFERENCE")
    return result

def flags_for(names, current_channel, active_context, conflict, own_fields, old_index=""):
    values = [norm(n) for n in names]
    feeder = any("联接" in n for n in values)
    etf = any(re.search(r"ETF|交易型开放式", n) and "联接" not in n and "FOF" not in n and "LOF" not in n for n in values)
    index = any("指数" in n or "INDEX" in n for n in values)
    fof = any("FOF" in n or "基金中基金" in n for n in values)
    enhanced = any("增强" in n and re.search(r"指数|ETF|INDEX", n) for n in values)
    target_relation = bool(active_context.get("target_etf_signal")) or feeder
    target_relation |= any(f.get("relation_type") or f.get("target_etf_relation") or (f.get("label") in ("投资目标", "投资策略") and re.search(r"(?:目标|标的)ETF", norm(f.get("text", "")))) for f in own_fields)
    wrapper = old_index == "PASSIVE_FOF_OR_TARGET_ETF_WRAPPER"
    passive_unresolved = bool(etf or target_relation or active_context.get("passive_protection") or active_context.get("index_context_ambiguous"))
    return {"sp500_strong_signal": any(re.search(r"(?:标普500|标准普尔500|S&P-?500)(?!\d)", n) for n in values),
            "nasdaq100_strong_signal": any(re.search(r"(?:纳斯达克100|纳指100|NASDAQ-?100)(?!\d)", n) for n in values),
            "etf_feeder_signal": feeder, "etf_signal": etf, "index_signal": index,
            "plain_index_signal": index and not (feeder or etf or fof or enhanced), "index_enhanced_signal": enhanced,
            "lof_signal": any(re.search(r"LOF|上市开放式", n) for n in values), "fof_signal": fof,
            "qdii_signal": any("QDII" in n for n in values) or bool(active_context.get("qdii")), "target_etf_relation_signal": target_relation,
            "wrapper_signal": wrapper, "index_or_passive_relation_unresolved": passive_unresolved,
            "channel_unknown": current_channel == "CHANNEL_STILL_UNKNOWN", "cutoff_conflict": bool(conflict)}

def route(flags):
    # A must catch every explicit strong target name even when another flag is
    # present. Remaining conflicts precede structural research routes.
    if flags["sp500_strong_signal"] or flags["nasdaq100_strong_signal"]:
        return ROUTES[0]
    if flags["cutoff_conflict"]:
        return ROUTES[5]
    if flags["etf_feeder_signal"] or flags["index_signal"]:
        return ROUTES[1]
    if flags["fof_signal"] or flags["wrapper_signal"]:
        return ROUTES[2]
    if flags["index_or_passive_relation_unresolved"]:
        return ROUTES[3]
    if flags["channel_unknown"]:
        return ROUTES[4]
    return ROUTES[6]

def write_json(name, value):
    (ROOT / DOCS / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

def write_csv(name, rows, columns):
    with (ROOT / DOCS / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: packed(v) if isinstance(v, (dict, list)) else "TRUE" if v is True else "FALSE" if v is False else v for k, v in row.items()})

def read_csv(name):
    with (ROOT / DOCS / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def run():
    reader = Reader()
    fixed_rows, targets, negatives, U, funnel, early, unknown, pipeline, initial_counts, old_141_index = load_partition(reader)
    modules = fixed_modules(reader)
    w1, w2, _, _, w5 = modules
    _, raw_names, own_fields, old_targets, old_negatives, _ = w1["gather"]()
    assert targets == old_targets and negatives == old_negatives
    early_results = revalidate_early(reader, modules, early, raw_names, own_fields)
    K = codes(early)
    W = set().union(*(wave["E"] for wave in pipeline))
    W5R = pipeline[-1]["R"]
    early_terminal = {c for c, d in early_results.items() if d["status"] == EXCLUDE}
    early_required = {c for c, d in early_results.items() if d["status"] == REQUIRED}
    early_conflict = {c for c, d in early_results.items() if d["status"] == CONFLICT}
    assert len(early_terminal) + len(early_required) + len(early_conflict) == len(K)
    assert early_terminal | early_required | early_conflict == K
    E, F = W | early_terminal, W5R | early_required | early_conflict
    assert not W & K and not E & F and E | F == U
    assert not F & (set(targets) | negatives)
    bindings = {b["path"]: b for b in w1["INPUTS"].values()}
    # Revalidate every official name field used for final routing, including
    # names absent from the initial short-name CSV. No narrative/holdings scan.
    validated_final_names = {}
    for c in sorted(F):
        validated_final_names[c] = [w2["validate_reference"](c, o["name"], o["source"] + "#" + o["ref"], bindings) for o in raw_names[c]]
    for b in w2["INPUTS"].values():
        reader.verify_git(b)
    fixed_map = {r["primary_code"]: (i, r) for i, r in enumerate(fixed_rows, 2)}
    wave4_evidence = {r["primary_code"]: r for r in reader.read(WAVES[3][2] + "-evidence.csv", WAVES[3][1])}
    wave5_evidence = {r["primary_code"]: r for r in reader.read(WAVES[4][2] + "-evidence.csv", PARENT)}
    master = []
    for fi, old in enumerate(funnel, 2):
        c = old["primary_code"]
        observations = raw_names[c]
        def name_rank(o):
            return (0 if o["cutoff_eligible"] and o["kind"].startswith("OWN_LEGAL") else 1 if o["cutoff_eligible"] else 2, o["source"], o["ref"])
        name = min(observations, key=name_rank)["name"]
        all_names = sorted({o["name"] for o in observations})
        current_channel, active_context, conflicts = "CHANNEL_STILL_UNKNOWN", {}, []
        if c in K:
            d = early_results[c]
            current_channel = d["policy_results"][4]["channel_decision"]
            active_context = d["policy_results"][3]
            conflicts = d["conflicts"]
        else:
            if c in wave4_evidence:
                r = wave4_evidence[c]
                active_context = {k: r[k] == "TRUE" for k in ("target_etf_signal", "passive_protection", "index_context_ambiguous")}
                if r["cutoff_conflict"] == "TRUE":
                    conflicts += json.loads(r["conflict_detail"])
            if c in wave5_evidence:
                current_channel = wave5_evidence[c]["channel_decision"]
                conflicts += json.loads(wave5_evidence[c]["channel_conflicts"])
        flags = flags_for(all_names, current_channel, active_context, conflicts, own_fields[c], old["index_class"])
        history = {wave["stage"].lower() + "_decision": "NOT_IN_WAVE_PIPELINE" if c in K else "HARD_EXCLUDE" if c in wave["E"] else "KEEP" if c in wave["R"] else "NOT_REACHED_AFTER_EXCLUSION" for wave in pipeline}
        stage, reason, category = "", "", ""
        refs = [{"source_sha": FUNNEL, "ref": DOCS + "FUND-OTC-INDEX-FUNNEL-20261016.csv#row=" + str(fi), "role": "ORIGINAL_UNRESOLVED_FUNNEL_ROW"},
                {"source_sha": MAIN, "ref": DOCS + "FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv#row=" + str(fixed_map[c][0]), "role": "FIXED_CODE_SNAPSHOT_IDENTITY"}]
        for wave in pipeline:
            if c not in wave["E"]:
                continue
            ei, proof = next((i, r) for i, r in enumerate(wave["excluded"], 2) if r["primary_code"] == c)
            stage = wave["stage"]
            reason = proof.get("exclusion_reason", proof.get("channel_reason", ""))
            assert reason
            refs.append({"source_sha": wave["revision"], "ref": DOCS + wave["prefix"] + "-excluded.csv#row=" + str(ei), "role": "ACCEPTED_TERMINAL_EXCLUSION"})
            break
        if c in early_terminal:
            d = early_results[c]
            stage = "EARLY_REVALIDATED_" + d["terminal_stage"]
            reason = d["reason"]
        if c in K:
            refs.append({"source_sha": MAIN, "ref": early_results[c]["own_legal_channel_report"]["ref"], "role": "REPARSED_OWN_LEGAL_EVIDENCE_FOR_ALL_FIVE_FIXED_POLICIES"})
        if stage:
            simple_stage = stage.removeprefix("EARLY_REVALIDATED_")
            category = {"WAVE1": "PROVEN_OTHER_ASSET_CLASS", "WAVE2_R2": "PROVEN_OTHER_COMMODITY_OR_MAINLAND_UNDERLYING", "WAVE3": "PROVEN_OTHER_INDEX", "WAVE4": "PROVEN_ACTIVE_NONINDEX", "WAVE5": "PROVEN_EXCHANGE_ONLY_OTC_SCOPE_EXCLUSION"}[simple_stage]
        name_refs = {n: sorted({o["source"] + "#" + o["ref"] for o in observations if o["name"] == n}) for n in all_names} if c in F else {}
        row = {"primary_code": c, "official_name_at_cutoff": name, "all_official_names": all_names,
               "base_status": "UNRESOLVED_BASE_EARLY_CHANNEL_KNOWN" if c in K else "UNRESOLVED_BASE_CHANNEL_UNKNOWN_PIPELINE",
               "initial_channel_class": old["channel_class"], "initial_index_class": old["index_class"], "revalidated_channel_state": current_channel,
               **history, "early_branch_revalidated_status": early_results[c]["status"] if c in K else "NOT_APPLICABLE_CHANNEL_UNKNOWN_BRANCH",
               "terminal_exclusion": c in E, "terminal_exclusion_stage": stage, "terminal_exclusion_reason": reason, "terminal_exclusion_category": category,
               "final_identification_required": c in F, "final_route": route(flags) if c in F else "NOT_APPLICABLE_TERMINAL_EXCLUDED",
               **flags, "evidence_refs": refs, "official_name_field_refs": name_refs, "conflict_details": conflicts,
               "decision_scope": "UNRESOLVED_BASE_13972_INPUT", "index_classification_changed": False,
               "notes": "RESEARCH_ROUTE_ONLY_NOT_NEW_TARGET_ADJUDICATION" if c in F else "INHERITED_OR_REVALIDATED_POSITIVE_EXCLUSION_NOT_ABSENCE_INFERENCE"}
        assert row["terminal_exclusion"] != row["final_identification_required"]
        master.append(row)
    final_rows = [r for r in master if r["final_identification_required"]]
    terminal_rows = [r for r in master if r["terminal_exclusion"]]
    early_rows = [dict(r, current_policy_results=early_results[r["primary_code"]]["policy_results"], positive_policy_stages=early_results[r["primary_code"]]["positive_policy_stages"], early_branch_reason=early_results[r["primary_code"]]["reason"], own_legal_channel_report=early_results[r["primary_code"]]["own_legal_channel_report"]) for r in master if r["primary_code"] in K]
    write_csv(PREFIX + "-master.csv", master, list(master[0]))
    write_csv(FINAL, final_rows, list(master[0]))
    write_csv(TERMINAL, terminal_rows, list(master[0]))
    write_csv(PREFIX + "-early-branch-revalidation.csv", early_rows, list(early_rows[0]))
    persisted_master, persisted_final, persisted_terminal, persisted_early = [read_csv(name) for name in (PREFIX + "-master.csv", FINAL, TERMINAL, PREFIX + "-early-branch-revalidation.csv")]
    MS, FS, ES, KS = map(codes, (persisted_master, persisted_final, persisted_terminal, persisted_early))
    assert MS == U and FS == F and ES == E and KS == K
    assert not FS & ES and FS | ES == U and not FS & (set(targets) | negatives)
    assert all(r["final_identification_required"] == "TRUE" and r["terminal_exclusion"] == "FALSE" and r["final_route"] in ROUTES for r in persisted_final)
    assert all(r["final_identification_required"] == "FALSE" and r["terminal_exclusion"] == "TRUE" and r["terminal_exclusion_stage"] and r["terminal_exclusion_reason"] for r in persisted_terminal)
    assert [r["primary_code"] for r in persisted_final] == [r["primary_code"] for r in persisted_master if r["final_identification_required"] == "TRUE"]
    assert [r["primary_code"] for r in persisted_terminal] == [r["primary_code"] for r in persisted_master if r["terminal_exclusion"] == "TRUE"]
    assert all(r == next(m for m in persisted_master if m["primary_code"] == r["primary_code"]) for r in persisted_final + persisted_terminal)
    route_counts = {r: sum(x["final_route"] == r for x in persisted_final) for r in ROUTES}
    assert sum(route_counts.values()) == len(F)
    sp = sorted(r["primary_code"] for r in final_rows if r["sp500_strong_signal"])
    ndx = sorted(r["primary_code"] for r in final_rows if r["nasdaq100_strong_signal"])
    rescanned_sp, rescanned_ndx = [], []
    for row in persisted_final:
        values = json.loads(row["all_official_names"])
        flags = flags_for(values, "CHANNEL_STILL_UNKNOWN", {}, False, [])
        if flags["sp500_strong_signal"]:
            rescanned_sp.append(row["primary_code"])
        if flags["nasdaq100_strong_signal"]:
            rescanned_ndx.append(row["primary_code"])
    assert sorted(rescanned_sp) == sp and sorted(rescanned_ndx) == ndx
    assert all(r["final_route"] == ROUTES[0] for r in persisted_final if r["sp500_strong_signal"] == "TRUE" or r["nasdaq100_strong_signal"] == "TRUE")
    structures = {label: sum(row[field] == "TRUE" for row in persisted_final) for label, field in (("ETF_FEEDER", "etf_feeder_signal"), ("PLAIN_INDEX", "plain_index_signal"), ("INDEX_ENHANCED", "index_enhanced_signal"), ("LOF", "lof_signal"), ("FOF", "fof_signal"), ("QDII", "qdii_signal"), ("TARGET_ETF_RELATION_PRESENT", "target_etf_relation_signal"), ("CHANNEL_UNKNOWN", "channel_unknown"), ("CUTOFF_CONFLICT", "cutoff_conflict"))}
    legacy_early_claims = {r["primary_code"] for r in early if r["channel_class"] == "EXCHANGE_ONLY" or r["index_class"] == "NON_INDEX_ACTIVE"}
    legacy_claims_withheld = legacy_early_claims - early_terminal
    formerly_unknown_closed = {c for c in early_terminal if early_results[c]["old_index_class"] == "INDEX_STATUS_UNKNOWN"}
    diagnostic = {"initial_channel_counts_from_csv": initial_counts, "early_otc_or_dual_index_counts_from_csv": old_141_index,
                  "early_branch_status_counts": dict(collections.Counter(d["status"] for d in early_results.values())),
                  "early_current_channel_counts": dict(collections.Counter(d["policy_results"][4]["channel_decision"] for d in early_results.values())),
                  "early_terminal_by_revalidated_stage": dict(collections.Counter(d["terminal_stage"] for d in early_results.values() if d["status"] == EXCLUDE)),
                  "early_old_index_by_terminal_status": {old: dict(collections.Counter(d["status"] for d in early_results.values() if d["old_index_class"] == old)) for old in sorted({d["old_index_class"] for d in early_results.values()})},
                  "early_positive_proofs_withheld_due_conflict": sorted(c for c, d in early_results.items() if d["status"] == CONFLICT and d["positive_policy_stages"]),
                  "legacy_early_terminal_claim_count": len(legacy_early_claims), "legacy_terminal_claims_now_retained": sorted(legacy_claims_withheld), "legacy_unknown_rows_now_supported_terminal": sorted(formerly_unknown_closed),
                  "final_route_counts": route_counts, "structure_flag_counts": structures, "sp500_strong_name_codes": sp, "nasdaq100_strong_name_codes": ndx,
                  "strong_name_match_details": [{"primary_code": row["primary_code"], "all_names": row["all_official_names"], "source_refs": row["official_name_field_refs"]} for row in final_rows if row["sp500_strong_signal"] or row["nasdaq100_strong_signal"]],
                  "final_name_reference_count": sum(len(v) for v in validated_final_names.values()),
                  "routing_priority": [ROUTES[i] for i in (0, 5, 1, 2, 3, 4, 6)], "routing_affects_exclusion": False,
                  "structure_definitions": {"PLAIN_INDEX": "Own official name has 指数/INDEX, excluding feeder/directETF/FOF/enhanced; LOF may overlap", "TARGET_ETF_RELATION_PRESENT": "Own feeder name, explicit target relation, or own objective/strategy targetETF field; signal does not assert closure", "CUTOFF_CONFLICT": "Inherited accepted policy material/name conflicts or early revalidation conflicts; conservative name equivalence gaps included"}}
    write_json(PREFIX + "-diagnostic.json", diagnostic)
    stable_names = [PREFIX + "-reconciler.py", PREFIX + "-master.csv", FINAL, TERMINAL, PREFIX + "-early-branch-revalidation.csv", PREFIX + "-diagnostic.json"]
    stable = [{"path": DOCS + name, "sha256": sha((ROOT / DOCS / name).read_bytes()), "bytes": (ROOT / DOCS / name).stat().st_size} for name in stable_names]
    receipt_path = ROOT / DOCS / (PREFIX + "-accuracy-review.json")
    receipt = json.loads(receipt_path.read_text("utf-8-sig")) if receipt_path.exists() else None
    if receipt:
        assert receipt["status"] == "PASS" and not receipt["open_findings"] and receipt["reviewed_stable_artifact_bindings"] == stable, "Independent review stale or failed"
        for b in stable:
            raw = git("show", receipt["reviewed_author_candidate_commit"] + ":" + b["path"])
            assert sha(raw) == b["sha256"] and len(raw) == b["bytes"]
    assert len(targets) + len(negatives) + len(E) + len(F) == len(fixed_rows)
    summary = {"result": "FUND_FINAL_RECONCILIATION_COMPLETE" if receipt else "AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW",
               "source_main_sha": MAIN, "wave5_sha": PARENT, "fixed_cutoff": "2026-06-30", "fixed_universe": len(fixed_rows), "known_targets": len(targets), "known_non_targets": len(negatives), "unresolved_base": len(U),
               "known_target_counts": dict(collections.Counter(targets.values())), "channel_unknown_branch": len(unknown), "channel_known_branch": len(early), "initial_channel_counts": initial_counts, "early_141_old_index_counts": old_141_index,
               "wave_pipeline": [{"stage": wave["stage"], "source_sha": wave["revision"], "input": len(wave["input_codes"]), "excluded": len(wave["E"]), "remaining": len(wave["R"]), "partition_verified": True} for wave in pipeline],
               "wave_terminal_excluded": len(W), "wave5_remaining": len(W5R), "early_branch_terminal_excluded": len(early_terminal), "early_branch_identification_required": len(early_required), "early_branch_conflict": len(early_conflict),
               "total_terminal_excluded_from_unresolved": len(E), "final_identification_input": len(F), "expected_sanity_value_1719_match": len(F) == 1719,
               "legacy_early_terminal_claims": len(legacy_early_claims), "legacy_early_terminal_claims_withheld": len(legacy_claims_withheld), "legacy_early_unknown_closed_by_current_positive_evidence": len(formerly_unknown_closed),
               "final_routes": route_counts, "structure_flags": structures, "sp500_strong_name_codes": sp, "nasdaq100_strong_name_codes": ndx,
               "known_target_leakage_in_final_input": len(F & set(targets)), "known_non_target_leakage_in_final_input": len(F & negatives),
               "conservation_pass": True, "conservation": {"fixed_universe_total": len(targets) + len(negatives) + len(E) + len(F), "unresolved_total": len(E) + len(F), "funnel_intersection": len(K & codes(unknown)), "funnel_union": len(K | codes(unknown)), "terminal_final_intersection": len(E & F), "duplicates": 0, "missing": len(U - ES - FS), "extra": len((ES | FS) - U), "cross_wave_duplicate_codes": [], "all_five_wave_partitions_verified": True, "master_exact_filters_verified": True},
               "policy_authority": [{"stage": row[0], "sha": row[1], "classifier": DOCS + row[2] + "-classifier.py"} for row in WAVES],
               "early_conflict_policy": "Any current fixed policy conflict, positive legacy channel not revalidated, later-report vs accepted cutoff-name difference, or old active claim failing current passive/positive gates is retained; unrelated proofs cannot force exclusion of a conflicted early row",
               "early_unknown_policy": "Old UNKNOWN is neither exclusion evidence nor proof against current positive evidence. A current accepted asset/active/other-index proof may close it only if all conflict gates clear; unresolved outcomes remain final input",
               "route_priority": diagnostic["routing_priority"], "new_business_classification_rules": False, "new_external_requests": 0, "authorized_git_fetch_origin_performed": True, "historical_artifacts_modified": False, "rejected_r1_used_as_authority": False,
               "source_input_bindings": sorted(reader.bindings.values(), key=lambda b: (b["source_sha"], b["path"])), "retained_local_official_evidence_bindings": sorted(reader.local.values(), key=lambda b: b["path"]),
               "stable_artifact_bindings": stable, "independent_accuracy_review": "PASS" if receipt else "PENDING", "accuracy_review_receipt": DOCS + receipt_path.name if receipt else None, "reviewed_author_candidate_commit": receipt.get("reviewed_author_candidate_commit") if receipt else None,
               "branch": BRANCH, "branch_base": PARENT, "push": "NOT_PERFORMED", "merge": "NOT_PERFORMED", "next_action": "RETURN_TO_OWNER_FOR_FINAL_IDENTIFICATION"}
    write_json(PREFIX + ".json", summary)
    report = f"""# Fund Final Reconciliation — Pre-final master partition（2026-10-16）

RESULT = {summary['result']}
INDEPENDENT_ACCURACY_REVIEW = {summary['independent_accuracy_review']}

固定main `{MAIN}`，分支基于Wave5 `{PARENT}`；全部要求的candidate对象已核验，R1仅验证存在，拒绝结果不作排除权威。只新增本轮研究文件，没有修改历史Wave、产品或指数分类，没有基金官网/CSRC/SSE/SZSE/第三方新请求。开始时git fetch origin为用户明确要求的lineage操作。

## 逐码重建与完整分区

14170固定主代码来自已有官方coverage，原始官方XLSX的所有主代码和名称由固定Wave1只读gather重新核验。已接受法律数据重建10个S&P500＋29个Nasdaq100和45＋114=159个非目标，集合互斥；14170减39减159实际得到{len(U)}，与原funnel逐码完全相等。不能将summary常数当输入。

原funnel CSV重算渠道 `{packed(initial_counts)}`；150旁支与13822未知分支互斥、并集13972；141个OTC/dual的旧指数分类重算 `{packed(old_141_index)}`。全部150重新读现有官方原件并核验hash/bytes、自有首组介绍主代码/名称、报告期和运作/上市字段，逐项比对旧funnel字段。当前渠道重验 `{packed(diagnostic['early_current_channel_counts'])}`，不把旧channel label直接当结论。

五轮实际CSV依次验证 input=excluded∪remaining、交集0、唯一代码及跨Wave两两互斥：`{packed(summary['wave_pipeline'])}`。13822分支排除{len(W)}、剩余{len(W5R)}。这些已接受排除仅继承验证，不重新改判。

## 早期150复核

直接加载固定Git的Wave1/Wave2 R2/Wave3/Wave4/Wave5原分类函数，禁止调用其writer。重用原官方名称、case264自有法律字段和原SSE结构化关系，运作/上市字段使用固定Wave5原解析器。原分类器业务规则未修改；发行人/管理人名称正规化及accepted QDII_LEGAL_MEMBERSHIP附录阳性均按原Wave4准备逻辑注入。QDII仅修饰已有正面主动类别，不独立形成排除；master的QDII研究flag同时保留该自有法律阳性。

早期终态排除{len(early_terminal)}，继续识别{len(early_required)}，冲突{len(early_conflict)}；终态按原policy阶段 `{packed(diagnostic['early_terminal_by_revalidated_stage'])}`。旧分类交叉表 `{packed(diagnostic['early_old_index_by_terminal_status'])}`。每一只的五个原policy结果、自有法律字段、正证、冲突和旧标签均保存在 early-branch-revalidation.csv。未知本身不构成排除：只有现行原policy正证且无任何冲突才可终态；早期UNKNOWN可由确切债券/资产或主动正证闭合，但未决结果、未闭合wrapper和冲突全部保留。旧主动未被当前正证重新证明、旧渠道未重验成立，按用户要求标CONFLICT。跨不同policy的任何未解决冲突也保留，不以另一项正证强排。

160140在本轮13972原未决全集中，属于早期150旁支；因此本轮input scope有效，不能误沿用Wave5的非输入control范围。它的实际早期结果为 `{early_results['160140']['status']}`；旧Wave5控制文件和历史语义未改。

实际总排除{len(E)}，最终待识别={len(W5R)}＋{len(early_required)}＋{len(early_conflict)}={len(F)}；与1719的sanity比较为{summary['expected_sanity_value_1719_match']}。1719仅在所有集合与复核结果已计算后比较，不参与筛选、分支或目标数量约束。

偏离旧sanity的逐码原因：旧早期终态主张共{len(legacy_early_claims)}码，其中{len(legacy_claims_withheld)}码未能通过当前全部正证/冲突门，保留；另有旧INDEX_STATUS_UNKNOWN中的{len(formerly_unknown_closed)}码获得当前固定policy正证且无冲突，才形成新增终态。名单见diagnostic，不能把旧UNKNOWN直接当排除。最终{len(F)}虽与旧Wave4 remaining行数相同，集合实际为{len(W5R)}个Wave5余码＋{len(early_required | early_conflict)}个早期旁支余码，与旧Wave4集合不同。

## 最终研究路由和关键词

唯一下一阶段输入 `{FINAL}` 由master逐码过滤 final_identification_required=TRUE产生；terminal总表为其互斥补集。最终route优先级 A→F→B→C→D→E→G：明确强目标名称优先，其余冲突先于结构候选；route不影响任何排除决定。统计 `{packed(route_counts)}`。非互斥结构flags `{packed(structures)}`；PLAIN_INDEX排除联接/直接ETF/FOF/增强，LOF可重叠。TARGET_ETF_RELATION_PRESENT是自有联接/关系/目标字段信号，不声称标的ETF关系已闭合。渠道未知或冲突数量不等于实际场外可购数量。

对最终集合全部官方名称字段完整扫描并回查固定Git字段，共验证{diagnostic['final_name_reference_count']}个名称引用，不扫描持仓或目标基金叙述冒充自身名字；写出后再次扫描CSV校验。SP500 strong={packed(sp)}；Nasdaq100 strong={packed(ndx)}。采用用户给出的明确500/100词形并屏蔽1000等更长数字；仅路由A，不自动升级目标。

## 守恒与审查

39＋159＋{len(E)}＋{len(F)}=14170；{len(E)}＋{len(F)}=13972。全部表落盘重读，master=13972唯一码；terminal与final互斥、并集全覆盖；两子表逐行等于master过滤；重复/丢码/额外0；Known39和159泄漏均0。全部五轮集合、来源Git blob与现有本机原件hash/bytes绑定见JSON；早期150没有遗漏或control插入。

复跑：`python {DOCS}{PREFIX}-reconciler.py --self-test` 检查重叠/遗漏/额外/重复排除与UNKNOWN/冲突边界；默认完全离线重建本轮数据。独立fresh accuracy review绑定作者提交和六个稳定产物，变化即拒绝旧回执。本轮独立状态{summary['independent_accuracy_review']}，作者候选 `{summary['reviewed_author_candidate_commit']}`。本地提交，不push、不merge，停止并交owner授权最终识别；仍未开始逐只目标识别和管理人官网补证。
"""
    (ROOT / DOCS / (PREFIX + ".md")).write_text(report, encoding="utf-8", newline="\n")
    manifest_names = stable_names + [PREFIX + ".json", PREFIX + ".md"] + ([receipt_path.name] if receipt else [])
    manifest = "".join(sha((ROOT / DOCS / name).read_bytes()) + "  " + DOCS + name + "\n" for name in sorted(manifest_names))
    (ROOT / DOCS / (PREFIX + ".sha256")).write_text(manifest, encoding="utf-8", newline="\n")
    print(packed({k: summary[k] for k in ("result", "fixed_universe", "known_targets", "known_non_targets", "unresolved_base", "initial_channel_counts", "early_141_old_index_counts", "wave_terminal_excluded", "wave5_remaining", "early_branch_terminal_excluded", "early_branch_identification_required", "early_branch_conflict", "total_terminal_excluded_from_unresolved", "final_identification_input", "expected_sanity_value_1719_match", "final_routes", "structure_flags", "sp500_strong_name_codes", "nasdaq100_strong_name_codes", "conservation", "independent_accuracy_review")}))

def self_test():
    assert partition({"a", "b"}, {"a"}, {"b"}) == {"a"}
    for ex, rem, prior in (({"a"}, {"a", "b"}, set()), ({"a"}, set(), set()), ({"a", "x"}, {"b"}, set()), ({"a"}, {"b"}, {"a"})):
        try:
            partition({"a", "b"}, ex, rem, prior)
        except ValueError:
            pass
        else:
            raise AssertionError("Partition must reject overlap/missing/extra/repeated exclusion")
    def decision(hard=False, **kw):
        return {"hard_exclusion": hard, **kw}
    blank = [decision() for _ in range(5)]
    assert choose_early({"channel_class": "OTC_ONLY", "index_class": "INDEX_STATUS_UNKNOWN"}, blank, [])["status"] == REQUIRED
    assert choose_early({"channel_class": "OTC_ONLY", "index_class": "NON_INDEX_ACTIVE"}, blank, [])["status"] == CONFLICT
    asset = [decision(True, exclusion_reason="PROVEN_BOND"), *blank[1:]]
    assert choose_early({"channel_class": "OTC_ONLY", "index_class": "INDEX_STATUS_UNKNOWN"}, asset, [])["status"] == EXCLUDE
    assert choose_early({"channel_class": "OTC_ONLY", "index_class": "INDEX_STATUS_UNKNOWN"}, asset, ["CUTOFF_CONFLICT"])["status"] == CONFLICT
    assert choose_early({"channel_class": "EXCHANGE_ONLY", "index_class": "STRICT_PASSIVE_INDEX"}, [*blank[:4], decision(True)], [])["status"] == EXCLUDE
    assert flags_for(["某 S&P 500 ETF"], "CHANNEL_STILL_UNKNOWN", {}, False, [])["sp500_strong_signal"]
    assert flags_for(["某 NASDAQ-100 基金"], "CHANNEL_STILL_UNKNOWN", {}, False, [])["nasdaq100_strong_signal"]
    assert not flags_for(["某纳指1000指数"], "CHANNEL_STILL_UNKNOWN", {}, False, [])["nasdaq100_strong_signal"]
    assert not flags_for(["某标普5000指数"], "CHANNEL_STILL_UNKNOWN", {}, False, [])["sp500_strong_signal"]
    assert flags_for(["某海外混合基金"], "PROVEN_OTC_ACCESSIBLE", {"qdii": True}, False, [])["qdii_signal"]
    assert route(flags_for(["某纳指100联接"], "CHANNEL_STILL_UNKNOWN", {}, True, [])) == ROUTES[0]
    assert route(flags_for(["某ETF联接"], "CHANNEL_STILL_UNKNOWN", {}, True, [])) == ROUTES[5]
    print("EXACT_PARTITION_AND_NO_UNKNOWN_EXCLUSION_GUARDS=PASS")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        self_test()
        run()
