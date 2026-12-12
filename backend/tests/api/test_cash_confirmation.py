"""Cash facts use the real owner/CSRF and the existing confirmation routes."""

from copy import deepcopy
from datetime import timedelta
import json
from uuid import uuid4

import pytest

from tests.account_fixtures import accept, commit_body, money, post, preview, candidate as fund_candidate
from tests.bond_fixtures import candidate as bond_candidate, revise as revise_bond
from tests.cash_fixtures import candidate, carry, intended, revise


CONTEXT = "/api/v1/manual-confirmations/context/?module=cash&period=2026-10"
COMMIT = "/api/v1/manual-confirmations/commit/"


def binding_for(browser, value, bases=None):
    response = preview(browser, value, bases)
    assert response.status_code == 200, response.content
    binding = response.json()["data"]
    assert set(binding["change_summary"]) == {"cash_positions"}
    assert binding["candidate"]["module"] == "cash"
    return binding


def fact_state():
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    return {model.__name__: list(model.objects.order_by("pk").values())
            for model in (AccountConfirmation, CashPosition, CashPositionRevision, CoreAudit)} | {
                "generation": read_generation()}


def reject_without_writes(browser, value, *, bases=None, status=400):
    before = fact_state()
    response = preview(browser, value, bases)
    assert response.status_code == status, response.content
    assert fact_state() == before


