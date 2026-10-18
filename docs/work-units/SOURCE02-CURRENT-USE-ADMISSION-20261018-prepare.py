"""Extract accepted source provenance without making a network request."""
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

D = Path(__file__).resolve().parent
P = "SOURCE02-CURRENT-USE-ADMISSION-20261018"


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def readcsv(name):
    with (D / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(name, value):
    (D / name).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def urls(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from urls(item)
    elif isinstance(value, list):
        for item in value:
            yield from urls(item)
    elif isinstance(value, str):
        for match in re.findall(r'https?://[^\s<>"\[\]\\]+', value):
            yield match.rstrip(",;。)")


def main():
    final_name = "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv"
    final = readcsv(final_name)
    r5_name = "FUND-CURRENT-SHARE-VECTOR-R5-20261017.json"
    r5 = load(r5_name)
    universe_name = "FUND-FINAL-UNIVERSE-20260630-R2.json"
    universe = load(universe_name)
    v10_name = "SOURCE02-direct-sales-assessment-20261014-v10.json"
    v10 = load(v10_name)
    assert len(final) == len({r["share_code"] for r in final}) == 79
    assert len({r["parent_code"] for r in final}) == 23
    assert not any(r["eligibility"] == "UNRESOLVED" for r in final)
    evidence_index = defaultdict(list)
    for path in sorted(D.glob("*evidence.csv")):
        if not path.name.startswith(("FUND-", "SOURCE02")):
            continue
        for row in readcsv(path.name):
            if row.get("evidence_id"):
                evidence_index[row["evidence_id"]].append((path.name, row))
    bindings = []
    seen = set()

    def add(url, owner, role, ref, *, scope="CURRENT_TARGET_ROLE", parent="", share="", acquisition="ACCEPTED_OFFICIAL_EVIDENCE", raw="", digest="", checked="", locator=""):
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            return
        clean = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))
        key = (clean, role, ref, parent, share)
        if key in seen:
            return
        seen.add(key)
        bindings.append(dict(url=clean, official_host=parsed.hostname.lower(), official_owner=owner,
                             source_role=role, evidence_ref=ref, scope=scope, parent_code=parent, share_code=share,
                             acquisition_provenance=acquisition, raw_path=raw, body_sha256=digest, access_checked_at=checked,
                             deterministic_locator=locator))

    for row in final:
        code, parent, owner = row["share_code"], row["parent_code"], row["manager_name"]
        for key in ("current_source_urls", "source_refs", "final10_source_refs", "final_known_status_or_announcement_urls", "current_official_product_url", "final_current_official_product_url"):
            for url in urls(row.get(key, "")):
                add(url, owner, "MANAGER_DIRECT_STATUS_LIMIT_REFERENCE", final_name + "#share_code=" + code + "/" + key,
                    parent=parent, share=code, checked=row["current_check_cutoff"], acquisition="ACCEPTED_ROW_URL_REFERENCE_NOT_A_NEW_FETCH")
        fields = {
            "direct_sales_evidence_refs": "MANAGER_OWN_DIRECT_ELIGIBILITY",
            "purchase_status_evidence_refs": "CURRENT_PURCHASE_STATUS",
            "purchase_limit_evidence_refs": "CURRENT_PURCHASE_LIMIT",
        }
        for field, role in fields.items():
            try:
                ids = json.loads(row[field])
            except (ValueError, TypeError):
                ids = []
            for evidence_id in ids:
                for path, evidence in evidence_index.get(evidence_id, []):
                    # Repeated historical IDs require exact share/parent corroboration.
                    codes = str(evidence.get("share_code", "")) + str(evidence.get("share_codes", "")) + str(evidence.get("covered_share_codes", ""))
                    if codes and code not in codes:
                        continue
                    locator = evidence.get("exact_locator") or evidence.get("locator") or ""
                    if not locator and evidence.get("claim") and evidence.get("observed_value"):
                        try:
                            observed = json.loads(evidence["observed_value"])
                        except ValueError:
                            observed = None
                        if isinstance(observed, dict) and observed:
                            locator = "Accepted exact-code field observation: " + evidence["claim"] + "; normalized observation keys=" + ",".join(sorted(observed)) + "; use retained raw and literal source path, not a domain selector."
                    for url in urls(evidence.get("source_url", evidence.get("official_url", ""))):
                        add(url, owner, role, path + "#evidence_id=" + evidence_id, parent=parent, share=code,
                            acquisition=evidence.get("source_type", evidence.get("evidence_kind", "ACCEPTED_OFFICIAL_ORIGINAL")),
                            raw=evidence.get("raw_path", ""), digest=evidence.get("body_sha256", evidence.get("retained_artifact_sha256", "")),
                            checked=evidence.get("retrieved_at", evidence.get("artifact_saved_at", "")),
                            locator=locator)
    by_parent = {r["parent_code"]: r for r in final}
    for parent, record in r5["parents"].items():
        for key, role in (("evidence_refs", "EXACT_SHARE_IDENTITY_CLASS_CURRENCY"), ("current_target_index_evidence", "LEGAL_TARGET_INDEX_ETF_FEEDER_RELATION")):
            entries = record[key] if isinstance(record[key], list) else [record[key]]
            for evidence in entries:
                for url in urls(evidence.get("source_url", evidence.get("url", ""))):
                    add(url, by_parent[parent]["manager_name"], role, r5_name + "#/parents/" + parent + "/" + key,
                        parent=parent, raw=evidence.get("raw_path", ""), digest=evidence.get("body_sha256", ""), checked=evidence.get("retrieved_at", ""), locator=evidence.get("locator", ""))
    for row in universe["records"]:
        for url in urls(row.get("evidence_url", "")):
            add(url, row.get("fund_manager_name") or "Official owner recorded in accepted fixed-universe evidence",
                "FIXED_UNIVERSE_CLASSIFICATION_ARCHIVE", universe_name + "#primary_code=" + row["primary_code"],
                scope="ARCHIVAL_FIXED_UNIVERSE_PROVENANCE_ONLY", parent=row["primary_code"],
                acquisition="IMMUTABLE_ACCEPTED_CLASSIFICATION_PROVENANCE; NO_REFRESH_OF_ALL_FUNDS",
                digest=row.get("evidence_hash", ""))
    for url in urls(v10["official_snapshot"]):
        if urlsplit(url).hostname == "www.csrc.gov.cn":
            add(url, "中国证券监督管理委员会", "FIXED_OFFICIAL_UNIVERSE_CATALOG",
                v10_name + "#/official_snapshot", scope="OFFICIAL_CATALOG_RECONCILE_ONLY")
    for key in ("page_evidence", "full_attachment"):
        record = v10["official_snapshot"][key]
        add(record["url"], "中国证券监督管理委员会", "FIXED_OFFICIAL_UNIVERSE_CATALOG",
            v10_name + "#/official_snapshot/" + key, scope="OFFICIAL_CATALOG_RECONCILE_ONLY",
            raw=record["path"], digest=record["sha256"], locator=record["locator"])
    # Every actual host is derived above, never a manually maintained manager list.
    grouped = defaultdict(list)
    for item in bindings:
        grouped[item["official_host"]].append(item)
    inventory = []
    for host, records in sorted(grouped.items()):
        current = [r for r in records if r["scope"] != "ARCHIVAL_FIXED_UNIVERSE_PROVENANCE_ONLY"]
        owners = sorted({r["official_owner"] for r in current or records})
        if host in ("www.csrc.gov.cn", "eid.csrc.gov.cn"):
            owners = ["中国证券监督管理委员会"]
        roles = sorted({r["source_role"] for r in records})
        identity_parents = {r["parent_code"] for r in current if r["source_role"] in ("EXACT_SHARE_IDENTITY_CLASS_CURRENCY", "LEGAL_TARGET_INDEX_ETF_FEEDER_RELATION")}
        scope_shares = {r["share_code"] for r in current if r["share_code"]} | {r["share_code"] for r in final if r["parent_code"] in identity_parents}
        sid = "S02-" + hashlib.sha256(host.encode()).hexdigest()[:12].upper()
        if host == "eid.csrc.gov.cn":
            kind = "CSRC_EID"
        elif host == "www.csrc.gov.cn":
            kind = "CSRC_OFFICIAL_UNIVERSE_CATALOG"
        elif any("DIRECT" in r for r in roles):
            kind = "MANAGER_PRODUCT_ANNOUNCEMENT_OR_DIRECT_PATH"
        else:
            kind = "MANAGER_OFFICIAL_ANNOUNCEMENT_STATIC_OR_CDN"
        inventory.append(dict(source_id=sid, official_owner="; ".join(owners), official_host=host,
                              source_kind=kind, source_roles=roles,
                              current_role_candidate=bool(current), current_scope_modes=sorted({r["scope"] for r in records}),
                              parent_codes=sorted({r["parent_code"] for r in current if r["parent_code"]}),
                              share_codes=sorted(scope_shares),
                              current_urls=sorted({r["url"] for r in current}),
                              archival_url_count=len({r["url"] for r in records if r["scope"] == "ARCHIVAL_FIXED_UNIVERSE_PROVENANCE_ONLY"}),
                              evidence_ref_count=len({r["evidence_ref"] for r in records}),
                              acquisition_provenance=sorted({r["acquisition_provenance"] for r in current or records})))
    assert len({r["source_id"] for r in inventory}) == len(inventory)
    write(P + "-source-inventory.json", inventory)
    write(P + "-url-bindings.json", bindings)
    write(P + "-input-bindings.json", [dict(path=name, sha256=hashlib.sha256((D / name).read_bytes()).hexdigest()) for name in
          (final_name, r5_name, universe_name, v10_name, "FUND-CURRENT-DIRECT-SALES-BUSINESS-FREEZE-20261018.json",
           "FUND-NAV-OWNER-REQUIRED-SCOPE-POLICY-20261018.json")])
    print(json.dumps(dict(source_count=len(inventory), current_role_hosts=sum(r["current_role_candidate"] for r in inventory),
                          archival_only_hosts=sum(not r["current_role_candidate"] for r in inventory), url_evidence_bindings=len(bindings))))


if __name__ == "__main__":
    main()
