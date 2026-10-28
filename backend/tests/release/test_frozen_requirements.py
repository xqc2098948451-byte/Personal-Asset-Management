"""A falsely complete trace map must never authorize a trial PASS."""
from copy import deepcopy
from hashlib import sha256
import importlib.util
from pathlib import Path

import pytest


RUNNER = Path(__file__).resolve().parents[3] / "ops/server/test_release.py"


def test_EQ004_mapping_has_requirement_specific_independent_scope_oracles():
    import json
    path = RUNNER.parents[2] / 'docs/implementation/evidence/WU-041/requirements-test-map.json'
    row = next(r for r in json.loads(path.read_text(encoding='utf-8'))['requirements'] if r['id'] == 'EQ-004')
    oracles = {c['polarity']: c['oracle']['expected'] for c in row['cases']}
    assert oracles['positive'] == dict(held_fund='020602', bucket='china_low_vol_dividend', units='100',
        dca_amount='123.45', active=True, nav='1.25', nav_date='2026-10-09',
        official_source='official-nav-020602', valuation_date='2026-10-12')
    assert oracles['negative'] == dict(unheld_candidate='UNHELD-DIVIDEND', candidate_held=False,
        candidate_has_dca=False, china_pool_http=400, china_pool_error='FUND_POOL_NOT_APPLICABLE',
        whole_market_china_members=[])


def test_retention_N_mapping_keeps_observable_configuration_problem_obligation():
    import json
    base = RUNNER.parents[2] / 'docs/implementation/evidence/WU-041'
    row = next(r for r in json.loads((base / 'retention-test-map.json').read_text(encoding='utf-8'))['retention'] if r['case'] == 'N')
    assert 'configuration_problem_displayed_in_health_api_and_ui' in row['required_results']
    assert 'valuation_risk_datastatus_unchanged' in row['required_results']
    all_cases = [c for r in json.loads((base / 'requirements-test-map.json').read_text(encoding='utf-8'))['requirements'] for c in r['cases']]
    selected = [c for c in all_cases if c['case_id'] in row['core_case_ids'] + row['supplemental_case_ids']]
    assert {'backend', 'vitest'} <= {c['suite'] for c in selected}


