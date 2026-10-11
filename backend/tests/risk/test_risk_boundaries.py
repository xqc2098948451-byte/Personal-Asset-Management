from dataclasses import replace
from decimal import localcontext, ROUND_UP

import pytest

from tests.calculation.helpers import D, STRATEGY
from .helpers import aggregate, definition, dependency, evaluate, target


@pytest.mark.parametrize("value,want", [
    ("0.199999", "YELLOW"), ("0.2", "GREEN"), ("0.200001", "GREEN"),
    ("0.399999", "GREEN"), ("0.4", "GREEN"), ("0.400001", "YELLOW"),
    ("0.149999", "RED"), ("0.15", "YELLOW"), ("0.150001", "YELLOW"),
    ("0.499999", "YELLOW"), ("0.5", "YELLOW"), ("0.500001", "RED"),
])
def test_exact_four_boundaries_and_neighbors(value, want):
    assert evaluate(value).status == want


@pytest.mark.parametrize("value,want", [("0.199999", "RED"), ("0.2", "GREEN"),
    ("0.4", "GREEN"), ("0.400001", "RED")])
def test_zero_tolerance_has_no_yellow_band(value, want):
    from pam.risk.rules import IntervalRule, evaluate_interval
    rule = IntervalRule(definition(), target(lower_tolerance=D("0"), upper_tolerance=D("0")), "metric", "parameters")
    assert evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dependency(value),)).status == want


@pytest.mark.parametrize("field", ["lower", "upper", "lower_tolerance", "upper_tolerance"])
def test_missing_target_or_tolerance_is_unknown(field):
    from pam.risk.rules import IntervalRule, evaluate_interval
    rule = IntervalRule(definition(), target(**{field: None}), "metric", "parameters")
    result = evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dependency(),))
    assert result.status == "NOT_EVALUATED"
    assert result.missing_dependency_ids == ("parameters",)


def test_whole_target_missing_is_unknown():
    from pam.risk.rules import IntervalRule, evaluate_interval
    result = evaluate_interval(IntervalRule(definition(), None, "metric", "parameters"),
        strategy_version_ref=STRATEGY, dependencies=(dependency(),))
    assert result.status == "NOT_EVALUATED"
    assert result.missing_dependency_ids == ("parameters",)


@pytest.mark.parametrize("changes", [{"lower": D("0.5")}, {"lower_tolerance": D("-0.1")},
    {"upper_tolerance": D("-0.1")}, {"lower": D("NaN")}, {"upper": D("Infinity")},
    {"upper": D("1e25")}, {"upper": 0.4}])
def test_invalid_numeric_contract_rejected(changes):
    with pytest.raises((ValueError, TypeError)):
        target(**changes)


@pytest.mark.parametrize("unit", ["years", "CNY"])
def test_unit_mismatch_rejected(unit):
    from pam.risk.rules import IntervalRule
    with pytest.raises(ValueError):
        IntervalRule(definition(), target(unit=unit), "metric", "parameters")
    with pytest.raises(ValueError):
        evaluate(dep=replace(dependency(), metric=replace(dependency().metric, unit=unit)))


def test_metric_unknown_retains_reason_dates_and_provenance():
    dep = dependency(None)
    result = evaluate(dep=dep)
    assert result.status == "NOT_EVALUATED" and result.current is None
    assert result.missing_dependency_ids == ("metric",)
    assert "INPUT_MISSING" in result.reason
    assert result.input_dates == dep.metric.input_dates
    assert result.provenance == dep.metric.provenance
    assert result.rule_id == "allocation" and result.rule_version == "v1"


def test_fixed_decimal_context_and_explicit_targets():
    baseline = evaluate("0.500001")
    with localcontext() as ctx:
        ctx.prec, ctx.rounding, ctx.Emax = 3, ROUND_UP, 9
        assert evaluate("0.500001") == baseline
    from pam.risk.rules import IntervalRule, evaluate_interval
    result = evaluate_interval(IntervalRule(definition(), target(upper=D("0.6")), "metric", "parameters"),
        strategy_version_ref=STRATEGY, dependencies=(dependency("0.500001"),))
    assert result.status == "GREEN"
