"""Reject untyped/ambiguous strategies; preserve exact configuration semantics."""

from copy import deepcopy
from decimal import Decimal, localcontext

import pytest

from tests.strategy_fixtures import candidate


def normalize(value):
    from pam.strategy.schema import normalize_candidate
    return normalize_candidate(value)


def configured_candidate():
    from pam.strategy.schema import GROUP_SWITCHES
    value = candidate()
    value['schema_version'] = 3
    value['parameters'].update({key: {'type': 'boolean', 'unit': 'boolean', 'value': True} for key in GROUP_SWITCHES})
    for group, weights in [('curve', {'CYCC000': '.5', 'CYCC021': '.2', 'CYCC023': '.1', 'CYCC024': '.1', 'CYCC84A': '.1'}), ('tenor', {'3': '.1', '6': '.15', '12': '.25', '24': '.25', '36': '.15', '60': '.05', '84': '.03', '120': '.02'})]:
        value['parameters'].update({f'bond.benchmark.{group}.{key}': {'type':'decimal', 'unit':'fraction', 'value': str(Decimal(weight))} for key, weight in weights.items()})
    return value


def test_v3_duration_explicit_target_with_limits_and_frozen_weight_groups():
    value = configured_candidate()
    for part, number in [('target', '2.2'), ('lower', '1'), ('upper', '3')]:
        value['parameters'][f'bond.duration.{part}']['value'] = number
    assert normalize(value)['parameters']['bond.duration.target']['value'] == '2.2'
    value['parameters']['bond.duration.target']['value'] = '3.1'
    with pytest.raises(ValueError, match='target'):
        normalize(value)


def test_v3_weights_must_balance_without_normalization_and_old_hash_unchanged():
    from pam.strategy.schema import content_hash
    old = normalize(candidate()); before = content_hash(old)
    value = configured_candidate()
    assert normalize(value)['schema_version'] == 3
    value['parameters']['bond.benchmark.curve.CYCC000']['value'] = '0.51'
    with pytest.raises(ValueError, match='weight'):
        normalize(value)
    assert content_hash(normalize(candidate())) == before


def test_v2_group_switches_are_closed_and_versioned_without_changing_v1_hash():
    from pam.strategy.schema import GROUP_SWITCHES, content_hash, change_summary
    old = normalize(candidate())
    assert old['schema_version'] == 1
    upgraded = candidate()
    upgraded['schema_version'] = 2
    upgraded['parameters'].update({key: {'type': 'boolean', 'unit': 'boolean', 'value': True}
                                    for key in GROUP_SWITCHES})
    new = normalize(upgraded)
    assert new['schema_version'] == 2
    assert content_hash(new) != content_hash(old)
    upgraded['parameters']['settings.equity.enabled']['value'] = False
    disabled = normalize(upgraded)
    assert change_summary(new, disabled)['changes'] == [{
        'path': 'settings.equity.enabled', 'old': True, 'new': False,
        'type': 'boolean', 'unit': 'boolean'}]
    del upgraded['parameters']['settings.bond.enabled']
    with pytest.raises(ValueError):
        normalize(upgraded)


def test_complete_candidate_normalizes_equivalent_decimals_and_order():
    from pam.strategy.schema import content_hash
    first = normalize(candidate())
    second = candidate()
    second["parameters"] = dict(reversed(list(second["parameters"].items())))
    second["parameters"]["allocation.equity.lower"]["value"] = Decimal("0.550000")
    assert normalize(second) == first
    assert first["parameters"]["allocation.equity.lower"] == {
        "value": "0.55", "type": "decimal", "unit": "fraction"}
    assert len(content_hash(first)) == 64
    assert content_hash(first) == content_hash(normalize(second))


@pytest.mark.parametrize("key", ["unknown", "dca.plan", "qdii.purchase_status", "qdii.purchase_limit"])
def test_unknown_and_account_fact_keys_rejected(key):
    value = candidate()
    value["parameters"][key] = {"value": None, "type": "decimal", "unit": "fraction"}
    with pytest.raises(ValueError):
        normalize(value)


