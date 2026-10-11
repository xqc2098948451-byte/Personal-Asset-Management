"""All authentication integration tests run migrations against a file database."""

import pytest


@pytest.fixture(autouse=True)
def synthetic_auth_key(settings):
    # Synthetic test configuration only; no operator or production secret is created.
    settings.SECRET_KEY = "wu-002-synthetic-test-key-not-for-any-real-owner-or-deployment"
    settings.PAM_AUTH_KEY_CONFIGURED = True


@pytest.fixture(scope="session")
def django_db_modify_db_settings(django_db_modify_db_settings_parallel_suffix, tmp_path_factory):
    from django.conf import settings

    database = tmp_path_factory.mktemp("auth-db") / "auth-test.scratch.sqlite3"
    settings.DATABASES["default"]["TEST"]["NAME"] = str(database)


@pytest.fixture
def owner(db, monkeypatch):
    from django.core.management import call_command

    monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
    call_command("bootstrap_owner")
    from django.contrib.auth import get_user_model

    return get_user_model().objects.get(username="owner")


@pytest.fixture
def browser():
    from django.test import Client

    return Client(enforce_csrf_checks=True)


@pytest.fixture
def csrf(browser):
    return browser.get("/auth/csrf/").json()["csrfToken"]


@pytest.fixture
def signed_in(owner, browser, csrf):
    response = browser.post(
        "/auth/login/",
        {"username": "owner", "password": "Test-only owner passphrase 920!"},
        content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert response.status_code == 200
    return browser