def all_keys(value):
    if isinstance(value, dict):
        return set(value) | set().union(*(all_keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(all_keys(item) for item in value))
    return set()


def test_initial_zero_is_a_normal_cash_confirmation(strategy_browser):
    response = preview(strategy_browser, candidate(amount="0"))
    assert response.status_code == 200, response.content
    binding = response.json()["data"]
    assert binding["high_impact"] == [] and binding["challenge"] is None
    accepted, _ = accept(strategy_browser, binding["candidate"])
    assert accepted["module"] == "cash"
    assert accepted["cash_positions"][0]["amount"] == {"value": "0", "unit": "CNY", "scale": 2}
    assert "holdings" not in accepted and "dca_plans" not in accepted


def test_empty_context_and_preview_do_not_publish_cash_facts(strategy_browser):
    from pam.core.transactions import read_generation
    before = read_generation()
    response = strategy_browser.get(CONTEXT)
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["cash_positions"] == data["carry_forward_candidates"] == data["previous_period_facts"] == []
    assert data["last_confirmation"] is None and data["base_revisions"] == {}
    assert data["data_generation"] == before
    assert "holdings" not in data and "dca_plans" not in data
    snapshot = fact_state()
    binding = binding_for(strategy_browser, candidate())
    assert binding["change_summary"]["cash_positions"][0]["old"] is None
    assert binding["change_summary"]["cash_positions"][0]["new"]["amount"] == money("1000.25")
    assert fact_state() == snapshot
    assert strategy_browser.get(CONTEXT).json()["data"] == data


@pytest.mark.parametrize("amount,canonical,minor", [
    ("0", "0", 0), ("0.01", "0.01", 1), ("1000.250", "1000.25", 100025),
    (1000, "1000", 100000), ("92233720368547758.07", "92233720368547758.07", 9223372036854775807),
])
def test_cash_amount_is_exact_canonical_nonnegative_int64(strategy_browser, amount, canonical, minor):
    from pam.accounts.models import CashPositionRevision
    accepted, binding = accept(strategy_browser, candidate(amount=amount))
    row = CashPositionRevision.objects.get()
    assert row.amount_minor == minor and row.currency == "CNY"
    assert accepted["cash_positions"][0]["amount"] == money(canonical)
    assert accepted["cash_positions"][0]["currency"] == "CNY"
    assert binding["candidate"]["changes"][0]["amount"] == money(canonical)
    assert binding["high_impact"] == [] and binding["challenge"] is None


@pytest.mark.parametrize("amount", [
    "-0.01", "-1", 1.5, True, None, "0.001", "1000.251", "NaN", "Infinity", "-Infinity",
    "92233720368547758.08", "1e9999999999999999999999999999999999", "", " 10 ", [], {},
])
def test_invalid_amount_cannot_become_a_cash_revision(strategy_browser, amount):
    binding_for(strategy_browser, candidate())
    reject_without_writes(strategy_browser, candidate(amount=amount))


@pytest.mark.parametrize("path,value", [
    (("amount", "unit"), "USD"), (("amount", "scale"), 3), (("amount", "scale"), True),
    (("amount", "value"), 0.01), (("currency",), "USD"), (("currency",), "JPY"),
    (("currency",), "HKD"), (("currency",), None), (("currency",), "cny"),
])
def test_money_metadata_and_explicit_currency_have_no_implicit_fx(strategy_browser, path, value):
    data = candidate()
    binding_for(strategy_browser, data)
    target = data["changes"][0]
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    reject_without_writes(strategy_browser, data)


def test_three_cash_kinds_coexist_and_duplicate_kind_is_allowed(strategy_browser):
    from pam.accounts.models import CashPosition, CashPositionRevision
    data = candidate(amount="100")
    data["changes"] += candidate(kind="INVESTMENT", amount="200")["changes"]
    data["changes"] += candidate(kind="PENDING_ALLOCATION", amount="300", intended=intended())["changes"]
    accepted, _ = accept(strategy_browser, data)
    positions = accepted["cash_positions"]
    assert {item["cash_kind"] for item in positions} == {"EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION"}
    assert len(positions) == CashPosition.objects.count() == CashPositionRevision.objects.count() == 3
    assert {item["confirmation_id"] for item in positions} == {accepted["id"]}
    duplicate, _ = accept(strategy_browser, candidate(kind="EMERGENCY", amount="50"), key="second-emergency")
    assert duplicate["cash_positions"][0]["cash_kind"] == "EMERGENCY"
    assert CashPosition.objects.filter(cash_kind="EMERGENCY").count() == 2


def test_monthly_fixed_expense_has_free_text_purpose_and_is_not_pending_cash(strategy_browser):
    from pam.accounts.models import CashPositionRevision

    value = candidate(kind="FIXED_EXPENSE", amount="2500")
    value["changes"][0]["planned_use"] = "房租、水电"
    accepted, _ = accept(strategy_browser, value)
    fact = accepted["cash_positions"][0]
    assert fact["cash_kind"] == "FIXED_EXPENSE"
    assert fact["planned_use"] == "房租、水电"
    assert fact["intended_asset"] is None
    row = CashPositionRevision.objects.get()
    assert row.planned_use == "房租、水电"


def test_investment_cash_can_keep_free_text_purpose(strategy_browser):
    value = candidate(kind="INVESTMENT", amount="1000")
    value["changes"][0]["planned_use"] = "债券投资"
    accepted, _ = accept(strategy_browser, value)
    assert accepted["cash_positions"][0]["planned_use"] == "债券投资"


def test_fixed_expense_rejects_investment_intent_and_overlong_purpose(strategy_browser):
    value = candidate(kind="FIXED_EXPENSE", intended=intended())
    reject_without_writes(strategy_browser, value)
    value = candidate(kind="FIXED_EXPENSE")
    value["changes"][0]["planned_use"] = "x" * 161
    reject_without_writes(strategy_browser, value)


def test_duplicate_cash_kind_in_one_candidate_creates_two_entries(strategy_browser):
    data = candidate()
    binding_for(strategy_browser, data)
    data["changes"] += candidate(amount="2000")["changes"]
    accepted, _ = accept(strategy_browser, data)
    assert len(accepted["cash_positions"]) == 2
    assert len({item["position_id"] for item in accepted["cash_positions"]}) == 2


@pytest.mark.parametrize("kind", ["PENDING", "emergency", "EMERGENCY+INVESTMENT", ["EMERGENCY", "INVESTMENT"], None, 1])
def test_cash_classification_is_one_closed_kind(strategy_browser, kind):
    binding_for(strategy_browser, candidate())
    reject_without_writes(strategy_browser, candidate(kind=kind))


def test_cash_kind_and_account_label_change_on_revision_without_mutating_identity(strategy_browser):
    from pam.accounts.models import CashPosition, CashPositionRevision
    accepted, _ = accept(strategy_browser, candidate())
    value, bases = revise(accepted)
    value["changes"][0]["cash_kind"] = "INVESTMENT"
    value["changes"][0]["storage_label"] = "招商银行活期"
    revised, binding = accept(strategy_browser, value, bases, key="cash-reclassified")
    assert binding["change_summary"]["cash_positions"][0]["new"]["cash_kind"] == "INVESTMENT"
    assert revised["cash_positions"][0]["storage_label"] == "招商银行活期"
    assert CashPositionRevision.objects.get(pk=accepted["cash_positions"][0]["revision_id"]).cash_kind == "EMERGENCY"
    assert CashPosition.objects.get().cash_kind == "EMERGENCY"


def test_current_cash_rows_use_latest_category_and_storage_for_each_entry(strategy_browser):
    from types import SimpleNamespace
    from pam.accounts.models import CashPosition
    from pam.api.holdings import account_facts
    from pam.calculation.inputs import account_inputs

    first, _ = accept(strategy_browser, candidate(amount="100"), key="cash-first")
    second = candidate(amount="200")
    second["changes"][0]["storage_label"] = "建设银行活期"
    accept(strategy_browser, second, key="cash-second")
    revised, bases = revise(first, amount="150")
    revised["changes"][0].update(cash_kind="INVESTMENT", storage_label="招商银行活期")
    accept(strategy_browser, revised, bases, key="cash-reclassify")

    owner_id = CashPosition.objects.first().owner_id
    accounts = account_inputs(owner_id)
    ctx = SimpleNamespace(manifest={"accounts": accounts},
        confirmations={row["data"]["confirmation_id"]: {} for row in accounts})
    rows = account_facts(ctx, "cash")
    assert sorted((row["classification"], row["storage_label"], row["amount"]) for row in rows) == sorted([
        ("INVESTMENT", "招商银行活期", "150"),
        ("EMERGENCY", "建设银行活期", "200"),
    ])
    legacy = deepcopy(accounts)
    for item in legacy:
        if item["reference"]["entity_type"] == "cash_position_revision":
            item["data"].pop("cash_kind", None)
            item["data"].pop("storage_label", None)
    old_ctx = SimpleNamespace(manifest={"accounts": legacy}, confirmations=ctx.confirmations)
    assert all(row["classification"] == "EMERGENCY" for row in account_facts(old_ctx, "cash"))


def test_reclassifying_pending_cash_preserves_amount_and_can_copy_purpose_as_text(strategy_browser):
    first, _ = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", intended=intended()), key="pending-before-change")
    value, bases = revise(first)
    value["changes"][0]["cash_kind"] = "INVESTMENT"
    value["changes"][0]["intended_asset"] = intended()
    reject_without_writes(strategy_browser, value, bases=bases)
    value["changes"][0]["intended_asset"] = None
    value["changes"][0]["planned_use"] = "股票"
    saved, _ = accept(strategy_browser, value, bases, key="pending-to-investment")
    assert saved["cash_positions"][0]["cash_kind"] == "INVESTMENT"
    assert saved["cash_positions"][0]["intended_asset"] is None
    assert saved["cash_positions"][0]["planned_use"] == "股票"
    assert saved["cash_positions"][0]["amount"] == first["cash_positions"][0]["amount"]


@pytest.mark.parametrize("asset", [
    None, {"asset_class": "equity", "equity_bucket": "sp500"},
    {"asset_class": "equity", "equity_bucket": "nasdaq100"},
    {"asset_class": "equity", "equity_bucket": "china_low_vol_dividend"},
    {"asset_class": "bond", "equity_bucket": None}, {"asset_class": "gold", "equity_bucket": None},
])
def test_pending_cash_saves_only_typed_optional_intended_asset(strategy_browser, asset):
    from pam.accounts.models import CashPositionRevision
    accepted, _ = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", intended=asset))
    row = CashPositionRevision.objects.get()
    assert accepted["cash_positions"][0]["intended_asset"] == asset
    assert row.intended_asset_class == (asset["asset_class"] if asset else None)
    assert row.intended_equity_bucket == (asset["equity_bucket"] if asset else None)


@pytest.mark.parametrize("asset", [
    {"asset_class": "cash", "equity_bucket": None}, {"asset_class": "equity", "equity_bucket": None},
    {"asset_class": "equity", "equity_bucket": "other"}, {"asset_class": "equity"},
    {"asset_class": "bond", "equity_bucket": "sp500"}, {"asset_class": "gold", "equity_bucket": "nasdaq100"},
    {"asset_class": "other", "equity_bucket": None}, {"asset_class": ["bond"], "equity_bucket": None},
    {"asset_class": "equity", "equity_bucket": "sp500", "fund_code": "SYNTH-A"},
    {"asset_class": "bond", "equity_bucket": None, "holding_id": "synthetic-id"},
    {"asset_class": "bond", "equity_bucket": None, "bond_code": "SYNTH-BOND"}, "nasdaq100", [], {},
])
def test_invalid_or_product_specific_intention_is_rejected(strategy_browser, asset):
    binding_for(strategy_browser, candidate(kind="PENDING_ALLOCATION", intended=intended()))
    reject_without_writes(strategy_browser, candidate(kind="PENDING_ALLOCATION", intended=asset))


@pytest.mark.parametrize("kind", ["EMERGENCY", "INVESTMENT"])
@pytest.mark.parametrize("asset", [intended(), intended("bond"), intended("gold")])
def test_emergency_and_investment_cash_cannot_have_intended_asset(strategy_browser, kind, asset):
    binding_for(strategy_browser, candidate(kind=kind))
    reject_without_writes(strategy_browser, candidate(kind=kind, intended=asset))


def test_pending_20000_for_nasdaq_remains_physical_cash_without_other_side_effects(strategy_browser):
    from pam.accounts.models import Holding, HoldingRevision, BondHolding, BondHoldingRevision, DCAPlan, DCAPlanRevision
    from pam.strategy.models import StrategyVersion
    models = (Holding, HoldingRevision, BondHolding, BondHoldingRevision, DCAPlan, DCAPlanRevision, StrategyVersion)
    before = {model.__name__: list(model.objects.order_by("pk").values()) for model in models}
    accepted, binding = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", amount="20000", intended=intended()))
    assert len(accepted["cash_positions"]) == 1
    position = accepted["cash_positions"][0]
    assert position["cash_kind"] == "PENDING_ALLOCATION"
    assert position["amount"] == money("20000") and position["intended_asset"] == intended()
    assert {model.__name__: list(model.objects.order_by("pk").values()) for model in models} == before
    assert set(binding["change_summary"]) == {"cash_positions"}
    response_keys = all_keys(accepted) | all_keys(binding["change_summary"]) | all_keys(strategy_browser.get(CONTEXT).json()["data"])
    assert not response_keys & {"holdings", "dca_plans", "total_cash", "personal_total", "strategic_base",
        "strategic_weight", "cash_weight", "allocation_deviation", "emergency_coverage_months", "coverage_months",
        "coverage", "emergency_coverage", "total_assets", "data_status", "freshness_status", "conflict_status",
        "status", "freshness", "exclude_from_strategy", "strategic_weight_flag", "market_value"}


@pytest.mark.parametrize("amount", ["1000.26", "1000.24", "0"])
def test_every_existing_amount_change_requires_a_cash_challenge(strategy_browser, amount):
    accepted, _ = accept(strategy_browser, candidate())
    value, bases = revise(accepted, amount=amount)
    binding = binding_for(strategy_browser, value, bases)
    identity = accepted["cash_positions"][0]["position_id"]
    assert binding["high_impact"] == [{"position_id": identity, "reason": "CASH_AMOUNT_CHANGE_REVIEW_REQUIRED"}]
    assert isinstance(binding["challenge"], str) and binding["challenge"]
    summary = binding["change_summary"]["cash_positions"][0]
    assert summary["old"]["amount"] == money("1000.25") and summary["new"]["amount"] == money(amount)
    missing = commit_body(binding)
    missing["challenge"] = None
    response = post(strategy_browser, COMMIT, missing, "change")
    assert response.status_code == 409 and response.json()["code"] == "CHALLENGE_REQUIRED"
    assert post(strategy_browser, COMMIT, commit_body(binding), "change").status_code == 201


def test_same_amount_and_intended_only_revisions_are_normal_and_append_history(strategy_browser):
    from pam.accounts.models import CashPositionRevision
    first, _ = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", intended=intended()))
    value, bases = revise(first, intended=intended("gold"), period="2026-09", as_of="2026-09-30")
    second, binding = accept(strategy_browser, value, bases, key="intended-only")
    assert binding["high_impact"] == [] and binding["challenge"] is None
    new = second["cash_positions"][0]
    old = first["cash_positions"][0]
    assert new["amount"] == old["amount"] == money("1000.25")
    assert new["intended_asset"] == intended("gold") and new["previous_revision"] == old["revision_id"]
    assert second["period"] == first["period"] and second["published_generation"] == first["published_generation"] + 1
    original = CashPositionRevision.objects.get(pk=old["revision_id"])
    assert original.intended_asset_class == "equity" and original.intended_equity_bucket == "nasdaq100"
    assert CashPositionRevision.objects.count() == 2


@pytest.mark.parametrize("kind", ["EMERGENCY", "INVESTMENT"])
def test_revision_cannot_add_an_intended_asset_to_nonpending_cash(strategy_browser, kind):
    first, _ = accept(strategy_browser, candidate(kind=kind))
    value, bases = revise(first)
    binding_for(strategy_browser, value, bases)
    value["changes"][0]["intended_asset"] = intended()
    reject_without_writes(strategy_browser, value, bases=bases)


def test_intended_only_change_is_bound_to_signed_preview_even_without_high_impact(strategy_browser):
    from pam.accounts.funds import digest
    first, _ = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", intended=intended()))
    value, bases = revise(first, intended=intended("gold"))
    binding = binding_for(strategy_browser, value, bases)
    assert binding["high_impact"] == [] and binding["challenge"] is None
    body = commit_body(binding)
    body["candidate"]["changes"][0]["intended_asset"] = intended("bond")
    body["content_hash"] = digest(body["candidate"])
    before = fact_state()
    response = post(strategy_browser, COMMIT, body, "changed-intention")
    assert response.status_code == 409 and response.json()["code"] == "INVALID_PREVIEW"
    assert fact_state() == before
    assert post(strategy_browser, COMMIT, commit_body(binding), "original-intention").status_code == 201


def test_monthly_carry_context_is_draft_only_and_same_value_creates_new_revision(strategy_browser):
    from pam.accounts.models import CashPositionRevision, AccountConfirmation
    first, _ = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", amount="20000", intended=intended()))
    old = first["cash_positions"][0]
    before = fact_state()
    response = strategy_browser.get(CONTEXT)
    assert response.status_code == 200, response.content
    context = response.json()["data"]
    assert context["cash_positions"] == context["previous_period_facts"] == [old]
    assert context["base_revisions"] == {old["position_id"]: {"cash_revision": old["revision_id"]}}
    assert context["last_confirmation"]["id"] == first["id"]
    assert context["last_confirmation"]["confirmed_at"] == first["confirmed_at"]
    assert context["carry_forward_candidates"] == [{"position_id": old["position_id"],
        "confirmation_id": first["id"], "draft_only": True}]
    value, bases = carry(context["previous_period_facts"])
    binding = binding_for(strategy_browser, value, bases)
    assert binding["high_impact"] == [] and binding["challenge"] is None
    assert fact_state() == before
    assert strategy_browser.get(CONTEXT).json()["data"] == context
    second, _ = accept(strategy_browser, value, bases, key="carry")
    new = second["cash_positions"][0]
    assert second["source_kind"] == "USER_CARRY_FORWARD_CONFIRMATION" and second["carry_from"] == first["id"]
    assert new["revision_id"] != old["revision_id"] and new["previous_revision"] == old["revision_id"]
    assert new["amount"] == old["amount"] == money("20000") and new["intended_asset"] == old["intended_asset"]
    assert new["as_of_date"] == "2026-10-01" and new["confirmation_id"] == second["id"]
    assert CashPositionRevision.objects.count() == AccountConfirmation.objects.count() == 2
    following = strategy_browser.get(CONTEXT).json()["data"]
    assert following["cash_positions"] == [new] and following["previous_period_facts"] == [old]
    assert following["carry_forward_candidates"] == []
    assert following["data_generation"] == second["published_generation"]


def test_multisource_carry_parent_uses_greatest_selected_generation_only(strategy_browser):
    from pam.accounts.models import CashPositionRevision
    emergency, _ = accept(strategy_browser, candidate(amount="0"), key="emergency")
    investment, _ = accept(strategy_browser, candidate(kind="INVESTMENT", amount="200"), key="investment")
    pending, _ = accept(strategy_browser, candidate(kind="PENDING_ALLOCATION", amount="300"), key="unselected")
    value, bases = carry(emergency["cash_positions"] + investment["cash_positions"])
    value["carry_forward"].reverse()
    carried, binding = accept(strategy_browser, value, bases, key="selected")
    assert carried["carry_from"] == investment["id"] and carried["carry_from"] != pending["id"]
    assert binding["high_impact"] == [] and binding["challenge"] is None
    assert {item["previous_revision"] for item in carried["cash_positions"]} == {
        emergency["cash_positions"][0]["revision_id"], investment["cash_positions"][0]["revision_id"]}
    assert CashPositionRevision.objects.count() == 5
    historical = strategy_browser.get(CONTEXT).json()["data"]["previous_period_facts"]
    assert {item["revision_id"] for item in historical} == {
        emergency["cash_positions"][0]["revision_id"], investment["cash_positions"][0]["revision_id"],
        pending["cash_positions"][0]["revision_id"]}


@pytest.mark.parametrize("attack", ["same-period", "wrong-source", "wrong-base", "include-dca", "duplicate", "change-and-carry"])
def test_carry_has_explicit_current_cash_source_and_no_dca_fields(strategy_browser, attack):
    first, _ = accept(strategy_browser, candidate())
    value, bases = carry(first["cash_positions"])
    binding_for(strategy_browser, value, bases)
    status = 409
    if attack == "same-period":
        value.update(period="2026-09", as_of="2026-09-30")
    elif attack == "wrong-source":
        value["carry_forward"][0]["confirmation_id"] = str(uuid4())
    elif attack == "wrong-base":
        bases[next(iter(bases))]["cash_revision"] = str(uuid4())
    elif attack == "include-dca":
        value["carry_forward"][0]["include_dca"] = False
        status = 400
    elif attack == "duplicate":
        value["carry_forward"].append(deepcopy(value["carry_forward"][0]))
        status = 400
    else:
        value["changes"] = revise(first)[0]["changes"]
        status = 400
    reject_without_writes(strategy_browser, value, bases=bases, status=status)


def test_cash_and_other_module_confirmations_preserve_exact_timestamps_and_revisions_both_directions(strategy_browser):
    from pam.accounts.models import AccountConfirmation, HoldingRevision, BondHoldingRevision, DCAPlanRevision, CashPositionRevision
    funds = [accept(strategy_browser, fund_candidate(module, code="SYNTH-" + module.upper()), key=module)[0]
             for module in ("equity", "gold")]
    bond, _ = accept(strategy_browser, bond_candidate(), key="bond")
    other_models = (AccountConfirmation, HoldingRevision, BondHoldingRevision, DCAPlanRevision)
    before = {model.__name__: list(model.objects.order_by("pk").values()) for model in other_models}
    first, _ = accept(strategy_browser, candidate(), key="cash")
    for model in other_models:
        queryset = model.objects.exclude(module="cash") if model is AccountConfirmation else model.objects.all()
        assert list(queryset.order_by("pk").values()) == before[model.__name__]
    for accepted in funds + [bond]:
        record = AccountConfirmation.objects.get(pk=accepted["id"])
        assert record.confirmed_at.isoformat().replace("+00:00", "Z") == accepted["confirmed_at"]
        assert record.as_of_date.isoformat() == accepted["as_of_date"]
    value, bases = carry(first["cash_positions"])
    carried, _ = accept(strategy_browser, value, bases, key="cash-carry")
    for model in other_models:
        queryset = model.objects.exclude(module="cash") if model is AccountConfirmation else model.objects.all()
        assert list(queryset.order_by("pk").values()) == before[model.__name__]
    cash_before = list(CashPositionRevision.objects.values())
    confirmation_before = list(AccountConfirmation.objects.filter(module="cash").values())
    accept(strategy_browser, fund_candidate("equity", code="SYNTH-EQUITY-SECOND"), key="new-equity")
    accept(strategy_browser, fund_candidate("gold", code="SYNTH-GOLD-SECOND"), key="new-gold")
    value, bases = revise_bond(bond)
    accept(strategy_browser, value, bases, key="new-bond")
    assert list(CashPositionRevision.objects.values()) == cash_before
    assert list(AccountConfirmation.objects.filter(module="cash").values()) == confirmation_before
    context = strategy_browser.get(CONTEXT).json()["data"]
    assert context["last_confirmation"]["id"] == carried["id"]
    assert context["last_confirmation"]["confirmed_at"] == carried["confirmed_at"]
    assert context["cash_positions"] == carried["cash_positions"]
    assert context["previous_period_facts"] == first["cash_positions"]


@pytest.mark.parametrize("field", ["bank_name", "bank_account", "account_number", "balance_api", "credential",
    "password", "cookie", "token", "statement_file", "pdf", "csv", "upload"])
@pytest.mark.parametrize("location", ["candidate", "change"])
def test_closed_cash_schema_rejects_bank_import_or_credential_fields(strategy_browser, field, location):
    data = candidate()
    binding_for(strategy_browser, data)
    target = data if location == "candidate" else data["changes"][0]
    target[field] = "synthetic-prohibited"
    reject_without_writes(strategy_browser, data)


@pytest.mark.parametrize("attack", ["dca", "empty", "unknown-envelope", "unknown-change", "amount-extra",
    "invalid-id", "missing-currency", "missing-intended", "archive", "delete", "duplicate-id"])
def test_cash_candidate_is_closed_and_supports_only_manual_create_or_revise(strategy_browser, attack):
    data = candidate()
    binding_for(strategy_browser, data)
    if attack == "dca":
        data["dca_changes"] = fund_candidate()["dca_changes"]
    elif attack == "empty":
        data["changes"] = []
    elif attack == "unknown-envelope":
        data["confirmed"] = True
    elif attack == "unknown-change":
        data["changes"][0]["exclude_from_strategy"] = True
    elif attack == "amount-extra":
        data["changes"][0]["amount"]["rounding"] = "HALF_UP"
    elif attack == "invalid-id":
        data["changes"][0]["position_id"] = "00000000-0000-0000-0000-000000000000"
    elif attack in ("missing-currency", "missing-intended"):
        del data["changes"][0]["currency" if attack == "missing-currency" else "intended_asset"]
    elif attack in ("archive", "delete"):
        data["changes"][0]["operation"] = attack.upper()
    else:
        data["changes"].append(deepcopy(data["changes"][0]))
    reject_without_writes(strategy_browser, data)


@pytest.mark.parametrize("attack", ["missing", "fund-base", "extra-dca-base", "extra-identity", "wrong-revision"])
def test_cash_bases_bind_only_the_explicit_cash_revision(strategy_browser, attack):
    accepted, _ = accept(strategy_browser, candidate())
    value, bases = revise(accepted)
    binding_for(strategy_browser, value, bases)
    identity = next(iter(bases))
    status = 400
    if attack == "missing":
        bases = {}
    elif attack == "fund-base":
        bases[identity] = {"holding_revision": bases[identity]["cash_revision"], "dca_revision": None}
    elif attack == "extra-dca-base":
        bases[identity]["dca_revision"] = None
    elif attack == "extra-identity":
        bases[str(uuid4())] = deepcopy(bases[identity])
    else:
        bases[identity]["cash_revision"] = str(uuid4())
        status = 409
    reject_without_writes(strategy_browser, value, bases=bases, status=status)


@pytest.mark.parametrize("attack", ["missing", "wrong", "boolean", "candidate", "candidate-rehash",
    "signature", "base", "generation", "expired", "confirmed", "unknown-commit"])
def test_shared_cash_challenge_and_preview_binding_cannot_be_bypassed(strategy_browser, monkeypatch, attack):
    from pam.accounts import challenge
    from pam.accounts.funds import digest
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, amount="2000")
    binding = binding_for(strategy_browser, value, bases)
    assert binding["high_impact"] == [{"position_id": first["cash_positions"][0]["position_id"],
                                      "reason": "CASH_AMOUNT_CHANGE_REVIEW_REQUIRED"}]
    body = commit_body(binding)
    if attack in ("missing", "wrong", "boolean"):
        body["challenge"] = {"missing": None, "wrong": binding["preview_binding"], "boolean": True}[attack]
    elif attack in ("candidate", "candidate-rehash"):
        body["candidate"]["changes"][0]["amount"] = money("2001")
        if attack == "candidate-rehash":
            body["content_hash"] = digest(body["candidate"])
    elif attack == "signature":
        body["challenge"] = body["challenge"][:-1] + ("a" if body["challenge"][-1] != "a" else "b")
    elif attack == "base":
        body["base_revisions"][next(iter(bases))]["cash_revision"] = str(uuid4())
    elif attack == "generation":
        body["base_generation"] += 1
    elif attack == "expired":
        now = challenge.utc_now()
        monkeypatch.setattr(challenge, "utc_now", lambda: now + timedelta(seconds=601))
    elif attack == "confirmed":
        body["confirmed"] = True
    else:
        body["bank_name"] = "synthetic-prohibited"
    before = fact_state()
    response = post(strategy_browser, COMMIT, body, "attack")
    assert response.status_code in (400, 409), response.content
    assert fact_state() == before


