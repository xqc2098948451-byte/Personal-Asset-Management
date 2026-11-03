from dataclasses import replace
from datetime import date
from decimal import localcontext

import pytest

from .helpers import ACCOUNT, CASH, DAY, FX, NAV, SERIES, SOURCE, D, STRATEGY, context, ref
from .test_valuation import holding, pending


def vector(values=("60", "20", "10", "5", "5", "5"), *, include_emergency=False, transit=(), complete=True, intended="nasdaq100"):
    from pam.calculation.allocation import AllocationInput, AllocationStrategy, ValuedPosition
    from pam.calculation.context import InputDate
    categories = (("equity", "nasdaq100", None), ("bond", None, None), ("gold", None, None),
                  ("cash", None, "EMERGENCY"), ("cash", None, "INVESTMENT"), ("cash", None, "PENDING_ALLOCATION"))
    accounts, markets, positions = [], [], []
    for n, (value, (kind, bucket, cash_kind)) in enumerate(zip(values, categories), 10):
        identity = ref("cash_position_revision" if kind == "cash" else "holding_revision", n)
        accounts.append(identity)
        dates, sources = (InputDate("account", identity, DAY),), ()
        if kind != "cash":
            market = ref("bond_quote_observation" if kind == "bond" else "nav_observation", n + 100)
            markets.append(market)
            dates += (InputDate("market", market, DAY),)
            sources = (market, SOURCE)
        positions.append(ValuedPosition(identity, kind, None if value is None else D(value), "CNY",
                                       dates, sources, True,
                                       bucket, cash_kind, intended if cash_kind == "PENDING_ALLOCATION" else None))
    ctx = context(account_revision_refs=(ACCOUNT, CASH, *accounts), market_observation_refs=(NAV, FX, SERIES, *markets))
    return ctx, AllocationInput(AllocationStrategy(STRATEGY, include_emergency), tuple(positions), transit, complete)


def test_allocation_literal_hand_vector_keeps_pending_cash_and_emergency_personal():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    result = calculate_allocation(ctx, inputs)
    assert result.personal_total.value == D("105")
    assert result.strategic_base.value == D("100")
    assert result.equity.value == D("60")
    assert [m.value for _, m in result.top_level_weights] == [D("0.60"), D("0.20"), D("0.10"), D("0.10")]
    assert result.active_cash.value == D("5") and result.pending_cash.value == D("5")
    assert result.intended_attributions == ((ref("cash_position_revision", 15), "nasdaq100"),)
    assert result.coverage_complete


def test_monthly_fixed_expense_is_not_an_asset_or_strategic_cash():
    from pam.calculation.allocation import ValuedPosition, calculate_allocation
    from pam.calculation.context import InputDate

    ctx, inputs = vector()
    identity = ref("cash_position_revision", 90)
    ctx = replace(ctx, account_revision_refs=(*ctx.account_revision_refs, identity))
    expense = ValuedPosition(identity, "cash", D("7"), "CNY",
                             (InputDate("account", identity, DAY),), (identity,), True,
                             None, "FIXED_EXPENSE", None)
    result = calculate_allocation(ctx, replace(inputs, positions=(*inputs.positions, expense)))
    assert result.personal_total.value == D("105")
    assert result.strategic_base.value == D("100")
    assert result.monthly_fixed_expense.value == D("7")
    assert result.cash_total.value == D("15")
    assert dict(result.top_level_weights)["cash"].value == D("0.10")


def test_unavailable_monthly_fixed_expense_does_not_hide_known_assets():
    from pam.calculation.allocation import ValuedPosition, calculate_allocation
    from pam.calculation.context import InputDate, Reason

    ctx, inputs = vector()
    identity = ref("cash_position_revision", 91)
    ctx = replace(ctx, account_revision_refs=(*ctx.account_revision_refs, identity))
    expense = ValuedPosition(identity, "cash", None, "CNY",
                             (InputDate("account", identity, DAY),), (identity,), False,
                             None, "FIXED_EXPENSE", None, Reason.INPUT_MISSING)
    result = calculate_allocation(ctx, replace(inputs, positions=(*inputs.positions, expense)))
    assert result.monthly_fixed_expense.value is None
    assert result.personal_total.value == D("105")
    assert result.cash_total.value == D("15")


@pytest.mark.parametrize("intended", ["nasdaq100", "bond", "gold", None])
def test_pending_intent_never_virtualizes_actual_exposure(intended):
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector(intended=intended)
    result = calculate_allocation(ctx, inputs)
    assert (result.equity.value, result.bond.value, result.gold.value) == (D("60"), D("20"), D("10"))
    assert dict(result.top_level_weights)["cash"].value == D("0.10")


def test_explicit_emergency_inclusion_uses_consistent_cash_numerator():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector(include_emergency=True)
    result = calculate_allocation(ctx, inputs)
    assert result.strategic_base.value == D("105")
    assert dict(result.top_level_weights)["cash"].value == D("0.14285714285714285714285714285714285714285714285714")
    with localcontext() as local:
        local.prec = 50
        assert sum(m.value for _, m in result.top_level_weights) == D("1")


