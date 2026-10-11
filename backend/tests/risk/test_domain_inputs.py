from dataclasses import replace

import pytest

from tests.calculation.helpers import ACCOUNT, DAY, D, STRATEGY, context, ref
from pam.calculation.context import InputDate, Reason, make_metric
from .helpers import aggregate, definition, dependency, evaluate, target


def test_ytm_disabled_only_removes_ytm_control():
    from pam.risk.rules import IntervalRule, RiskDomain, YTMMode, evaluate_interval
    results = []
    for domain in (RiskDomain.BOND_YTM, RiskDomain.BOND_DURATION, RiskDomain.LIQUIDITY, RiskDomain.ALLOCATION):
        unit = "years" if domain == RiskDomain.BOND_DURATION else "fraction"
        dep = dependency("0.6")
        dep = replace(dep, metric=replace(dep.metric, unit=unit))
        rule = IntervalRule(definition(domain.value.lower(), module=domain, unit=unit), target(unit=unit), "metric", "parameters")
        results.append(evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dep,), ytm_mode=YTMMode.DISABLED))
    assert not results[0].applicable and results[0].reason == "YTM_DISABLED"
    assert all(r.status == "RED" for r in results[1:])
    assert aggregate(tuple(results)).investment_risk_status == "RED"


def execution(state="CONSTRAINED", *, policy=None, reliable=True, present=True):
    from pam.risk.rules import (DataStatus, ExecutionInput, ExecutionPolicy, ExecutionRule,
        ExecutionState, RiskDomain, RiskLevel, evaluate_execution)
    rules = ExecutionPolicy(((ExecutionState.NORMAL, RiskLevel.GREEN),
        (ExecutionState.CONSTRAINED, RiskLevel.YELLOW), (ExecutionState.SUSPENDED, RiskLevel.RED))) if policy is None else policy
    dep = ExecutionInput("metric", ExecutionState(state) if present else None, DataStatus.FRESH,
        reliable, "public_constraint", (InputDate("account", ACCOUNT, DAY),), (ACCOUNT,))
    rule = ExecutionRule(definition("qdii", module=RiskDomain.EXECUTION, unit="execution_state"), rules, "metric", "parameters")
    return evaluate_execution(rule, strategy_version_ref=STRATEGY, dependencies=(dep,))


@pytest.mark.parametrize("state,want", [("NORMAL", "GREEN"), ("CONSTRAINED", "YELLOW"), ("SUSPENDED", "RED")])
def test_qdii_uses_only_explicit_policy_and_preserves_state(state, want):
    result = execution(state)
    assert result.status == want and result.current == state and result.module == "EXECUTION"
    assert result.data_date == DAY and ACCOUNT in result.provenance


def test_qdii_has_no_default_severity_and_cannot_change_allocation():
    from pam.risk.rules import ExecutionPolicy, ExecutionState, RiskLevel
    missing = execution(policy=ExecutionPolicy(()))
    assert missing.status == "NOT_EVALUATED" and missing.missing_dependency_ids == ("parameters",)
    configured = execution(policy=ExecutionPolicy(((ExecutionState.CONSTRAINED, RiskLevel.RED),)))
    assert configured.status == "RED"
    allocation = evaluate("0.45", name="cash")
    result = aggregate((allocation, configured))
    assert result.known_findings[1] == allocation
    assert allocation.target == target() and allocation.current == D("0.45")


@pytest.mark.parametrize("changes", [{"reliable": False}, {"present": False}])
def test_qdii_unreliable_or_missing_input_is_unknown(changes):
    result = execution(**changes)
    assert result.status == "NOT_EVALUATED" and result.missing_dependency_ids == ("metric",)


def test_explicit_green_execution_policy_cannot_relabel_constrained_as_normal():
    from pam.risk.rules import ExecutionPolicy, ExecutionState, RiskLevel
    result = execution(policy=ExecutionPolicy(((ExecutionState.CONSTRAINED, RiskLevel.GREEN),)))
    assert result.status == "GREEN" and result.current == "CONSTRAINED"
    assert result.reason == "EXECUTION_STATE_CONSTRAINED"


def test_fresh_but_unreliable_data_issue_explains_reliability():
    result = aggregate((evaluate(dep=dependency(reliable_for_rule=False)),))
    issue, = result.data_evaluation.data_issues
    assert issue.data_status == "FRESH" and not issue.reliable_for_rule
    assert issue.reason == "INPUT_UNRELIABLE"


def test_liquidity_requires_quote_threshold_and_coverage_inputs():
    from pam.risk.rules import IntervalRule, RiskDomain, evaluate_interval
    rule = IntervalRule(definition("liquidity", module=RiskDomain.LIQUIDITY,
        dependency_ids=("metric", "parameters", "coverage")), target(), "metric", "parameters")
    missing_quote = evaluate_interval(rule, strategy_version_ref=STRATEGY,
        dependencies=(dependency(None), dependency("1", dependency_id="coverage")))
    assert missing_quote.status == "NOT_EVALUATED" and missing_quote.missing_dependency_ids == ("metric",)
    partial = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dependency("0.6"),))
    assert partial.status == "NOT_EVALUATED" and partial.missing_dependency_ids == ("coverage",)
    complete = evaluate_interval(rule, strategy_version_ref=STRATEGY,
        dependencies=(dependency("0.6"), dependency("1", dependency_id="coverage")))
    assert complete.status == "RED"