def test_failed_challenge_does_not_consume_preview_and_audits_bind_old_new_revisions(strategy_browser):
    from pam.accounts.models import CashPositionRevision
    from pam.core.models import CoreAudit
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, amount="0")
    binding = binding_for(strategy_browser, value, bases)
    body = commit_body(binding)
    body["challenge"] = None
    before = fact_state()
    assert post(strategy_browser, COMMIT, body, "retry").status_code == 409
    assert fact_state() == before
    response = post(strategy_browser, COMMIT, commit_body(binding), "retry")
    assert response.status_code == 201, response.content
    second = response.json()["data"]
    assert CashPositionRevision.objects.count() == 2
    audits = [json.loads(item.payload) for item in CoreAudit.objects.order_by("created_at", "pk")]
    assert len(audits) == 2
    assert audits[0]["old_revision"] is None
    assert audits[0]["new_revision"]["id"] == first["cash_positions"][0]["revision_id"]
    assert audits[1]["old_revision"]["id"] == first["cash_positions"][0]["revision_id"]
    assert audits[1]["new_revision"]["id"] == second["cash_positions"][0]["revision_id"]
    assert audits[1]["confirmation"]["id"] == second["id"]
    assert audits[1]["challenge"]["id"] == binding["preview_id"]
    assert not all_keys(audits) & {"amount", "cash_kind", "intended_asset", "credential", "bank_account"}


