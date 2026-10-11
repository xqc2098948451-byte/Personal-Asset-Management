"""Second WU-008 review: dated transit facts and market-backed drawdown."""

from dataclasses import replace
from datetime import date, datetime

import pytest

from pam.calculation.allocation import ValuedPosition, calculate_allocation
from pam.calculation.context import InputDate
from pam.calculation.drawdown import maximum_drawdown
from pam.calculation.valuation import InTransitInput, value_fund
from pam.core.references import EntityRef

from .helpers import ACCOUNT, DAY, D, SERIES, SOURCE, context, ref
from .test_allocation import vector
from .test_drawdown import series
from .test_valuation import holding, pending

OLDER = date(2025, 12, 1)
FUTURE = date(2026, 1, 11)


def transit(as_of=OLDER, **changes):
    return pending(account_as_of_date=as_of, kind="AMOUNT", value=D("5"),
                   accounting_owner_ref=ref("cash_position_revision", 15), **changes)


def aggregate_metrics(result):
    return (result.personal_total, result.strategic_base,
            *(metric for _, metric in result.top_level_weights),
            *(metric for _, metric in result.equity_bucket_weights))


def test_transit_date_is_a_required_explicit_input():
    with pytest.raises(TypeError, match="account_as_of_date"):
        InTransitInput(revision_ref=ACCOUNT, kind="AMOUNT", value=D("5"), attribution="CASH",
                       included_in_cash="YES", included_in_total_cost="NO",
                       accounting_owner_ref=ref("cash_position_revision", 15))


@pytest.mark.parametrize("bad", [None, "2025-12-01", datetime(2025, 12, 1), 1])
def test_transit_requires_a_calendar_date(bad):
    with pytest.raises(TypeError):
        transit(bad)


@pytest.mark.parametrize("as_of", [OLDER, DAY])
def test_independent_transit_date_is_in_every_affected_aggregate_vector(as_of):
    ctx, inputs = vector()
    fact = transit(as_of)
    result = calculate_allocation(ctx, replace(inputs, in_transit=(fact,)))
    expected = {*(d for position in inputs.positions for d in position.input_dates),
                InputDate("account", ACCOUNT, as_of)}
    for metric in aggregate_metrics(result):
        assert set(metric.input_dates) == expected
        assert metric.as_of_date == as_of
        assert ACCOUNT in metric.provenance
    assert result.personal_total.value == D("105")
    assert result.coverage_complete
    for metric in (result.equity, result.bond, result.gold, result.emergency_cash,
                   result.active_cash, result.pending_cash):
        assert metric.as_of_date == DAY
        assert ACCOUNT not in {item.reference for item in metric.input_dates}


@pytest.mark.parametrize("attribution", ["CASH", "UNKNOWN"])
def test_future_transit_date_invalidates_all_affected_aggregates(attribution):
    ctx, inputs = vector()
    fact = transit(FUTURE, attribution=attribution)
    result = calculate_allocation(ctx, replace(inputs, in_transit=(fact,)))
    for metric in aggregate_metrics(result):
        assert InputDate("account", ACCOUNT, FUTURE) in metric.input_dates
        assert metric.value is None
        assert metric.state == "NOT_EVALUATED"
        assert metric.not_evaluated_reason == "INPUT_AFTER_VALUATION"
    assert not result.coverage_complete
    assert result.emergency_cash.value == D("5")
    assert result.emergency_cash.as_of_date == DAY


@pytest.mark.parametrize("as_of", [OLDER, DAY, FUTURE])
def test_fund_attached_transit_rejects_a_different_holding_date(as_of):
    with pytest.raises(ValueError, match="In-transit date must match holding account date"):
        holding(in_transit=pending(account_as_of_date=as_of))


