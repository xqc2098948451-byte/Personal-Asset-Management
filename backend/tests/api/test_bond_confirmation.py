"""Exercise the shared routes and real owner/CSRF for bond facts only."""
from copy import deepcopy
import pytest
from tests.account_fixtures import accept, commit_body, post, preview, candidate as fund_candidate
from tests.bond_fixtures import candidate, converted, direct, revise


def test_empty_context_and_preview_are_read_only(strategy_browser):
    from pam.core.transactions import read_generation
    before = read_generation()
    response = strategy_browser.get("/api/v1/manual-confirmations/context/?module=bond&period=2026-10")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["holdings"] == data["dca_plans"] == data["carry_forward_candidates"] == []
    assert data["last_confirmation"] is None and data["base_revisions"] == {}
    assert preview(strategy_browser, candidate()).status_code == 200
    from pam.accounts.models import AccountConfirmation
    assert AccountConfirmation.objects.count() == 0 and read_generation() == before


@pytest.mark.parametrize("quantity", [direct(), converted(), direct("0")])
def test_create_exact_quantity_provenance_and_cost(strategy_browser, quantity):
    from pam.accounts.models import BondHoldingRevision
    data, binding = accept(strategy_browser, candidate(quantity=quantity, cost="0"))
    row = BondHoldingRevision.objects.get()
    assert data["module"] == "bond" and row.total_cost_minor == 0
    assert row.face_amount_minor == (0 if quantity["face_amount"]["value"] == "0" else 125000)
    if quantity["basis"] == "DIRECT_FACE_AMOUNT":
        assert row.original_units_scaled is None and row.face_value_per_unit_minor is None and row.unit_source_confirmation_id is None
    else:
        assert row.original_units_scaled == 2500000 and row.face_value_per_unit_minor == 50000
        assert str(row.unit_source_confirmation_id) == data["id"]
    assert bool(binding["challenge"]) == (row.face_amount_minor == 0)


@pytest.mark.parametrize("field", ["bond_name", "coupon", "maturity", "bond_type", "clean_price", "dirty_price",
    "client_buy_price", "client_sell_price", "client_buy_ytm", "client_sell_ytm", "duration", "dv01",
    "schedule", "convention", "price", "ytm", "client_buy", "client_sell", "bank_login", "credential"])
def test_public_or_credential_fields_rejected_without_writes(strategy_browser, field):
    from pam.accounts.models import AccountConfirmation
    data = candidate()
    data["changes"][0][field] = "synthetic-prohibited"
    assert preview(strategy_browser, data).status_code == 400
    assert AccountConfirmation.objects.count() == 0


@pytest.mark.parametrize("cost", ["-0.01", 1.5, "0.001", "NaN", "92233720368547758.08"])
def test_invalid_cost_rejected(strategy_browser, cost):
    assert preview(strategy_browser, candidate(cost=cost)).status_code == 400


def test_same_period_immediate_update_and_module_independence(strategy_browser):
    from pam.accounts.models import AccountConfirmation, BondHoldingRevision
    from pam.core.models import CoreAudit
    funds = [accept(strategy_browser, fund_candidate(m, code="SYNTH-" + m.upper()), key=m)[0] for m in ("equity", "gold")]
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, quantity=direct("2500"), cost="2100", period="2026-09", as_of="2026-09-30")
    second, binding = accept(strategy_browser, value, bases, key="immediate")
    assert binding["high_impact"] == [{"holding_id": first["holdings"][0]["holding_id"], "reason": "TOTAL_COST_CHANGE_REVIEW_REQUIRED"}]
    assert second["period"] == first["period"] and second["published_generation"] == first["published_generation"] + 1
    assert BondHoldingRevision.objects.count() == 2
    for original in funds:
        row = AccountConfirmation.objects.get(pk=original["id"])
        assert row.confirmed_at.isoformat().replace("+00:00", "Z") == original["confirmed_at"]
        assert row.as_of_date.isoformat() == original["as_of_date"]
    audits = [__import__("json").loads(a.payload) for a in CoreAudit.objects.all()]
    assert all("face_amount" not in str(a) and "total_cost" not in str(a) for a in audits)


def test_top_up_revision_adds_face_and_actual_trade_total_to_old_cost(strategy_browser):
    from pam.accounts.models import BondHoldingRevision
    first, _ = accept(strategy_browser, candidate(quantity=direct("5000"), cost="5107.12"))
    change, bases = revise(first, quantity=converted("60", "100", "6000"), cost="6107.11")
    second, binding = accept(strategy_browser, change, bases, key="bond-top-up")
    assert binding["high_impact"] == [{"holding_id": first["holdings"][0]["holding_id"],
        "reason": "TOTAL_COST_CHANGE_REVIEW_REQUIRED"}]
    assert second["holdings"][0]["quantity"]["face_amount"]["value"] == "6000"
    assert second["holdings"][0]["total_cost"]["value"] == "6107.11"
    rows = list(BondHoldingRevision.objects.order_by("created_at"))
    assert len(rows) == 2
    assert {(row.face_amount_minor, row.total_cost_minor) for row in rows} == {(500000, 510712), (600000, 610711)}


