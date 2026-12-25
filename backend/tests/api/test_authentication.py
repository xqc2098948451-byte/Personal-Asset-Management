"""Authentication boundary tests use the real Django CSRF middleware."""

from django.test import Client
import pytest


def login(browser, token, username="owner", password="Test-only owner passphrase 920!", **extra):
    return browser.post("/auth/login/", {"username": username, "password": password},
                        content_type="application/json", HTTP_X_CSRFTOKEN=token, **extra)


def test_csrf_bootstrap_sets_cookie_and_masked_token():
    response = Client(enforce_csrf_checks=True).get("/auth/csrf/")
    assert response.status_code == 200
    assert len(response.json()["csrfToken"]) == 64
    assert response.cookies["csrftoken"]["samesite"] == "Lax"
    assert response["Cache-Control"] == "no-store"


def test_bad_csrf_is_rejected_before_credentials(owner, browser, csrf):
    response = login(browser, "a" * 64)
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"
    from pam.authentication.models import LoginAttempt
    assert LoginAttempt.objects.count() == 0


def test_valid_csrf_reaches_credential_validation(owner, browser, csrf):
    response = login(browser, csrf, password="wrong")
    assert response.status_code == 403
    assert response.json()["code"] == "INVALID_CREDENTIALS"


def test_unknown_account_and_wrong_password_have_identical_failure(owner, browser, csrf):
    known = login(browser, csrf, password="wrong").json()
    unknown = login(browser, csrf, username="does-not-exist").json()
    known.pop("request_id")
    unknown.pop("request_id")
    assert known == unknown
    assert set(known) == {"code", "message", "field_errors"}


def test_login_and_session_expose_only_minimal_auth_state(owner, browser, csrf):
    response = login(browser, csrf)
    assert response.status_code == 200
    assert response.json() == {"authenticated": True}
    assert browser.get("/auth/session/").json() == {"authenticated": True}
    cookie = response.cookies["sessionid"]
    assert cookie["httponly"] and cookie["samesite"] == "Lax"
    assert not cookie["secure"]
    assert "Access-Control-Allow-Origin" not in response


def test_anonymous_session_is_protected_and_error_has_no_details(browser):
    response = browser.get("/auth/session/")
    assert response.status_code == 403
    assert response.json()["code"] == "AUTH_REQUIRED"
    assert set(response.json()) == {"code", "message", "field_errors", "request_id"}
    assert response["Cache-Control"] == "no-store"
    for secret in [b"Traceback", b"SECRET_KEY", b"sqlite", b"password", b"session_key"]:
        assert secret not in response.content


@pytest.mark.parametrize("path", [
    "/register", "/register/", "/signup", "/signup/", "/auth/register", "/auth/register/",
    "/auth/signup/", "/admin/", "/auth/password-reset/", "/auth/password_reset/",
    "/password-reset/", "/auth/reset/", "/auth/token/", "/api/token/", "/health/", "/health/details/",
])
def test_forbidden_public_routes_do_not_exist(browser, path):
    assert browser.get(path).status_code == 404
    assert browser.post(path, {}, content_type="application/json").status_code == 404


def test_capital_alias_requires_authentication(browser):
    response = browser.get("/api/v1/strategy/capital/")
    assert response.status_code == 403
    assert response.json()["code"] == "AUTH_REQUIRED"


def test_production_route_inventory_contains_shell_and_authorized_strategies():
    from django.urls import get_resolver

    assert {str(pattern.pattern) for pattern in get_resolver().url_patterns} == {
        "alive/", "auth/csrf/", "auth/login/", "auth/logout/", "auth/session/",
        "api/v1/strategies/", "api/v1/strategy/capital/", "api/v1/",
    }


