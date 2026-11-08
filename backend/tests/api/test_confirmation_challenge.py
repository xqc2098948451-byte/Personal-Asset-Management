"""Typed account API, binding and high-impact security contracts."""

from copy import deepcopy
from datetime import timedelta
import pytest
from tests.account_fixtures import accept, candidate, commit_body, money, post, preview, quantity, revise


@pytest.mark.parametrize("path,value", [
    (("module",), "bond"), (("module",), "cash"), (("module",), []),
    (("changes", 0, "bucket"), "other"), (("changes", 0, "fund_code"), "../invalid"),
    (("changes", 0, "fund_code"), "X" * 33), (("changes", 0, "units", "value"), 1.5),
    (("changes", 0, "units", "value"), "-1"), (("changes", 0, "units", "value"), "0.0000001"),
    (("changes", 0, "units", "unit"), "CNY"), (("changes", 0, "total_cost", "value"), "-1"),
    (("changes", 0, "total_cost", "value"), "0.001"), (("changes", 0, "total_cost", "value"), 1.5),
    (("period",), "2026-13"), (("as_of",), "2026-09-31"), (("schema_version",), True),
    (("dca_changes", 0, "frequency", "kind"), "CRON"), (("dca_changes", 0, "active"), "true"),
    (("dca_changes", 0, "amount", "value"), "-1"),
])
def test_invalid_input_rejected_without_mutation(strategy_browser, path, value):
    data = candidate()
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    response = preview(strategy_browser, data)
    assert response.status_code == 400, response.content
    from pam.core.transactions import read_generation
    assert read_generation() == 0


@pytest.mark.parametrize("field", ["nav", "manager", "benchmark", "official_currency", "qdii_status", "purchase_limit", "credentials"])
def test_public_or_credential_fields_are_never_account_facts(strategy_browser, field):
    data = candidate()
    data["changes"][0][field] = "synthetic-invalid"
    assert preview(strategy_browser, data).status_code == 400
    data = candidate()
    data["dca_changes"][0][field] = "synthetic-invalid"
    assert preview(strategy_browser, data).status_code == 400


def test_gold_bucket_rejected_and_zero_cost_and_units_allowed(strategy_browser):
    data = candidate("gold")
    data["changes"][0]["bucket"] = "sp500"
    assert preview(strategy_browser, data).status_code == 400
    data = candidate()
    data["changes"][0].update(units=quantity("0"), total_cost=money("0"))
    binding = preview(strategy_browser, data).json()["data"]
    assert binding["high_impact"] and binding["challenge"]
    response = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "zero")
    assert response.status_code == 201


@pytest.mark.parametrize("cost,units,reason", [("1001", "12.345678", "TOTAL_COST_CHANGE_REVIEW_REQUIRED"),
    ("1000.25", "0", "UNITS_ZERO")])
def test_high_impact_requires_separate_bound_challenge(strategy_browser, cost, units, reason):
    accepted, _ = accept(strategy_browser, candidate())
    data, bases = revise(accepted, cost=cost, units=units)
    binding = preview(strategy_browser, data, bases).json()["data"]
    assert reason in [item["reason"] for item in binding["high_impact"]]
    missing = commit_body(binding)
    missing["challenge"] = None
    response = post(strategy_browser, "/api/v1/manual-confirmations/commit/", missing, "high-impact")
    assert response.status_code == 409 and response.json()["code"] == "CHALLENGE_REQUIRED"
    wrong = deepcopy(missing)
    wrong["challenge"] = binding["preview_binding"]
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", wrong, "high-impact").status_code == 409
    wrong["confirmed"] = True
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", wrong, "high-impact").status_code == 400
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "high-impact").status_code == 201


def test_preview_expiration_and_session_binding(strategy_browser, monkeypatch):
    from pam.accounts import challenge
    binding = preview(strategy_browser, candidate()).json()["data"]
    now = challenge.utc_now()
    monkeypatch.setattr(challenge, "utc_now", lambda: now + timedelta(seconds=601))
    response = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "expired")
    assert response.status_code == 409 and response.json()["code"] == "PREVIEW_EXPIRED"


