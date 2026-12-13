"""Owner-only immutable strategy API with real CSRF and safe conflict codes."""

import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import resolve, Resolver404

from tests.strategy_fixtures import changed_candidate


def post(browser, route, body, key=None, csrf=True):
    headers = {"HTTP_X_CSRFTOKEN": browser.cookies["csrftoken"].value} if csrf else {}
    if key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    return browser.post(route, body, content_type="application/json", **headers)


def preview_body(browser):
    response = browser.get("/api/v1/strategies/current/")
    assert response.status_code == 200
    current = response.json()
    return {"candidate": changed_candidate(), "base_version": current["strategy_version_id"],
            "base_generation": current["data_generation"]}


def write_body(browser):
    response = post(browser, "/api/v1/strategies/preview/", preview_body(browser))
    assert response.status_code == 200, response.content
    preview = response.json()["data"]
    return {key: preview[key] for key in ("candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge")}


@pytest.mark.parametrize("route", ["/api/v1/strategies/", "/api/v1/strategies/current/", "/api/v1/strategies/ec2e96e1-4503-5e47-b6db-b3f43e40df28/"])
def test_anonymous_read_denied(strategy_disk, route):
    response = Client().get(route)
    assert response.status_code == 403
    assert response.json()["code"] == "AUTH_REQUIRED"
    assert set(response.json()) == {"code", "message", "field_errors", "request_id"}


def test_owner_full_version_reads_stable_pages_and_safe_metadata(strategy_browser):
    browser = strategy_browser
    current = browser.get("/api/v1/strategies/current/").json()
    assert current["data_generation"] == 0
    version = current["data"]
    assert version["source"] == "INITIAL"
    assert version["configuration"]["goal"]["target_assets"] is None
    detail = browser.get(f'/api/v1/strategies/{version["id"]}/')
    assert detail.status_code == 200 and detail.json()["data"] == version
    assert detail.headers["Cache-Control"] == "no-store"
    serialized = json.dumps(version)
    assert all(key not in serialized for key in ("challenge", "session", "idempotency_key", "request_hash", "SECRET_KEY"))
    page = browser.get("/api/v1/strategies/?limit=1&offset=0").json()
    assert page["data"][0]["id"] == version["id"]
    assert page["pagination"] == {"limit": 1, "offset": 0, "count": 1, "has_more": False, "next_cursor": None}


@pytest.mark.parametrize("route", ["/api/v1/strategies/preview/", "/api/v1/strategies/"])
def test_post_missing_csrf_denied(strategy_browser, route):
    response = post(strategy_browser, route, {}, csrf=False)
    assert response.status_code == 403 and response.json()["code"] == "CSRF_FAILED"


def test_valid_owner_preview_and_create_then_read_old_version(strategy_browser):
    browser = strategy_browser
    old = browser.get("/api/v1/strategies/current/").json()["data"]
    body = write_body(browser)
    assert browser.get("/api/v1/strategies/current/").json()["data_generation"] == 0
    response = post(browser, "/api/v1/strategies/", body, "http-version-1")
    assert response.status_code == 201, response.content
    result = response.json()
    new = result["data"]
    assert new["parent_version"] == old["id"]
    assert result["data_generation"] == 1
    assert browser.get("/api/v1/strategies/current/").json()["data"]["id"] == new["id"]
    assert browser.get(f'/api/v1/strategies/{old["id"]}/').json()["data"] == old
    replay = post(browser, "/api/v1/strategies/", body, "http-version-1")
    assert replay.status_code == 200
    assert replay.json()["data"]["id"] == new["id"]
    conflict = post(browser, "/api/v1/strategies/", body, "http-version-2")
    assert conflict.status_code == 409 and conflict.json()["code"] == "PREVIEW_CONSUMED"
    page = browser.get("/api/v1/strategies/?limit=1&offset=0").json()
    second = browser.get("/api/v1/strategies/?limit=1&offset=1").json()
    assert page["data"][0]["id"] == new["id"] and second["data"][0]["id"] == old["id"]


def test_stale_tabs_have_stable_version_and_generation_conflicts(strategy_browser):
    from pam.core.transactions import bump_generation
    browser = strategy_browser
    first = write_body(browser)
    second = write_body(browser)
    assert post(browser, "/api/v1/strategies/", second, "tab-b").status_code == 201
    stale = post(browser, "/api/v1/strategies/", first, "tab-a")
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_VERSION"
    third = write_body(browser)
    bump_generation(1)
    stale = post(browser, "/api/v1/strategies/", third, "tab-c")
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_GENERATION"


@pytest.mark.parametrize("mutation", ["unknown", "float", "missing", "extra", "unit", "goal_example_key"])
def test_invalid_schema_safe_400(strategy_browser, mutation):
    body = preview_body(strategy_browser)
    if mutation == "unknown":
        body["candidate"]["parameters"]["secret"] = {"value": "private-value"}
    elif mutation == "float":
        body["candidate"]["parameters"]["allocation.equity.lower"]["value"] = 0.55
    elif mutation == "missing":
        del body["candidate"]["parameters"]["allocation.equity.upper"]
    elif mutation == "extra":
        body["secret"] = "private-value"
    elif mutation == "unit":
        body["candidate"]["parameters"]["allocation.equity.lower"]["unit"] = "percent"
    else:
        body["candidate"]["goal"]["birthday"] = "private-value"
    response = post(strategy_browser, "/api/v1/strategies/preview/", body)
    assert response.status_code == 400, response.content
    assert set(response.json()) == {"code", "message", "field_errors", "request_id"}
    assert b"private-value" not in response.content