def test_complete_configuration_and_exact_type_unit_required():
    for mutation in ("missing", "unit", "type", "extra", "schema"):
        value = candidate()
        field = value["parameters"]["allocation.equity.lower"]
        if mutation == "missing":
            del value["parameters"]["allocation.equity.lower"]
        elif mutation in ("unit", "type"):
            field[mutation] = "percent"
        elif mutation == "extra":
            field["secret"] = "not accepted"
        else:
            value["schema_version"] = True
        with pytest.raises(ValueError):
            normalize(value)


@pytest.mark.parametrize("number", [-1, "1.000001", "0.5500001", 0.55, True, "NaN", "Infinity", "-Infinity"])
def test_invalid_numeric_value_rejected(number):
    value = candidate()
    value["parameters"]["allocation.equity.lower"]["value"] = number
    with pytest.raises((ValueError, TypeError)):
        normalize(value)


@pytest.mark.parametrize("number", ["1e99999999999999999999999999", "1e-99999999999999999999999999", "0e99999999999999999999999999"])
@pytest.mark.parametrize("scope", ["parameter", "goal"])
def test_decimal_parser_exponent_overflow_is_a_schema_error(number, scope):
    value = candidate()
    if scope == "parameter":
        value["parameters"]["allocation.equity.lower"]["value"] = number
    else:
        value["goal"]["target_assets"] = number
    with pytest.raises(ValueError):
        normalize(value)


@pytest.mark.parametrize("group,bucket,side,value", [
    ("allocation", "equity", "lower", "0.66"),
    ("allocation", "equity", "lower", "0.65"),
    ("allocation", "equity", "upper", "0.55"),
    ("equity", "sp500", "lower", "0.45"),
    ("equity", "sp500", "upper", "0.35"),
])
def test_infeasible_interval_groups_rejected(group, bucket, side, value):
    config = candidate()
    config["parameters"][f"{group}.{bucket}.{side}"]["value"] = value
    if value == "0.65":
        config["parameters"]["allocation.gold.lower"]["value"] = "0.20"
        config["parameters"]["allocation.investment_cash.lower"]["value"] = "0.10"
    elif value == "0.55":
        config["parameters"]["allocation.bond.upper"]["value"] = "0.15"
        config["parameters"]["allocation.gold.upper"]["value"] = "0.10"
        config["parameters"]["allocation.investment_cash.upper"]["value"] = "0.10"
    elif value == "0.45":
        config["parameters"]["equity.nasdaq100.lower"]["value"] = "0.50"
        config["parameters"]["equity.china_low_vol_dividend.lower"]["value"] = "0.20"
    else:
        config["parameters"]["equity.nasdaq100.upper"]["value"] = "0.45"
        config["parameters"]["equity.china_low_vol_dividend.upper"]["value"] = "0.10"
    with pytest.raises(ValueError):
        normalize(config)


def test_inclusive_zero_one_and_exact_feasibility_without_decimal_context_rounding():
    value = candidate()
    for group, names in (("allocation", ("equity", "bond", "gold", "investment_cash")),
                         ("equity", ("sp500", "nasdaq100", "china_low_vol_dividend"))):
        for name in names:
            value["parameters"][f"{group}.{name}.lower"]["value"] = "0"
            value["parameters"][f"{group}.{name}.upper"]["value"] = "1"
    with localcontext() as context:
        context.prec = 2
        assert normalize(value)["parameters"]["allocation.equity.upper"]["value"] == "1"


def test_null_tolerance_differs_from_zero_and_changes_hash():
    from pam.strategy.schema import content_hash, change_summary
    old = normalize(candidate())
    changed = candidate()
    changed["parameters"]["allocation.equity.lower_tolerance"]["value"] = "0"
    new = normalize(changed)
    assert content_hash(old) != content_hash(new)
    assert change_summary(old, new) == {"kind": "USER_CHANGE", "changes": [{
        "path": "allocation.equity.lower_tolerance", "old": None, "new": "0",
        "type": "decimal", "unit": "fraction"}]}


