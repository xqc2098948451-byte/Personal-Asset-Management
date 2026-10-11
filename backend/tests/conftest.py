"""All authentication integration tests run migrations against a file database."""

import pytest

pytest_plugins = ["tests.strategy_conftest"]


def pytest_collection_modifyitems(items):
    # WU-002 transaction tests flush only their original authentication tables.
    # Immutable WU-004 seed rows must never be deleted, even by test teardown.
    auth_apps = ["django.contrib.auth", "django.contrib.contenttypes",
                 "django.contrib.sessions", "pam.authentication"]
    for item in items:
        marker = item.get_closest_marker("django_db")
        if (item.path.parent.name == "security" and marker is not None
                and marker.kwargs.get("transaction") and "available_apps" not in marker.kwargs):
            item.add_marker(pytest.mark.django_db(**{**marker.kwargs, "available_apps": auth_apps}), append=False)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item):
    marker = item.get_closest_marker("django_db")
    if item.path.parent.name != "security" or marker is None or not marker.kwargs.get("available_apps"):
        return (yield)
    from unittest.mock import patch
    from django.db.backends.sqlite3.operations import DatabaseOperations

    original_flush = DatabaseOperations.sql_flush

    def flush_auth_tables(self, style, tables, *, reset_sequences=False, allow_cascade=False):
        # Django subset teardown requests allow_cascade=True. SQLite expands that
        # by schema FKs, including immutable tables even when created_by is NULL.
        # Only these auth tests opt out; all original auth tables are still flushed.
        return original_flush(self, style, tables, reset_sequences=reset_sequences, allow_cascade=False)

    with patch.object(DatabaseOperations, "sql_flush", flush_auth_tables):
        return (yield)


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