def test_matching_fund_transit_date_survives_adapter_and_is_not_duplicated():
    ctx, inputs = vector()
    account_date = date(2026, 1, 8)
    fact = pending(account_as_of_date=account_date, value=D("0"), attribution="HOLDING",
                   included_in_cash="NO", accounting_owner_ref=ACCOUNT)
    fund = value_fund(ctx, holding(in_transit=fact))
    position = ValuedPosition.from_fund(fund)
    result = calculate_allocation(ctx, replace(inputs, positions=(*inputs.positions, position)))
    for metric in aggregate_metrics(result):
        assert metric.input_dates.count(InputDate("account", ACCOUNT, account_date)) == 1
        assert metric.as_of_date == account_date
    assert result.personal_total.value == D("130")


def test_actual_cash_owner_date_is_taken_from_its_position():
    ctx, inputs = vector()
    owner = next(position for position in inputs.positions if position.cash_kind == "PENDING_ALLOCATION")
    owner_date = date(2025, 11, 1)
    dated_owner = replace(owner, input_dates=(InputDate("account", owner.revision_ref, owner_date),))
    positions = tuple(dated_owner if position == owner else position for position in inputs.positions)
    result = calculate_allocation(ctx, replace(inputs, positions=positions, in_transit=(transit(),)))
    for metric in aggregate_metrics(result):
        assert InputDate("account", ACCOUNT, OLDER) in metric.input_dates
        assert InputDate("account", owner.revision_ref, owner_date) in metric.input_dates
        assert metric.as_of_date == owner_date


def test_transit_date_is_bound_to_immutable_revision_and_manifest():
    ctx, inputs = vector()
    current = replace(inputs, in_transit=(transit(DAY),))
    older = replace(inputs, in_transit=(transit(),))
    first = calculate_allocation(ctx, current)
    second = calculate_allocation(ctx, older)
    assert first.personal_total.value == second.personal_total.value
    assert first.personal_total.input_hash != second.personal_total.input_hash
    assert calculate_allocation(ctx, older) == second
    conflicting = transit(OLDER, revision_ref=inputs.positions[0].revision_ref)
    with pytest.raises(ValueError, match="contradictory as_of dates"):
        calculate_allocation(ctx, replace(inputs, in_transit=(conflicting,)))


@pytest.mark.parametrize("kind", ["INVESTMENT_NAV", "INVESTMENT_INDEX"])
@pytest.mark.parametrize("provenance", [
    (), (ref("manual_source", 80),), (ref("calculation_source", 81),),
    (ref("manual_source", 80), ref("calculation_source", 81)),
    (SERIES,), (EntityRef("market_source", SOURCE.id, SOURCE.version),),
])
def test_eligible_drawdown_rejects_missing_market_source(kind, provenance):
    with pytest.raises(ValueError, match="market source provenance"):
        series(series_kind=kind, provenance=provenance)


@pytest.mark.parametrize("kind", ["INVESTMENT_NAV", "INVESTMENT_INDEX"])
def test_market_backed_drawdown_keeps_existing_algorithm(kind):
    result = maximum_drawdown(context(), series(series_kind=kind))
    assert result.loss_magnitude_fraction.value == D("0.25")
    assert result.peak_date == date(2026, 1, 2)
    assert result.trough_date == date(2026, 1, 3)


def test_mixed_typed_drawdown_sources_are_accepted_and_canonical():
    refs = (SOURCE, SERIES, ref("manual_source", 80), ref("calculation_source", 81))
    left = maximum_drawdown(context(), series(provenance=refs))
    right = maximum_drawdown(context(), series(provenance=tuple(reversed(refs))))
    assert left == right
    assert left.loss_magnitude_fraction.value == D("0.25")
    assert set(refs) <= set(left.loss_magnitude_fraction.provenance)


def test_ineligible_series_without_market_source_remains_not_evaluated():
    result = maximum_drawdown(context(), series(series_kind="PERSONAL_ASSET_TOTAL", provenance=()))
    assert result.loss_magnitude_fraction.value is None
    assert result.loss_magnitude_fraction.not_evaluated_reason == "INELIGIBLE_SERIES"
