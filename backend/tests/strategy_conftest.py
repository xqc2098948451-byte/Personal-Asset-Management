"""Isolated file DB fixtures; immutable seeds are never flushed/deleted."""

import pytest
from django.core.management import call_command
from django.db import connection, connections
from django.test import Client


@pytest.fixture
def strategy_disk(tmp_path, django_db_blocker):
    original_name = connection.settings_dict["NAME"]
    connections.close_all()
    database = tmp_path / "strategy.scratch.sqlite3"
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            call_command("migrate", verbosity=0, interactive=False)
            yield database
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original_name


@pytest.fixture
def strategy_owner(strategy_disk, monkeypatch):
    from django.contrib.auth import get_user_model
    monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
    call_command("bootstrap_owner", verbosity=0)
    return get_user_model().objects.get(username="owner")


@pytest.fixture
def strategy_browser(strategy_owner):
    browser = Client(enforce_csrf_checks=True)
    token = browser.get("/auth/csrf/").json()["csrfToken"]
    response = browser.post("/auth/login/", {"username": "owner", "password": "Test-only owner passphrase 920!"},
                            content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200
    return browser
