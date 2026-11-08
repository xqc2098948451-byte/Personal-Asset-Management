from dataclasses import replace, fields
from datetime import date

import pytest

from .helpers import ACCOUNT, DAY, D, STRATEGY, context
from .test_allocation import vector


def goal(**changes):
    from pam.calculation.goals import GoalDefinition
    return GoalDefinition(**(dict(strategy_version_ref=STRATEGY, enabled=True, target_assets=D("150"), monthly_living_expense=D("2"),
                                   planning_return=D("0"), annual_contribution=D("10"),
                                   target_date=date(2031, 1, 10), target_age=None,
                                   age_reference_age=None, age_reference_date=None, currency="CNY") | changes))


def assessment(**changes):
    from pam.calculation.goals import assess_goal
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    return assess_goal(ctx, calculate_allocation(ctx, inputs), goal(**changes))


def test_net_asset_completion_retains_negative_but_does_not_compound_debt():
    from pam.calculation.goals import assess_goal
    from pam.calculation.allocation import calculate_allocation
    from pam.calculation.context import make_metric
    ctx,inputs=vector()
    net=make_metric(ctx,D('-30'),'CNY',(),(),inputs={'synthetic_net':True})
    result=assess_goal(ctx,calculate_allocation(ctx,inputs),goal(),current_assets=net)
    assert result.current_assets.value==D('-30')
    assert result.completion.value==D('-0.2')
    assert result.not_evaluated_reason=='NEGATIVE_NET_ASSET_PATH'
    assert result.path_points==()


def test_goal_uses_personal_total_including_emergency_for_completion():
    result = assessment(target_assets=D("105"))
    assert result.current_assets.value == D("105")
    assert result.completion.value == D("1")
    assert result.emergency_coverage_months.value == D("2.5")


@pytest.mark.parametrize("target,reason", [(None, "TARGET_MISSING"), (D("0"), "TARGET_NONPOSITIVE"), (D("-1"), "TARGET_NONPOSITIVE")])
def test_missing_or_nonpositive_target_is_ne(target, reason):
    result = assessment(target_assets=target)
    assert result.completion.value is None and result.completion.not_evaluated_reason == reason
    assert result.path_status == "NOT_EVALUATED"


@pytest.mark.parametrize("expense,reason", [(None, "EXPENSE_MISSING"), (D("0"), "EXPENSE_NONPOSITIVE"), (D("-1"), "EXPENSE_NONPOSITIVE")])
def test_expense_missing_or_nonpositive_never_returns_zero_infinity(expense, reason):
    result = assessment(monthly_living_expense=expense)
    assert result.emergency_coverage_months.value is None
    assert result.emergency_coverage_months.not_evaluated_reason == reason


@pytest.mark.parametrize("changes,reason", [({"enabled": False}, "GOAL_DISABLED"),
                                         ({"planning_return": None}, "RETURN_MISSING"),
                                         ({"annual_contribution": None}, "CONTRIBUTION_MISSING"),
                                         ({"target_date": None}, "TIME_MISSING")])
def test_disabled_and_missing_assumptions_do_not_generate_curve(changes, reason):
    result = assessment(**changes)
    assert result.path_status == "NOT_EVALUATED" and result.not_evaluated_reason == reason
    assert result.path_points == ()


@pytest.mark.parametrize("rate,contribution,years,want", [("0", "10", "5", "150"),
                                                        ("0.1", "0", "2", "121"),
                                                        ("-0.1", "10", "2", "100"),
                                                        ("0", "10", "0.5", "105"),
                                                        ("0.21", "0", "0.5", "110")])
def test_literal_projection_vectors_and_fractional_decimal_power(rate, contribution, years, want):
    from pam.calculation.goals import project_assets
    assert project_assets(D("100"), D(rate), D(contribution), D(years)) == D(want)


@pytest.mark.parametrize("rate,contribution,years", [("-1", "10", "5"), ("-1.1", "10", "5"),
                                                   ("0", "-1", "5"), ("0", "10", "-1"),
                                                   ("0", "10", "401")])
def test_projection_rejects_invalid_assumptions_and_resource_horizons(rate, contribution, years):
    from pam.calculation.goals import project_assets
    with pytest.raises(ValueError):
        project_assets(D("100"), D(rate), D(contribution), D(years))


def test_fractional_year_convention_fixed_by_explicit_dates():
    from pam.calculation.goals import remaining_years
    result = remaining_years(context(valuation_date=date(2024, 1, 1)), goal(target_date=date(2025, 1, 1)))
    assert result.value == D("1.0020533880903490759753593429158110882956878850103")
    assert result.unit == "years"


