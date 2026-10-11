"""WU-008 review regressions: strategy identity and actual field dependencies."""

from dataclasses import replace
import json

import pytest

from pam.calculation.allocation import (
    AllocationInput, AllocationStrategy, ValuedPosition, calculate_allocation,
)
from pam.calculation.context import (
    MAX_PROVENANCE_REFERENCES, MAX_REFERENCES, canonical_json, make_metric, ordered_refs,
)
from pam.calculation.goals import assess_goal, remaining_years
from pam.calculation.valuation import value_fund

from .helpers import ACCOUNT, CASH, FX, NAV, SERIES, SOURCE, STRATEGY, D, context, ref
from .test_allocation import vector
from .test_drawdown import series
from .test_goals import goal
from .test_valuation import fx, holding, pending


def bound_goal(strategy=STRATEGY, **changes):
    return goal(strategy_version_ref=strategy, **changes)


def test_matching_goal_strategy_binds_every_path_point_and_manifest():
    ctx, inputs = vector()
    assumptions = bound_goal()
    result = assess_goal(ctx, calculate_allocation(ctx, inputs), assumptions)
    assert result.assumptions is assumptions
    assert result.completion.value == D("0.7")
    assert remaining_years(ctx, assumptions) == result.remaining_years
    assert result.path_points
    for metric in (result.target_assets, result.completion, result.remaining_years,
                   result.projected_assets, *(point.assets for point in result.path_points)):
        manifest_goal = json.loads(metric.input_manifest)["inputs"]["goal"]
        assert manifest_goal == json.loads(canonical_json(assumptions))
        assert manifest_goal["planning_return"] == {"$decimal": "0"}
        assert manifest_goal["annual_contribution"] == {"$decimal": "10"}
        assert metric.context == ctx and STRATEGY in metric.provenance


@pytest.mark.parametrize("changes", [{}, {"enabled": False}, {"target_date": None}])
@pytest.mark.parametrize("strategy", [ref("strategy_version", 99), replace(STRATEGY, version=2)])
def test_mismatched_goal_strategy_rejects_in_both_entrypoints(changes, strategy):
    ctx, inputs = vector()
    assumptions = bound_goal(strategy, **changes)
    with pytest.raises(ValueError, match="Goal strategy differs from context strategy"):
        remaining_years(ctx, assumptions)
    with pytest.raises(ValueError, match="Goal strategy differs from context strategy"):
        assess_goal(ctx, calculate_allocation(ctx, inputs), assumptions)


def test_equal_numeric_goals_from_other_strategy_have_distinct_identity_and_hash():
    ctx, inputs = vector()
    other = ref("strategy_version", 99)
    other_ctx = replace(ctx, strategy_version_ref=other)
    other_inputs = replace(inputs, strategy=replace(inputs.strategy, strategy_version_ref=other))
    first = assess_goal(ctx, calculate_allocation(ctx, inputs), bound_goal())
    second = assess_goal(other_ctx, calculate_allocation(other_ctx, other_inputs), bound_goal(other))
    assert first.projected_assets.value == second.projected_assets.value
    assert first.projected_assets.input_hash != second.projected_assets.input_hash
    assert other in second.projected_assets.provenance
    assert STRATEGY not in second.projected_assets.provenance
    assert second.assumptions.strategy_version_ref == other


@pytest.mark.parametrize("bad", [ACCOUNT, "strategy_version"])
def test_goal_requires_typed_strategy_version(bad):
    with pytest.raises((TypeError, ValueError)):
        bound_goal(bad)


def test_foreign_fund_fields_use_only_holding_nav_fx_and_actual_sources():
    fx_source = ref("market_source", 80)
    item = holding(nav_currency="USD", fx=fx(source_ref=fx_source), in_transit=pending())
    ctx = context(account_revision_refs=(ACCOUNT, CASH, ref("holding_revision", 90)),
                  market_observation_refs=(NAV, FX, SERIES, ref("nav_observation", 91)))
    result = value_fund(ctx, item)
    assert set(result.native_market_value.provenance) == {STRATEGY, ACCOUNT, NAV, SOURCE}
    for metric in (result.market_value, result.unrealized_pl, result.unrealized_return):
        assert set(metric.provenance) == {STRATEGY, ACCOUNT, NAV, SOURCE, FX, fx_source}
        assert metric.context is ctx
        assert json.loads(metric.input_manifest)["context"] == json.loads(ctx.canonical_manifest)
    assert result.market_value.value == D("175")


