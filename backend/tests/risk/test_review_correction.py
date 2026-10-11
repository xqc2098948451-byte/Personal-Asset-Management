"""Published WU-009 corrections against frozen MD-04 and RC-04 contracts."""

from dataclasses import replace
from itertools import permutations

import pytest

from pam.calculation.context import InputDate
from pam.risk import (
    DataEvaluation, DataIssue, DataStatus, FindingLifecycle, IntervalRule,
    InvestmentRiskStatus, RiskDomain, RiskLevel, YTMMode, aggregate_data_status,
    aggregate_risk, evaluate_interval,
)
from tests.calculation.helpers import ACCOUNT, DAY, STRATEGY
from .helpers import aggregate, definition, dependency, evaluate, target
from .test_domain_inputs import execution


def issue(name, status):
    return DataIssue(name, status, "EXPLICIT_SOURCE_REVIEW", (),
        (InputDate("account", ACCOUNT, DAY),), (ACCOUNT,), True)


@pytest.mark.parametrize("statuses,want", [
    ((DataStatus.FRESH,), DataStatus.FRESH),
    ((DataStatus.FRESH, DataStatus.STALE), DataStatus.STALE),
    ((DataStatus.STALE, DataStatus.MISSING), DataStatus.MISSING),
    ((DataStatus.MISSING, DataStatus.CONFLICT), DataStatus.CONFLICT),
    (tuple(DataStatus), DataStatus.CONFLICT),
])
def test_md04_data_evaluation_aggregates_base_and_issue_statuses(statuses, want):
    issues = tuple(issue(f"source_{i}", status) for i, status in enumerate(statuses[1:]))
    data = DataEvaluation(statuses[0], issues)
    assert data.data_status == want
    assert set(data.data_issues) == set(issues)


def test_md04_status_permutations_have_the_same_priority():
    for order in permutations(tuple(DataStatus)):
        assert aggregate_data_status(order) == DataStatus.CONFLICT


def test_md04_status_priority_accepts_only_typed_data_status():
    for other in (RiskLevel.RED, InvestmentRiskStatus.RED, "CONFLICT"):
        with pytest.raises(TypeError):
            aggregate_data_status((DataStatus.FRESH, other))


def test_md04_status_vector_is_explicit_immutable_and_bounded():
    from pam.risk.rules import MAX_ITEMS
    for invalid in ((), [DataStatus.FRESH], (DataStatus.FRESH,) * (MAX_ITEMS + 2)):
        with pytest.raises(ValueError):
            aggregate_data_status(invalid)


@pytest.mark.parametrize("base,dep_status,want", [
    (DataStatus.FRESH, DataStatus.STALE, DataStatus.STALE),
    (DataStatus.STALE, DataStatus.CONFLICT, DataStatus.CONFLICT),
    (DataStatus.MISSING, DataStatus.FRESH, DataStatus.MISSING),
])
def test_md04_current_dependencies_contribute_without_downgrading_base(base, dep_status, want):
    dep = dependency(data_status=dep_status, reason="UPSTREAM_CLASSIFICATION")
    rule = evaluate(dep=dep)
    result = aggregate((rule,), base)
    assert result.data_evaluation.data_status == want
    if dep_status != DataStatus.FRESH:
        generated, = result.data_evaluation.data_issues
        assert generated == DataIssue("metric", dep_status, dep.reason,
            (rule.definition.key,), dep.input_dates, dep.provenance, True)


def test_md04_fresh_base_and_caller_missing_issue_reach_final_result():
    missing = issue("unrelated_source", DataStatus.MISSING)
    result = aggregate_risk((evaluate(),), strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(DataStatus.FRESH, (missing,)))
    assert result.data_evaluation.data_status == DataStatus.MISSING
    assert result.data_evaluation.data_issues == (missing,)
    assert result.investment_risk_status == InvestmentRiskStatus.GREEN


