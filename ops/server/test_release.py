#!/usr/bin/env python3
"""WU041 trial qualification. Stdlib only; no network or host mutations.

Native execution and structural traceability are separate: validating a map is
never evidence that the mapped tests passed. Every public function fails closed.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import secrets
import signal
import shutil
import sqlite3
import subprocess
import sys
from uuid import uuid4
import xml.etree.ElementTree as ET

SUITES = ("backend", "vitest", "playwright")
LAYERS = {"static", "unit", "calculation", "database", "integration", "api", "component", "e2e"}
ORACLES = {"frozen_contract", "independent_vector", "hand_calculation", "invariant"}
LINUX_EXCLUSIONS = {"tests/test_dev_entrypoint.py::test_backend_entrypoint_reaches_waitress_with_each_path_kind[" + kind + "]"
    for kind in ("default", "absolute", "relative")}
SUPPLEMENTS = {'unknown_owner','unknown_policy','cutoff','generation','unsafe_path','shared_body','fx_floor',
    'current_universe','long_term_contract','source_validation_pin','backup_collector_concurrency'}
CI_TOOLS_ROOT = Path('/home/pamtest/pam-wu040/runtime/trial-ci-20261028')
CI_LIBRARY_ROOT = CI_TOOLS_ROOT / 'libsysroot'
CI_BROWSER_ROOT = CI_TOOLS_ROOT / 'browsers'
PROGRESS_METADATA = {'docs/BASELINE_MANIFEST.md','docs/architecture/ARCHITECTURE_MANIFEST.md',
    'docs/implementation/IMPLEMENTATION_MANIFEST.md','docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md',
    'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml'}
TRIAL_MMA_KEYS = {'wu041_wu042_trial_runtime_reconciliation','wu041_wu042_trial_completion_publication'}
_NODE_TEST_WORKER_ENV = {"UV_THREADPOOL_SIZE": "1", "NODE_OPTIONS": "--v8-pool-size=1"}


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def _inside(root, relative):
    root = Path(root).resolve(strict=True)
    path = root / relative
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or path.is_symlink():
        raise ValueError("path escapes declared root or is a symlink")
    return resolved


def _closed(value, keys):
    return isinstance(value, dict) and set(value) == set(keys.split())


def _requirements_authority(path):
    rows = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) < 6 or not re.fullmatch(r"[A-Z][A-Z0-9-]*-\d+", cells[1]):
            continue
        primary = re.findall(r"WU-\d{3}", cells[3])
        supporting = list(dict.fromkeys(re.findall(r"WU-\d{3}", cells[4])))
        if len(set(primary)) != 1 or cells[1] in rows:
            raise ValueError("ambiguous frozen responsibility")
        rows[cells[1]] = (primary[0], supporting)
    if len(rows) != 79:
        raise ValueError("authority must contain exactly 79 frozen requirements")
    return rows


def _assertion_valid(repo, ref, node_symbol, suite):
    if not _closed(ref, "path symbol start end sha256"):
        return False
    path = _inside(repo, ref["path"])
    lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    start, end = ref["start"], ref["end"]
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
        return False
    if sha256("".join(lines[start-1:end]).encode()).hexdigest() != ref["sha256"]:
        return False
    if not ref["symbol"] or ref["symbol"] != node_symbol:
        return False
    if suite == "backend":
        tree = ast.parse("".join(lines))
        symbols = [item for item in ast.walk(tree) if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and item.name == ref["symbol"].split(".")[-1]]
        return any(min([symbol.lineno,*[item.lineno for item in symbol.decorator_list]]) <= start <= end <= symbol.end_lineno and any(
            isinstance(item, (ast.Assert, ast.With)) and start <= item.lineno <= item.end_lineno <= end
            for item in ast.walk(symbol)) for symbol in symbols)
    # JS collection provides the exact full title as symbol; assertion must live
    # in the reviewed span. Native inventory, not a guessed AST parser, binds it.
    return "expect(" in "".join(lines[start-1:end])


def _validate_coverage_maps(requirements: dict, retention: dict, inventory: dict, repo: Path) -> list[dict]:
    """Validate closed trace inputs against frozen responsibility and native nodes.

    Fingerprints prove the reviewed assertion has not changed. They do not
    replace a review of the assertion's meaning or independent oracle.
    """
    errors = []
    def fail(code, reference, detail):
        errors.append(dict(code=code, reference=reference, detail=detail))
    if not _closed(requirements, "schema_version profile authority requirements"):
        return [dict(code="SCHEMA", reference="requirements", detail="closed top-level object required")]
    if type(requirements["schema_version"]) is not int or requirements["schema_version"] != 1 or requirements["profile"] != "trial":
        fail("SCHEMA", "requirements", "unsupported schema/profile")
    try:
        authority = requirements["authority"]
        if not _closed(authority, "path sha256") or sha256(_inside(repo, authority["path"]).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != authority["sha256"]:
            raise ValueError("authority fingerprint changed")
        frozen = _requirements_authority(_inside(repo, authority["path"]))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        fail("AUTHORITY", "requirements", str(exc))
        return errors
    if not _closed(inventory, "schema_version suites") or type(inventory["schema_version"]) is not int or inventory["schema_version"] != 1 or set(inventory["suites"]) != set(SUITES):
        fail("SCHEMA", "inventory", "all three native suites required")
        return errors
    native = {}
    for suite in SUITES:
        for item in inventory["suites"][suite]:
            if not _closed(item, "node_id path symbol title_path parameter_id platform"):
                fail("SCHEMA", suite, "closed native node required")
                continue
            key = (suite, item["node_id"])
            if key in native:
                fail("SCHEMA", str(key), "duplicate collected node")
            native[key] = item
    rows = requirements["requirements"]
    ids = [row.get("id") for row in rows]
    if len(ids) != 79 or set(ids) != set(frozen) or len(set(ids)) != len(ids):
        fail("REQUIREMENT_SET", "requirements", "exact frozen 79-ID set required")
    all_cases = {}
    for row in rows:
        identity = row.get("id", "<absent>")
        if not _closed(row, "id primary supporting positive_case_ids negative_case_ids cases"):
            fail("SCHEMA", identity, "closed requirement required")
            continue
        if identity in frozen and (row["primary"], row["supporting"]) != frozen[identity]:
            fail("RESPONSIBILITY", identity, "primary/supporting differ from frozen authority")
        cases = {}
        for case in row["cases"]:
            cid = case.get("case_id", "<absent>")
            if not _closed(case, "case_id suite node_id layer polarity oracle assertion_ref fixture_refs platforms core_retention"):
                fail("SCHEMA", cid, "closed case required")
                continue
            if not cid or cid in cases or case["layer"] not in LAYERS or case["polarity"] not in ("positive", "negative") or not case["platforms"] or type(case["core_retention"]) is not bool:
                fail("SCHEMA", cid, "invalid case identity/layer/polarity/platform")
            cases[cid] = case
            if cid in all_cases and all_cases[cid] != case:
                fail("SCHEMA", cid, "same case ID has conflicting definitions")
            all_cases[cid] = case
            node = native.get((case["suite"], case["node_id"]))
            if node is None or "::" not in case["node_id"]:
                fail("UNCOLLECTED", cid, "exact native node missing")
            try:
                if not _assertion_valid(repo, case["assertion_ref"], node["symbol"] if node else "", case["suite"]):
                    raise ValueError("assertion span/symbol/fingerprint invalid")
                if node and case["assertion_ref"]["path"] != node["path"]:
                    raise ValueError("assertion belongs to another collected file")
            except (OSError, ValueError, KeyError, TypeError, SyntaxError) as exc:
                fail("ASSERTION", cid, str(exc))
            oracle = case["oracle"]
            try:
                if not _closed(oracle, "kind reference expected assertions") or oracle["kind"] not in ORACLES or oracle["expected"] in (None, "", [], {}) or not oracle["assertions"] or not all(isinstance(a, str) and a.strip() for a in oracle["assertions"]):
                    raise ValueError("independent nonempty oracle required")
                reference, line = oracle["reference"].rsplit(":", 1)
                reference_lines = _inside(repo, reference).read_text(encoding="utf-8-sig").splitlines()
                if not 1 <= int(line) <= len(reference_lines):
                    raise ValueError("oracle reference is outside source")
                for fixture in case["fixture_refs"]: _inside(repo, fixture)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                fail("ORACLE", cid, str(exc))
        for polarity in ("positive", "negative"):
            refs = row[polarity + "_case_ids"]
            if not refs or len(refs) != len(set(refs)) or any(cid not in cases or cases[cid]["polarity"] != polarity for cid in refs):
                fail("POLARITY", identity, f"independent {polarity} assertions required")
        for pos in row["positive_case_ids"]:
            for neg in row["negative_case_ids"]:
                if pos in cases and neg in cases and (cases[pos]["assertion_ref"] == cases[neg]["assertion_ref"] or (
                        (cases[pos]["suite"], cases[pos]["node_id"]) == (cases[neg]["suite"], cases[neg]["node_id"])
                        and cases[pos]["assertion_ref"]["sha256"] == cases[neg]["assertion_ref"]["sha256"])):
                    fail("POLARITY", identity, "one assertion cannot supply both polarities")
    if not _closed(retention, "schema_version profile retention supplements") or type(retention["schema_version"]) is not int or retention["schema_version"] != 1 or retention["profile"] != "trial":
        fail("SCHEMA", "retention", "closed retention object required")
        return errors
    letters = [row.get("case") for row in retention["retention"]]
    if len(letters) != 20 or set(letters) != set("ABCDEFGHIJKLMNOPQRST"):
        fail("RETENTION_SET", "retention", "exact unique A–T set required")
    supplements = [row.get('case') for row in retention['supplements']]
    if len(supplements) != len(SUPPLEMENTS) or set(supplements) != SUPPLEMENTS:
        fail('SUPPLEMENT_SET', 'supplements', 'exact reviewed supplemental assertion matrix required')
    for row in retention["retention"] + retention["supplements"]:
        if not _closed(row, "case owner_wus core_case_ids supplemental_case_ids required_results"):
            fail("SCHEMA", "retention", "closed retention row required")
            continue
        if not row["owner_wus"] or not row["core_case_ids"] or not row["required_results"]:
            fail("RETENTION_CASE", row["case"], "owner/core/required assertions empty")
        if not all(isinstance(value,str) and value.strip() for value in row['required_results']):
            fail('SCHEMA', row['case'], 'required_results must contain explicit assertion strings')
        for cid in row["core_case_ids"] + row["supplemental_case_ids"]:
            if cid not in all_cases or (cid in row["core_case_ids"] and not all_cases[cid]["core_retention"]):
                fail("RETENTION_CASE", row["case"], "unmapped core assertion")
    return errors


def validate_coverage_maps(requirements: dict, retention: dict, inventory: dict, repo: Path) -> list[dict]:
    try:
        return _validate_coverage_maps(requirements, retention, inventory, repo)
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
        return [dict(code="SCHEMA", reference="coverage", detail="malformed closed input: " + str(exc))]


def validate_governance_evidence(seal, repo):
    """Static preservation check, never a substitute for Owner approval/review."""
    errors = []
    fixed = dict(governance_mode="MANUAL_GIT_GOVERNANCE",
        framework_role="ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE", research_role="EVOLVING_RESEARCH_KNOWLEDGE_BASE",
        formal_gate1="NOT_CLAIMED", human_gates=dict(gate5="BLOCKED_INDEPENDENT_COPY", gate8="NOT_CLAIMED", gate9="NOT_CLAIMED"))
    try:
        if not _closed(seal, "schema_version source_governance_commit governance_mode framework_role research_role formal_gate1 human_gates files_sha256"):
            raise ValueError("closed governance seal required")
        if type(seal["schema_version"]) is not int or seal["schema_version"] != 1 or not re.fullmatch("[0-9a-f]{40}", seal["source_governance_commit"]):
            raise ValueError("invalid published governance identity")
        for key, value in fixed.items():
            if seal[key] != value: errors.append("governance authority/gate conflict: " + key)
        if errors: return dict(fixed,status='FAIL',errors=errors)
        if not seal["files_sha256"]: errors.append("empty frozen authority set")
        published = {}
        for path, expected in seal["files_sha256"].items():
            historic = _published_governance_blob(repo,seal['source_governance_commit'],path).replace(b'\r\n',b'\n')
            published[path] = historic
            if sha256(historic).hexdigest()!=expected: errors.append('published Git authority hash differs: '+path)
            content = _inside(repo, path).read_bytes().replace(b"\r\n", b"\n")
            if path not in PROGRESS_METADATA and sha256(content).hexdigest() != expected:
                errors.append("published normative authority changed: " + path)
        expected_archive = {name for name in seal["files_sha256"] if name.startswith(".gpt-codex/")}
        actual_archive = {path.relative_to(repo).as_posix() for path in (Path(repo) / ".gpt-codex").rglob("*") if path.is_file()}
        if expected_archive != actual_archive: errors.append("archived evidence file set changed")
        if not errors:
            errors.extend(_current_governance_metadata(repo,published))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc: errors.append(str(exc))
    return dict(fixed, status="FAIL" if errors else "STATIC_GOVERNANCE_EVIDENCE_VALIDATED", errors=errors)


def _published_governance_blob(repo,commit,path):
    return subprocess.run(['git','-C',str(repo),'show',commit+':'+path],check=True,capture_output=True,timeout=30).stdout


def _unique_json(raw):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('duplicate governance JSON key: '+key)
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=pairs)


def _trial_metadata_errors(overlay):
    errors=[]
    if not isinstance(overlay,dict) or not overlay:return ['trial MMA overlay must be a nonempty object']
    expected_versions=dict(product=11,architecture=25,plan=22,frontend=4)
    progress=[]
    def visit(value,context=''):
        if isinstance(value,dict):
            for key,child in value.items():
                normalized=re.sub(r'[^a-z0-9]','',key.lower())
                if normalized in ('baselines','baselineversions','targetbaselines') and child!=expected_versions:
                    errors.append('trial baseline versions differ from published V11/V25/V22/V4')
                allowed={
                    'formalgate1':{'NOT_CLAIMED','NOT_AUTOMATICALLY_CLAIMED'},'gate1':{'NOT_CLAIMED','NOT_AUTOMATICALLY_CLAIMED'},
                    'formalgate5':{'BLOCKED_INDEPENDENT_COPY'},'gate5':{'BLOCKED_INDEPENDENT_COPY'},
                    'formalgate67':{'NOT_FORMALLY_PASSED','NOT_CLAIMED'},'formalgate6':{'NOT_FORMALLY_PASSED','NOT_CLAIMED'},
                    'formalgate7':{'NOT_FORMALLY_PASSED','NOT_CLAIMED'},'mmapredeploy':{'NOT_PASSED','NOT_CLAIMED'},
                    'gate8':{'OWNER_ONLY_UNCLAIMED','NOT_CLAIMED'},'formalgate8':{'OWNER_ONLY_UNCLAIMED','NOT_CLAIMED'},
                    'gate9':{'PRODUCTION_NOT_AUTHORIZED','NOT_CLAIMED'},'formalgate9':{'PRODUCTION_NOT_AUTHORIZED','NOT_CLAIMED'}}
                trial_local_gate=context.startswith('trial_gates') and normalized in ('gate1','gate5')
                if normalized in allowed and not trial_local_gate and (not isinstance(child,str) or child not in allowed[normalized]):
                    errors.append('trial metadata cannot grant formal authorization: '+key)
                if normalized in ('productionauthorized','productiondeploymentauthorized') and child is not False:
                    errors.append('production authorization is not granted by trial metadata')
                if normalized in ('progress','formalprogress','projectprogress','trialprogress','trialprofileprogress'):
                    if child not in ('39/44','40/44','41/44'):errors.append('trial progress outside approved 39→40→41 sequence')
                    else:progress.append(child)
                if normalized in ('completedworkunits','completedset'):
                    accepted={'WU001-WU038,WU040','WU001-WU038,WU040-WU041','WU001-WU038,WU040-WU042',
                        'WU001-WU038,WU040,WU041','WU001-WU038,WU040,WU041,WU042'}
                    if not isinstance(child,str) or child.replace('–','-').replace('—','-').replace(' ','') not in accepted:
                        errors.append('trial completion set includes uncompleted/out-of-scope WUs')
                visit(child,key if not context else context+'.'+key)
        elif isinstance(value,list):
            for child in value:visit(child,context)
    visit(overlay)
    for count in progress:
        if count in ('40/44','41/44') and overlay.get('WU041',overlay.get('wu041'))!='INTEGRATED_COMPLETE_TRIAL_PROFILE':
            errors.append('40/41 progress requires explicit WU041 trial-profile completion')
        if count=='41/44' and overlay.get('WU042',overlay.get('wu042'))!='INTEGRATED_COMPLETE_TRIAL_PROFILE':
            errors.append('41 progress requires explicit WU042 trial-profile completion')
    return errors


def _current_governance_metadata(repo,published):
    errors=[]
    relative='docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml'
    historic=_unique_json(published[relative].decode('utf-8'))
    current=_unique_json(_inside(repo,relative).read_text(encoding='utf-8'))
    if not isinstance(current,dict):raise ValueError('MMA top level must be a closed JSON object')
    schema=historic['contract_schema']
    required=set(schema['required_top_level_keys']);allowed=set(schema['allowed_top_level_keys'])
    if schema['additional_top_level_keys_allowed'] is not False or not required<=set(current)<=allowed:
        errors.append('current MMA violates published closed top-level schema')
    if current.get('contract_schema')!=schema:errors.append('current MMA changed published schema/allowlist')
    for key,value in historic.items():
        if current.get(key)!=value:errors.append('historical/normative MMA object changed: '+key)
    additions=set(current)-set(historic)
    if not additions<=TRIAL_MMA_KEYS:errors.append('MMA addition is outside the two approved trial metadata keys')
    for key in additions:errors.extend(_trial_metadata_errors(current[key]))
    policy=current.get('wu041_wu042_one_month_trial_policy_publication',{})
    if policy.get('baselines')!=dict(product=11,architecture=25,plan=22,frontend=4):errors.append('current published baseline identity differs')
    for path in PROGRESS_METADATA- {relative}:
        original=published[path].decode('utf-8')
        content=_inside(repo,path).read_text(encoding='utf-8')
        if content.count(original)!=1:
            errors.append('published normative manifest/MD text was rewritten: '+path);continue
        added=content.replace(original,'',1).strip()
        if added:
            if not additions:errors.append('new publication text lacks an approved structured MMA overlay')
            if not re.search(r'WU-?041|WU-?042|trial',added,re.I):errors.append('metadata append lacks explicit trial scope')
            if re.search(r'(?:formal[_ -]?gate[1589]|gate[589]|MMA[-_]PREDEPLOY|production_authorized)\s*[=:]\s*(?:PASS|AUTHORIZED|true)',added,re.I):
                errors.append('manifest append falsely grants a formal gate/production authorization')
            for label,want in (('PRODUCT_BASELINE_V',11),('ARCHITECTURE_BASELINE_V',25),('IMPLEMENTATION_PLAN_V',22),('FRONTEND_BASELINE_V',4)):
                if any(int(found)!=want for found in re.findall(label+r'(\d+)',added)):
                    errors.append('metadata append silently changes a frozen baseline version')
    return errors


def _native_identity(suite, node):
    if suite == "backend":
        address, bracket, parameter = node["node_id"].partition("[")
        parts = address.split("::")
        parts[-1] += bracket + parameter
        return (".".join([parts[0].removesuffix(".py").replace("/", "."), *parts[1:-1]]), parts[-1])
    if suite == "vitest":
        return (node["path"].removeprefix("frontend/"), " > ".join(node["title_path"]))
    project, *titles = node["title_path"]
    return (node["path"].removeprefix("frontend/tests/"), f"[{project}] " + " › ".join(titles))


def _pytest_terminal_outcomes(rows, stdout):
    """Require one native -vv status per exact collected node, including XPASS.

    pytest 9.1.1 JUnit represents non-strict XPASS as an ordinary passing case.
    Its already-bound terminal stream is therefore required as a second source.
    Parameter/title substrings never classify outcomes.
    """
    expected = {row['node_id'] for row in rows}
    if stdout is None: raise ValueError('native pytest stdout is required')
    outcomes = {}
    for line in Path(stdout).read_text(encoding='utf-8').splitlines():
        candidates = []
        for match in re.finditer(r' (PASSED|FAILED|SKIPPED|XFAIL|XPASS|ERROR)(?= |$)', line):
            prefix, tail = line[:match.start()], line[match.end():]
            if tail and not (tail.startswith(' (') or re.fullmatch(r'\s+\[\s*\d+%\]\s*', tail)):
                continue
            # Inherited tests may include pytest's source-location annotation.
            node_id = prefix if prefix in expected else prefix.rsplit(' <- ', 1)[0]
            if node_id in expected: candidates.append((node_id, match.group(1).lower()))
        if not candidates:
            if re.match(r'^.+?\.py::', line) and re.search(r' (PASSED|FAILED|SKIPPED|XFAIL|XPASS|ERROR)(?= |$)', line):
                raise ValueError('unknown native pytest terminal node/status')
            continue
        if len(candidates) != 1 or candidates[0][0] in outcomes:
            raise ValueError('duplicate or ambiguous native pytest terminal status')
        node_id, status = candidates[0]
        outcomes[node_id] = 'failed' if status == 'error' else status
    if set(outcomes) != expected: raise ValueError('native pytest terminal set differs from collected set')
    return outcomes


def read_native_results(inventory: dict, reports: dict[str, Path], *, backend_stdout=None) -> dict:
    """Parse native JUnit using a pre-collected, unambiguous identity map.

    Playwright must set PLAYWRIGHT_JUNIT_INCLUDE_PROJECT_IN_TEST_NAME=1.
    XML errors, rerun duplicates, unknown/omitted testcases and xfail all fail.
    """
    nodes, failures = [], []
    for suite in SUITES:
        try:
            expected = {}
            rows = inventory["suites"][suite]
            if not rows: raise ValueError("empty native suite")
            for row in rows:
                identity = _native_identity(suite, row)
                if identity in expected: raise ValueError("ambiguous native classname/name")
                expected[identity] = row
            terminal = _pytest_terminal_outcomes(rows, backend_stdout) if suite == 'backend' else None
            path = Path(reports[suite])
            root = ET.parse(path).getroot()
            if root.tag not in ("testsuites", "testsuite"): raise ValueError("not native JUnit")
            seen = set()
            for testcase in root.iter("testcase"):
                identity = (testcase.get("classname"), testcase.get("name"))
                if identity not in expected or identity in seen:
                    raise ValueError("extra, duplicate or ambiguous native testcase")
                seen.add(identity)
                skipped, failed, error = testcase.find("skipped"), testcase.find("failure"), testcase.find("error")
                outcome = "passed"
                if skipped is not None:
                    outcome = "xfail" if "xfail" in (skipped.get("type", "") + skipped.get("message", "")).lower() else "skipped"
                elif failed is not None or error is not None:
                    outcome = "failed"
                if terminal is not None:
                    status = terminal[expected[identity]['node_id']]
                    if outcome == 'passed' and status == 'xpass': outcome = 'xpass'
                    elif status != outcome: raise ValueError('native pytest terminal/JUnit outcome differs')
                nodes.append(dict(suite=suite, node_id=expected[identity]["node_id"],
                    native_identity=list(identity), outcome=outcome, duration=float(testcase.get("time", "0")),
                    report=str(path), report_sha256=digest(path)))
                if outcome not in ("passed", "skipped"): failures.append(f"{suite}: {identity}: {outcome}")
            if seen != set(expected): raise ValueError("native completed set differs from collected set")
            # Native reporters emit suite-level errors for collection/unhandled failures.
            if any(int(item.get(field, "0")) for item in [root,*root.iter("testsuite")] for field in ('errors','failures')):
                raise ValueError("native suite/root reports errors or failures")
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
            failures.append(f"{suite}: {exc}")
    return dict(status="FAIL" if failures else "COMPLETE", nodes=nodes, failures=failures)


def aggregate_trial_report(bindings: dict, inventory: dict, results: dict, coverage: dict) -> dict:
    """Qualify one exact execution; retain original failure/exit evidence."""
    failures = list(results.get("failures", []))
    expected_commands = {"backend", "typecheck", "lint", "build", "vitest", "playwright"}
    if (bindings.get("status") != "VERIFIED" or bindings.get("profile") != "trial"
            or not bindings.get("execution_id") or not bindings.get("host_verified")
            or not bindings.get("before_sha256") or bindings.get("before_sha256") != bindings.get("after_sha256")
            or bindings.get("formal_gate1") != "NOT_CLAIMED" or bindings.get("gate5") != "BLOCKED_INDEPENDENT_COPY"
            or bindings.get("production_authorized") is not False):
        failures.append("unverified, changed or incompatible execution binding")
    commands = results.get("commands", [])
    names = [item.get("name") for item in commands]
    if set(names) != expected_commands or len(names) != len(expected_commands):
        failures.append("exact six full commands required")
    for command in commands:
        if command.get("exit_code") != 0 or command.get("signal") or command.get("timeout") or command.get("execution_id") != bindings.get("execution_id"):
            failures.append(f"command failed, terminated or stale: {command.get('name')}")
    expected = []
    try:
        for suite in SUITES:
            rows = inventory["suites"][suite]
            if not rows: failures.append(f"empty collected suite: {suite}")
            expected.extend((suite, item["node_id"]) for item in rows)
    except (KeyError, TypeError): failures.append("invalid native inventory")
    actual = [(item.get("suite"), item.get("node_id")) for item in results.get("nodes", [])]
    if Counter(actual) != Counter(expected) or len(set(expected)) != len(expected):
        failures.append("collected/completed exact sets differ or contain duplicate nodes")
    core = {(row.get("suite"), row.get("node_id")) for row in coverage.get("core_nodes", [])}
    exclusions = {}
    for row in bindings.get("platform_exclusions", []):
        if (_closed(row, "suite node_id platform reason") and row["platform"] == "linux" and row["reason"]
                and row["suite"] == "backend" and row["node_id"] in LINUX_EXCLUSIONS
                and any(item["node_id"] == row["node_id"] and item["platform"] == "linux" for item in inventory.get("suites", {}).get("backend", []))):
            exclusions[(row["suite"], row["node_id"])] = row
        else: failures.append("invalid platform exclusion")
    for row in results.get("nodes", []):
        key = (row.get("suite"), row.get("node_id"))
        outcome = row.get("outcome")
        if outcome != "passed" and not (outcome == "skipped" and key in exclusions and key not in core):
            failures.append(f"nonpassing native node: {key}: {outcome}")
    rc02 = coverage.get("rc02", {})
    if (coverage.get("status") != "COVERAGE_MAP_VALIDATED" or coverage.get("requirements") != 79
            or coverage.get("retention_cases") != 20 or coverage.get("errors")
            or rc02.get("status") != "COMPLETE" or Counter(rc02.get("cases", [])) != Counter("ABCDEFG")
            or set(rc02.get("layers", [])) != {"domain", "api", "component", "e2e"}):
        failures.append("79/A–T/RC02 coverage incomplete")
    if results.get("status") != "COMPLETE": failures.append("native results incomplete")
    return dict(schema_version=1, kind="TrialAutomatedTestReport", profile="trial",
        status="FAIL" if failures else "TRIAL_AUTOMATED_TESTS_PASS",
        execution_id=bindings.get("execution_id"), authority=bindings.get("authority", {}), bindings=bindings,
        host=bindings.get("host", {}), started_at=bindings.get("started_at"), finished_at=datetime.now(timezone.utc).isoformat(),
        commands=commands, inventory=inventory, results=results.get("nodes", []), coverage=coverage,
        skips=[row for row in results.get("nodes", []) if row.get("outcome") == "skipped"],
        xfails=[row for row in results.get("nodes", []) if row.get("outcome") in ("xfail", "xpass")],
        failures=failures, artifacts=results.get("artifacts", []), limitations=["Formal Gate1 is not claimed; independent backup copy remains blocked."],
        formal_gate1="NOT_CLAIMED", gate5="BLOCKED_INDEPENDENT_COPY", production_authorized=False)


def _unique_nodes(rows):
    identities = [row["node_id"] for row in rows]
    if not identities or len(identities) != len(set(identities)):
        raise ValueError("empty or ambiguous native collection")
    return rows


def parse_pytest_inventory(output):
    rows = []
    for line in output.splitlines():
        if not re.match(r"^tests/.*\.py::", line): continue
        path, *symbols = line.split("::")
        title = symbols[-1]
        parameter = title[title.index("[")+1:-1] if "[" in title and title.endswith("]") else None
        symbol = ".".join([*symbols[:-1], title.split("[", 1)[0]])
        rows.append(dict(node_id=line, path="backend/" + path, symbol=symbol,
            title_path=symbols, parameter_id=parameter, platform=sys.platform))
    return _unique_nodes(rows)


def parse_vitest_inventory(collected, repo):
    if not isinstance(collected, list): raise ValueError("Vitest native list JSON must be a list")
    rows = []
    for item in collected:
        if set(item) != {"name", "file"} or not item["name"]: raise ValueError("unrecognized native Vitest identity")
        path = Path(item["file"]).resolve().relative_to(Path(repo).resolve()).as_posix()
        title = item["name"]
        rows.append(dict(node_id=path + "::" + json.dumps(title, ensure_ascii=False), path=path,
            symbol=title, title_path=[title], parameter_id=None, platform=sys.platform))
    return _unique_nodes(rows)


def parse_playwright_inventory(collected):
    if collected.get("errors"): raise ValueError("Playwright native collection failed")
    rows = []
    def visit(suite, ancestors):
        for spec in suite.get("specs", []):
            for test in spec["tests"]:
                project = test["projectName"]
                titles = [project, *ancestors, spec["title"]]
                path = "frontend/tests/" + spec["file"].replace("\\", "/")
                rows.append(dict(node_id=path + "::" + json.dumps(titles, ensure_ascii=False), path=path,
                    symbol=" › ".join(titles), title_path=titles, parameter_id=None, platform=sys.platform))
        for child in suite.get("suites", []): visit(child, [*ancestors, child["title"]])
    for suite in collected["suites"]: visit(suite, [])
    return _unique_nodes(rows)


def validate_scratch_environment(scratch: Path, env: dict):
    """Only a fresh absolute scratch root and one canonical test DB are accepted."""
    scratch = Path(scratch)
    if not scratch.is_absolute() or not scratch.is_dir() or scratch.is_symlink() or any(p.is_symlink() for p in scratch.parents):
        raise ValueError("scratch must be an existing absolute directory without symlink traversal")
    if any((scratch / name).exists() for name in ("report.json", "artifact-index.json", "bindings.json", "inventory", "junit", "logs", "fixtures", "pytest", "browser-artifacts")):
        raise ValueError("scratch contains prior execution artifacts")
    canonical = Path(env.get("PAM_DB_PATH", ""))
    if not canonical.is_absolute() or not canonical.resolve().is_relative_to(scratch.resolve()) or not canonical.name.endswith(".scratch.sqlite3"):
        raise ValueError("canonical test DB must be inside scratch")
    if canonical.exists() or canonical.is_symlink(): raise ValueError('canonical test DB must not contain prior data')
    if env.get("PAM_AUTH_DB_PATH"):
        raise ValueError("legacy DB environment must be empty")
    if env.get("PAM_ENVIRONMENT") != "test" or env.get("DJANGO_SETTINGS_MODULE") != "pam.config.settings":
        raise ValueError("only base test settings may be loaded")
    if any(name in env for name in ("PAM_SECRET_KEY_FILE", "PAM_ENV_FILE", "DJANGO_CONFIGURATION", "PAM_RUNTIME_CONFIG")):
        raise ValueError("production/secret configuration environment forbidden")


def verify_host_attestation(attestation, scratch, source_commit):
    actual, errors = {}, []
    required = "execution_id linux_namespace_id default_route uid resource_limits tool_versions scratch_root source_commit recorded_at".split()
    if not _closed(attestation, " ".join(required)):
        errors.append("closed root attestation fields required")
    try:
        if sys.platform != "linux": raise ValueError("final trial qualification requires Linux")
        actual["uid"] = os.getuid()
        actual["linux_namespace_id"] = int(re.search(r"\[(\d+)\]", os.readlink("/proc/self/ns/net")).group(1))
        actual["cwd"] = str(Path.cwd().resolve())
        default_routes = []
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            fields = line.split()
            if fields[1] == "00000000" and int(fields[3], 16) & 1: default_routes.append(fields[0])
        for line in Path("/proc/net/ipv6_route").read_text().splitlines():
            fields = line.split()
            if fields[0] == "0" * 32 and fields[1] == "00" and fields[-1] != "lo" and int(fields[8], 16) & 1:
                default_routes.append(fields[-1])
        actual["default_route"] = bool(default_routes)
        cgroup_path, actual["resource_limits"] = _observe_cgroup_limits()
        # Observation comes only from pinned, verified kernel directories.
        # Keep the canonical membership and existing closed consumer fields.
        # An optional proc-root bridge grants no authority to application jobs.
        # These reserved lines preserve reviewed source assertion positions.


        if not _closed(attestation["resource_limits"], "memory_max_bytes cpu_quota_percent tasks_max"):
            raise ValueError("closed resource limits required")
        for key in ("uid", "linux_namespace_id", "default_route", "resource_limits"):
            if actual[key] != attestation[key]: errors.append(f"actual host {key} differs from root attestation")
        if actual["uid"] == 0 or actual["default_route"]: errors.append("root or routed final execution forbidden")
        if Path(attestation["scratch_root"]).resolve() != Path(scratch).resolve() or attestation["source_commit"] != source_commit:
            errors.append("root scratch/source binding differs")
        if not attestation["execution_id"] or not attestation["tool_versions"]: errors.append("root execution/tool binding missing")
        actual["cgroup"] = cgroup_path
    except (OSError, ValueError, KeyError, TypeError, StopIteration, AttributeError) as exc:
        errors.append(str(exc))
    return dict(verified=not errors, actual=actual, attestation=attestation, errors=errors)


def _git(repo, *arguments):
    return subprocess.run(["git", "-C", str(repo), *arguments], check=True, capture_output=True,
        text=True, encoding="utf-8", timeout=30).stdout.strip()


def _hash_files(repo, paths):
    return {Path(path).relative_to(repo).as_posix(): digest(path) for path in sorted(paths) if Path(path).is_file()}


def source_bindings(repo: Path):
    """Return the RC schema's source bindings without importing application code."""
    repo = Path(repo).resolve(strict=True)
    head = _git(repo, "rev-parse", "HEAD")
    return dict(backend_commit=head, backend_app_tree=_git(repo, "rev-parse", "HEAD:backend/pam"),
        frontend_commit=head, frontend_tree=_git(repo, "rev-parse", "HEAD:frontend"),
        backend_lock_sha256=digest(repo / "backend/requirements.lock"),
        frontend_lock_sha256=digest(repo / "frontend/package-lock.json"),
        migration_files_sha256=_hash_files(repo, (repo / "backend/pam").glob("*/migrations/*.py")),
        calculator_files_sha256=_hash_files(repo, [*(repo / "backend/pam/calculation").rglob("*.py"), *(repo / "backend/pam/risk").rglob("*.py")]),
        adapter_files_sha256=_hash_files(repo, (repo / "backend/pam/market").rglob("*.py")),
        dist_files_sha256=_hash_files(repo, (repo / "frontend/dist").rglob("*")),
        operational_templates_sha256=_hash_files(repo, (repo / "ops/server").glob("*")))