def test_cny_fund_provenance_excludes_unused_fx():
    result = value_fund(context(), holding(fx=fx()))
    assert set(result.market_value.provenance) == {STRATEGY, ACCOUNT, NAV, SOURCE}


def test_factory_provenance_permutation_and_duplicates_are_canonical():
    ctx = context()
    first = make_metric(ctx, D("1"), "CNY", (), (NAV, SOURCE, ACCOUNT, NAV), inputs={})
    second = make_metric(ctx, D("1"), "CNY", (), (SOURCE, NAV, ACCOUNT), inputs={})
    assert first == second
    assert first.provenance == ordered_refs((STRATEGY, ACCOUNT, NAV, SOURCE))


def test_actual_date_references_are_field_dependencies_even_when_not_repeated_in_refs():
    ctx, inputs = vector()
    equity = next(p for p in inputs.positions if p.asset_class == "equity")
    dated_refs = {d.reference for d in equity.input_dates}
    metric = make_metric(ctx, D("60"), "CNY", equity.input_dates, (SOURCE,), inputs={})
    assert set(metric.provenance) == {STRATEGY, SOURCE, *dated_refs}
    source_only_position = replace(equity, provenance=(SOURCE,))
    changed_inputs = replace(inputs, positions=tuple(source_only_position if p == equity else p for p in inputs.positions))
    result = calculate_allocation(ctx, changed_inputs)
    assert set(result.equity.provenance) == {STRATEGY, SOURCE, *dated_refs}
    assert dated_refs <= set(result.personal_total.provenance)
    assert NAV not in result.personal_total.provenance


def test_direct_metric_cannot_omit_its_actual_date_dependencies():
    fund = value_fund(context(), holding())
    with pytest.raises(ValueError, match="date dependencies"):
        replace(fund.market_value, provenance=ordered_refs((STRATEGY, SOURCE)))


@pytest.mark.parametrize("malformation", [
    "list", "untyped", "missing_strategy", "other_strategy", "unregistered_account",
    "unregistered_market", "duplicate", "unordered", "oversized", "conflicting_version",
])
def test_direct_metric_construction_rejects_malformed_provenance(malformation):
    metric = make_metric(context(), D("1"), "CNY", (), (ACCOUNT, NAV, SOURCE), inputs={})
    bad = {
        "list": list(metric.provenance),
        "untyped": (STRATEGY, "holding_revision"),
        "missing_strategy": (SOURCE,),
        "other_strategy": (ref("strategy_version", 99),),
        "unregistered_account": ordered_refs((STRATEGY, ref("holding_revision", 99))),
        "unregistered_market": ordered_refs((STRATEGY, ref("nav_observation", 99))),
        "duplicate": (*metric.provenance, SOURCE),
        "unordered": tuple(reversed(metric.provenance)),
        "oversized": (SOURCE,) * (MAX_PROVENANCE_REFERENCES + 1),
        "conflicting_version": (*metric.provenance, replace(ACCOUNT, version=2)),
    }[malformation]
    with pytest.raises((TypeError, ValueError)):
        replace(metric, provenance=bad)


def test_direct_metric_accepts_canonical_actual_refs_and_global_source_kinds():
    metric = make_metric(context(), D("1"), "CNY", (), (ACCOUNT, SOURCE), inputs={})
    assert replace(metric, provenance=metric.provenance) == metric
    for kind in ("manual_source", "calculation_source"):
        source = ref(kind, 99)
        assert source in replace(metric, provenance=ordered_refs((STRATEGY, source))).provenance


