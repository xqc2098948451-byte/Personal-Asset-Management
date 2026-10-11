from dataclasses import replace
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, localcontext, ROUND_DOWN, InvalidOperation
import json

import pytest

from .helpers import ACCOUNT, CASH, DAY, FX, NAV, STRATEGY, D, context, ref


def test_canonical_context_semantic_sets_and_sha256():
    left = context()
    right = context(account_revision_refs=(CASH, ACCOUNT, ACCOUNT), market_observation_refs=(FX, NAV, ref("nav_series", 7)))
    assert left.canonical_manifest == right.canonical_manifest
    assert left.input_hash == right.input_hash
    assert len(left.input_hash) == 64
    assert json.loads(left.canonical_manifest)["valuation_date"] == "2026-01-10"


@pytest.mark.parametrize("change", [
    {"strategy_version_ref": ref("strategy_version", 8)},
    {"account_revision_refs": (CASH,)}, {"market_observation_refs": (NAV,)},
    {"valuation_date": date(2026, 1, 11)}, {"calculator_version": "wu-008.v2"},
    {"calculator_name": "other_calculator"},
    {"valuation_at": datetime(2026, 1, 10, tzinfo=timezone.utc)},
])
def test_context_hash_binds_each_authority(change):
    assert context().input_hash != context(**change).input_hash


def test_context_requires_typed_refs_dates_and_explicit_utc():
    with pytest.raises((TypeError, ValueError)):
        context(strategy_version_ref=ACCOUNT)
    with pytest.raises((TypeError, ValueError)):
        context(account_revision_refs=(NAV,))
    for at in (datetime(2026, 1, 10), datetime(2026, 1, 10, tzinfo=timezone(timedelta(hours=8)))):
        with pytest.raises((TypeError, ValueError)):
            context(valuation_at=at)
    with pytest.raises((TypeError, ValueError)):
        context(valuation_date=datetime(2026, 1, 10))


@pytest.mark.parametrize("bad", [1.0, D("NaN"), D("Infinity"), D("-Infinity"), D("1e10000"), D("1e-10000"), D("12345678901234567890123456789")])
def test_decimal_input_contract_rejects_untrusted_numbers(bad):
    from pam.calculation.context import require_decimal
    with pytest.raises((TypeError, ValueError)):
        require_decimal(bad)


def test_canonical_values_ignore_decimal_scale_but_preserve_types_and_sequence_order():
    from pam.calculation.context import canonical_json
    assert canonical_json({"rate": D("1.00")}) == canonical_json({"rate": D("1")})
    assert canonical_json({"rate": D("-0.00")}) == canonical_json({"rate": D("0")})
    assert canonical_json(D("1")) != canonical_json("1")
    assert canonical_json((1, 2)) != canonical_json((2, 1))
    assert canonical_json({"b": 2, "a": 1}) == canonical_json({"a": 1, "b": 2})


def test_canonical_limits_prevent_recursive_or_excessive_payloads():
    from pam.calculation.context import canonical_json
    nested = []
    nested.append(nested)
    for value in (nested, [0] * 10001, {"bad": 0.1}, "x" * 4097):
        with pytest.raises((TypeError, ValueError)):
            canonical_json(value)
    with pytest.raises(ValueError):
        context(account_revision_refs=(ACCOUNT,) * 1025)


def test_metrics_keep_null_reason_dates_context_and_bind_actual_values():
    from pam.calculation.context import InputDate, make_metric, EvaluationState, Reason
    dates = (InputDate("account", ACCOUNT, date(2026, 1, 8)), InputDate("nav", NAV, DAY))
    metric = make_metric(context(), D("25"), "CNY", dates, (ACCOUNT, NAV), inputs={"units": D("10")})
    assert metric.as_of_date == date(2026, 1, 8)
    assert metric.input_dates == dates
    assert metric.context.strategy_version_ref == STRATEGY
    assert metric.state == EvaluationState.EVALUATED
    assert metric.not_evaluated_reason is None
    other = make_metric(context(), D("25"), "CNY", dates, (ACCOUNT, NAV), inputs={"units": D("11")})
    assert metric.input_hash != other.input_hash
    unknown = make_metric(context(), None, "CNY", (), (), reason=Reason.NAV_MISSING, inputs={})
    assert unknown.value is None and unknown.state == EvaluationState.NOT_EVALUATED
    assert unknown.not_evaluated_reason == Reason.NAV_MISSING
    with pytest.raises(ValueError):
        make_metric(context(), None, "CNY", (), (), inputs={})


def test_dates_and_provenance_must_belong_to_context():
    from pam.calculation.context import InputDate, make_metric
    with pytest.raises(ValueError):
        make_metric(context(), D("1"), "CNY", (InputDate("nav", ref("nav_observation", 99), DAY),), (), inputs={})


def test_precision_and_cny_rounding_do_not_inherit_decimal_global_state():
    from pam.calculation.context import arithmetic, display_cny
    with localcontext() as ambient:
        ambient.prec = 2
        ambient.rounding = ROUND_DOWN
        ambient.traps[InvalidOperation] = False
        with arithmetic():
            result = D("100") / D("3")
        assert str(result) == "33.333333333333333333333333333333333333333333333333"
        assert display_cny(D("10.005")) == D("10.01")
    assert display_cny(D("-10.005")) == D("-10.01")


def test_decimal_default_context_traps_and_large_cny_display_are_independent():
    from decimal import DefaultContext, Inexact
    from pam.calculation.goals import project_assets
    from pam.calculation.context import display_cny
    old = DefaultContext.traps[Inexact]
    try:
        baseline = project_assets(D("100"), D("0.05"), D("10"), D("1.5"))
        DefaultContext.traps[Inexact] = True
        assert project_assets(D("100"), D("0.05"), D("10"), D("1.5")) == baseline
        assert display_cny(D("1e60")) == D("1e60")
    finally:
        DefaultContext.traps[Inexact] = old


def test_context_and_metric_reject_contradictory_versions_or_fact_dates():
    from pam.calculation.context import InputDate, make_metric
    with pytest.raises(ValueError):
        context(account_revision_refs=(ACCOUNT, replace(ACCOUNT, version=2)))
    with pytest.raises(ValueError):
        make_metric(context(), D("1"), "CNY", (InputDate("account", ACCOUNT, DAY),
                    InputDate("account", ACCOUNT, date(2026, 1, 9))), (), inputs={})


def test_metric_constructor_enforces_typed_state_reason_and_conservative_summary():
    from pam.calculation.context import InputDate, make_metric
    metric = make_metric(context(), D("1"), "CNY", (InputDate("account", ACCOUNT, DAY),), (), inputs={})
    for changes in ({"state": "GREEN"}, {"not_evaluated_reason": "COST_ZERO"}, {"as_of_date": date(2020, 1, 1)}):
        with pytest.raises((TypeError, ValueError)):
            replace(metric, **changes)