def test_md04_issue_and_rule_permutations_preserve_all_evidence_and_hash():
    issues = tuple(issue(status.value.lower(), status)
        for status in (DataStatus.STALE, DataStatus.MISSING, DataStatus.CONFLICT))
    rules = tuple(evaluate(name=status.value.lower(),
        dep=dependency(data_status=status, reason=status.value + "_EVIDENCE"))
        for status in (DataStatus.FRESH, DataStatus.STALE, DataStatus.CONFLICT))
    baseline = aggregate_risk(rules, strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(DataStatus.FRESH, issues))
    assert baseline.data_evaluation.data_status == DataStatus.CONFLICT
    assert set(issues).issubset(baseline.data_evaluation.data_issues)
    assert len(baseline.data_evaluation.data_issues) == 5
    for rule_order in permutations(rules):
        for issue_order in permutations(issues):
            actual = aggregate_risk(rule_order, strategy_version_ref=STRATEGY,
                data_evaluation=DataEvaluation(DataStatus.FRESH, issue_order))
            assert actual == baseline
            assert actual.input_hash == baseline.input_hash
            assert actual.canonical_manifest == baseline.canonical_manifest


@pytest.mark.parametrize("lifecycle", [FindingLifecycle.RESOLVED,
    FindingLifecycle.HISTORICAL, FindingLifecycle.INACTIVE])
def test_md04_noncurrent_dependency_status_does_not_enter_current_aggregation(lifecycle):
    old = evaluate("0.6", name="old", lifecycle=lifecycle,
        dep=dependency("0.6", data_status=DataStatus.CONFLICT))
    actual = aggregate((old, evaluate()))
    assert actual == aggregate((evaluate(),))
    assert actual.data_evaluation.data_status == DataStatus.FRESH


@pytest.mark.parametrize("value,dep_status,reliable,want", [
    ("0.3", DataStatus.STALE, True, InvestmentRiskStatus.GREEN),
    ("0.6", DataStatus.CONFLICT, True, InvestmentRiskStatus.RED),
    ("0.3", DataStatus.STALE, False, InvestmentRiskStatus.NOT_EVALUATED),
    ("0.3", DataStatus.FRESH, False, InvestmentRiskStatus.NOT_EVALUATED),
])
def test_md04_data_ordering_does_not_replace_rc02_reliability(value, dep_status, reliable, want):
    rule = evaluate(dep=dependency(value, data_status=dep_status, reliable_for_rule=reliable))
    result = aggregate((rule,))
    assert result.investment_risk_status == want
    assert result.data_evaluation.data_status == dep_status
    if not reliable:
        assert rule.missing_dependency_ids == ("metric",)
        assert result.evaluation_coverage.critical_unknown_rules == 1


def test_md04_green_and_noncritical_missing_remain_separate():
    missing = evaluate(name="noncritical", critical=False,
        dep=dependency(None, data_status=DataStatus.MISSING, reliable_for_rule=False))
    result = aggregate((evaluate(), missing))
    assert result.investment_risk_status == InvestmentRiskStatus.GREEN
    assert result.data_evaluation.data_status == DataStatus.MISSING
    assert result.unknown_rules == (missing,)
    assert result.evaluation_coverage.critical_unknown_rules == 0
    assert not result.evaluation_coverage.complete


def ytm_rule(*, required=("metric", "parameters")):
    return IntervalRule(definition("ytm", module=RiskDomain.BOND_YTM,
        dependency_ids=required), target(), "metric", "parameters")


@pytest.mark.parametrize("value", ["0.3", "0.45", "0.6"])
def test_ytm_unconfigured_mode_never_enables_supplied_interval(value):
    result = evaluate_interval(ytm_rule(), strategy_version_ref=STRATEGY,
        dependencies=(dependency(value),), ytm_mode=None)
    assert result.applicable
    assert result.status == InvestmentRiskStatus.NOT_EVALUATED
    assert result.level is None
    assert result.missing_dependency_ids == ("parameters",)
    assert result.reason == "YTM_MODE_MISSING"
    assert result.ytm_mode is None


