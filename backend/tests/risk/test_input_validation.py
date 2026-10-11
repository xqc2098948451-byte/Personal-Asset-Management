from dataclasses import replace
from decimal import localcontext, ROUND_UP

import pytest

from pam.calculation.context import InputDate, Reason, make_metric
from tests.calculation.helpers import ACCOUNT, DAY, D, STRATEGY, context
from .helpers import aggregate, definition, dependency, evaluate, target


@pytest.mark.parametrize("value", [D("NaN"), D("Infinity"), D("1e101"), 0.3])
def test_metric_numeric_input_rejected_before_risk(value):
    with pytest.raises((ValueError, TypeError)):
        make_metric(context(), value, "fraction", (), (), inputs={})


@pytest.mark.parametrize("changes", [{"critical": 1}, {"module": "ALLOCATION"},
    {"applicability": "APPLICABLE"}, {"rule_version": ""}, {"unit": ""},
    {"applicability_reason": "disabled"}, {"dependency_ids": ["metric", "parameters"]},
    {"dependency_ids": tuple(f"dep_{i}" for i in range(65))}])
def test_rule_requires_explicit_bounded_typed_identity(changes):
    with pytest.raises((TypeError, ValueError)):
        definition(**changes)


def test_nonapplicable_requires_reason_and_exposure_is_not_inferred_from_zero():
    from pam.risk.rules import Applicability
    with pytest.raises(ValueError):
        definition(applicability=Applicability.NO_EXPOSURE)
    assert evaluate("0").applicable and evaluate("0").status == "RED"


def test_duplicate_or_excessive_dependency_vector_is_rejected():
    from pam.risk.rules import MAX_DEPENDENCIES
    with pytest.raises(ValueError):
        evaluate(dependencies=(dependency(), dependency()))
    with pytest.raises(ValueError):
        evaluate(dependencies=tuple(dependency(dependency_id=f"dep_{i}") for i in range(MAX_DEPENDENCIES + 1)))


def test_missing_input_preserves_caller_reason_and_all_unavailable_ids():
    from pam.risk.rules import DataStatus, IntervalRule, evaluate_interval
    rule = IntervalRule(definition(dependency_ids=("metric", "parameters", "quote")), None, "metric", "parameters")
    dep = dependency(metric=None, reason="quote_contract_missing", data_status=DataStatus.MISSING,
        input_dates=(InputDate("account", ACCOUNT, DAY),), provenance=(ACCOUNT,))
    result = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dep,))
    assert result.missing_dependency_ids == ("metric", "parameters", "quote")
    assert "quote_contract_missing" in result.reason
    assert result.input_dates == dep.input_dates and ACCOUNT in result.provenance


def test_no_target_defaults_and_unknown_results_keep_real_units():
    from pam.risk.rules import IntervalRule, evaluate_interval
    result = evaluate_interval(IntervalRule(definition(unit="years"), None, "metric", "parameters"),
        strategy_version_ref=STRATEGY, dependencies=())
    assert result.unit == "years" and result.target is None and result.current is None
    assert aggregate((result,)).worst_known_risk is None


def test_canonical_data_issues_and_info_are_permutation_independent():
    from pam.risk.aggregate import aggregate_risk
    from pam.risk.rules import DataEvaluation, DataIssue, DataStatus, InfoItem
    a = DataIssue("a", DataStatus.STALE, "stale", (), (), (), True)
    b = DataIssue("b", DataStatus.MISSING, "missing", (), (), (), None)
    first, second = InfoItem("first", "explanation", (), ()), InfoItem("second", "explanation", (), ())
    result = aggregate_risk((evaluate(),), strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(DataStatus.CONFLICT, (a, b)), info_items=(first, second))
    reversed_result = aggregate_risk((evaluate(),), strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(DataStatus.CONFLICT, (b, a)), info_items=(second, first))
    assert result == reversed_result and result.data_evaluation.data_status == "CONFLICT"


def test_rule_and_aggregate_hashes_change_with_parameters_version_and_reliability():
    from pam.risk.rules import IntervalRule, evaluate_interval
    baseline = evaluate()
    new_rule = IntervalRule(definition(rule_version="v2"), target(), "metric", "parameters")
    new = evaluate_interval(new_rule, strategy_version_ref=STRATEGY, dependencies=(dependency(),))
    unreliable = evaluate(dep=dependency(reliable_for_rule=False))
    assert len({baseline.input_hash, new.input_hash, unreliable.input_hash}) == 3
    assert len({aggregate((r,)).input_hash for r in (baseline, new, unreliable)}) == 3


def test_equal_target_bound_and_substantial_decimal_scale_span_remain_exact():
    from pam.risk.rules import IntervalRule, evaluate_interval
    rule = IntervalRule(definition(), target(lower=D("0.3"), upper=D("0.3"),
        lower_tolerance=D("0"), upper_tolerance=D("0")), "metric", "parameters")
    assert evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dependency(),)).status == "GREEN"
    huge = IntervalRule(definition(), target(lower=D("-1e24"), upper=D("1e24"),
        lower_tolerance=D("1e-24"), upper_tolerance=D("1e-24")), "metric", "parameters")
    metric = make_metric(context(), D("1000000000000000000000000.000000000000000000000001"), "fraction",
        (), (), inputs={})
    with localcontext() as ambient:
        ambient.prec, ambient.rounding = 2, ROUND_UP
        assert evaluate_interval(huge, strategy_version_ref=STRATEGY, dependencies=(dependency(metric=metric),)).status == "YELLOW"


def test_info_and_data_vectors_have_resource_bounds():
    from pam.risk.rules import DataEvaluation, DataIssue, DataStatus, InfoItem, MAX_ITEMS
    with pytest.raises(ValueError):
        aggregate((evaluate(),), info_items=(InfoItem("info", "explanation", (), ()),) * (MAX_ITEMS + 1))
    issue = DataIssue("input", DataStatus.MISSING, "missing", (), (), (), None)
    with pytest.raises(ValueError):
        DataEvaluation(DataStatus.MISSING, (issue,) * (MAX_ITEMS + 1))


@pytest.mark.parametrize("case", ["null_green", "wrong_level", "unreliable_known", "disabled_known", "fake_manifest", "fake_dates"])
def test_contradictory_public_result_cannot_fabricate_known_evaluation(case):
    from pam.risk.rules import Applicability, InvestmentRiskStatus
    baseline = evaluate(None) if case == "null_green" else evaluate("0.6")
    changes = {
        "null_green": {"status": InvestmentRiskStatus.GREEN, "missing_dependency_ids": ()},
        "wrong_level": {"status": InvestmentRiskStatus.GREEN},
        "unreliable_known": {"dependencies": (dependency("0.6", reliable_for_rule=False),)},
        "disabled_known": {"definition": definition(applicability=Applicability.DISABLED, applicability_reason="DISABLED")},
        "fake_manifest": {"rule_input_manifest": "{}"},
        "fake_dates": {"input_dates": ()},
    }[case]
    with pytest.raises(ValueError):
        aggregate((replace(baseline, **changes),))