def test_repeating_weights_sum_exactly_one_and_document_numeric_residual():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector(("1", "1", "1", "0", "0", "0"))
    result = calculate_allocation(ctx, inputs)
    with localcontext() as local:
        local.prec = 50
        assert sum(m.value for _, m in result.top_level_weights) == D("1")
    assert dict(result.top_level_weights)["cash"].value == D("0")


def test_zero_strategic_and_equity_denominators_are_null():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector(("0", "0", "0", "5", "0", "0"))
    result = calculate_allocation(ctx, inputs)
    assert result.personal_total.value == D("5")
    for _, metric in result.top_level_weights:
        assert metric.value is None and metric.not_evaluated_reason == "ZERO_STRATEGIC_BASE"
    for _, metric in result.equity_bucket_weights:
        assert metric.value is None and metric.not_evaluated_reason == "ZERO_EQUITY_BASE"


def test_equity_bucket_denominator_is_actual_equity():
    from pam.calculation.allocation import calculate_allocation, ValuedPosition
    from pam.calculation.context import InputDate
    ctx, inputs = vector()
    extra = ref("holding_revision", 50)
    ctx = replace(ctx, account_revision_refs=(*ctx.account_revision_refs, extra))
    position = ValuedPosition(extra, "equity", D("40"), "CNY", (InputDate("account", extra, DAY), InputDate("nav", NAV, DAY)), (SOURCE,), True, "sp500", None, None)
    result = calculate_allocation(ctx, replace(inputs, positions=(*inputs.positions, position)))
    assert [m.value for _, m in result.equity_bucket_weights] == [D("0.4"), D("0.6"), D("0")]


@pytest.mark.parametrize("changes,reason", [
    ({"attribution": "UNKNOWN"}, "IN_TRANSIT_UNRESOLVED"),
    ({"attribution": "CONFLICT"}, "IN_TRANSIT_UNRESOLVED"),
    ({"included_in_cash": "UNKNOWN"}, "IN_TRANSIT_UNRESOLVED"),
    ({"included_in_total_cost": "UNKNOWN"}, "IN_TRANSIT_UNRESOLVED"),
    ({"accounting_owner_ref": None}, "IN_TRANSIT_OWNER_MISSING"),
    ({"included_in_total_cost": "YES"}, "IN_TRANSIT_OWNER_CONFLICT"),
    ({"included_in_cash": "NO"}, "IN_TRANSIT_NOT_REPRESENTED"),
    ({"attribution": "HOLDING", "included_in_cash": "NO", "accounting_owner_ref": ACCOUNT}, "IN_TRANSIT_NOT_REPRESENTED"),
])
def test_unresolved_transit_blocks_all_aggregate_denominators(changes, reason):
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    transit = pending(accounting_owner_ref=ref("cash_position_revision", 15), **changes) if "accounting_owner_ref" not in changes else pending(**changes)
    result = calculate_allocation(ctx, replace(inputs, in_transit=(transit,)))
    for metric in (result.personal_total, result.strategic_base, *(m for _, m in result.top_level_weights)):
        assert metric.value is None and metric.not_evaluated_reason == reason
    assert not result.coverage_complete


def test_cash_owned_pending_is_not_added_again_and_unrepresented_owner_is_ne():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    owner = ref("cash_position_revision", 15)
    item = pending(kind="AMOUNT", value=D("5"), accounting_owner_ref=owner)
    assert calculate_allocation(ctx, replace(inputs, in_transit=(item,))).personal_total.value == D("105")
    assert calculate_allocation(ctx, replace(inputs, in_transit=(pending(),))).personal_total.not_evaluated_reason == "IN_TRANSIT_NOT_REPRESENTED"
    result = calculate_allocation(ctx, replace(inputs, in_transit=(replace(item, value=D("6")),)))
    assert result.personal_total.not_evaluated_reason == "IN_TRANSIT_OWNER_CONFLICT"


@pytest.mark.parametrize("mode,reason", [("missing", "INPUT_MISSING"), ("incomplete", "HISTORY_INCOMPLETE"),
                                         ("unit", "UNIT_MISMATCH"), ("unreliable", "INPUT_UNRELIABLE"),
                                         ("duplicate", "DUPLICATE_COMPONENT")])
def test_partial_inputs_never_renormalize_to_a_complete_total(mode, reason):
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    if mode == "incomplete":
        inputs = replace(inputs, complete=False)
    elif mode == "duplicate":
        inputs = replace(inputs, positions=(*inputs.positions, inputs.positions[0]))
    else:
        change = {"missing": dict(value=None), "unit": dict(unit="USD"), "unreliable": dict(reliable=False)}[mode]
        inputs = replace(inputs, positions=(replace(inputs.positions[0], **change), *inputs.positions[1:]))
    result = calculate_allocation(ctx, inputs)
    assert result.personal_total.value is None and result.personal_total.not_evaluated_reason == reason
    assert result.strategic_base.value is None