def test_csrf_owner_only_methods_and_closed_routes(strategy_browser, strategy_owner):
    from django.test import Client
    paths = ["/api/v1/manual-confirmations/context/?module=equity&period=2026-09",
        "/api/v1/manual-confirmations/preview/", "/api/v1/manual-confirmations/commit/"]
    for path in paths:
        assert Client().get(path).status_code == 403
    assert strategy_browser.post(paths[1], {}, content_type="application/json").status_code == 403
    assert strategy_browser.get(paths[1]).status_code == 405
    # WU024 now exposes the read route; this fixture has no published assessment.
    holdings = strategy_browser.get("/api/v1/holdings/")
    assert holdings.status_code == 503
    assert holdings.json()["code"] == "CURRENT_ASSESSMENT_UNAVAILABLE"
    for method in ("put", "patch", "delete"):
        assert getattr(strategy_browser, method)("/api/v1/holdings/00000000-0000-0000-0000-000000000001/",
            {}, content_type="application/json", HTTP_X_CSRFTOKEN=strategy_browser.cookies["csrftoken"].value).status_code == 404


def test_binding_tamper_and_new_owner_session_rejected(strategy_browser):
    from pam.accounts.funds import digest
    binding = preview(strategy_browser, candidate()).json()["data"]
    changed = commit_body(binding)
    changed["candidate"]["changes"][0]["total_cost"]["value"] = "2500"
    changed["content_hash"] = digest(changed["candidate"])
    response = post(strategy_browser, "/api/v1/manual-confirmations/commit/", changed, "tampered")
    assert response.status_code == 409 and response.json()["code"] == "INVALID_PREVIEW"
    wrong = commit_body(binding)
    wrong["preview_binding"] = wrong["preview_binding"][:-1] + ("a" if wrong["preview_binding"][-1] != "a" else "b")
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", wrong, "bad-signature").status_code == 409
    from django.test import Client
    other = Client(enforce_csrf_checks=True)
    token = other.get("/auth/csrf/").json()["csrfToken"]
    assert other.post("/auth/login/", {"username": "owner", "password": "Test-only owner passphrase 920!"},
        content_type="application/json", HTTP_X_CSRFTOKEN=token).status_code == 200
    assert post(other, "/api/v1/manual-confirmations/commit/", commit_body(binding), "new-session").status_code == 409


@pytest.mark.parametrize("body", ['{"candidate":{},"candidate":{},"base_revisions":{},"base_generation":0}',
    '{"candidate":NaN,"base_revisions":{},"base_generation":0}', '[]', '{'])
def test_invalid_json_and_duplicate_keys_rejected(strategy_browser, body):
    response = strategy_browser.post("/api/v1/manual-confirmations/preview/", body, content_type="application/json",
        HTTP_X_CSRFTOKEN=strategy_browser.cookies["csrftoken"].value)
    assert response.status_code == 400 and response.json()["code"] == "INVALID_REQUEST"


def test_high_impact_challenge_tampering_and_expiry_do_not_consume_preview(strategy_browser, monkeypatch):
    from pam.accounts import challenge
    from pam.core.transactions import read_generation
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, cost="2000")
    binding = preview(strategy_browser, value, bases).json()["data"]
    wrong = commit_body(binding)
    wrong["challenge"] = wrong["challenge"][:-1] + ("a" if wrong["challenge"][-1] != "a" else "b")
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", wrong, "challenge").status_code == 409
    now = challenge.utc_now()
    with monkeypatch.context() as patch:
        patch.setattr(challenge, "utc_now", lambda: now + timedelta(seconds=601))
        assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "challenge").json()["code"] == "PREVIEW_EXPIRED"
    assert read_generation() == 1
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "challenge").status_code == 201


def test_account_route_inventory_includes_only_manual_and_settlement_routes():
    from pam.accounts.api import urlpatterns
    assert {str(pattern.pattern) for pattern in urlpatterns} == {
        "investments/preview/", "investments/settlements/", "investments/abandon/",
        "manual-confirmations/context/", "manual-confirmations/preview/", "manual-confirmations/commit/",
        "holdings/<uuid:holding_id>/archive/preview/", "holdings/<uuid:holding_id>/archive/commit/"}


@pytest.mark.parametrize("field", ["units", "total_cost"])
def test_extreme_decimal_exponent_is_stable_input_error(strategy_browser, field):
    value = candidate()
    value["changes"][0][field]["value"] = "1e9999999999999999999999999999999999"
    strategy_browser.raise_request_exception = False
    response = preview(strategy_browser, value)
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_EXACT_VALUE"


def test_duplicate_fund_identity_inside_candidate_is_rejected_at_preview(strategy_browser):
    from uuid import uuid4
    value = candidate()
    second = deepcopy(value["changes"][0])
    second["holding_id"] = str(uuid4())
    value["changes"].append(second)
    response = preview(strategy_browser, value)
    assert response.status_code == 409 and response.json()["code"] == "HOLDING_IDENTITY_CONFLICT"