def _node_command():
    node = os.environ.get("PAM_TEST_NODE") or shutil.which("node")
    if not node: raise ValueError("native Node executable unavailable")
    return str(Path(node).resolve(strict=True))


def _npm_command():
    if os.environ.get("PAM_TEST_NPM_CLI"):
        return [_node_command(), str(Path(os.environ["PAM_TEST_NPM_CLI"]).resolve(strict=True))]
    npm = shutil.which("npm")
    if not npm: raise ValueError("native npm executable unavailable")
    return [npm]


def current_tool_versions():
    """Actual interpreter, native host tools and complete installed distribution inventory."""
    from importlib.metadata import distributions
    tools = dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
        python_executable_sha256=digest(sys.executable), node_executable_sha256=digest(_node_command()))
    npm_command = _npm_command()
    tools["npm_executable_sha256"] = digest(npm_command[-1])
    for name, argv in (("node", [_node_command(), "--version"]), ("npm", [*_npm_command(), "--version"]),
            ("git", ["git", "--version"])):
        result = subprocess.run(argv, check=True, capture_output=True, text=True, encoding="utf-8", timeout=30)
        tools[name] = result.stdout.strip().splitlines()[0]
    for name, flag in (("age", "--version"), ("age-keygen", "--version"), ("caddy", "version"), ("logrotate", "--version")):
        configured = os.environ.get({"age": "PAM_TEST_AGE_BIN", "age-keygen": "PAM_TEST_AGE_KEYGEN"}.get(name, ""))
        if configured and (not Path(configured).is_absolute() or not Path(configured).is_file()):
            raise ValueError("absolute regular test age executable required")
        executable = configured or shutil.which(name)
        if not executable: raise ValueError(f"native host tool unavailable: {name}")
        result = subprocess.run([executable, flag], check=True, capture_output=True, text=True, timeout=30)
        tools[name] = dict(version=(result.stdout or result.stderr).strip().splitlines()[0], binary_sha256=digest(executable))
    tools["python_distributions"] = {item.metadata["Name"]: item.version for item in sorted(distributions(), key=lambda item: item.metadata["Name"].lower())}
    tools["platform"] = dict(system=platform.system(), release=platform.release(), machine=platform.machine(), libc=list(platform.libc_ver()))
    loader, libraries = _qualified_loader_paths(os.environ.get('LD_LIBRARY_PATH'))
    tools['ci_loader'] = dict(LD_LIBRARY_PATH=loader, files=libraries)
    tools['playwright_binaries'] = _playwright_binary_inventory()
    return tools


