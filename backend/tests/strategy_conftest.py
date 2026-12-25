"""Isolated file DB fixtures; immutable seeds are never flushed/deleted."""

import shutil

import pytest
from django.conf import settings
from django.core.management import call_command
from django.db import connection, connections
from django.test import Client


@pytest.fixture
def strategy_disk(tmp_path, django_db_blocker, request):
    target = getattr(request, "param", None)
    # API tests use independent file copies of the same fully migrated SQLite seed.
    # Keep targeted migration tests and non-SQLite fixtures on their original paths.
    database = tmp_path / "strategy.scratch.sqlite3"
    use_template = (target is None and connection.vendor == "sqlite" and request.path.parent.name == "api"
                    and "pam.managed_accounts" not in settings.INSTALLED_APPS)
    if use_template:
        shutil.copyfile(request.getfixturevalue("strategy_template"), database)
    original_name = connection.settings_dict["NAME"]
    connections.close_all()
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            if target is None:
                if not use_template:
                    call_command("migrate", verbosity=0, interactive=False)
            else:
                from django.core.management.sql import emit_post_migrate_signal
                from django.db.migrations.executor import MigrationExecutor
                executor = MigrationExecutor(connection)
                targets = [node for node in executor.loader.graph.leaf_nodes() if node[0] != target[0]]
                state = executor.migrate([*targets, target])
                emit_post_migrate_signal(verbosity=0, interactive=False, db=connection.alias, apps=state.apps)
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


@pytest.fixture
def normal_dca_evidence(monkeypatch):
    # Narrow fixture for tests of cash accounting after a verified purchase.
    from pam.market import announcement_checks

    code, identity = "017641", "synthetic-official-disclosure"
    constraint = dict(code=code, state="NORMAL", identity=identity, channel="ALL_CHANNELS")
    monkeypatch.setattr(announcement_checks, "_assessment_constraints", lambda owner_id, day, at: [constraint])

    def receipt(at, *, code):
        return {code: dict(identity=identity, state="OPEN", result="UNCHANGED_RECONFIRMED", checked_at=at)}

    monkeypatch.setattr(announcement_checks, "latest", receipt)
