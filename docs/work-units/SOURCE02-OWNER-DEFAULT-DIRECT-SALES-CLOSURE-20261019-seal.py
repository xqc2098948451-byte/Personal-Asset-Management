"""Seal immutable closure inputs separately from mutable review/gate metadata.

Default: create a new seal for fresh review, then refresh the package hash index.
--verify-inputs: read-only verification of the existing seal; never re-seals.
--index-only: verify the existing seal and refresh display/review metadata hashes.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "docs/work-units"
P = "SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019"
MATRIX = "SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv"
DEFAULTS = "SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CELLS-20261019.csv"
POLICY = "SOURCE02-FINAL-SOURCE-POLICY-COVERAGE-20261019.json"
BASE = "2604d623a891ff062008b7572c6c2a6f05c8cca3"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record(path):
    data = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(data), "bytes": len(data)}


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def save(name, value):
    (D / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def immutable_records():
    source = load(P + "-source-inputs.json")
    records = {}
    for expected in source["input_artifacts"]:
        actual = record(ROOT / expected["path"])
        if actual != expected:
            raise AssertionError("SOURCE_INPUT_CHANGED:" + expected["path"])
        records[actual["path"]] = actual
    names = [MATRIX, DEFAULTS, POLICY, P + "-source-inputs.json", P + "-build.py", P + "-verify.py", P + "-seal.py"]
    for name in names:
        actual = record(D / name)
        records[actual["path"]] = actual
    return [records[path] for path in sorted(records)]


def create_seal():
    inputs = immutable_records()
    save(P + "-review-inputs.json", {
        "schema_version": 1,
        "seal_type": "SOURCE02_OWNER_POLICY_CLOSURE_IMMUTABLE_REVIEW_INPUTS",
        "source_base_sha": BASE,
        "owner_instruction_sha256": load(P + "-source-inputs.json")["owner_instruction_sha256"],
        "source_input_manifest_sha256": sha((D / (P + "-source-inputs.json")).read_bytes()),
        "candidate_data_artifacts": [record(D / name) for name in (MATRIX, DEFAULTS, POLICY)],
        "input_artifacts": inputs,
        "mutable_metadata_excluded": [P + ".md", P + ".json", P + "-verification.json", P + "-sha256.json", "independent review receipts"],
        "mutable_metadata_policy": "Only review/gate presentation metadata may change after review. Any immutable input change requires a new seal and fresh independent review.",
        "author_does_not_admit_gate": True,
        "runtime_implemented_by_closure_author": False,
    })
    return inputs


def verify_seal():
    existing = load(P + "-review-inputs.json")
    if existing["input_artifacts"] != immutable_records():
        raise AssertionError("IMMUTABLE_REVIEW_INPUT_SET_OR_BYTES_CHANGED")
    if existing["source_base_sha"] != BASE:
        raise AssertionError("SOURCE_BASE_CHANGED")
    for expected in existing["candidate_data_artifacts"]:
        if record(ROOT / expected["path"]) != expected:
            raise AssertionError("SEALED_CANDIDATE_CHANGED:" + expected["path"])
    return existing["input_artifacts"]


def refresh_index():
    # A full package index may include mutable reports/receipts; it never changes
    # the separate immutable review-input manifest or its accepted hash.
    paths = set(D.glob(P + "*"))
    paths.update(D / name for name in (MATRIX, DEFAULTS, POLICY))
    paths.discard(D / (P + "-sha256.json"))
    save(P + "-sha256.json", {"schema_version": 1, "algorithm": "SHA256",
                              "artifacts": [record(path) for path in sorted(paths) if path.is_file()],
                              "self_hash": "EXCLUDED_TO_AVOID_RECURSION",
                              "immutable_review_input_manifest_sha256": sha((D / (P + "-review-inputs.json")).read_bytes()),
                              "upstream_eid_raw_evidence": "Unchanged; transitively sealed via source-inputs and review-inputs."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--verify-inputs", action="store_true")
    options.add_argument("--index-only", action="store_true")
    args = parser.parse_args()
    records = verify_seal() if args.verify_inputs or args.index_only else create_seal()
    if not args.verify_inputs:
        refresh_index()
    print(json.dumps({"result": "IMMUTABLE_INPUTS_VERIFIED" if args.verify_inputs else "SEALED_FOR_FRESH_REVIEW" if not args.index_only else "METADATA_INDEX_REFRESHED",
                      "input_artifacts": len(records),
                      "review_input_manifest_sha256": sha((D / (P + "-review-inputs.json")).read_bytes()),
                      "gate_admitted": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
