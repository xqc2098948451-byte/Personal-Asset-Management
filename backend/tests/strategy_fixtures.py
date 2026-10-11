"""Synthetic complete candidates, independently specified from product requirements."""

from copy import deepcopy


def candidate():
    parameters = {}

    def add(key, value, kind, unit):
        parameters[key] = {"value": value, "type": kind, "unit": unit}

    for group, ranges in {
        "allocation": {"equity": ("0.55", "0.65"), "bond": ("0.15", "0.25"),
                       "gold": ("0.10", "0.20"), "investment_cash": ("0", "0.10")},
        "equity": {"sp500": ("0.35", "0.45"), "nasdaq100": ("0.45", "0.50"),
                   "china_low_vol_dividend": ("0.10", "0.20")},
    }.items():
        for bucket, bounds in ranges.items():
            for side, value in zip(("lower", "upper"), bounds):
                add(f"{group}.{bucket}.{side}", value, "decimal", "fraction")
                add(f"{group}.{bucket}.{side}_tolerance", None, "decimal", "fraction")
    for part in ("target", "lower", "upper", "lower_tolerance", "upper_tolerance"):
        add(f"bond.duration.{part}", None, "decimal", "years")
    add("bond.ytm.mode", None, "enum", "mode")
    for part in ("lower", "upper", "lower_tolerance", "upper_tolerance"):
        add(f"bond.ytm.{part}", None, "decimal", "fraction")
    for part, kind, unit in (
        ("currency", "currency", "currency_code"), ("bond_types", "enum_list", "bond_type"),
        ("maturity_lower", "decimal", "years"), ("maturity_upper", "decimal", "years"),
        ("minimum_sample_size", "integer", "count"),
    ):
        add(f"bond.ytm.reference.{part}", None, kind, unit)
    add("cash.emergency.include_in_strategic_denominator", False, "boolean", "boolean")
    for scope, count, basis in (
        ("equity_market", 3, "TRADING_DAYS"), ("gold_market", 3, "TRADING_DAYS"),
        ("abc_quote", 2, "TRADING_DAYS"), ("manual_holdings", 40, "CALENDAR_DAYS"),
        ("cash", 40, "CALENDAR_DAYS"), ("qdii_nav", None, "DISCLOSURE_CADENCE"),
    ):
        add(f"freshness.{scope}.basis", basis, "enum", "freshness_basis")
        add(f"freshness.{scope}.max_age", count, "integer", "days")
        add(f"freshness.{scope}.calendar", None, "identifier", "calendar_id")
    add("freshness.qdii_nav.disclosure_reference", None, "identifier", "disclosure_rule_id")
    add("rebalance.interval_months", 6, "integer", "months")
    add("rebalance.months", [4, 10], "integer_list", "month_of_year")
    return {"schema_version": 1, "parameters": parameters, "goal": {
        "enabled": False, "target_age": None, "age_reference_age": None,
        "age_reference_date": None, "target_date": None, "currency": "CNY",
        "target_assets": None, "monthly_living_expense": None,
        "planning_return": None, "annual_contribution": None,
    }}


def changed_candidate():
    result = deepcopy(candidate())
    result["parameters"]["allocation.equity.upper"]["value"] = "0.60"
    return result