def test_target_age_uses_age_reference_without_birthday():
    from pam.calculation.goals import remaining_years
    result = remaining_years(context(valuation_date=date(2024, 2, 29)),
                             goal(target_date=None, target_age=41, age_reference_age=40, age_reference_date=date(2024, 2, 29)))
    assert result.value == D("0.99931553730321697467488021902806297056810403832991")


def test_conflicting_time_definitions_do_not_choose_silently():
    result = assessment(target_age=41, age_reference_age=40, age_reference_date=DAY)
    assert result.path_status == "NOT_EVALUATED" and result.not_evaluated_reason == "TIME_CONFLICT"
    consistent = assessment(target_date=date(2027, 1, 10), target_age=41, age_reference_age=40, age_reference_date=DAY)
    assert consistent.path_status != "NOT_EVALUATED"


@pytest.mark.parametrize("target_date", [DAY, date(2020, 1, 1)])
def test_reached_or_passed_target_uses_current_assets_even_without_future_assumptions(target_date):
    result = assessment(target_date=target_date, target_assets=D("105"), planning_return=None, annual_contribution=None)
    assert result.remaining_years.value == D("0")
    assert result.projected_assets.value == D("105")
    assert result.path_status == "ON_TRACK"
    assert result.path_points == ()


@pytest.mark.parametrize("target,status", [("104.99", "AHEAD"), ("105.004", "ON_TRACK"), ("105.005", "BEHIND")])
def test_path_status_compares_at_cny_display_precision(target, status):
    result = assessment(target_date=DAY, target_assets=D(target))
    assert result.path_status == status


def test_path_is_annual_milestones_with_fractional_final_same_assumptions():
    result = assessment(target_date=date(2027, 7, 10))
    assert len(result.path_points) == 3
    assert [p.years for p in result.path_points[:2]] == [D("0"), D("1")]
    assert result.path_points[-1].years == result.remaining_years.value
    assert result.path_points[-1].assets == result.projected_assets
    assert result.planning_basis == "YEAR_END_CONTINUOUS_PLANNING_APPROXIMATION"


def test_unreliable_personal_total_propagates_to_completion_and_path():
    from pam.calculation.goals import assess_goal
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector(complete=False)
    result = assess_goal(ctx, calculate_allocation(ctx, inputs), goal())
    assert result.completion.value is None and result.projected_assets.value is None
    assert result.path_status == "NOT_EVALUATED" and not result.path_points


def test_goal_result_has_only_planning_status_no_risk_advice_or_recommendation():
    result = assessment(target_date=DAY, target_assets=D("1000"))
    assert result.path_status == "BEHIND"
    assert {f.name for f in fields(result)} == {"current_assets", "target_assets", "completion", "emergency_coverage_months",
                                              "remaining_years", "projected_assets", "path_status", "not_evaluated_reason",
                                              "path_points", "planning_basis", "assumptions"}


def test_same_input_goal_result_is_deterministic():
    assert assessment() == assessment()


def test_reliable_emergency_coverage_survives_missing_equity_and_personal_total():
    from pam.calculation.goals import assess_goal
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector((None, "20", "10", "5", "5", "5"))
    result = assess_goal(ctx, calculate_allocation(ctx, inputs), goal())
    assert result.current_assets.value is None
    assert result.emergency_coverage_months.value == D("2.5")
    assert result.path_status == "NOT_EVALUATED"


def test_large_valid_goal_projection_uses_bounded_display_precision():
    result = assessment(target_date=date(2226, 1, 10), planning_return=D("1"))
    assert result.path_status == "AHEAD"
    assert result.projected_assets.value > D("1e60")


def test_contradictory_cross_category_revision_blocks_emergency_coverage():
    from pam.calculation.goals import assess_goal
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    emergency = next(p for p in inputs.positions if p.cash_kind == "EMERGENCY")
    duplicate = replace(emergency, cash_kind="INVESTMENT", value=D("999"))
    result = assess_goal(ctx, calculate_allocation(ctx, replace(inputs, positions=(*inputs.positions, duplicate))), goal())
    assert result.emergency_coverage_months.value is None
    assert result.emergency_coverage_months.not_evaluated_reason == "DUPLICATE_COMPONENT"


def test_age_reference_fact_date_is_in_full_remaining_time_vector():
    from pam.calculation.goals import remaining_years
    reference = date(2020, 1, 10)
    result = remaining_years(context(), goal(target_date=None, target_age=50, age_reference_age=40, age_reference_date=reference))
    assert ("age_reference", reference) in [(d.kind, d.as_of_date) for d in result.input_dates]
    assert result.as_of_date == reference


def test_future_age_reference_cannot_be_presented_as_current_account_fact():
    from pam.calculation.goals import remaining_years
    result = remaining_years(context(), goal(target_date=None, target_age=50, age_reference_age=40, age_reference_date=date(2027, 1, 10)))
    assert result.value is None and result.not_evaluated_reason == "INPUT_AFTER_VALUATION"