def test_multisource_carry_preserves_original_unit_provenance(strategy_browser):
    from pam.accounts.models import AccountConfirmation, BondHoldingRevision
    first, _ = accept(strategy_browser, candidate(quantity=converted()))
    second, _ = accept(strategy_browser, candidate(code="SYNTH-BOND-B"), key="second")
    context = strategy_browser.get("/api/v1/manual-confirmations/context/?module=bond&period=2026-10").json()["data"]
    assert len(context["previous_period_facts"]) == len(context["carry_forward_candidates"]) == 2
    value = {"schema_version": 1, "module": "bond", "period": "2026-10", "as_of": "2026-10-01", "changes": [],
        "carry_forward": [{"holding_id": r["holding_id"], "confirmation_id": r["confirmation_id"], "include_dca": False}
            for r in context["carry_forward_candidates"]], "dca_changes": []}
    carry, _ = accept(strategy_browser, value, context["base_revisions"], key="carry")
    assert carry["source_kind"] == "USER_CARRY_FORWARD_CONFIRMATION" and carry["carry_from"] == second["id"]
    assert BondHoldingRevision.objects.count() == 4 and AccountConfirmation.objects.count() == 3
    converted_row = BondHoldingRevision.objects.get(confirmation_id=carry["id"], quantity_basis="UNITS_CONVERSION")
    assert str(converted_row.unit_source_confirmation_id) == first["id"]


def test_bond_disallows_dca_and_archive_uses_explicit_module(strategy_browser):
    data = candidate()
    data["dca_changes"] = fund_candidate()["dca_changes"]
    assert preview(strategy_browser, data).status_code == 400
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first)
    identity = first["holdings"][0]["holding_id"]
    value["changes"] = [{"operation": "ARCHIVE", "holding_id": identity}]
    assert preview(strategy_browser, value, bases).status_code == 400
    route = f"/api/v1/holdings/{identity}/archive/"
    wrong = deepcopy(value)
    wrong["module"] = "gold"
    assert preview(strategy_browser, wrong, bases, route=route+"preview/").status_code == 404
    blocked = preview(strategy_browser, value, bases, route=route+"preview/")
    assert blocked.status_code == 409 and blocked.json()['code'] == 'HOLDING_NOT_CLEARED'
    clear, _ = accept(strategy_browser, revise(first, quantity=direct("0"), cost="0")[0], bases, key="clear")
    _, bases = revise(clear)
    binding = preview(strategy_browser, value, bases, route=route+"preview/").json()["data"]
    body = commit_body(binding)
    body["challenge"] = None
    assert post(strategy_browser, route+"commit/", body, "archive").status_code == 409
    assert post(strategy_browser, route+"commit/", commit_body(binding), "archive").status_code == 201
    assert preview(strategy_browser, revise(first)[0], bases).status_code == 409


@pytest.mark.parametrize("attack", ["missing", "wrong", "boolean", "tamper", "expired", "confirmed"])
def test_shared_challenge_cannot_be_bypassed(strategy_browser, monkeypatch, attack):
    from datetime import timedelta
    from pam.accounts import challenge
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, quantity=direct("0"))
    binding = preview(strategy_browser, value, bases).json()["data"]
    body = commit_body(binding)
    if attack in ("missing", "wrong", "boolean"):
        body["challenge"] = {"missing": None, "wrong": "wrong-token", "boolean": True}[attack]
    elif attack == "tamper":
        body["candidate"]["changes"][0]["quantity"] = direct("1")
    elif attack == "expired":
        now = challenge.utc_now()
        monkeypatch.setattr(challenge, "utc_now", lambda: now + timedelta(seconds=601))
    else:
        body["confirmed"] = True
    response = post(strategy_browser, "/api/v1/manual-confirmations/commit/", body, "attack")
    assert response.status_code in (400, 409)
    from pam.accounts.models import BondHoldingRevision
    assert BondHoldingRevision.objects.count() == 1