def release_module():
    spec = importlib.util.spec_from_file_location("wu041_release", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def contract(tmp_path):
    """Literal independent oracle and distinct positive/negative assertion spans."""
    source = "def test_boundary():\n    assert accepts(1) is True\n    assert accepts(0) is False\n"
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/check.py").write_text(source, encoding="utf-8")
    rows = [f"| REQ-{i:03} | requirement | [WU-001](x) | [WU-041](x) |" for i in range(79)]
    authority = tmp_path / "requirements.md"
    authority.write_text("\n".join(rows), encoding="utf-8")
    cases = []
    for polarity, line, expected in (("positive", 2, True), ("negative", 3, False)):
        cases.append(dict(case_id=polarity, suite="backend", node_id="tests/check.py::test_boundary",
            layer="unit", polarity=polarity,
            oracle=dict(kind="frozen_contract", reference="requirements.md:1", expected=expected,
                        assertions=["input 1 accepted" if expected else "input 0 rejected"]),
            assertion_ref=dict(path="tests/check.py", symbol="test_boundary", start=line, end=line,
                sha256=sha256(source.splitlines(keepends=True)[line-1].encode()).hexdigest()),
            fixture_refs=[], platforms=["linux", "win32"], core_retention=True))
    req = dict(schema_version=1, profile="trial", authority=dict(path="requirements.md",
        sha256=sha256(authority.read_bytes().replace(b'\r\n', b'\n')).hexdigest()), requirements=[dict(id=f"REQ-{i:03}",
        primary="WU-001", supporting=["WU-041"], positive_case_ids=["positive"],
        negative_case_ids=["negative"], cases=deepcopy(cases)) for i in range(79)])
    retention = dict(schema_version=1, profile="trial", retention=[dict(case=letter,
        owner_wus=["WU-001"], core_case_ids=["positive", "negative"], supplemental_case_ids=[],
        required_results=["accepts valid input", "rejects invalid input"]) for letter in "ABCDEFGHIJKLMNOPQRST"],
        supplements=[dict(case=name, owner_wus=['WU-001'], core_case_ids=['positive'], supplemental_case_ids=[],
            required_results=['Explicit supplemental invariant']) for name in ('unknown_owner','unknown_policy','cutoff','generation',
            'unsafe_path','shared_body','fx_floor','current_universe','long_term_contract','source_validation_pin','backup_collector_concurrency')])
    inventory = dict(schema_version=1, suites={"backend": [dict(node_id="tests/check.py::test_boundary",
        path="tests/check.py", symbol="test_boundary", title_path=["test_boundary"],
        parameter_id=None, platform="linux")], "vitest": [], "playwright": []})
    return tmp_path, req, retention, inventory


def errors(contract):
    repo, req, retention, inventory = contract
    return release_module().validate_coverage_maps(req, retention, inventory, repo)


def test_distinct_assertions_in_same_native_node_are_valid(contract):
    assert errors(contract) == []


@pytest.mark.parametrize("mutation,code", [
    ("missing_requirement", "REQUIREMENT_SET"), ("extra_requirement", "REQUIREMENT_SET"),
    ("primary", "RESPONSIBILITY"), ("supporting", "RESPONSIBILITY"),
    ("positive", "POLARITY"), ("negative", "POLARITY"),
    ("node", "UNCOLLECTED"), ("symbol", "ASSERTION"), ("span", "ASSERTION"),
    ("fingerprint", "ASSERTION"), ("oracle", "ORACLE"), ("actual_oracle", "ORACLE"),
    ("same_assertion", "POLARITY"), ("file_only", "UNCOLLECTED"),
    ("missing_T", "RETENTION_SET"), ("duplicate_A", "RETENTION_SET"),
    ("unknown_case", "RETENTION_CASE"), ("unknown_field", "SCHEMA"),
    ("authority_drift", "AUTHORITY"), ("parameter_not_collected", "UNCOLLECTED"),
])
def test_false_complete_map_is_rejected(contract, mutation, code):
    repo, req, retention, inventory = contract
    row = req["requirements"][0]
    case = row["cases"][0]
    if mutation == "missing_requirement": req["requirements"].pop()
    elif mutation == "extra_requirement": req["requirements"].append(dict(row, id="ALIEN"))
    elif mutation == "primary": row["primary"] = "WU-002"
    elif mutation == "supporting": row["supporting"] = []
    elif mutation in ("positive", "negative"): row[mutation + "_case_ids"] = []
    elif mutation == "node": case["node_id"] = "tests/check.py::test_absent"
    elif mutation == "symbol": case["assertion_ref"]["symbol"] = "absent"
    elif mutation == "span": case["assertion_ref"]["start"] = 1
    elif mutation == "fingerprint": case["assertion_ref"]["sha256"] = "0" * 64
    elif mutation == "oracle": case["oracle"]["expected"] = ""
    elif mutation == "actual_oracle": case["oracle"]["kind"] = "actual_output"
    elif mutation == "same_assertion": row["cases"][1]["assertion_ref"] = deepcopy(case["assertion_ref"])
    elif mutation == "file_only": case["node_id"] = "tests/check.py"
    elif mutation == "missing_T": retention["retention"].pop()
    elif mutation == "duplicate_A": retention["retention"][-1]["case"] = "A"
    elif mutation == "unknown_case": retention["retention"][0]["core_case_ids"] = ["unknown"]
    elif mutation == "unknown_field": case["trust_me"] = True
    elif mutation == "authority_drift": (repo / "requirements.md").write_text("altered")
    elif mutation == "parameter_not_collected": case["node_id"] += "[未收集]"
    assert code in {item["code"] for item in errors(contract)}


def test_same_title_different_file_does_not_match_missing_node(contract):
    _, req, _, inventory = contract
    inventory["suites"]["backend"][0]["node_id"] = "tests/other.py::test_boundary"
    assert "UNCOLLECTED" in {item["code"] for item in errors(contract)}


def test_chinese_parameter_node_is_matched_exactly(contract):
    _, req, _, inventory = contract
    node = "tests/check.py::test_boundary[中文 空格]"
    inventory["suites"]["backend"][0].update(node_id=node, parameter_id="中文 空格")
    for row in req["requirements"]:
        for case in row["cases"]: case["node_id"] = node
    assert errors(contract) == []


@pytest.mark.parametrize('field,value', [('requirements', None), ('requirements', [None]),
    ('schema_version', True), ('authority', []), ('profile', 'formal')])
def test_malformed_map_returns_closed_failure_instead_of_crashing(contract, field, value):
    _, req, _, _ = contract
    req[field] = value
    result = errors(contract)
    assert result and all('code' in item for item in result)


def test_two_labels_on_same_node_with_identical_assertion_text_are_not_two_polarities(contract):
    repo, req, _, _ = contract
    source = 'def test_boundary():\n    assert accepts(1) is True\n    assert accepts(1) is True\n'
    (repo / 'tests/check.py').write_text(source, encoding='utf-8')
    for row in req['requirements']:
        for case in row['cases']:
            case['assertion_ref']['sha256'] = sha256(source.splitlines(keepends=True)[1].encode()).hexdigest()
    assert 'POLARITY' in {item['code'] for item in errors(contract)}


def test_supplement_matrix_cannot_be_omitted_or_contain_nonstrings(contract):
    _, _, retention, _ = contract
    retention['supplements'].pop()
    retention['retention'][0]['required_results'] = [['nested list is not an assertion']]
    assert {'SUPPLEMENT_SET','SCHEMA'} <= {item['code'] for item in errors(contract)}


def test_independent_parametric_vector_is_in_assertion_fingerprint(contract):
    repo, req, _, _ = contract
    source='@cases([1, True], [0, False])\ndef test_boundary():\n    assert accepts(1) is True\n    assert accepts(0) is False\n'
    (repo/'tests/check.py').write_text(source,encoding='utf-8')
    lines=source.splitlines(keepends=True)
    for row in req['requirements']:
        row['cases'][0]['assertion_ref'].update(start=1,end=3,sha256=sha256(''.join(lines[:3]).encode()).hexdigest())
        row['cases'][1]['assertion_ref'].update(start=4,end=4,sha256=sha256(lines[3].encode()).hexdigest())
    assert errors(contract)==[]