def _qualified_loader_paths(value):
    if value is None: return '', {}
    directories = value.split(os.pathsep)
    if any(not item for item in directories) or len(set(directories)) != len(directories):
        raise ValueError('empty or duplicate private CI loader path')
    root = CI_LIBRARY_ROOT.resolve(strict=True)
    for directory in directories:
        path = Path(directory)
        if (not path.is_absolute() or not path.is_dir() or path.is_symlink()
                or str(path) != str(path.resolve(strict=True)) or not path.resolve().is_relative_to(root)):
            raise ValueError('private CI loader path is noncanonical or outside fixed libsysroot')
    files = {}
    for path in sorted(root.rglob('*')):
        if not path.is_file(): continue
        target = path.resolve(strict=True)
        if not target.is_relative_to(root): raise ValueError('CI library target escapes fixed libsysroot')
        files[path.relative_to(root).as_posix()] = dict(sha256=digest(target), size=target.stat().st_size,
            target=target.relative_to(root).as_posix())
    if not files: raise ValueError('private CI loader root contains no qualified libraries')
    return value, files


def _playwright_binary_inventory():
    configured = os.environ.get('PLAYWRIGHT_BROWSERS_PATH')
    if not configured: raise ValueError('explicit fixed Playwright browser root required')
    root = Path(configured)
    if (not root.is_absolute() or root.is_symlink() or str(root) != str(root.resolve(strict=True))
            or root.resolve() != CI_BROWSER_ROOT.resolve(strict=True)):
        raise ValueError('Playwright binary root differs from fixed reviewed CI root')
    repo = Path(__file__).resolve().parents[2]
    declaration = json.loads((repo / 'frontend/node_modules/playwright-core/browsers.json').read_text(encoding='utf-8'))
    revisions = {row['name']: row for row in declaration['browsers']}
    if revisions['chromium-headless-shell']['revision'] != '1248': raise ValueError('Playwright revision differs from reviewed 1248')
    result = {}
    for name, glob, flag in (('chromium-headless-shell','chrome-headless-shell','--version'),('ffmpeg','ffmpeg-linux','-version')):
        revision = revisions[name]['revision']
        directory = root / (name.replace('-','_') + '-' + revision if name != 'ffmpeg' else 'ffmpeg-' + revision)
        candidates = [path for path in directory.rglob(glob) if path.is_file()]
        if len(candidates) != 1: raise ValueError('missing or ambiguous native browser executable: ' + name)
        executable = candidates[0].resolve(strict=True)
        if not executable.is_relative_to(root): raise ValueError('browser executable escapes reviewed root')
        version = subprocess.run([str(executable),flag],check=True,capture_output=True,text=True,timeout=30)
        actual_version = (version.stdout or version.stderr).strip().splitlines()[0]
        if name == 'chromium-headless-shell' and revisions[name]['browserVersion'] not in actual_version:
            raise ValueError('actual Chromium version differs from pinned browser package')
        result[name] = dict(path=str(executable),revision=revision,version=actual_version,
            sha256=digest(executable),size=executable.stat().st_size)
    # Locale/ICU/resources also affect browser execution, so bind the installed
    # browser tree alongside its actual executable version and package revision.
    resources={}
    for path in sorted(root.rglob('*')):
        if not path.is_file(): continue
        if not path.resolve(strict=True).is_relative_to(root): raise ValueError('browser resource escapes fixed root')
        resources[path.relative_to(root).as_posix()] = digest(path)
    result['files_sha256'] = resources
    return result


