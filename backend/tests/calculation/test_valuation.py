from dataclasses import replace
from datetime import date

import pytest

from .helpers import ACCOUNT, CASH, DAY, FX, NAV, SOURCE, D, context


def holding(**changes):
    from pam.calculation.valuation import FundValuationInput
    values = dict(holding_revision_ref=ACCOUNT, account_as_of_date=date(2026, 1, 8),
                  settled_units=D("10"), confirmed_total_cost=D("20"), cost_currency="CNY",
                  asset_class="equity", equity_bucket="nasdaq100", official_unit_nav=D("2.50"),
                  nav_currency="CNY", nav_as_of_date=date(2026, 1, 9), nav_observation_ref=NAV,
                  nav_source_ref=SOURCE, nav_reliable=True, fx=None, in_transit=None)
    return FundValuationInput(**(values | changes))


def fx(**changes):
    from pam.calculation.valuation import FXReference
    return FXReference(**(dict(base_currency="USD", counter_currency="CNY", rate=D("7"),
                               quoted_base_units=D("1"), basis="COUNTER_PER_BASE_UNITS",
                               as_of_date=date(2026, 1, 7), observation_ref=FX, source_ref=SOURCE,
                               reliable=True) | changes))


def pending(**changes):
    from pam.calculation.valuation import InTransitInput
    return InTransitInput(**(dict(revision_ref=ACCOUNT, account_as_of_date=date(2026, 1, 8), kind="UNITS", value=D("100"),
                                 attribution="CASH", included_in_cash="YES", included_in_total_cost="NO",
                                 accounting_owner_ref=CASH) | changes))


@pytest.mark.parametrize("cost,pl,returned", [("20", "5", "0.25"), ("30", "-5", "-0.16666666666666666666666666666666666666666666666667"), ("25", "0", "0")])
def test_fund_literal_settled_valuation_pl_and_return(cost, pl, returned):
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(confirmed_total_cost=D(cost)))
    assert result.market_value.value == D("25")
    assert result.unrealized_pl.value == D(pl)
    assert result.unrealized_return.value == D(returned)
    assert result.market_value.unit == "CNY"
    assert result.unrealized_return.unit == "fraction"


@pytest.mark.parametrize("cost,reason", [(D("0"), "COST_ZERO"), (None, "COST_MISSING")])
def test_zero_or_missing_cost_never_fabricates_return(cost, reason):
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(confirmed_total_cost=cost))
    assert result.market_value.value == D("25")
    assert result.unrealized_return.value is None
    assert result.unrealized_return.not_evaluated_reason == reason


@pytest.mark.parametrize("change,reason", [
    ({"official_unit_nav": None}, "NAV_MISSING"), ({"nav_as_of_date": None}, "NAV_DATE_MISSING"),
    ({"nav_reliable": False}, "NAV_UNRELIABLE"),
    ({"nav_as_of_date": date(2026, 1, 11)}, "INPUT_AFTER_VALUATION"),
])
def test_nav_gaps_invalidate_all_dependent_metrics(change, reason):
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(**change))
    for metric in (result.market_value, result.unrealized_pl, result.unrealized_return):
        assert metric.value is None and metric.not_evaluated_reason == reason



def test_confirmed_zero_position_has_no_nav_dependency_when_scoped():
    from pam.calculation.valuation import value_fund

    item = holding(settled_units=D("0"), confirmed_total_cost=D("0"), official_unit_nav=None,
                   nav_as_of_date=None, nav_observation_ref=None, nav_source_ref=None, nav_reliable=False)
    result = value_fund(context(), item, active_nav_only=True)

    assert result.market_value.value == result.unrealized_pl.value == D("0")
    assert result.unrealized_return.not_evaluated_reason == 'COST_ZERO'
    assert result.aggregate_eligible
    from pam.calculation.allocation import ValuedPosition
    position = ValuedPosition.from_fund(result)
    assert position.reliable and position.value == D('0')
    assert item.holding_revision_ref in position.provenance
    assert value_fund(context(), item).market_value.not_evaluated_reason == 'NAV_MISSING'
    assert value_fund(context(), replace(item, in_transit=pending()), active_nav_only=True
                      ).market_value.not_evaluated_reason == 'NAV_MISSING'


