"""Versioned closed strategy schemas; canonical exact values, never runtime defaults."""

from dataclasses import dataclass
from datetime import date
from decimal import DecimalException
import hashlib
import json
import re
from types import MappingProxyType

from pam.core.values import DecimalValue, ValueUnit, require_identifier

SCHEMA_VERSION = 3
BENCHMARK_CURVES = ('CYCC000', 'CYCC021', 'CYCC023', 'CYCC024', 'CYCC84A')
BENCHMARK_TENORS = (3, 6, 12, 24, 36, 60, 84, 120)
GROUP_SWITCHES = (
    'settings.allocation.enabled', 'settings.equity.enabled',
    'settings.bond.enabled', 'settings.cash.enabled', 'settings.rebalance.enabled',
)
FRACTION_SCALE = YEARS_SCALE = 6
MONEY_UNIT = ValueUnit.currency("CNY", minor_unit_scale=2)
TOP_LEVEL = ("equity", "bond", "gold", "investment_cash")
EQUITY_BUCKETS = ("sp500", "nasdaq100", "china_low_vol_dividend")
BOND_TYPES = ("GOVERNMENT", "LOCAL_GOVERNMENT", "CHINA_DEVELOPMENT_BANK",
              "AGRICULTURAL_DEVELOPMENT_BANK", "EXPORT_IMPORT_BANK")
FRESHNESS_SCOPES = ("equity_market", "gold_market", "abc_quote", "manual_holdings", "cash", "qdii_nav")


@dataclass(frozen=True)
class ParameterSpec:
    type: str
    unit: str
    nullable: bool = True
    scale: int | None = None
    minimum: int | None = None  # scaled integer for decimals
    maximum: int | None = None
    choices: tuple = ()


def _registry():
    result = {}
    fraction = ParameterSpec("decimal", "fraction", scale=FRACTION_SCALE, minimum=0, maximum=10**6)
    years = ParameterSpec("decimal", "years", scale=YEARS_SCALE, minimum=0)
    for group, buckets in (("allocation", TOP_LEVEL), ("equity", EQUITY_BUCKETS)):
        for bucket in buckets:
            for side in ("lower", "upper"):
                result[f"{group}.{bucket}.{side}"] = ParameterSpec(
                    "decimal", "fraction", nullable=False, scale=FRACTION_SCALE, minimum=0, maximum=10**6)
                result[f"{group}.{bucket}.{side}_tolerance"] = fraction
    for part in ("target", "lower", "upper", "lower_tolerance", "upper_tolerance"):
        result[f"bond.duration.{part}"] = years
    result["bond.ytm.mode"] = ParameterSpec("enum", "mode", choices=(
        "MARKET_MEDIAN", "FIXED_RANGE", "DISABLED", "WEIGHTED_BENCHMARK"))
    for part in ("lower", "upper", "lower_tolerance", "upper_tolerance"):
        result[f"bond.ytm.{part}"] = (fraction if part.endswith("tolerance") else
            ParameterSpec("decimal", "fraction", scale=FRACTION_SCALE))
    result["bond.ytm.reference.currency"] = ParameterSpec("currency", "currency_code")
    result["bond.ytm.reference.bond_types"] = ParameterSpec("enum_list", "bond_type", choices=BOND_TYPES)
    result["bond.ytm.reference.maturity_lower"] = years
    result["bond.ytm.reference.maturity_upper"] = years
    result["bond.ytm.reference.minimum_sample_size"] = ParameterSpec("integer", "count", minimum=1, maximum=100000)
    result["cash.emergency.include_in_strategic_denominator"] = ParameterSpec("boolean", "boolean", nullable=False)
    for scope in FRESHNESS_SCOPES:
        choices = (("DISCLOSURE_CADENCE",) if scope == "qdii_nav" else
                   ("CALENDAR_DAYS",) if scope in {"manual_holdings", "cash"} else
                   ("TRADING_DAYS", "CALENDAR_DAYS"))
        result[f"freshness.{scope}.basis"] = ParameterSpec("enum", "freshness_basis", nullable=False, choices=choices)
        result[f"freshness.{scope}.max_age"] = ParameterSpec("integer", "days", minimum=0, maximum=36500)
        result[f"freshness.{scope}.calendar"] = ParameterSpec("identifier", "calendar_id")
    result["freshness.qdii_nav.disclosure_reference"] = ParameterSpec("identifier", "disclosure_rule_id")
    result["rebalance.interval_months"] = ParameterSpec("integer", "months", nullable=False, minimum=1, maximum=12)
    result["rebalance.months"] = ParameterSpec("integer_list", "month_of_year", nullable=False, minimum=1, maximum=12)
    return MappingProxyType(result)


PARAMETER_REGISTRY_V1 = _registry()
PARAMETER_REGISTRY_V2 = MappingProxyType({**PARAMETER_REGISTRY_V1,
    **{key: ParameterSpec('boolean', 'boolean', nullable=False) for key in GROUP_SWITCHES}})