def test_ytm_missing_mode_retains_other_unavailable_dependencies_and_reasons():
    result = evaluate_interval(ytm_rule(), strategy_version_ref=STRATEGY,
        dependencies=(dependency(None, reason="QUOTE_UNAVAILABLE"),), ytm_mode=None)
    assert result.status == InvestmentRiskStatus.NOT_EVALUATED
    assert result.missing_dependency_ids == ("metric", "parameters")
    assert "metric:INPUT_MISSING" in result.reason and "YTM_MODE_MISSING" in result.reason
    assert result.dependencies[0].reason == "QUOTE_UNAVAILABLE"


def test_ytm_disabled_is_explicitly_not_applicable():
    result = evaluate_interval(ytm_rule(), strategy_version_ref=STRATEGY,
        dependencies=(dependency("0.6"),), ytm_mode=YTMMode.DISABLED)
    assert not result.applicable and result.status is None and result.level is None
    assert result.reason == "YTM_DISABLED" and result.missing_dependency_ids == ()


@pytest.mark.parametrize("mode", [YTMMode.FIXED_RANGE, YTMMode.MARKET_MEDIAN])
@pytest.mark.parametrize("value,want", [("0.3", "GREEN"), ("0.45", "YELLOW"), ("0.6", "RED")])
def test_ytm_explicit_enabled_modes_evaluate_complete_reliable_inputs(mode, value, want):
    required = ("metric", "parameters", "reference", "sample") if mode == YTMMode.MARKET_MEDIAN else ("metric", "parameters")
    deps = (dependency(value),)
    if mode == YTMMode.MARKET_MEDIAN:
        deps += (dependency(dependency_id="reference"), dependency("1", dependency_id="sample"))
    result = evaluate_interval(ytm_rule(required=required), strategy_version_ref=STRATEGY,
        dependencies=deps, ytm_mode=mode)
    assert result.status == want and result.ytm_mode == mode
    assert result.missing_dependency_ids == () and result.applicable


@pytest.mark.parametrize("unavailable", ["reference", "sample"])
@pytest.mark.parametrize("failure", ["absent", "missing", "unreliable"])
def test_ytm_market_median_required_evidence_has_no_fixed_range_fallback(unavailable, failure):
    deps = [dependency("0.6")]
    for name in ("reference", "sample"):
        if name == unavailable and failure == "absent":
            continue
        deps.append(dependency(None if name == unavailable and failure == "missing" else "0.3",
            dependency_id=name, reliable_for_rule=not (name == unavailable and failure == "unreliable")))
    result = evaluate_interval(ytm_rule(required=("metric", "parameters", "reference", "sample")),
        strategy_version_ref=STRATEGY, dependencies=tuple(deps), ytm_mode=YTMMode.MARKET_MEDIAN)
    assert result.status == InvestmentRiskStatus.NOT_EVALUATED and result.level is None
    assert result.missing_dependency_ids == (unavailable,)
    assert result.ytm_mode == YTMMode.MARKET_MEDIAN


@pytest.mark.parametrize("mode", [None, YTMMode.DISABLED])
@pytest.mark.parametrize("domain", [RiskDomain.BOND_DURATION, RiskDomain.LIQUIDITY, RiskDomain.ALLOCATION])
def test_ytm_mode_does_not_affect_other_interval_domains_or_execution(mode, domain):
    unit = "years" if domain == RiskDomain.BOND_DURATION else "fraction"
    dep = dependency("0.6")
    dep = replace(dep, metric=replace(dep.metric, unit=unit))
    rule = IntervalRule(definition(domain.value.lower(), module=domain, unit=unit),
        target(unit=unit), "metric", "parameters")
    common = dict(strategy_version_ref=STRATEGY, dependencies=(dep,))
    actual = evaluate_interval(rule, **common, ytm_mode=mode)
    assert actual.status == InvestmentRiskStatus.RED and actual.applicable
    assert actual.missing_dependency_ids == ()
    qdii = execution("CONSTRAINED")
    total = aggregate((actual, qdii))
    assert qdii.status == InvestmentRiskStatus.YELLOW
    assert qdii in total.known_findings and actual in total.known_findings
    assert total.investment_risk_status == InvestmentRiskStatus.RED