def validate_js_dependencies(locked, installed, system, architecture, libc=None):
    errors = []
    def applies(selectors, actual):
        if not selectors: return True
        positive = [item for item in selectors if not item.startswith("!")]
        return (not positive or actual in positive) and "!" + actual not in selectors
    for name, entry in locked.items():
        if not name: continue
        supported = applies(entry.get("os", []), system) and applies(entry.get("cpu", []), architecture) and applies(entry.get('libc', []),libc)
        if not supported and entry.get("optional") and name not in installed: continue
        if installed.get(name) != entry.get("version"): errors.append("installed JS package differs from lock: " + name)
    return errors


def _dependency_inventory(repo, tools):
    errors = []
    python = {re.sub(r"[-_.]+", "-", name).lower(): version for name, version in tools["python_distributions"].items()}
    for filename in ("requirements.lock", "requirements-test.lock", "requirements-postgresql.lock"):
        path = repo / "backend" / filename
        for name, version in re.findall(r"(?m)^([a-zA-Z0-9_.-]+)==([^\s;\\]+)", path.read_text(encoding="utf-8")):
            if python.get(re.sub(r"[-_.]+", "-", name).lower()) != version: errors.append("installed Python package differs from lock: " + name)
    lock = json.loads((repo / "frontend/package-lock.json").read_text(encoding="utf-8"))["packages"]
    installed = {}
    for name in lock:
        if not name: continue
        path = repo / "frontend" / name / "package.json"
        if path.is_file(): installed[name] = json.loads(path.read_text(encoding="utf-8"))["version"]
    architecture = {"x86_64": "x64", "AMD64": "x64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    libc=platform.libc_ver()[0] or None
    errors.extend(validate_js_dependencies(lock, installed, sys.platform, architecture,libc))
    if tools["node"] != "v24.21.0" or tools["npm"] != "11.19.0" or not tools["python"].startswith("3.13."):
        errors.append("native Python/Node/npm differ from frozen runtime family/versions")
    return dict(python=python, javascript=installed, platform=dict(system=sys.platform, architecture=architecture,libc=libc), errors=errors)


def validate_runtime_versions(runtime, tools):
    distributions = {name.lower(): version for name, version in tools['python_distributions'].items()}
    actual = dict(python=tools['python'],sqlite=tools['sqlite'],django=distributions.get('django'),
        drf=distributions.get('djangorestframework'),waitress=distributions.get('waitress'),
        caddy=tools['caddy']['version'],caddy_binary_sha256=tools['caddy']['binary_sha256'])
    errors=[]
    for key,value in actual.items():
        expected=runtime.get(key)
        if key=='caddy':
            expected_version=re.match(r'v?\d+\.\d+\.\d+',expected or '')
            actual_version=re.match(r'v?\d+\.\d+\.\d+',value or '')
            if not expected_version or not actual_version or expected_version[0].lstrip('v')!=actual_version[0].lstrip('v'):
                errors.append('RC runtime version differs: '+key)
        elif value is None or value!=expected:errors.append('RC runtime binding differs: '+key)
    return errors


def _schema_errors(value, schema, location="manifest"):
    errors = []
    if "const" in schema and (type(value) is not type(schema["const"]) or value != schema["const"]):
        errors.append(location + ": constant mismatch")
    kind = schema.get("type")
    valid = {"object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
        "boolean": type(value) is bool, "integer": type(value) is int, "number": type(value) in (int, float)}
    if kind and not valid.get(kind, False): return [location + ": wrong type"]
    if isinstance(value, dict):
        missing = set(schema.get("required", [])) - set(value)
        if missing: errors.append(location + ": missing " + ",".join(sorted(missing)))
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        if len(value) < schema.get("minProperties", 0): errors.append(location + ": empty object")
        for key, child in value.items():
            if key in properties: errors.extend(_schema_errors(child, properties[key], location + "." + key))
            elif additional is False: errors.append(location + ": unknown field " + key)
            elif isinstance(additional, dict): errors.extend(_schema_errors(child, additional, location + "." + key))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0): errors.append(location + ": empty array")
        for index, child in enumerate(value): errors.extend(_schema_errors(child, schema.get("items", {}), f"{location}[{index}]"))
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or ("pattern" in schema and not re.search(schema["pattern"], value)):
            errors.append(location + ": invalid string")
        if schema.get("format") == "date-time":
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is None: raise ValueError("timezone missing")
            except ValueError: errors.append(location + ": invalid zoned timestamp")
    return errors


