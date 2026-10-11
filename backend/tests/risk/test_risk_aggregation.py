from dataclasses import replace
from itertools import permutations

import pytest

from .helpers import aggregate, definition, dependency, evaluate, target
from tests.calculation.helpers import STRATEGY


@pytest.mark.parametrize("values,want,worst,unknown", [
    (("0.6", None), "RED", "RED", 1),
    (("0.45", None), "NOT_EVALUATED", "YELLOW", 1),
    (("0.45", "0.3"), "YELLOW", "YELLOW", 0),
    (("0.3", "0.3"), "GREEN", "GREEN", 0),
    ((None,), "NOT_EVALUATED", None, 1),
    (("0.6", "0.45"), "RED", "RED", 0),
])
def test_rc02_matrix_a_to_f(values, want, worst, unknown):
    result = aggregate(tuple(evaluate(value, name=f"rule_{i}") for i, value in enumerate(values)))
    assert result.investment_risk_status == want
    assert result.worst_known_risk == worst
    assert len(result.unknown_rules) == unknown
    assert len(result.known_findings) == len(values) - unknown
    coverage = result.evaluation_coverage
    assert coverage.total_current_rules == len(values)
    assert coverage.applicable_rules == len(values)
    assert coverage.evaluable_applicable_rules == len(values) - unknown
    assert coverage.critical_unknown_rules == unknown
    assert coverage.complete is (unknown == 0)
    if unknown:
        assert result.unknown_rules[0].critical
        assert result.unknown_rules[0].missing_dependency_ids == ("metric",)


def test_rc02_g_green_reliable_stale_with_true_dates():
    from pam.risk.rules import DataStatus
    dep = dependency(data_status=DataStatus.STALE)
    result = aggregate((evaluate(dep=dep),), DataStatus.STALE)
    assert result.investment_risk_status == "GREEN" and result.data_evaluation.data_status == "STALE"
    assert result.known_findings[0].data_date == dep.metric.as_of_date
    issue, = result.data_evaluation.data_issues
    assert issue.reliable_for_rule and issue.dependency_id == "metric"


@pytest.mark.parametrize("values,want", [(("0.6", "0.6"), "RED"), (("0.6", "0.3"), "RED"),
    (("0.45", "0.3"), "YELLOW")])
def test_known_results_are_never_averaged(values, want):
    assert aggregate(tuple(evaluate(v, name=f"rule_{i}") for i, v in enumerate(values))).investment_risk_status == want


def test_noncritical_unknown_preserved_without_blocking_green():
    result = aggregate((evaluate(), evaluate(None, name="optional", critical=False)))
    assert result.investment_risk_status == "GREEN"
    assert result.evaluation_coverage.critical_unknown_rules == 0
    assert not result.evaluation_coverage.complete
    assert not result.unknown_rules[0].critical


@pytest.mark.parametrize("state", ["NO_EXPOSURE", "DISABLED"])
def test_explicit_not_applicable_is_neither_unknown_nor_green(state):
    from pam.risk.rules import Applicability, IntervalRule, evaluate_interval
    rule = IntervalRule(definition("absent", applicability=Applicability(state), applicability_reason=state), None, "metric", "parameters")
    result = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=())
    assert not result.applicable and result.status is None and result.reason == state
    total = aggregate((evaluate(), result)) if state == "NO_EXPOSURE" else aggregate((result,))
    assert total.unknown_rules == ()
    assert total.evaluation_coverage.not_applicable_rules == 1
    assert total.investment_risk_status == ("GREEN" if state == "NO_EXPOSURE" else "NOT_EVALUATED")


def test_empty_or_all_unknown_never_fabricates_known_green():
    for results in ((), (evaluate(None, critical=False),)):
        result = aggregate(results)
        assert result.investment_risk_status == "NOT_EVALUATED"
        assert result.worst_known_risk is None and result.known_findings == ()


@pytest.mark.parametrize("lifecycle", ["RESOLVED", "HISTORICAL", "INACTIVE"])
def test_noncurrent_red_excluded_from_risk_and_coverage(lifecycle):
    from pam.risk.rules import FindingLifecycle
    result = aggregate((evaluate("0.6", name="old", lifecycle=FindingLifecycle(lifecycle)), evaluate()))
    assert result.investment_risk_status == "GREEN"
    assert result.evaluation_coverage.total_current_rules == 1
    assert [r.rule_id for r in result.known_findings] == ["allocation"]


@pytest.mark.parametrize("value,status,reliable,want", [
    ("0.3", "FRESH", True, "GREEN"), ("0.3", "STALE", True, "GREEN"),
    ("0.6", "FRESH", True, "RED"), ("0.3", "STALE", False, "NOT_EVALUATED"),
    ("0.3", "CONFLICT", True, "GREEN"), ("0.6", "CONFLICT", False, "NOT_EVALUATED"),
])
def test_data_status_and_reliability_are_independent(value, status, reliable, want):
    from pam.risk.rules import DataStatus
    dep = dependency(value, data_status=DataStatus(status), reliable_for_rule=reliable, reason="source_review")
    result = aggregate((evaluate(dep=dep),), DataStatus(status))
    assert result.investment_risk_status == want and result.data_evaluation.data_status == status


@pytest.mark.parametrize("value,critical,want", [("0.6", True, "RED"), ("0.45", False, "YELLOW")])
def test_missing_data_retained_with_known_risk(value, critical, want):
    from pam.risk.rules import DataStatus
    missing = dependency(None, data_status=DataStatus.MISSING)
    result = aggregate((evaluate(value), evaluate(name="missing", critical=critical, dep=missing)), DataStatus.MISSING)
    assert result.investment_risk_status == want
    assert result.data_evaluation.data_status == "MISSING" and len(result.unknown_rules) == 1


def test_canonical_output_hash_ignores_input_order_but_preserves_identity():
    results = (evaluate("0.6", name="red"), evaluate("0.45", name="yellow"), evaluate(None, name="unknown"))
    baseline = aggregate(results)
    for permutation in permutations(results):
        assert aggregate(permutation) == baseline
    assert [r.rule_id for r in baseline.known_findings] == ["red", "yellow"]
    assert len(baseline.input_hash) == 64 and baseline.canonical_manifest


def test_duplicate_current_rule_and_strategy_mismatch_rejected():
    from tests.calculation.helpers import ref
    with pytest.raises(ValueError):
        aggregate((evaluate(), evaluate()))
    with pytest.raises(ValueError):
        aggregate((replace(evaluate(), strategy_version_ref=ref("strategy_version", 50)),))


def test_info_does_not_enter_risk_and_goal_cannot_be_a_risk_domain():
    from pam.risk.rules import InfoItem, RiskDomain, RiskLevel
    info = InfoItem("goal_path", "BEHIND", (), ())
    result = aggregate((evaluate(),), info_items=(info,))
    assert result.investment_risk_status == "GREEN" and result.info_items == (info,)
    assert {v.value for v in RiskLevel} == {"RED", "YELLOW", "GREEN"}
    with pytest.raises(ValueError):
        RiskDomain("GOAL")


def test_reason_identity_dependency_and_result_bounds():
    from pam.risk.rules import MAX_RULES
    with pytest.raises(ValueError):
        definition(rule_id="")
    with pytest.raises(ValueError):
        definition(dependency_ids=("metric", "metric"))
    with pytest.raises(ValueError):
        aggregate(tuple(evaluate(name=f"rule_{i}") for i in range(MAX_RULES + 1)))