def test_missing_idempotency_key_and_bad_json_rejected(strategy_browser):
    response = post(strategy_browser, "/api/v1/strategies/", write_body(strategy_browser))
    assert response.status_code == 400 and response.json()["code"] == "INVALID_IDEMPOTENCY_KEY"
    for body in ('{"candidate":1,"candidate":2}', '{"candidate":NaN}', '{', '[' * 1500):
        response = post(strategy_browser, "/api/v1/strategies/preview/", body)
        assert response.status_code == 400


@pytest.mark.parametrize("number", ["1e99999999999999999999999999", "1e-99999999999999999999999999", "0e99999999999999999999999999"])
def test_decimal_parser_overflow_returns_safe_schema_error(strategy_browser, number):
    body = preview_body(strategy_browser)
    body["candidate"]["parameters"]["allocation.equity.lower"]["value"] = number
    response = post(strategy_browser, "/api/v1/strategies/preview/", body)
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_STRATEGY_SCHEMA"
    assert set(response.json()) == {"code", "message", "field_errors", "request_id"}


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
@pytest.mark.parametrize("route", ["/api/v1/strategies/", "/api/v1/strategies/current/", "/api/v1/strategies/ec2e96e1-4503-5e47-b6db-b3f43e40df28/"])
def test_no_version_update_routes(strategy_browser, method, route):
    response = getattr(strategy_browser, method)(route, {}, content_type="application/json",
        HTTP_X_CSRFTOKEN=strategy_browser.cookies["csrftoken"].value)
    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"


def test_no_independent_goal_write_or_trade_route(strategy_browser):
    # WU024/WU025 own asset/goal GETs. Goal writes remain strategy versions.
    assert post(strategy_browser, '/api/v1/goals/', {}).status_code == 405
    for route in ("/api/v1/trades/", "/api/v1/orders/", "/api/v1/dca/"):
        with pytest.raises(Resolver404):
            resolve(route)
    response = strategy_browser.get(f"/api/v1/strategies/{uuid4()}/")
    assert response.status_code == 404 and response.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=bad", "unexpected=x", "limit=1&limit=2"])
def test_invalid_pagination_rejected(strategy_browser, query):
    response = strategy_browser.get("/api/v1/strategies/?" + query)
    assert response.status_code == 400


def test_v3_weights_and_independent_duration_publish_once_and_leave_old_snapshot_exact(strategy_browser):
    from tests.unit.test_strategy_schema import configured_candidate
    browser = strategy_browser
    old = browser.get('/api/v1/strategies/current/').json()
    value = configured_candidate()
    for key, number in {'target':'2.4', 'lower':'1', 'upper':'3'}.items():
        value['parameters']['bond.duration.' + key]['value'] = number
    request = {'candidate': value, 'base_version': old['strategy_version_id'], 'base_generation': old['data_generation']}
    preview = post(browser, '/api/v1/strategies/preview/', request)
    assert preview.status_code == 200, preview.content
    body = {key: preview.json()['data'][key] for key in ('candidate','base_version','base_generation','preview_id','content_hash','challenge')}
    saved = post(browser, '/api/v1/strategies/', body, 'v3-configurable-weights')
    assert saved.status_code == 201, saved.content
    data = saved.json()['data']
    assert data['configuration']['parameters']['bond.duration.target']['value'] == '2.4'
    assert data['configuration']['parameters']['bond.benchmark.curve.CYCC000']['value'] == '0.5'
    assert post(browser, '/api/v1/strategies/', body, 'v3-configurable-weights').json()['data']['id'] == data['id']
    assert browser.get('/api/v1/strategies/' + old['strategy_version_id'] + '/').json()['data'] == old['data']


def test_cursor_pages_break_timestamp_ties_by_descending_uuid(strategy_browser, monkeypatch):
    from pam.strategy.models import StrategyVersion

    route = "/api/v1/strategies/"
    browser = strategy_browser
    initial = StrategyVersion.objects.get()
    field = StrategyVersion._meta.get_field("created_at")
    monkeypatch.setattr(field, "pre_save", lambda instance, add: initial.created_at)
    created = post(browser, route, write_body(browser), "cursor-tie")
    assert created.status_code == 201, created.content
    assert StrategyVersion.objects.filter(created_at=initial.created_at).count() == 2
    first = browser.get(route, {"limit": 1}).json()
    cursor = first["pagination"]["next_cursor"]
    assert first["pagination"]["has_more"] and cursor
    assert browser.get(route, {"limit": 1, "offset": 0}).json()["pagination"] == first["pagination"]
    last = browser.get(route, {"limit": 1, "cursor": cursor}).json()
    assert last["pagination"] == {"limit": 1, "offset": None, "count": 2, "has_more": False, "next_cursor": None}
    assert [first["data"][0]["id"], last["data"][0]["id"]] == sorted(
        [str(initial.pk), created.json()["data"]["id"]], reverse=True)
    for query in ({"cursor": cursor, "offset": 0}, {"cursor": [cursor, cursor]},
                  {"cursor": cursor + "="}, {"cursor": ""}, {"cursor": "!"}, {"cursor": "A" * 92}):
        response = browser.get(route, query)
        assert response.status_code == 400 and response.json()["code"] == "INVALID_REQUEST"
