"""Versioned actual WU014 overlay on the reviewed, immutable V4 machine map."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "docs/work-units"
P = "WU014-IMPLEMENTATION-20261019"
BASE = "bcdc7f2f3aa7fd5cbc8082387ef65274f65fba92"
GOVERNANCE = "2b22eec80320b414f384247495aac41a2ec1e00c"
MAP = "docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml"
HUMAN_MAP = "docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md"
OUT = D / (P + "-machine-reconciliation.json")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def textgit(*args):
    return git(*args).decode("utf-8").strip()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def symbols(body):
    tree = ast.parse(body.decode("utf-8-sig"))
    result = []
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            result.append(dict(symbol=node.name, line=node.lineno, kind=type(node).__name__))
            if isinstance(node, ast.ClassDef):
                result.extend(dict(symbol=node.name + "." + n.name, line=n.lineno, kind="method")
                              for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
    return result


def model_declarations(body):
    result = []
    for node in ast.parse(body.decode("utf-8-sig")).body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [ast.unparse(base) for base in node.bases]
        if not any(base in {"ImmutableModel", "models.Model"} for base in bases):
            continue
        table, fields, abstract = "market_" + node.name.lower(), [], False
        for child in node.body:
            if isinstance(child, ast.ClassDef) and child.name == "Meta":
                for option in child.body:
                    if isinstance(option, ast.Assign) and isinstance(option.value, ast.Constant):
                        names = [t.id for t in option.targets if isinstance(t, ast.Name)]
                        if "db_table" in names:
                            table = option.value.value
                        if "abstract" in names:
                            abstract = option.value.value is True
            if isinstance(child, ast.Assign) and isinstance(child.value, ast.Call):
                name = child.targets[0].id if isinstance(child.targets[0], ast.Name) else None
                if name:
                    field = dict(name=name, field_type=ast.unparse(child.value.func), line=child.lineno)
                    if not field["field_type"].endswith(("Field", "ForeignKey")):
                        continue
                    if field["field_type"].endswith(("ForeignKey", "OneToOneField")):
                        field["target"] = ast.unparse(child.value.args[0]) if child.value.args else None
                        field["on_delete"] = next((ast.unparse(k.value) for k in child.value.keywords if k.arg == "on_delete"), None)
                    fields.append(field)
        if not abstract:
            result.append(dict(model=node.name, table=table, line=node.lineno, bases=bases, fields=fields,
                               table_binding="Declared Meta.db_table or Django market-app default, cross-checked by migration tests and independent review"))
    return result


def expected_overlay(code_work):
    assert re.fullmatch(r"[a-f0-9]{40}", code_work), "Existing exact commit SHA required."
    assert textgit("cat-file", "-t", code_work) == "commit"
    subprocess.run(["git", "merge-base", "--is-ancestor", BASE, code_work], cwd=ROOT, check=True)
    assert not textgit("diff", "--name-only", BASE, code_work, "--", "frontend", "ops", ".gpt-codex")
    backend_tree = textgit("rev-parse", code_work + ":backend")
    base_contract = json.loads(git("show", GOVERNANCE + ":" + MAP))
    assert base_contract["metadata"]["version"] == "MACHINE_MAINTENANCE_ARCHITECTURE_V4"
    for path in (MAP, HUMAN_MAP):
        assert textgit("rev-parse", code_work + ":" + path) == textgit("rev-parse", GOVERNANCE + ":" + path)
    changed = textgit("diff", "--name-only", "--diff-filter=ACMR", BASE, code_work, "--", "backend").splitlines()
    deleted = textgit("diff", "--name-only", "--diff-filter=D", BASE, code_work, "--", "backend")
    assert changed and not deleted, "WU014 adds/integrates a bounded runtime; no historical code deletion."
    records = []
    for path in changed:
        assert path.startswith(("backend/pam/market/", "backend/tests/collector/")) or path == "backend/tests/security/test_session.py", path
        body = git("show", code_work + ":" + path)
        kind = "test" if path.startswith("backend/tests/") else "migration" if "/migrations/" in path else "data" if "/data/" in path else "runtime"
        row = dict(path=path, role=kind, git_blob_sha=textgit("rev-parse", code_work + ":" + path),
                   git_content_sha256=sha(body), git_content_bytes=len(body))
        if path.endswith(".py"):
            row["symbols"] = symbols(body)
        records.append(row)
    old_models = {n["model"] for n in model_declarations(git("show", BASE + ":backend/pam/market/models.py"))}
    new_models = [n for n in model_declarations(git("show", code_work + ":backend/pam/market/models.py"))
                  if n["model"] not in old_models]
    closure_path = "docs/work-units/SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019.json"
    closure = json.loads(git("show", code_work + ":" + closure_path))
    assert closure["SOURCE_CLOSURE_REVIEW"] == "PASS" and closure["SOURCE02_STATUS"] == "PASS_FOR_WU014_V1_SCOPE"
    return dict(schema_version=1, overlay_id="WU014_ACTUAL_RUNTIME_OVERLAY_V1",
                authority="ACR-016 reviewed V4-base-plus-exact-runtime-overlay protocol",
                base_governance_work_sha=GOVERNANCE, base_machine_contract=MAP,
                base_machine_git_blob=textgit("rev-parse", GOVERNANCE + ":" + MAP),
                base_machine_git_content_sha256=sha(git("show", GOVERNANCE + ":" + MAP)),
                architecture_manifest="docs/architecture/ARCHITECTURE_MANIFEST.md",
                architecture_manifest_git_blob=textgit("rev-parse", code_work + ":docs/architecture/ARCHITECTURE_MANIFEST.md"),
                architecture_manifest_git_content_sha256=sha(git("show", code_work + ":docs/architecture/ARCHITECTURE_MANIFEST.md")),
                base_runtime_work_sha=BASE, code_work_sha=code_work, backend_tree=backend_tree,
                frontend_tree=textgit("rev-parse", code_work + ":frontend"),
                ops_tree=textgit("rev-parse", code_work + ":ops"),
                file_hash_semantics="Exact Git blobs/canonical Git content; working-tree Git filters must produce the same blob.",
                actual_changed_files=records, new_market_model_declarations=new_models,
                new_models_must_match_migration_and_review="Review exact model fields/table mappings and guards in these linked code/migration files.",
                actual_topology=dict(source_adapter="pam.market.adapters.fund_universe",
                                     domain="pam.market.universe", publication_storage="pam.market.universe_store",
                                     input="Hash-bound accepted SOURCE02 artifacts; no network collector or refresh activation",
                                     snapshot_contract="Immutable exact-scope snapshot/member manifest; atomic complete publication and required protections",
                                     policy_contract="Official current negative > official positive > exact bounded Owner default; availability basis remains separate"),
                source_closure=dict(path=closure_path, git_content_sha256=sha(git("show", code_work + ":" + closure_path)),
                                    status="PASS_FOR_WU014_V1_SCOPE", official_eid_cells=690,
                                    owner_policy_cells=21, required_official_cells=632, business_cells=711,
                                    review_receipt=closure["SOURCE_CLOSURE_REVIEW_RECEIPT"],
                                    review_sha256=closure["SOURCE_CLOSURE_REVIEW_SHA256"]),
                evidence_refs=dict(code_review="docs/work-units/" + P + "-code-review.json",
                                   full_backend="docs/work-units/" + P + "-full-backend.json",
                                   target_scope="Exact code and this overlay are reviewed together; final full suite must bind the same backend tree"),
                activation_condition="Current map admission requires matching fresh PASS/0-material code review and full-backend PASS receipts; overlay authoring does not self-grant either gate.",
                missing_or_mismatch="MACHINE_MAP_STALE", scope="WU014_IMPLEMENTATION_CANDIDATE_LOCAL_BRANCH_ONLY",
                preserved=dict(WU016_STARTED=False, WU020_STARTED=False, SCHEDULER_ENABLED=False,
                               CLEANUP_ENABLED=False, WU013_REOPENED=False, SOURCE01_MODIFIED=False,
                               live_source_http_activated=False, push=False, merge=False,
                               deployment_or_linux_topology_admission=False))


def verify(overlay, *, require_review=False, require_full=False):
    assert overlay == expected_overlay(overlay["code_work_sha"]), "MACHINE_MAP_STALE"
    for path in (MAP, HUMAN_MAP):
        assert textgit("hash-object", "--path=" + path, path) == textgit("rev-parse", GOVERNANCE + ":" + path), "MACHINE_MAP_STALE"
    path = overlay["architecture_manifest"]
    assert textgit("hash-object", "--path=" + path, path) == overlay["architecture_manifest_git_blob"], "MACHINE_MAP_STALE"
    assert textgit("rev-parse", "HEAD:backend") == overlay["backend_tree"], "MACHINE_MAP_STALE"
    assert not textgit("status", "--porcelain", "--untracked-files=normal", "--", "backend"), "MACHINE_MAP_STALE"
    for row in overlay["actual_changed_files"]:
        assert textgit("hash-object", "--path=" + row["path"], row["path"]) == row["git_blob_sha"], "MACHINE_MAP_STALE"
    if require_review:
        review = json.loads((ROOT / overlay["evidence_refs"]["code_review"]).read_text("utf-8-sig"))
        assert review["result"] == "PASS" and review["material_finding_count"] == 0 and review["material_findings"] == []
        assert review["reviewed_backend_tree"] == overlay["backend_tree"]
        assert review["machine_overlay_sha256"] == sha(OUT.read_bytes())
        assert textgit("rev-parse", review["reviewed_source_work_sha"] + ":backend") == overlay["backend_tree"]
    if require_full:
        full = json.loads((ROOT / overlay["evidence_refs"]["full_backend"]).read_text("utf-8-sig"))
        assert full["result"] == "PASS" and full["exit_code"] == 0
        assert full["backend_tree"] == overlay["backend_tree"] and full["exact_reviewed_backend_tree_unchanged"] is True
        review_path = ROOT / overlay["evidence_refs"]["code_review"]
        assert full["code_review_sha256"] == sha(review_path.read_bytes())
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code-work")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--require-review", action="store_true")
    parser.add_argument("--require-full", action="store_true")
    args = parser.parse_args()
    if args.verify_only:
        overlay = json.loads(OUT.read_text("utf-8-sig"))
        verify(overlay, require_review=args.require_review, require_full=args.require_full)
    else:
        assert args.code_work and not args.require_review and not args.require_full
        overlay = expected_overlay(args.code_work)
        OUT.write_text(json.dumps(overlay, ensure_ascii=False, indent=2)+"\n", "utf-8", newline="\n")
        lines = ["# WU-014 actual machine reconciliation overlay", "",
                 "Frozen V4 base plus this exact overlay is the current-map contract under ACR-016.", "",
                 "Code Work: `"+overlay["code_work_sha"]+"`; backend tree: `"+overlay["backend_tree"]+"`.", "",
                 "This records actual code topology; review/full admission is read from matching receipts and is not self-granted by the overlay.", "",
                 "| Actual path | Role | Git blob |", "|---|---|---|"]
        lines += ["| "+r["path"]+" | "+r["role"]+" | `"+r["git_blob_sha"]+"` |" for r in overlay["actual_changed_files"]]
        lines += ["", "New market model/table declarations: "+", ".join(r["model"]+" / "+r["table"] for r in overlay["new_market_model_declarations"])+".", "",
                  "Exact interfaces/lines, migration and test paths, source/Owner-policy contracts and per-file content hashes are in the JSON. Missing or mismatching base/blob/tree/receipt is MACHINE_MAP_STALE.", "",
                  "No WU016/WU020, scheduler, cleanup, HTTP source activation, push/merge or deployment admission.", ""]
        (D / (P+"-machine-reconciliation.md")).write_text("\n".join(lines), "utf-8", newline="\n")
        verify(overlay)
    print(json.dumps(dict(result="PASS", backend_tree=overlay["backend_tree"],
                         code_work_sha=overlay["code_work_sha"], actual_changed_files=len(overlay["actual_changed_files"]),
                         code_review_required=args.require_review, full_backend_required=args.require_full,
                         overlay_sha256=sha(OUT.read_bytes()))))


if __name__ == "__main__":
    main()
