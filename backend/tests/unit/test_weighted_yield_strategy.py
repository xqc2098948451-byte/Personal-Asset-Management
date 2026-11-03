"""The weighted reference is an additive mode, never a renamed historical median."""
import json
from copy import deepcopy

from django.core.management import call_command
from django.db import connection
import pytest

from tests.strategy_fixtures import candidate


def weighted_candidate():
    value = candidate()
    value["parameters"]["bond.ytm.mode"]["value"] = "WEIGHTED_BENCHMARK"
    return value


def test_weighted_mode_needs_no_fixed_bounds_legacy_sample_or_assumed_tolerance():
    from pam.strategy.schema import normalize_candidate
    from pam.risk.rules import YTMMode
    value = normalize_candidate(weighted_candidate())
    assert value["parameters"]["bond.ytm.mode"]["value"] == YTMMode.WEIGHTED_BENCHMARK
    assert value["parameters"]["bond.ytm.lower_tolerance"]["value"] is None
    assert value["parameters"]["bond.ytm.upper_tolerance"]["value"] is None
    assert value["parameters"]["bond.ytm.reference.minimum_sample_size"]["value"] is None


@pytest.mark.parametrize("fields", [
    {"bond.ytm.lower": ".01", "bond.ytm.upper": ".02"},
    {"bond.ytm.reference.currency": "CNY"},
    {"bond.ytm.reference.minimum_sample_size": 5},
    {"bond.ytm.reference.bond_types": ["GOVERNMENT"]},
    {"bond.ytm.reference.maturity_lower": "1", "bond.ytm.reference.maturity_upper": "10"},
])
def test_weighted_mode_rejects_inactive_legacy_control_fields(fields):
    from pam.strategy.schema import normalize_candidate
    value = weighted_candidate()
    for key, item in fields.items():
        value["parameters"][key]["value"] = item
    with pytest.raises(ValueError):
        normalize_candidate(value)


def test_weighted_tolerances_can_be_explicit_without_requiring_a_sample():
    from pam.strategy.schema import normalize_candidate
    value = weighted_candidate()
    value["parameters"]["bond.ytm.lower_tolerance"]["value"] = "0.005"
    normalized = normalize_candidate(value)
    assert normalized["parameters"]["bond.ytm.lower_tolerance"]["value"] == "0.005"
    assert normalized["parameters"]["bond.ytm.upper_tolerance"]["value"] is None


def test_legacy_median_remains_distinct_and_keeps_its_sample_configuration():
    from pam.strategy.schema import normalize_candidate
    from pam.risk.rules import YTMMode
    value = candidate()
    value["parameters"]["bond.ytm.mode"]["value"] = "MARKET_MEDIAN"
    value["parameters"]["bond.ytm.reference.minimum_sample_size"]["value"] = 5
    before = deepcopy(value)
    normalized = normalize_candidate(value)
    assert value == before
    assert normalized["parameters"]["bond.ytm.mode"]["value"] == "MARKET_MEDIAN"
    assert normalized["parameters"]["bond.ytm.reference.minimum_sample_size"]["value"] == 5
    assert YTMMode.MARKET_MEDIAN.value == "MARKET_MEDIAN"


def test_new_enum_publishes_without_rewriting_old_version_or_personal_parameters(strategy_owner):
    from pam.core.transactions import read_generation
    from pam.strategy.service import current_activation, configuration, preview, create_version
    old = current_activation().strategy_version
    old_value, old_hash = configuration(old), old.content_hash
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM strategy_strategyparameter WHERE strategy_version_id=%s ORDER BY id", [old.pk.hex])
        old_rows = cursor.fetchall()
    call_command("migrate", interactive=False, verbosity=0)
    value = deepcopy(old_value)
    value["parameters"]["bond.ytm.mode"]["value"] = "WEIGHTED_BENCHMARK"
    binding = preview(candidate=value, base_version=str(old.pk), base_generation=read_generation(),
        actor=strategy_owner, session_key="weighted-mode-fixture")
    created = create_version(**{key: binding[key] for key in (
        "candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge")},
        actor=strategy_owner, session_key="weighted-mode-fixture", idempotency_key="weighted-mode-fixture").version
    assert configuration(created)["parameters"]["bond.ytm.mode"]["value"] == "WEIGHTED_BENCHMARK"
    assert configuration(old) == old_value and old.content_hash == old_hash
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM strategy_strategyparameter WHERE strategy_version_id=%s ORDER BY id", [old.pk.hex])
        assert cursor.fetchall() == old_rows
    assert json.loads(created.parameters.get(key="bond.ytm.lower_tolerance").canonical_value) is None