def test_pending_units_are_excluded_and_settled_value_survives_ownership_conflict():
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(in_transit=pending(attribution="UNKNOWN")))
    assert result.market_value.value == D("25")
    assert not result.aggregate_eligible
    assert result.aggregate_reason == "IN_TRANSIT_UNRESOLVED"


@pytest.mark.parametrize("change,reason", [
    ({"fx": None}, "FX_MISSING"),
    ({"fx": "pair"}, "FX_PAIR_MISMATCH"), ({"fx": "unit"}, "FX_UNIT_MISMATCH"),
    ({"fx": "date"}, "FX_DATE_MISSING"), ({"fx": "unreliable"}, "FX_UNRELIABLE"),
    ({"fx": "ref"}, "FX_REFERENCE_MISSING"),
])
def test_foreign_nav_needs_explicit_valid_fx(change, reason):
    from pam.calculation.valuation import value_fund
    item = change["fx"]
    alternatives = {"pair": dict(base_currency="CNY", counter_currency="USD"),
                    "unit": dict(basis="BASE_PER_COUNTER"), "date": dict(as_of_date=None),
                    "unreliable": dict(reliable=False), "ref": dict(observation_ref=None)}
    rate = None if item is None else fx(**alternatives[item])
    result = value_fund(context(), holding(nav_currency="USD", fx=rate))
    assert result.market_value.value is None
    assert result.market_value.not_evaluated_reason == reason


def test_fx_quoted_units_and_full_date_vector_are_preserved():
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(nav_currency="USD", fx=fx(rate=D("700"), quoted_base_units=D("100"))))
    assert result.native_market_value.value == D("25")
    assert result.native_market_value.unit == "USD"
    assert result.market_value.value == D("175")
    assert result.unrealized_pl.value == D("155")
    assert result.market_value.as_of_date == date(2026, 1, 7)
    assert [(d.kind, d.as_of_date) for d in result.market_value.input_dates] == [
        ("account", date(2026, 1, 8)), ("fx", date(2026, 1, 7)), ("nav", date(2026, 1, 9))]
    assert result.fx_role == "VALUATION_REFERENCE_NOT_EXECUTABLE_RATE"


def test_cny_identity_does_not_require_or_use_fx():
    from pam.calculation.valuation import value_fund
    assert value_fund(context(), holding(fx=fx(rate=D("99")))).market_value.value == D("25")


def test_pending_cost_inclusion_does_not_mislabel_settled_pl():
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(in_transit=pending(included_in_total_cost="YES")))
    assert result.market_value.value == D("25")
    assert result.unrealized_pl.value is None
    assert result.unrealized_pl.not_evaluated_reason == "COST_BASIS_UNRESOLVED"


@pytest.mark.parametrize("changes", [{"settled_units": 10.0}, {"official_unit_nav": D("NaN")},
                                      {"confirmed_total_cost": D("-1")}, {"nav_currency": "bad"},
                                      {"settled_units": D("1e25")}, {"equity_bucket": None}])
def test_invalid_fund_inputs_are_rejected(changes):
    with pytest.raises((TypeError, ValueError)):
        holding(**changes)


def test_full_fund_result_is_deterministic_and_hash_binds_values():
    from pam.calculation.valuation import value_fund
    assert value_fund(context(), holding()) == value_fund(context(), holding())
    assert value_fund(context(), holding()).market_value.input_hash != value_fund(context(), holding(settled_units=D("11"))).market_value.input_hash


def test_extreme_but_valid_inputs_degrade_return_overflow_to_stable_null():
    from pam.calculation.valuation import value_fund
    result = value_fund(context(), holding(settled_units=D("1e24"), official_unit_nav=D("1e24"),
                        confirmed_total_cost=D("1e-24"), nav_currency="USD",
                        fx=fx(rate=D("1e24"), quoted_base_units=D("1e-24"))))
    assert result.market_value.value == D("1e96")
    assert result.unrealized_return.value is None
    assert result.unrealized_return.not_evaluated_reason == "NUMERIC_RANGE"