def test_fund_adapter_carries_unresolved_pending_into_allocation():
    from pam.calculation.allocation import calculate_allocation, ValuedPosition
    from pam.calculation.valuation import value_fund
    ctx, inputs = vector()
    fund = value_fund(ctx, holding(in_transit=pending(attribution="UNKNOWN")))
    adapted = ValuedPosition.from_fund(fund)
    result = calculate_allocation(ctx, replace(inputs, positions=(adapted, *inputs.positions[1:])))
    assert result.personal_total.not_evaluated_reason == "IN_TRANSIT_UNRESOLVED"
    assert fund.market_value.value == D("25")


@pytest.mark.parametrize("current,lower,upper,want", [("0.3", "0.2", "0.4", "0"), ("0.1", "0.2", "0.4", "0.1"),
                                                      ("0.6", "0.2", "0.4", "0.2"), ("0.4", "0.2", "0.4", "0")])
def test_target_distance_is_numeric_fraction_only(current, lower, upper, want):
    from pam.calculation.allocation import distance_to_interval
    assert distance_to_interval(D(current), D(lower), D(upper)) == D(want)


def test_allocation_context_strategy_and_bucket_contracts_reject_ambiguity():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    with pytest.raises(ValueError):
        calculate_allocation(ctx, replace(inputs, strategy=replace(inputs.strategy, strategy_version_ref=ref("strategy_version", 99))))
    with pytest.raises(ValueError):
        replace(next(p for p in inputs.positions if p.asset_class == "equity"), equity_bucket=None)
    with pytest.raises(TypeError):
        replace(inputs.positions[0], value=1.0)


def test_allocation_permutation_has_same_results_and_metric_hash():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector()
    left = calculate_allocation(ctx, inputs)
    right = calculate_allocation(ctx, replace(inputs, positions=tuple(reversed(inputs.positions))))
    assert left == right


def test_cash_kind_matches_existing_confirmed_account_contract():
    ctx, inputs = vector()
    pending_position = next(p for p in inputs.positions if p.intended_asset is not None)
    assert replace(pending_position, cash_kind="PENDING_ALLOCATION").cash_kind == "PENDING_ALLOCATION"
    with pytest.raises(ValueError):
        replace(pending_position, cash_kind="PENDING")


def test_input_date_and_provenance_permutations_do_not_change_allocation_hash():
    from pam.calculation.allocation import calculate_allocation
    from pam.calculation.context import InputDate
    from .helpers import SOURCE
    ctx, inputs = vector()
    equity = next(p for p in inputs.positions if p.asset_class == "equity")
    dated = replace(equity, input_dates=(*equity.input_dates, InputDate("nav", NAV, DAY)), provenance=(NAV, SOURCE))
    first = replace(inputs, positions=tuple(dated if p == equity else p for p in inputs.positions))
    reversed_input = replace(dated, input_dates=tuple(reversed(dated.input_dates)), provenance=tuple(reversed(dated.provenance)))
    second = replace(inputs, positions=tuple(reversed_input if p == dated else p for p in first.positions))
    assert calculate_allocation(ctx, first).personal_total.input_hash == calculate_allocation(ctx, second).personal_total.input_hash


def test_reliable_valued_position_requires_own_account_and_market_provenance():
    from pam.calculation.context import InputDate
    ctx, inputs = vector()
    equity = next(p for p in inputs.positions if p.asset_class == "equity")
    with pytest.raises(ValueError):
        replace(equity, input_dates=(InputDate("nav", NAV, DAY),))
    with pytest.raises(ValueError):
        replace(equity, input_dates=(InputDate("account", equity.revision_ref, DAY),))


def test_reliable_position_cannot_carry_unavailable_reason_and_large_total_is_ne():
    from pam.calculation.allocation import calculate_allocation
    from pam.calculation.context import Reason
    ctx, inputs = vector(("9e100",) * 6)
    with pytest.raises(ValueError):
        replace(inputs.positions[0], unavailable_reason=Reason.NAV_MISSING)
    result = calculate_allocation(ctx, inputs)
    assert result.personal_total.value is None
    assert result.personal_total.not_evaluated_reason == "NUMERIC_RANGE"


def test_maximum_account_reference_count_is_supported_without_duplicate_counting():
    from pam.calculation.allocation import AllocationInput, AllocationStrategy, ValuedPosition, calculate_allocation
    from pam.calculation.context import InputDate
    revisions = tuple(ref("cash_position_revision", n) for n in range(1000, 2024))
    ctx = context(account_revision_refs=revisions, market_observation_refs=())
    positions = tuple(ValuedPosition(r, "cash", D("1"), "CNY", (InputDate("account", r, DAY),), (), True, None, "INVESTMENT", None) for r in revisions)
    inputs = AllocationInput(AllocationStrategy(STRATEGY, False), positions, (), True)
    assert calculate_allocation(ctx, inputs).personal_total.value == D("1024")


def test_extreme_weights_underflow_is_ne_without_fabricating_zero_exposure():
    from pam.calculation.allocation import calculate_allocation
    ctx, inputs = vector(("1e-100", "1e100", "0", "0", "0", "0"))
    result = calculate_allocation(ctx, inputs)
    assert result.personal_total.value == D("1e100")
    for _, metric in result.top_level_weights:
        assert metric.value is None and metric.not_evaluated_reason == "NUMERIC_RANGE"