def test_duration_and_negative_fixed_ytm_use_explicit_units():
    value = candidate()
    p = value["parameters"]
    p["bond.duration.target"]["value"] = "5.25"
    p["bond.duration.lower_tolerance"]["value"] = "0"
    p["bond.ytm.mode"]["value"] = "FIXED_RANGE"
    p["bond.ytm.lower"]["value"] = "-0.025"
    p["bond.ytm.upper"]["value"] = "0.01"
    assert normalize(value)["parameters"]["bond.ytm.lower"]["value"] == "-0.025"
    p["bond.duration.target"]["unit"] = "fraction"
    with pytest.raises(ValueError):
        normalize(value)


@pytest.mark.parametrize("mutation", ["unknown_mode", "fixed_missing", "disabled_target", "duration_half_interval", "duration_negative", "negative_tolerance", "qdii_days", "month_duplicate", "month_outside", "schedule_mismatch"])
def test_cross_field_controls_reject_invalid_combinations(mutation):
    value = candidate()
    p = value["parameters"]
    edits = {
        "unknown_mode": {"bond.ytm.mode": "GUESS"},
        "fixed_missing": {"bond.ytm.mode": "FIXED_RANGE"},
        "disabled_target": {"bond.ytm.mode": "DISABLED", "bond.ytm.lower": "0.01"},
        "duration_half_interval": {"bond.duration.lower": "2"},
        "duration_negative": {"bond.duration.target": "-1"},
        "negative_tolerance": {"allocation.gold.upper_tolerance": "-0.001"},
        "qdii_days": {"freshness.qdii_nav.max_age": 1},
        "month_duplicate": {"rebalance.months": [4, 4]},
        "month_outside": {"rebalance.months": [4, 13]},
        "schedule_mismatch": {"rebalance.months": [4, 9]},
    }[mutation]
    for key, number in edits.items():
        p[key]["value"] = number
    with pytest.raises(ValueError):
        normalize(value)


def test_market_median_can_remain_partially_unconfigured_then_hold_comparable_sample_config():
    value = candidate()
    p = value["parameters"]
    p["bond.ytm.mode"]["value"] = "MARKET_MEDIAN"
    assert normalize(value)["parameters"]["bond.ytm.reference.minimum_sample_size"]["value"] is None
    for key, number in {"currency": "CNY", "bond_types": ["CHINA_DEVELOPMENT_BANK", "GOVERNMENT"],
                        "maturity_lower": "2", "maturity_upper": "6", "minimum_sample_size": 5}.items():
        p[f"bond.ytm.reference.{key}"]["value"] = number
    assert normalize(value)["parameters"]["bond.ytm.reference.bond_types"]["value"] == ["CHINA_DEVELOPMENT_BANK", "GOVERNMENT"]


def test_goal_allows_disabled_null_and_age_reference_without_birthday():
    value = candidate()
    goal = normalize(value)["goal"]
    assert goal["enabled"] is False
    assert all(goal[key] is None for key in goal if key not in {"enabled", "currency"})
    value["goal"].update(enabled=True, target_age=50, age_reference_age=31,
                         age_reference_date="2026-10-01", target_assets="1234567.89",
                         monthly_living_expense="5200.50", planning_return="0.04", annual_contribution="12000")
    assert normalize(value)["goal"]["target_assets"] == "1234567.89"


@pytest.mark.parametrize("field,number", [("target_assets", "0"), ("target_assets", "-1"),
    ("target_assets", "1.001"), ("target_assets", 1.5), ("planning_return", "-1"),
    ("planning_return", "NaN"), ("annual_contribution", "-0.01"),
    ("monthly_living_expense", "-1"), ("target_age", True), ("target_date", "2026-02-30")])
def test_invalid_goal_values_rejected(field, number):
    value = candidate()
    value["goal"][field] = number
    with pytest.raises((ValueError, TypeError)):
        normalize(value)


def test_goal_semantic_change_is_in_summary_and_hash():
    from pam.strategy.schema import change_summary, content_hash
    old = normalize(candidate())
    new = deepcopy(old)
    new["goal"]["planning_return"] = "-0.01"
    new = normalize(new)
    assert content_hash(new) != content_hash(old)
    assert change_summary(old, new)["changes"] == [{"path": "goal.planning_return", "old": None,
        "new": "-0.01", "type": "decimal", "unit": "fraction"}]