PARAMETER_REGISTRY = MappingProxyType({**PARAMETER_REGISTRY_V2,
    **{f'bond.benchmark.{group}.{key}': ParameterSpec('decimal', 'fraction', nullable=False,
        scale=FRACTION_SCALE, minimum=0, maximum=10**6)
       for group, keys in (('curve', BENCHMARK_CURVES), ('tenor', BENCHMARK_TENORS)) for key in keys}})
GOAL_REGISTRY = MappingProxyType({
    "enabled": ParameterSpec("boolean", "boolean", nullable=False),
    "target_age": ParameterSpec("integer", "years", minimum=1, maximum=150),
    "age_reference_age": ParameterSpec("integer", "years", minimum=0, maximum=150),
    "age_reference_date": ParameterSpec("date", "calendar_date"),
    "target_date": ParameterSpec("date", "calendar_date"),
    "currency": ParameterSpec("enum", "currency_code", nullable=False, choices=("CNY",)),
    "target_assets": ParameterSpec("decimal", "currency", scale=2, minimum=1),
    "monthly_living_expense": ParameterSpec("decimal", "currency", scale=2, minimum=0),
    "planning_return": ParameterSpec("decimal", "fraction", scale=FRACTION_SCALE, minimum=-999999),
    "annual_contribution": ParameterSpec("decimal", "currency", scale=2, minimum=0),
})


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _exact_keys(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("Incomplete or unknown strategy fields.")


def normalize_value(value, spec):
    if value is None:
        if not spec.nullable:
            raise ValueError("Required strategy field.")
        return None
    if spec.type == "decimal":
        unit = MONEY_UNIT if spec.unit == "currency" else ValueUnit(spec.unit, spec.scale)
        try:
            exact = DecimalValue(value, unit)
        except DecimalException:
            raise ValueError("Invalid strategy decimal.") from None
        integer = exact.to_scaled().integer
        if ((spec.minimum is not None and integer < spec.minimum)
                or (spec.maximum is not None and integer > spec.maximum)):
            raise ValueError("Strategy number out of bounds.")
        return exact.canonical
    if spec.type == "integer":
        if type(value) is not int or not spec.minimum <= value <= spec.maximum:
            raise ValueError("Invalid strategy integer.")
        return value
    if spec.type == "boolean":
        if type(value) is not bool:
            raise ValueError("Invalid strategy boolean.")
        return value
    if spec.type in {"integer_list", "enum_list"}:
        if not isinstance(value, list) or not 1 <= len(value) <= 12:
            raise ValueError("Invalid strategy list.")
        item_spec = ParameterSpec("integer", spec.unit, minimum=spec.minimum, maximum=spec.maximum) if spec.type == "integer_list" else ParameterSpec("enum", spec.unit, choices=spec.choices)
        items = [normalize_value(item, item_spec) for item in value]
        if len(set(items)) != len(items):
            raise ValueError("Duplicate strategy list items.")
        return sorted(items)
    if spec.type == "enum":
        if not isinstance(value, str) or value not in spec.choices:
            raise ValueError("Invalid strategy enum.")
        return value
    if spec.type == "identifier":
        return require_identifier(value)
    if spec.type == "currency":
        if not isinstance(value, str) or not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError("Invalid currency code.")
        return value
    if spec.type == "date":
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError("Explicit ISO business date required.")
        result = date.fromisoformat(value)
        if result.isoformat() != value:
            raise ValueError("Invalid business date.")
        return value
    raise ValueError("Unknown strategy type.")


def normalize_parameter(key, entry):
    if key not in PARAMETER_REGISTRY:
        raise ValueError("Unknown strategy parameter.")
    _exact_keys(entry, {"type", "unit", "value"})
    spec = PARAMETER_REGISTRY[key]
    if entry["type"] != spec.type or entry["unit"] != spec.unit:
        raise ValueError("Incorrect strategy type/unit.")
    return {"type": spec.type, "unit": spec.unit, "value": normalize_value(entry["value"], spec)}


def normalize_goal(value):
    _exact_keys(value, GOAL_REGISTRY)
    result = {key: normalize_value(value[key], spec) for key, spec in GOAL_REGISTRY.items()}
    if (result["age_reference_age"] is None) != (result["age_reference_date"] is None):
        raise ValueError("Age reference requires age and reference date together.")
    return result


def _scaled(value, unit, scale=6):
    return DecimalValue(value, ValueUnit(unit, scale)).to_scaled().integer


def _interval(values, prefix, unit, *, required=False, separator="."):
    lower, upper = values[f"{prefix}{separator}lower"], values[f"{prefix}{separator}upper"]
    if (lower is None) != (upper is None) or (required and lower is None):
        raise ValueError("Complete interval required.")
    if lower is not None and _scaled(lower, unit) > _scaled(upper, unit):
        raise ValueError("Reversed interval.")


def _validate_groups(values):
    for group, buckets in (("allocation", TOP_LEVEL), ("equity", EQUITY_BUCKETS)):
        for bucket in buckets:
            _interval(values, f"{group}.{bucket}", "fraction", required=True)
        # Sum exact int64-scaled weights in Python's arbitrary-precision integers.
        lowers = sum(_scaled(values[f"{group}.{bucket}.lower"], "fraction") for bucket in buckets)
        uppers = sum(_scaled(values[f"{group}.{bucket}.upper"], "fraction") for bucket in buckets)
        if not lowers <= 10**6 <= uppers:
            raise ValueError("Infeasible allocation intervals.")


def _validate_controls(values, version):
    _interval(values, "bond.duration", "years")
    target, lower, upper = (values['bond.duration.' + key] for key in ('target', 'lower', 'upper'))
    if target is not None and lower is not None:
        if version < 3:
            raise ValueError("Choose duration target or interval.")
        if not _scaled(lower, 'years') <= _scaled(target, 'years') <= _scaled(upper, 'years'):
            raise ValueError('Duration target must be inside limits.')
    if version >= 3:
        for group, keys in (('curve', BENCHMARK_CURVES), ('tenor', BENCHMARK_TENORS)):
            if sum(_scaled(values[f'bond.benchmark.{group}.{key}'], 'fraction') for key in keys) != 10**6:
                raise ValueError('Benchmark weights must total 100%.')
    mode = values["bond.ytm.mode"]
    _interval(values, "bond.ytm", "fraction", required=mode == "FIXED_RANGE")
    _interval(values, "bond.ytm.reference.maturity", "years", separator="_")
    fixed_keys = ("bond.ytm.lower", "bond.ytm.upper")
    reference_keys = tuple(key for key in values if key.startswith("bond.ytm.reference."))
    if mode in {None, "DISABLED"}:
        if any(values[key] is not None for key in (*fixed_keys, *reference_keys,
            "bond.ytm.lower_tolerance", "bond.ytm.upper_tolerance")):
            raise ValueError("YTM unconfigured/disabled has no active control values.")
    elif mode == "MARKET_MEDIAN" and any(values[key] is not None for key in fixed_keys):
        raise ValueError("Market median cannot carry fixed target interval.")
    elif mode == "FIXED_RANGE" and any(values[key] is not None for key in reference_keys):
        raise ValueError("Fixed interval cannot carry median sample configuration.")
    elif mode == "WEIGHTED_BENCHMARK" and any(values[key] is not None for key in (*fixed_keys, *reference_keys)):
        raise ValueError("Weighted benchmark cannot carry fixed limits or legacy median sample configuration.")
    for scope in FRESHNESS_SCOPES:
        basis = values[f"freshness.{scope}.basis"]
        if basis == "DISCLOSURE_CADENCE":
            if values[f"freshness.{scope}.max_age"] is not None:
                raise ValueError("Disclosure cadence cannot be a fixed day count.")
        elif values[f"freshness.{scope}.max_age"] is None:
            raise ValueError("Day-based freshness requires a day count.")
        if basis == "CALENDAR_DAYS" and values[f"freshness.{scope}.calendar"] is not None:
            raise ValueError("Calendar-day freshness does not require a trading calendar.")
    interval, months = values["rebalance.interval_months"], values["rebalance.months"]
    if 12 % interval or len(months) != 12 // interval:
        raise ValueError("Rebalance interval/months disagree.")
    if any((months[(i + 1) % len(months)] - month) % 12 != interval % 12 for i, month in enumerate(months)):
        raise ValueError("Rebalance months do not form the specified cycle.")


def normalize_candidate(value):
    _exact_keys(value, {"schema_version", "parameters", "goal"})
    version = value["schema_version"]
    if type(version) is not int or version not in (1, 2, SCHEMA_VERSION):
        raise ValueError("Unsupported strategy schema.")
    registry = {1: PARAMETER_REGISTRY_V1, 2: PARAMETER_REGISTRY_V2, 3: PARAMETER_REGISTRY}[version]
    _exact_keys(value["parameters"], registry)
    parameters = {key: normalize_parameter(key, value["parameters"][key]) for key in sorted(registry)}
    values = {key: entry["value"] for key, entry in parameters.items()}
    _validate_groups(values)
    _validate_controls(values, version)
    return {"schema_version": version, "parameters": parameters, "goal": normalize_goal(value["goal"])}


def content_hash(normalized):
    return hashlib.sha256(canonical_json(normalized).encode("ascii")).hexdigest()


def change_summary(old, new):
    changes = []
    for key, spec in PARAMETER_REGISTRY.items():
        fallback = True if key in GROUP_SWITCHES else None
        before = old["parameters"].get(key, {"value": fallback})["value"]
        after = new["parameters"].get(key, {"value": fallback})["value"]
        if before != after:
            changes.append({"path": key, "old": before, "new": after, "type": spec.type, "unit": spec.unit})
    for key, spec in GOAL_REGISTRY.items():
        before, after = old["goal"][key], new["goal"][key]
        if before != after:
            changes.append({"path": f"goal.{key}", "old": before, "new": after, "type": spec.type,
                            "unit": "CNY" if spec.unit == "currency" else spec.unit})
    return {"kind": "USER_CHANGE", "changes": sorted(changes, key=lambda change: change["path"])}