def test_multiple_creates_in_one_confirmation_duplicate_identity_and_sparse_carry(strategy_browser):
    from pam.accounts.models import BondHoldingRevision
    value = candidate(quantity=converted())
    value["changes"].extend(candidate(code="SYNTH-BOND-B")["changes"])
    duplicate = deepcopy(value)
    duplicate["changes"][1]["bond_code"] = duplicate["changes"][0]["bond_code"]
    assert preview(strategy_browser, duplicate).status_code == 409
    first, _ = accept(strategy_browser, value)
    assert len(first["holdings"]) == 2 and len({r["confirmation_id"] for r in first["holdings"]}) == 1
    later, _ = accept(strategy_browser, candidate(code="SYNTH-BOND-C"), key="unselected")
    old = first["holdings"][0]
    carry = {"schema_version": 1, "module": "bond", "period": "2026-10", "as_of": "2026-10-01",
        "changes": [], "carry_forward": [{"holding_id": old["holding_id"], "confirmation_id": first["id"], "include_dca": False}], "dca_changes": []}
    bases = {old["holding_id"]: {"holding_revision": old["revision_id"], "dca_revision": None}}
    second, _ = accept(strategy_browser, carry, bases, key="sparse-carry")
    assert second["carry_from"] == first["id"] and second["carry_from"] != later["id"]
    assert BondHoldingRevision.objects.count() == 4


def test_archive_honors_module_with_colliding_fund_and_bond_uuid(strategy_browser):
    from pam.accounts.models import Holding, BondHolding
    fund = fund_candidate("gold", dca=False)
    bond = candidate(quantity=direct("0"), cost="0")
    identity = bond["changes"][0]["holding_id"]
    fund["changes"][0]["holding_id"] = identity
    original_fund, _ = accept(strategy_browser, fund, key="fund")
    original_bond, _ = accept(strategy_browser, bond, key="bond")
    value, bases = revise(original_bond)
    value["changes"] = [{"operation": "ARCHIVE", "holding_id": identity}]
    route = f"/api/v1/holdings/{identity}/archive/"
    binding = preview(strategy_browser, value, bases, route=route+"preview/").json()["data"]
    assert post(strategy_browser, route+"commit/", commit_body(binding), "bond-archive").status_code == 201
    assert BondHolding.objects.get().archived_at is not None and Holding.objects.get().archived_at is None


def test_equity_confirmation_does_not_refresh_bond_and_context_stays_read_only(strategy_browser):
    first, _ = accept(strategy_browser, candidate())
    accept(strategy_browser, fund_candidate(), key="equity")
    before = strategy_browser.get("/api/v1/manual-confirmations/context/?module=bond&period=2026-10").json()["data"]
    after = strategy_browser.get("/api/v1/manual-confirmations/context/?module=bond&period=2026-10").json()["data"]
    assert before == after and before["last_confirmation"]["id"] == first["id"]
    assert before["last_confirmation"]["confirmed_at"] == first["confirmed_at"]


def test_bond_uses_real_owner_csrf_session_and_has_no_write_shortcuts(strategy_browser):
    from django.test import Client
    assert Client().get("/api/v1/manual-confirmations/context/?module=bond&period=2026-10").status_code == 403
    assert strategy_browser.post("/api/v1/manual-confirmations/preview/", {}, content_type="application/json").status_code == 403
    binding = preview(strategy_browser, candidate()).json()["data"]
    other = Client(enforce_csrf_checks=True)
    token = other.get("/auth/csrf/").json()["csrfToken"]
    assert other.post("/auth/login/", {"username": "owner", "password": "Test-only owner passphrase 920!"},
        content_type="application/json", HTTP_X_CSRFTOKEN=token).status_code == 200
    assert post(other, "/api/v1/manual-confirmations/commit/", commit_body(binding), "session").status_code == 409
    from pam.accounts.funds import digest
    tampered = commit_body(binding)
    tampered["candidate"]["changes"][0]["quantity"] = direct("1500")
    tampered["content_hash"] = digest(tampered["candidate"])
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", tampered, "tamper").status_code == 409
    for suffix in ("bond/trade/", "bond/buy/", "bond/sell/", "order/", "redeem/"):
        assert post(strategy_browser, "/api/v1/"+suffix, {}).status_code == 404
    first, _ = accept(strategy_browser, candidate(), key="real")
    for method in ("put", "patch", "delete"):
        assert getattr(strategy_browser, method)("/api/v1/holdings/"+first["holdings"][0]["holding_id"]+"/",
            {}, content_type="application/json", HTTP_X_CSRFTOKEN=strategy_browser.cookies["csrftoken"].value).status_code == 404


@pytest.mark.parametrize("code", ["../BOND", "B"*33, "", "lower-case", "债券", "A B"])
def test_bond_code_is_a_bounded_account_identity(strategy_browser, code):
    assert preview(strategy_browser, candidate(code=code)).status_code == 400


def test_nonempty_carry_dca_and_nonnull_dca_base_rejected(strategy_browser):
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first)
    bases[next(iter(bases))]["dca_revision"] = first["holdings"][0]["revision_id"]
    assert preview(strategy_browser, value, bases).status_code == 400
    value["changes"] = []
    value["carry_forward"] = [{"holding_id": first["holdings"][0]["holding_id"], "confirmation_id": first["id"], "include_dca": True}]
    assert preview(strategy_browser, value, {}).status_code == 400