def verify_bindings(repo: Path, supplied_manifest: dict, scratch: Path) -> dict:
    """Bind all tracked source/tests, exact locks, native tools and synthetic config.

    Dist is recorded here and compared with the RC only after the fresh build.
    No DB, operator environment file or live configuration is opened.
    """
    errors, result = [], {}
    try:
        repo = Path(repo).resolve(strict=True)
        schema = json.loads((repo / "ops/server/release-candidate.schema.json").read_text(encoding="utf-8"))
        errors.extend(_schema_errors(supplied_manifest, schema))
        if errors: return dict(status="FAIL", errors=errors)
        actual = source_bindings(repo)
        for key, expected in supplied_manifest["source"].items():
            if key != "dist_files_sha256" and actual.get(key) != expected: errors.append("RC source binding differs: " + key)
        if _git(repo, "status", "--porcelain", "--untracked-files=all"):
            errors.append("tracked or untracked repository inputs differ from committed RC")
        tracked = _git(repo, "ls-files", "-z").rstrip("\0").split("\0")
        files = {name: digest(_inside(repo, name)) for name in tracked}
        if any(not supplied_manifest["source"].get(key) for key in actual if key.endswith("files_sha256") and key != "dist_files_sha256"):
            errors.append("RC source category is empty")
        result.update(source_commit=actual["backend_commit"], source_tree=_git(repo, "rev-parse", "HEAD^{tree}"),
            files_sha256=files, source=actual, test_lock_sha256=digest(repo / "backend/requirements-test.lock"),
            test_profile_sha256=digest(repo / "docs/implementation/evidence/WU-041/requirements-test-map.json"),
            tools=current_tool_versions(), synthetic_config=dict(environment="test", settings="pam.config.settings",
                canonical_db_root=str(Path(scratch).resolve()), legacy_db="", jobs_enabled=False,
                cleanup_enabled=False, settings_sha256=digest(repo / "backend/pam/config/settings.py"),
                node_worker_environment=dict(_NODE_TEST_WORKER_ENV)))
        result["dependencies"] = _dependency_inventory(repo, result["tools"])
        errors.extend(result["dependencies"]["errors"])
        errors.extend(validate_runtime_versions(supplied_manifest['runtime'],result['tools']))
        governance = json.loads((repo / 'docs/implementation/evidence/WU-041/frozen-governance.json').read_text(encoding='utf-8'))
        errors.extend(validate_governance_evidence(governance,repo)['errors'])
        result['authority'] = dict(governance_commit=governance['source_governance_commit'],
            frozen_files_sha256=governance['files_sha256'], profile='trial', formal_gate1='NOT_CLAIMED',
            gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False)
        result['supplied_manifest_sha256'] = sha256(json.dumps(supplied_manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        result["fingerprint"] = sha256(json.dumps({key: value for key, value in result.items() if key != "source"}, sort_keys=True).encode()).hexdigest()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        errors.append(str(exc))
    return dict(result, status="FAIL" if errors else "VERIFIED", errors=errors)


def _write_json(path, data):
    with Path(path).open("x", encoding="utf-8") as stream: json.dump(data, stream, separators=(',', ':'), ensure_ascii=False)


def _execute(name, argv, cwd, env, scratch, execution_id, timeout=14400):
    """Open logs before launch. No pytest observer, progress hook or shared pointer."""
    started = datetime.now(timezone.utc).isoformat()
    stdout, stderr = scratch / "logs" / (name + ".stdout.log"), scratch / "logs" / (name + ".stderr.log")
    code, signal_number, timed_out = None, None, False
    with stdout.open("xb") as out, stderr.open("xb") as err:
        process = subprocess.Popen(argv, cwd=cwd, env=env, stdout=out, stderr=err, shell=False,
            start_new_session=sys.platform == 'linux')
        def stop_owned():
            try:
                if sys.platform == 'linux': os.killpg(process.pid, signal.SIGKILL)
                else: process.kill()
            except ProcessLookupError:
                pass  # The process may exit between wait failure and termination.
            return process.wait()
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            code = stop_owned()
        except BaseException:
            stop_owned()
            raise
        if code < 0: signal_number = -code
    return dict(name=name, argv=[str(arg) for arg in argv], cwd=str(cwd), execution_id=execution_id,
        started_at=started, finished_at=datetime.now(timezone.utc).isoformat(), exit_code=code,
        signal=signal_number, timeout=timed_out, stdout=str(stdout), stdout_sha256=digest(stdout),
        stderr=str(stderr), stderr_sha256=digest(stderr),
        synthetic_env={key: env.get(key) for key in ("PAM_ENVIRONMENT", "DJANGO_SETTINGS_MODULE", "PAM_DB_PATH",
            "PAM_AUTH_DB_PATH", "PAM_RELEASE_FIXTURE_ROOT", "PAM_TRANSPORT_MODE", "PAM_TEST_AGE_BIN", "PAM_TEST_AGE_KEYGEN")})


def _artifact_entries(scratch):
    """Index declared qualification outputs, never discover arbitrary pytest data.

    pytest/ retains adversarial bytes, unreadable directories and executable
    fixtures for debugging. It is deliberately not traversed or admitted as
    native proof. report.json is added once after report finalization below.
    """
    commands = ('collect-backend', 'collect-vitest', 'collect-playwright',
        'backend', 'typecheck', 'lint', 'build', 'vitest', 'playwright')
    names = {'bindings.json', 'supplied-release-candidate.json',
        'inventory/normalized.json', 'inventory/vitest.native.json',
        *(f'junit/{suite}.xml' for suite in SUITES),
        *(f'logs/{name}.{stream}.log' for name in commands for stream in ('stdout', 'stderr')),
        *(f'fixtures/{letter}/rc02.scratch.sqlite3' for letter in 'ABCDEFG')}
    private_names = {'identity', 'identity.txt', 'private-fixture.json'}
    def regular(path):
        # Check parents before touching a potentially redirected leaf. A
        # missing required native file remains missing, never substituted.
        return not any(parent.is_symlink() for parent in (path, *path.parents)) and path.is_file()
    paths = {scratch / name for name in names if regular(scratch / name)}
    browser = scratch / 'browser-artifacts'
    if not browser.is_symlink() and browser.is_dir():
        paths.update(path for path in browser.rglob('*')
            if path.name.casefold() not in private_names and regular(path))
    return [dict(path=path.relative_to(scratch).as_posix(), sha256=digest(path), size=path.stat().st_size,
                 type='native-junit' if path.suffix == '.xml' else 'json' if path.suffix == '.json' else 'evidence')
        for path in sorted(paths)]


def _synthetic_environment(scratch):
    allowed = {"PATH", "HOME", "USER", "TMP", "TEMP", "TMPDIR", "SYSTEMROOT", "SystemRoot", "COMSPEC",
        "LANG", "LC_ALL", "TZ", "PLAYWRIGHT_BROWSERS_PATH", "XDG_CACHE_HOME"}
    env = {key: value for key, value in os.environ.items() if key in allowed}
    loader, _ = _qualified_loader_paths(os.environ.get('LD_LIBRARY_PATH'))
    if loader: env['LD_LIBRARY_PATH'] = loader
    for key in ("PAM_TEST_AGE_BIN", "PAM_TEST_AGE_KEYGEN"):
        if key in os.environ:
            tool = Path(os.environ[key])
            if not tool.is_absolute() or not tool.is_file() or tool.is_symlink():
                raise ValueError("absolute regular test age tool required: " + key)
            env[key] = str(tool)
    env.update(CI="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", DJANGO_SETTINGS_MODULE="pam.config.settings",
        PAM_ENVIRONMENT="test", PAM_DB_PATH=str(scratch / "default.scratch.sqlite3"), PAM_AUTH_DB_PATH="",
        PAM_SECRET_KEY=secrets.token_hex(48), PAM_TEST_PYTHON=sys.executable,
        PAM_RELEASE_FIXTURE_ROOT=str(scratch / "fixtures"), PAM_TRANSPORT_MODE="loopback_http",
        PLAYWRIGHT_JUNIT_INCLUDE_PROJECT_IN_TEST_NAME="1", PLAYWRIGHT_JUNIT_STRIP_ANSI="1")
    # Fixed test-child policy; never inherit arbitrary Node flags or alter the parent.
    env.update(_NODE_TEST_WORKER_ENV)
    return env


def _coverage_summary(repo, inventory):
    base = repo / "docs/implementation/evidence/WU-041"
    requirements = json.loads((base / "requirements-test-map.json").read_text(encoding="utf-8"))
    retention = json.loads((base / "retention-test-map.json").read_text(encoding="utf-8"))
    vectors = json.loads((base / "rc02-cases.json").read_text(encoding="utf-8"))
    errors = validate_coverage_maps(requirements, retention, inventory, repo)
    cases = {case["case_id"]: case for row in requirements["requirements"] for case in row["cases"]}
    matrix = vectors.get("test_bindings", [])
    layers = {"domain": {"unit", "calculation", "database"}, "api": {"api"}, "component": {"component"}, "e2e": {"e2e"}}
    rc_errors = []
    if Counter(row.get("case_id") for row in matrix) != Counter("ABCDEFG"):
        rc_errors.append("exact A–G RC02 test bindings missing")
    for row in matrix:
        if set(row.get("layers", {})) != set(layers): rc_errors.append("RC02 four layers missing")
        for layer, cid in row.get("layers", {}).items():
            if layer not in layers or cid not in cases or cases[cid]["layer"] not in layers[layer]:
                rc_errors.append(f"RC02 {row.get('case_id')} {layer} missing actual assertion")
    errors.extend(dict(code="RC02", reference="rc02-cases.json", detail=message) for message in rc_errors)
    return dict(status="FAIL" if errors else "COVERAGE_MAP_VALIDATED", requirements=len(requirements["requirements"]),
        retention_cases=len(retention["retention"]), errors=errors,
        rc02=dict(status="FAIL" if rc_errors else "COMPLETE", cases=[row.get("case_id") for row in matrix], layers=list(layers)),
        core_nodes=[dict(suite=case["suite"], node_id=case["node_id"]) for case in cases.values() if case["core_retention"]])


def run_trial_release(repo: Path, scratch: Path, manifest: Path, host_attestation: Path, *, validate_only=False) -> int:
    """Execute one fresh complete trial, or retain an explicit non-PASS report."""
    scratch, repo = Path(scratch), Path(repo)
    failures, commands, scratch_validated = [], [], False
    bindings = dict(profile="trial", formal_gate1="NOT_CLAIMED", gate5="BLOCKED_INDEPENDENT_COPY", production_authorized=False)
    inventory = dict(schema_version=1, suites={suite: [] for suite in SUITES})
    results, coverage = {}, {}
    try:
        env = _synthetic_environment(scratch)
        validate_scratch_environment(scratch, env)
        scratch_validated = True
        if not repo.is_absolute() or not repo.is_dir(): raise ValueError('repo must be an existing absolute directory')
        supplied = json.loads(Path(manifest).read_text(encoding="utf-8"))
        attestation = json.loads(Path(host_attestation).read_text(encoding="utf-8"))
        before = verify_bindings(repo, supplied, scratch)
        if before["status"] != "VERIFIED":
            failures.extend(before["errors"])
            raise ValueError("RC preflight failed")
        host = verify_host_attestation(attestation, scratch, before["source_commit"])
        if not host["verified"]: failures.extend(host["errors"]); raise ValueError("host preflight failed")
        if attestation["tool_versions"] != before["tools"]: raise ValueError("actual tool versions differ from root attestation")
        bindings.update(status="VERIFIED", execution_id=attestation["execution_id"], host_verified=True,
            host=host, before_sha256=before["fingerprint"], authority=before['authority'],
            started_at=datetime.now(timezone.utc).isoformat(), platform_exclusions=[dict(suite="backend", node_id=node,
                platform="linux", reason="Windows PowerShell development entrypoint; native Linux qualification excludes this exact node")
                for node in sorted(LINUX_EXCLUSIONS)] if sys.platform == "linux" else [])
        for directory in ("logs", "inventory", "junit", "fixtures"): (scratch / directory).mkdir(mode=0o700)
        node = _node_command()
        frontend = repo / "frontend"
        collect = [
            ("collect-backend", [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"], repo / "backend"),
            ("collect-vitest", [node, str(frontend / "node_modules/vitest/vitest.mjs"), "list", "--staticParse=false", "--maxWorkers=1", "--no-file-parallelism", "--json=" + str(scratch / "inventory/vitest.native.json")], frontend),
            ("collect-playwright", [node, str(frontend / "node_modules/@playwright/test/cli.js"), "test", "--list", "--reporter=json"], frontend)]
        for name, argv, cwd in collect:
            receipt = _execute(name, argv, cwd, env, scratch, bindings["execution_id"], timeout=600)
            bindings.setdefault('collection_commands', []).append(receipt)
            if receipt["exit_code"] != 0 or receipt["timeout"] or receipt["signal"]: raise ValueError("native collection failed: " + name)
        inventory["suites"]["backend"] = parse_pytest_inventory((scratch / "logs/collect-backend.stdout.log").read_text(encoding="utf-8"))
        inventory["suites"]["vitest"] = parse_vitest_inventory(json.loads((scratch / "inventory/vitest.native.json").read_text(encoding="utf-8")), repo)
        inventory["suites"]["playwright"] = parse_playwright_inventory(json.loads((scratch / "logs/collect-playwright.stdout.log").read_text(encoding="utf-8")))
        _write_json(scratch / "inventory/normalized.json", inventory)
        coverage = _coverage_summary(repo, inventory)
        if coverage["errors"]: raise ValueError("coverage map incomplete; full suites not launched")
        if validate_only:
            bindings["after_sha256"] = before["fingerprint"]
            report = aggregate_trial_report(bindings, inventory, {}, coverage)
            report.update(status="NOT_RUN", failures=[], limitations=["Validation only: no test execution or trial PASS claimed."])
            _write_json(scratch / "report.json", report)
            return 2
        programs = [
            ("backend", [sys.executable, "-m", "pytest", "-vv", "-p", "no:cacheprovider", "--basetemp=" + str(scratch / "pytest"), "--junitxml=" + str(scratch / "junit/backend.xml")], repo / "backend"),
            *[(name, [*_npm_command(), "run", name], frontend) for name in ("typecheck", "lint", "build")],
            ("vitest", [node, str(frontend / "node_modules/vitest/vitest.mjs"), "run", "--maxWorkers=1", "--no-file-parallelism", "--reporter=junit", "--outputFile=" + str(scratch / "junit/vitest.xml")], frontend),
            ("playwright", [node, str(frontend / "node_modules/@playwright/test/cli.js"), "test", "--reporter=junit", "--output=" + str(scratch / "browser-artifacts")], frontend)]
        env["PLAYWRIGHT_JUNIT_OUTPUT_FILE"] = str(scratch / "junit/playwright.xml")
        for name, argv, cwd in programs:
            command = _execute(name, argv, cwd, env, scratch, bindings["execution_id"])
            command['tool_versions'] = before['tools']
            if name in SUITES and (scratch / 'junit' / (name + '.xml')).is_file():
                command['junit'] = dict(path=str(scratch / 'junit' / (name + '.xml')),
                    sha256=digest(scratch / 'junit' / (name + '.xml')))
            commands.append(command)
            if command["exit_code"] != 0 or command["timeout"] or command["signal"]:
                raise ValueError("full command failed: " + name)
        after = verify_bindings(repo, supplied, scratch)
        bindings.update(after_sha256=after.get("fingerprint"))
        if after["status"] != "VERIFIED": failures.extend(after["errors"])
        if after.get("source", {}).get("dist_files_sha256") != supplied["source"]["dist_files_sha256"]:
            failures.append("fresh build dist differs from RC manifest")
        results = read_native_results(inventory, {suite: scratch / "junit" / (suite + ".xml") for suite in SUITES},
            backend_stdout=scratch / 'logs/backend.stdout.log')
        _write_json(scratch / "bindings.json", dict(before=before, after=after))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        failures.append(str(exc))
    results.update(commands=commands, failures=[*results.get("failures", []), *failures],
        artifacts=_artifact_entries(scratch) if scratch_validated else [])
    report = aggregate_trial_report(bindings, inventory, results, coverage)
    if scratch_validated and not (scratch / "report.json").exists():
        _write_json(scratch / "report.json", report)
        _write_json(scratch / 'artifact-index.json', dict(schema_version=1, execution_id=bindings.get('execution_id'),
            files=[*report['artifacts'], dict(path='report.json',sha256=digest(scratch / 'report.json'),
                size=(scratch / 'report.json').stat().st_size,type='TrialAutomatedTestReport')]))
    return 0 if report["status"] == "TRIAL_AUTOMATED_TESTS_PASS" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["trial"], required=True)
    for name in ("repo", "scratch", "manifest", "host-attestation"): parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args(argv)
    return run_trial_release(args.repo, args.scratch, args.manifest, args.host_attestation, validate_only=args.validate_only)


def _linux_filesystem_type(fd):
    """Linux fstatfs; oversized aligned storage accommodates supported ABIs."""
    import ctypes
    buffer = (ctypes.c_long * 64)()
    library = ctypes.CDLL(None, use_errno=True)
    function = library.fstatfs
    function.argtypes = [ctypes.c_int, ctypes.c_void_p]
    function.restype = ctypes.c_int
    if function(fd, ctypes.byref(buffer)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return buffer[0]


def _kernel_text(directory, name, limit=65536, cgroup_view=None):
    """Read bounded fixed proc/control files without following file symlinks."""
    import stat
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode): raise ValueError('nonregular kernel control file')
        if cgroup_view is not None:
            proc, current, root = cgroup_view
            if _kernel_mount_root(proc, fd, current) != root: raise ValueError('kernel control mount changed')
        data = b''
        while True:
            chunk = os.read(fd, min(65536, limit + 1 - len(data)))
            data += chunk
            if len(data) > limit: raise ValueError('oversized kernel observation')
            if not chunk: return data.decode('ascii')
    finally:
        os.close(fd)


def _kernel_membership(path):
    if path == '/': return ()
    parts = path.split('/')
    if not path.startswith('/') or any(not part or part in ('.', '..') or
            any(ord(char) < 33 or ord(char) > 126 or char == '\\' for char in part) for part in parts[1:]):
        raise ValueError('unsafe absolute kernel cgroup membership')
    return tuple(parts[1:])


def _kernel_proc_identity(directory, uid):
    metadata = os.fstat(directory)
    if metadata.st_uid != uid or _linux_filesystem_type(directory) != 0x9fa0:
        raise ValueError('kernel proc owner/filesystem differs from execution user')
    status = [line.split()[1:] for line in _kernel_text(directory, 'status').splitlines() if line.startswith('Uid:')]
    if len(status) != 1 or status[0] != [str(uid)] * 4:
        raise ValueError('kernel proc real/effective/saved/fs UID differs')
    text = _kernel_text(directory, 'stat')
    end = text.rfind(') ')
    fields = text[end + 2:].split()
    if end < 0 or len(fields) < 20 or not fields[19].isdigit(): raise ValueError('invalid kernel PID identity')
    rows = _kernel_text(directory, 'cgroup').splitlines()
    if len(rows) != 1 or not rows[0].startswith('0::'): raise ValueError('ambiguous unified cgroup membership')
    membership = rows[0][3:]
    _kernel_membership(membership)
    namespace = os.stat('ns/cgroup', dir_fd=directory)
    return (metadata.st_dev, metadata.st_ino, metadata.st_uid, fields[19],
        namespace.st_dev, namespace.st_ino, membership)


def _kernel_mount_root(proc, mount, self_proc):
    """Bind opened cgroup2 FD to the source namespace's kernel mount root."""
    def unescape(value):
        value = re.sub(r'\\(040|011|012|134)', lambda match: chr(int(match[1], 8)), value)
        if '\\' in value: raise ValueError('ambiguous mountinfo escape')
        return value
    rows = []
    for line in _kernel_text(proc, 'mountinfo', 1048576).splitlines():
        halves = line.split(' - ')
        if len(halves) != 2: raise ValueError('invalid kernel mountinfo')
        fields, filesystem = halves[0].split(), halves[1].split()
        if len(fields) < 6 or len(filesystem) < 3: raise ValueError('invalid kernel mountinfo fields')
        if unescape(fields[4]) == '/sys/fs/cgroup': rows.append((fields[0], unescape(fields[3]), filesystem[0]))
    ids = [line.split()[1:] for line in _kernel_text(self_proc, 'fdinfo/' + str(mount)).splitlines()
        if line.startswith('mnt_id:')]
    if len(rows) != 1 or len(ids) != 1 or len(ids[0]) != 1 or not ids[0][0].isdigit():
        raise ValueError('ambiguous kernel cgroup mount identity')
    mount_id, root, filesystem = rows[0]
    if mount_id != ids[0][0] or filesystem != 'cgroup2' or _linux_filesystem_type(mount) != 0x63677270:
        raise ValueError('opened view is not the declared genuine cgroup2 mount')
    _kernel_membership(root)
    return root


def _read_kernel_cgroup(view_pid=None):
    from contextlib import ExitStack
    with ExitStack() as stack:
        def directory(path, parent=None, follow=False):
            flags = os.O_RDONLY | os.O_DIRECTORY | (0 if follow else os.O_NOFOLLOW)
            fd = os.open(path, flags, **({} if parent is None else dict(dir_fd=parent)))
            stack.callback(os.close, fd)
            return fd
        uid = os.getuid()
        if uid == 0 or os.geteuid() != uid: raise ValueError('nonroot matching execution UID required')
        self_path = '/proc/' + str(os.getpid())
        current = directory(self_path)
        before = _kernel_proc_identity(current, uid)
        view_path = '/proc/' + str(view_pid) if view_pid is not None else self_path
        view = directory(view_path) if view_pid is not None else current
        view_before = _kernel_proc_identity(view, uid) if view_pid is not None else before
        if before[4:6] != view_before[4:6]: raise ValueError('cgroup namespace differs from execution process')
        if view_pid is None:
            try: mount = directory('/sys/fs/cgroup')
            except FileNotFoundError: return None
        else:
            # This one kernel proc root link is intentional; all descendants
            # are opened relative to pinned directories with O_NOFOLLOW.
            root = directory('root', view, follow=True)
            mount = directory('cgroup', directory('fs', directory('sys', root)))
        if _linux_filesystem_type(mount) != 0x63677270:
            if view_pid is None and not os.listdir(mount): return None
            raise ValueError('cgroup view is not genuine cgroup2')
        mount_root = _kernel_mount_root(view, mount, current)
        membership = _kernel_membership(before[6])
        root_parts = _kernel_membership(mount_root)
        if membership[:len(root_parts)] != root_parts: raise ValueError('cgroup mount root does not contain current membership')
        group = mount
        for part in membership[len(root_parts):]: group = directory(part, group)
        if _kernel_mount_root(view, group, current) != mount_root: raise ValueError('membership crossed cgroup mount')
        cgroup_view = (view, current, mount_root)
        def positive(value):
            if not re.fullmatch(r'[1-9][0-9]{0,18}', value) or int(value) > 9223372036854775807:
                raise ValueError('unbounded or invalid execution cgroup limit')
            return int(value)
        memory = positive(_kernel_text(group, 'memory.max', 4096, cgroup_view).strip())
        cpu = _kernel_text(group, 'cpu.max', 4096, cgroup_view).split()
        if len(cpu) != 2: raise ValueError('invalid execution cpu.max')
        quota, period = map(positive, cpu)
        tasks = positive(_kernel_text(group, 'pids.max', 4096, cgroup_view).strip())
        if _kernel_proc_identity(current, uid) != before or _kernel_proc_identity(view, uid) != view_before:
            raise ValueError('PID identity/namespace/membership changed during kernel observation')
        for path, identity in ((self_path, before), (view_path, view_before)):
            metadata = os.stat(path, follow_symlinks=False)
            if (metadata.st_dev, metadata.st_ino, metadata.st_uid) != identity[:3]:
                raise ValueError('kernel PID path identity changed during observation')
        if _kernel_mount_root(view, mount, current) != mount_root: raise ValueError('kernel cgroup mount root changed')
        return before[6], dict(memory_max_bytes=memory, cpu_quota_percent=quota * 100 / period, tasks_max=tasks)


def _observe_cgroup_limits():
    configured = os.environ.get('PAM_TEST_CGROUP_VIEW_PID')
    pid = None
    if configured is not None:
        if not re.fullmatch(r'[1-9][0-9]{0,9}', configured) or int(configured) > 2147483647:
            raise ValueError('PAM_TEST_CGROUP_VIEW_PID must be an explicit positive kernel PID')
        pid = int(configured)
    direct = _read_kernel_cgroup()
    # Explicit invalid bridge authority always fails closed, even when direct
    # observation is available. Limits still prefer the ordinary kernel mount.
    alternate = _read_kernel_cgroup(pid) if pid is not None else None
    if direct is not None and alternate is not None and direct != alternate:
        raise ValueError('kernel membership/limits changed between direct and bridge observations')
    if direct is None and alternate is None: raise ValueError('direct cgroup2 mount absent; verified kernel view PID required')
    return direct if direct is not None else alternate


if __name__ == "__main__":
    raise SystemExit(main())