def test_optional_input_absence_does_not_become_critical_unknown():
    from pam.risk.rules import DataStatus
    optional = dependency(None, dependency_id="optional", data_status=DataStatus.MISSING)
    result = evaluate(dependencies=(dependency(), optional))
    risk = aggregate((result,), DataStatus.MISSING)
    assert risk.investment_risk_status == "GREEN" and risk.unknown_rules == ()
    assert risk.data_evaluation.data_issues[0].dependency_id == "optional"


def test_unreliable_parameter_evidence_blocks_evaluation():
    parameters = dependency(None, dependency_id="parameters", reliable_for_rule=False, reason="unconfirmed_parameters")
    result = evaluate(dependencies=(dependency(), parameters))
    assert result.status == "NOT_EVALUATED" and result.missing_dependency_ids == ("parameters",)


def test_partial_bond_calculation_is_not_renormalized_or_filled():
    from pam.risk.rules import IntervalRule, RiskDomain, evaluate_interval
    metric = make_metric(context(), None, "years", (InputDate("account", ACCOUNT, DAY),), (ACCOUNT,),
        inputs={"coverage_complete": False}, reason=Reason.HISTORY_INCOMPLETE)
    dep = dependency(metric=metric)
    result = evaluate_interval(IntervalRule(definition("duration", module=RiskDomain.BOND_DURATION, unit="years"),
        target(unit="years"), "metric", "parameters"), strategy_version_ref=STRATEGY, dependencies=(dep,))
    assert result.status == "NOT_EVALUATED" and result.current is None
    assert "HISTORY_INCOMPLETE" in result.reason


def test_pending_intent_does_not_add_exposure_or_exempt_cash_deviation():
    from pam.calculation.allocation import calculate_allocation
    from tests.calculation.test_allocation import vector
    from pam.risk.rules import IntervalRule, evaluate_interval
    ctx, inputs = vector()
    original = calculate_allocation(ctx, inputs)
    changed = replace(inputs, positions=tuple(replace(p, intended_asset="bond")
        if p.cash_kind == "PENDING_ALLOCATION" else p for p in inputs.positions))
    reattributed = calculate_allocation(ctx, changed)
    assert [(k, m.value) for k, m in original.top_level_weights] == [(k, m.value) for k, m in reattributed.top_level_weights]
    cash_metric = dict(original.top_level_weights)["cash"]
    dep = dependency(metric=cash_metric)
    rule = IntervalRule(definition("cash"), target(lower=D("0"), upper=D("0.01"),
        lower_tolerance=D("0"), upper_tolerance=D("0")), "metric", "parameters")
    result = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dep,))
    assert result.status == "RED" and result.current == cash_metric.value


def test_real_goal_behind_is_an_explanation_and_cannot_raise_risk():
    from pam.calculation.allocation import calculate_allocation
    from pam.calculation.goals import assess_goal
    from tests.calculation.test_allocation import vector
    from tests.calculation.test_goals import goal
    from pam.risk.rules import InfoItem
    ctx, inputs = vector()
    assessed = assess_goal(ctx, calculate_allocation(ctx, inputs), goal(target_assets=D("10000")))
    assert assessed.path_status == "BEHIND"
    item = InfoItem("goal_path", assessed.path_status, (), (STRATEGY,))
    result = aggregate((evaluate(),), info_items=(item,))
    assert result.investment_risk_status == "GREEN" and result.worst_known_risk == "GREEN"


def test_monthly_confirmation_overdue_is_only_a_data_issue():
    from pam.risk.rules import DataEvaluation, DataIssue, DataStatus
    from pam.risk.aggregate import aggregate_risk
    issue = DataIssue("monthly_confirmation", DataStatus.STALE, "CONFIRMATION_OVERDUE", (),
        (InputDate("account", ACCOUNT, DAY),), (ACCOUNT,), True)
    result = aggregate_risk((evaluate(),), strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(DataStatus.STALE, (issue,)))
    assert result.investment_risk_status == "GREEN" and result.data_evaluation.data_issues == (issue,)


def test_dependency_order_canonical_and_metric_strategy_mismatch_rejected():
    from pam.risk.rules import IntervalRule, evaluate_interval
    rule = IntervalRule(definition(dependency_ids=("metric", "parameters", "coverage")), target(), "metric", "parameters")
    deps = (dependency(), dependency("1", dependency_id="coverage"))
    a = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=deps)
    b = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=tuple(reversed(deps)))
    assert a == b and a.input_hash == b.input_hash
    with pytest.raises(ValueError):
        evaluate_interval(rule, strategy_version_ref=ref("strategy_version", 99), dependencies=deps)