def test_cash_requires_real_owner_session_and_csrf_on_all_shared_routes(strategy_browser):
    from django.test import Client
    for route in (CONTEXT, "/api/v1/manual-confirmations/preview/", COMMIT):
        if route == CONTEXT:
            response = Client().get(route)
        else:
            response = Client().post(route, {}, content_type="application/json")
        assert response.status_code == 403
    binding = binding_for(strategy_browser, candidate())
    before = fact_state()
    for route, body in (("/api/v1/manual-confirmations/preview/", {"candidate": candidate(),
            "base_revisions": {}, "base_generation": 0}), (COMMIT, commit_body(binding))):
        response = strategy_browser.post(route, body, content_type="application/json")
        assert response.status_code == 403
    other = Client(enforce_csrf_checks=True)
    token = other.get("/auth/csrf/").json()["csrfToken"]
    response = other.post("/auth/login/", {"username": "owner", "password": "Test-only owner passphrase 920!"},
        content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200
    assert post(other, COMMIT, commit_body(binding), "other-session").status_code == 409
    assert fact_state() == before
    assert post(strategy_browser, COMMIT, commit_body(binding), "original-session").status_code == 201


def test_authenticated_nonowner_store_fails_closed_for_cash(strategy_browser):
    from django.contrib.auth import get_user_model
    from django.test import Client
    binding_for(strategy_browser, candidate())
    before = fact_state()
    other = Client(enforce_csrf_checks=True)
    assert other.get("/auth/csrf/").status_code == 200
    other_user = get_user_model().objects.create_user(username="synthetic-nonowner", password="synthetic-test-passphrase")
    other.force_login(other_user)
    assert other.get(CONTEXT).status_code == 403
    assert post(other, "/api/v1/manual-confirmations/preview/", {"candidate": candidate(),
        "base_revisions": {}, "base_generation": 0}).status_code == 403
    assert strategy_browser.get(CONTEXT).status_code == 403
    assert fact_state() == before


@pytest.mark.parametrize("collision", ["equity", "gold", "bond"])
def test_cash_archive_routes_reject_before_dispatch_even_for_uuid_collision(strategy_browser, strategy_owner, collision):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.models import Holding, BondHolding
    from tests.database.test_cashflow_book import command
    record_cashflow(owner=strategy_owner, value=command())
    value = candidate()
    identity = value["changes"][0]["position_id"]
    other = bond_candidate() if collision == "bond" else fund_candidate(collision, dca=False)
    other["funding_source"] = {"kind": "HISTORICAL"}
    other["changes"][0]["holding_id"] = identity
    original, _ = accept(strategy_browser, other, key="other-module")
    accepted, _ = accept(strategy_browser, value, key="cash")
    binding = binding_for(strategy_browser, revise(accepted)[0], revise(accepted)[1])
    route = f"/api/v1/holdings/{identity}/archive/"
    archive = deepcopy(value)
    archive["changes"] = [{"operation": "ARCHIVE", "holding_id": identity}]
    old = original["holdings"][0]
    fund_bases = {identity: {"holding_revision": old["revision_id"], "dca_revision": None}}
    before = fact_state()
    response = preview(strategy_browser, archive, fund_bases, route=route+"preview/")
    assert response.status_code == 400, response.content
    body = commit_body(binding)
    body["candidate"] = archive
    body["base_revisions"] = fund_bases
    assert post(strategy_browser, route+"commit/", body, "cash-archive").status_code == 400
    assert fact_state() == before
    model = BondHolding if collision == "bond" else Holding
    assert model.objects.get(pk=identity).archived_at is None


def archive_request(fact, *, as_of="2026-11-04"):
    identity = fact["position_id"]
    value = dict(schema_version=1, module="cash", period=as_of[:7], as_of=as_of,
        changes=[{"operation": "ARCHIVE", "position_id": identity}], carry_forward=[], dca_changes=[])
    return value, {identity: {"cash_revision": fact["revision_id"]}}, f"/api/v1/holdings/{identity}/archive/"


def test_cash_archive_keeps_calibrated_ledger_and_immutable_history(strategy_browser, strategy_owner):
    from datetime import date

    from pam.accounts.cash_calibration import calibrate
    from pam.accounts.models import CashflowEvent, CashPosition, CashPositionRevision, FinancialStateRevision
    from pam.calculation.inputs import account_inputs
    from pam.core.transactions import read_generation

    initial = candidate(kind="PENDING_ALLOCATION", amount="50", intended=intended())
    initial["changes"][0]["storage_label"] = "合成存放位置"
    active = candidate(amount="100")["changes"][0]
    initial["changes"].append(active)
    created, _ = accept(strategy_browser, initial)
    retired = initial["changes"][0]["position_id"]
    calibration = dict(as_of_date="2026-10-03", salary_in_balance=True, base_generation=read_generation(),
        accounts=[dict(position_id=row["position_id"], revision_id=row["revision_id"],
            amount=money("0" if row["position_id"] == retired else "100")) for row in created["cash_positions"]],
        idempotency_key="cash-before-archive")
    receipt = calibrate(strategy_owner, calibration, today=date(2026, 10, 3))
    checked = next(row for row in receipt["account_differences"] if row["position_id"] == retired)
    value, bases, route = archive_request(checked)
    ledger = list(CashflowEvent.objects.values())
    state = list(FinancialStateRevision.objects.values())
    assert preview(strategy_browser, value, bases).status_code == 400
    response = preview(strategy_browser, value, bases, route=route + "preview/")
    assert response.status_code == 200, response.content
    binding = response.json()["data"]
    assert binding["high_impact"] == [{"position_id": retired, "reason": "ARCHIVE"}]
    summary = binding["change_summary"]["cash_positions"][0]
    assert summary["old"]["archived"] is False and summary["new"]["archived"] is True
    assert summary["old"]["amount"] == summary["new"]["amount"] == money("0")

    body = commit_body(binding)
    response = post(strategy_browser, route + "commit/", body, "archive-cash")
    assert response.status_code == 201, response.content
    accepted = response.json()["data"]
    assert accepted["cash_positions"][0]["archived"] is True
    assert accepted["cash_positions"][0]["previous_revision"] == checked["revision_id"]
    assert accepted["cash_positions"][0]["intended_asset"] == intended()
    assert accepted["cash_positions"][0]["storage_label"] == "合成存放位置"
    replay = post(strategy_browser, route + "commit/", body, "archive-cash")
    assert replay.status_code == 200 and replay.json()["data"] == accepted
    assert CashPosition.objects.count() == 2
    assert list(CashPositionRevision.objects.filter(position_id=retired).order_by(
        "confirmation__published_generation").values_list("operation", "amount_minor")) == [
            ("CREATE", 5000), ("REVISE", 0), ("ARCHIVE", 0)]
    assert list(CashflowEvent.objects.values()) == ledger
    assert list(FinancialStateRevision.objects.values()) == state

    current = strategy_browser.get("/api/v1/manual-confirmations/context/?module=cash&period=2026-11").json()["data"]
    remaining = current["cash_positions"][0]
    assert [row["position_id"] for row in current["cash_positions"]] == [active["position_id"]]
    assert retired not in current["base_revisions"]
    assert retired not in {row["position_id"] for row in current["carry_forward_candidates"]}
    assert retired in {row["position_id"] for row in current["previous_period_facts"]}
    assert {item["entity"]["id"] for item in account_inputs(strategy_owner.pk)} == {active["position_id"]}
    stale = preview(strategy_browser, value, bases, route=route + "preview/")
    assert stale.status_code == 409
    revise_value, revise_bases = revise(accepted)
    denied = preview(strategy_browser, revise_value, revise_bases)
    assert denied.status_code == 409 and denied.json()["code"] == "CASH_ACCOUNT_ARCHIVED"

    next_check = dict(calibration, as_of_date="2026-11-04", base_generation=read_generation(),
        accounts=[dict(position_id=remaining["position_id"], revision_id=remaining["revision_id"], amount=money("100"))],
        idempotency_key="cash-after-archive")
    assert calibrate(strategy_owner, next_check, today=date(2026, 11, 4))["balance_minor"] == 10000


@pytest.mark.parametrize("kind,amount,code", [
    ("INVESTMENT", "0.01", "CASH_ACCOUNT_NONZERO"),
    ("FIXED_EXPENSE", "0", "CASH_ACCOUNT_REQUIRED"),
])
def test_cash_archive_rejects_ineligible_positions(strategy_browser, kind, amount, code):
    accepted, _ = accept(strategy_browser, candidate(kind=kind, amount=amount))
    value, bases, route = archive_request(accepted["cash_positions"][0])
    before = fact_state()
    response = preview(strategy_browser, value, bases, route=route + "preview/")
    assert response.status_code == 409 and response.json()["code"] == code
    assert fact_state() == before


def test_cash_archive_rechecks_owner_simulations_in_commit_and_keeps_replay(normal_dca_evidence, strategy_browser):
    from pam.core.transactions import read_generation
    from tests.database.test_cashflow_book import command

    cash, _ = accept(strategy_browser, candidate(amount="0"), key="cash-to-archive")
    event_route = "/api/v1/cash/events/"
    assert post(strategy_browser, event_route, command(generation=read_generation())).status_code == 201
    plan_value = fund_candidate(code="017641")
    plan_value.update(period="2026-11", as_of="2026-11-03", funding_source={"kind": "HISTORICAL"})
    plan_value["dca_changes"][0]["purchase_terms"] = dict(schema_version=1, channel="MANAGER_OWN_DIRECT", fee_amount="0")
    plan, _ = accept(strategy_browser, plan_value, key="archive-test-plan")
    plan_id = plan["dca_plans"][0]["plan_id"]
    assert post(strategy_browser, event_route, command("SIMULATION_PLAN", None,
        generation=read_generation(), key="cash-archive-plan", plan_id=plan_id)).status_code == 201
    value, bases, route = archive_request(cash["cash_positions"][0])
    response = preview(strategy_browser, value, bases, route=route + "preview/")
    assert response.status_code == 200, response.content
    binding = response.json()["data"]

    simulation = post(strategy_browser, event_route, command("SIMULATED_INVESTMENT", None,
        generation=read_generation(), key="started-before-archive", plan_id=plan_id))
    assert simulation.status_code == 201, simulation.content
    before = fact_state()
    rejected = post(strategy_browser, route + "commit/", commit_body(binding), "cash-archive-pending")
    assert rejected.status_code == 409 and rejected.json()["code"] == "CASH_PENDING_RECONCILIATION_REQUIRED"
    rejected = preview(strategy_browser, value, bases, route=route + "preview/")
    assert rejected.status_code == 409 and rejected.json()["code"] == "CASH_PENDING_RECONCILIATION_REQUIRED"
    assert fact_state() == before

    assert post(strategy_browser, event_route, command("CANCEL_SIMULATION", None,
        generation=read_generation(), key="cleared-before-archive", simulation_id=simulation.json()["data"]["id"])).status_code == 201
    binding = preview(strategy_browser, value, bases, route=route + "preview/").json()["data"]
    body = commit_body(binding)
    accepted = post(strategy_browser, route + "commit/", body, "cash-archive-resolved")
    assert accepted.status_code == 201, accepted.content

    later = post(strategy_browser, event_route, command("SIMULATED_INVESTMENT", None, as_of_date="2026-11-04",
        generation=read_generation(), key="started-after-archive", plan_id=plan_id))
    assert later.status_code == 201, later.content
    replay = post(strategy_browser, route + "commit/", body, "cash-archive-resolved")
    assert replay.status_code == 200 and replay.json()["data"] == accepted.json()["data"]


def test_cash_has_no_bank_import_transfer_or_mutation_shortcut_routes(strategy_browser):
    binding_for(strategy_browser, candidate())
    before = fact_state()
    for suffix in ("cash/archive/", "cash/delete/", "cash/unarchive/", "cash/transfer/", "cash/debit/",
                   "cash/allocation/", "cash/import/", "bank/connect/", "bank/login/", "bank/balance/", "cash/upload/"):
        assert post(strategy_browser, "/api/v1/" + suffix, {}).status_code == 404
    identity = candidate()["changes"][0]["position_id"]
    for method in ("put", "patch", "delete"):
        assert getattr(strategy_browser, method)(f"/api/v1/cash-positions/{identity}/", {}, content_type="application/json",
            HTTP_X_CSRFTOKEN=strategy_browser.cookies["csrftoken"].value).status_code == 404
    assert fact_state() == before