def test_allocation_and_goal_completion_have_exact_aggregated_dependencies():
    ctx, inputs = vector()
    result = calculate_allocation(ctx, inputs)
    actual = {STRATEGY, *(p.revision_ref for p in inputs.positions),
              *(r for p in inputs.positions for r in p.provenance)}
    assert set(result.personal_total.provenance) == actual
    assert ACCOUNT not in actual and CASH not in actual and NAV not in actual
    for kind, metric in (("equity", result.equity), ("bond", result.bond), ("gold", result.gold)):
        members = tuple(p for p in inputs.positions if p.asset_class == kind)
        assert set(metric.provenance) == {STRATEGY, *(p.revision_ref for p in members),
                                          *(r for p in members for r in p.provenance)}
    emergency = next(p for p in inputs.positions if p.cash_kind == "EMERGENCY")
    assert set(result.emergency_cash.provenance) == {STRATEGY, emergency.revision_ref}
    assessed = assess_goal(ctx, result, bound_goal())
    assert set(assessed.completion.provenance) == actual
    assert set(assessed.emergency_coverage_months.provenance) == {STRATEGY, emergency.revision_ref}


def test_drawdown_provenance_contains_only_actual_series_and_source():
    from pam.calculation.drawdown import maximum_drawdown
    result = maximum_drawdown(context(), series())
    assert set(result.loss_magnitude_fraction.provenance) == {STRATEGY, SERIES, SOURCE}


@pytest.mark.parametrize("amount,owner,reason", [
    ("5", ref("cash_position_revision", 15), None),
    ("6", ref("cash_position_revision", 15), "IN_TRANSIT_OWNER_CONFLICT"),
    ("5", CASH, "IN_TRANSIT_NOT_REPRESENTED"),
])
def test_aggregate_provenance_includes_actual_independent_transit_dependencies(amount, owner, reason):
    ctx, inputs = vector()
    transit = pending(kind="AMOUNT", value=D(amount), accounting_owner_ref=owner)
    result = calculate_allocation(ctx, replace(inputs, in_transit=(transit,)))
    actual = {STRATEGY, ACCOUNT, owner, *(p.revision_ref for p in inputs.positions),
              *(r for p in inputs.positions for r in p.provenance)}
    for metric in (result.personal_total, result.strategic_base,
                   *(m for _, m in result.top_level_weights), *(m for _, m in result.equity_bucket_weights)):
        assert set(metric.provenance) == actual
        assert metric.not_evaluated_reason == reason
    assert result.personal_total.value == (D("105") if reason is None else None)
    assert ACCOUNT not in result.equity.provenance
    assert set(result.emergency_cash.provenance) == {STRATEGY, ref("cash_position_revision", 13)}


@pytest.mark.parametrize("size", [512, MAX_REFERENCES])
def test_fund_adapter_allocation_scales_to_unique_actual_portfolio_refs(size):
    revisions = tuple(ref("holding_revision", 1000 + n) for n in range(size))
    observations = tuple(ref("nav_observation", 3000 + n) for n in range(size))
    ctx = context(account_revision_refs=revisions, market_observation_refs=observations)
    positions = []
    for revision, observation in zip(revisions, observations):
        fund = value_fund(ctx, holding(holding_revision_ref=revision, nav_observation_ref=observation))
        positions.append(ValuedPosition.from_fund(fund))
        assert set(fund.market_value.provenance) == {STRATEGY, revision, observation, SOURCE}
    result = calculate_allocation(ctx, AllocationInput(AllocationStrategy(STRATEGY, False), tuple(positions), (), True))
    assert result.personal_total.value == D("25") * size
    assert result.coverage_complete
    assert set(result.personal_total.provenance) == {STRATEGY, SOURCE, *revisions, *observations}
    assert len(result.personal_total.provenance) == 2 * size + 2
    assert len(result.personal_total.provenance) <= MAX_PROVENANCE_REFERENCES


@pytest.mark.parametrize("kind", ["manual_source", "calculation_source"])
def test_nav_rejects_nonmarket_source(kind):
    with pytest.raises(TypeError, match="market source"):
        holding(nav_source_ref=ref(kind, 99))


@pytest.mark.parametrize("kind", ["manual_source", "calculation_source"])
def test_fx_rejects_nonmarket_source(kind):
    with pytest.raises(TypeError, match="market source"):
        fx(source_ref=ref(kind, 99))


def test_nav_and_fx_accept_market_sources_and_keep_observation_types():
    assert holding().nav_source_ref == SOURCE
    assert fx().source_ref == SOURCE
    with pytest.raises(TypeError, match="NAV observation"):
        holding(nav_observation_ref=FX)
    with pytest.raises(TypeError, match="FX observation"):
        fx(observation_ref=NAV)