@pytest.mark.parametrize("path", ["/alive/", "/auth/csrf/", "/auth/session/"])
def test_security_headers_and_no_open_cors(browser, path):
    response = browser.get(path)
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "same-origin"
    assert response["X-Frame-Options"] == "DENY"
    csp = response["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert response["Cache-Control"] == "no-store"
    assert "Access-Control-Allow-Origin" not in response


def test_logout_requires_post_and_csrf(signed_in):
    assert signed_in.get("/auth/logout/").status_code == 405
    response = signed_in.post("/auth/logout/")
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"
    assert signed_in.get("/auth/session/").status_code == 200


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_authenticated_write_without_csrf_is_rejected(signed_in, settings, method):
    settings.ROOT_URLCONF = "tests.auth_urls"
    response = getattr(signed_in, method)("/api/v1/protected/", {}, content_type="application/json")
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"


def test_default_protected_boundary_and_valid_owner_write(signed_in, settings):
    settings.ROOT_URLCONF = "tests.auth_urls"
    assert Client(enforce_csrf_checks=True).get("/api/v1/protected/").status_code == 403
    assert signed_in.get("/api/v1/protected/").status_code == 200
    token = signed_in.get("/auth/csrf/").json()["csrfToken"]
    assert signed_in.post("/api/v1/protected/", {}, content_type="application/json",
                          HTTP_X_CSRFTOKEN=token).status_code == 200


def test_second_builtin_user_cannot_cross_owner_boundary(signed_in, settings):
    from django.contrib.auth import get_user_model

    settings.ROOT_URLCONF = "tests.auth_urls"
    second = get_user_model().objects.create_user(username="second", password="Second test-only passphrase!")
    assert signed_in.get("/api/v1/protected/").status_code == 403
    intruder = Client(enforce_csrf_checks=True)
    intruder.force_login(second)
    assert intruder.get("/api/v1/protected/").status_code == 403


def test_cross_origin_login_is_rejected(owner, browser, csrf):
    response = login(browser, csrf, HTTP_ORIGIN="https://outside.invalid")
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"


@pytest.mark.parametrize("body", ['{', '[]', '{"username": 2, "password": null}',
                                 '{"username": "owner", "password": ""}'])
def test_malformed_login_has_safe_machine_error(owner, browser, csrf, body):
    response = browser.post("/auth/login/", body, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_REQUEST"


def test_unknown_host_is_safe_json_even_on_auth_route(browser):
    response = browser.get("/auth/csrf/", HTTP_HOST="outside.invalid")
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_HOST"
    assert response["Cache-Control"] == "no-store"


def test_bearer_token_is_not_an_authentication_mechanism(browser):
    response = browser.get("/auth/session/", HTTP_AUTHORIZATION="Bearer not-a-real-token")
    assert response.status_code == 403
    assert response.json()["code"] == "AUTH_REQUIRED"


def test_https_cookie_attributes_on_real_login(owner, browser, settings):
    settings.SESSION_COOKIE_SECURE = settings.CSRF_COOKIE_SECURE = True
    bootstrap = browser.get("/auth/csrf/", secure=True, HTTP_HOST="localhost")
    assert bootstrap.cookies["csrftoken"]["secure"]
    response = login(browser, bootstrap.json()["csrfToken"], secure=True,
                     HTTP_HOST="localhost", HTTP_ORIGIN="https://localhost")
    assert response.status_code == 200
    assert response.cookies["sessionid"]["secure"]
    assert response.cookies["sessionid"]["httponly"]


@pytest.mark.parametrize("mode,secure", [("loopback_http", False), ("https", True)])
def test_transport_environment_selects_both_secure_cookies(mode, secure):
    import json
    import os
    import subprocess
    import sys

    environment = dict(os.environ, PAM_TRANSPORT_MODE=mode)
    result = subprocess.run([sys.executable, "-c",
        "import json; from pam.config import settings; "
        "print(json.dumps([settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE]))"],
        env=environment, capture_output=True, text=True, timeout=10, check=True)
    assert json.loads(result.stdout) == [secure, secure]


def test_authentication_fails_closed_without_explicit_stable_key(owner, browser, csrf, settings):
    settings.PAM_AUTH_KEY_CONFIGURED = False
    response = login(browser, csrf)
    assert response.status_code == 503
    assert response.json()["code"] == "AUTH_UNAVAILABLE"
    assert browser.get("/alive/").status_code == 200


def test_anonymous_login_without_csrf_is_json_rejection():
    response = Client(enforce_csrf_checks=True).post(
        "/auth/login/", {"username": "owner", "password": "test-only"},
        content_type="application/json",
    )
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"
    assert response["Cache-Control"] == "no-store"
