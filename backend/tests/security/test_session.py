"""Real DB sessions, rotation, server-side time limits, and SQLite mode."""

from datetime import timedelta

import pytest
from django.contrib.sessions.models import Session
from django.utils import timezone


def test_login_rotates_existing_session_and_csrf(owner, browser, csrf):
    session = browser.session
    session["test_prelogin"] = True
    session.save()
    old_key = session.session_key
    old_csrf_cookie = browser.cookies["csrftoken"].value
    response = browser.post("/auth/login/", {
        "username": "owner", "password": "Test-only owner passphrase 920!",
    }, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
    assert response.status_code == 200
    assert browser.session.session_key != old_key
    assert not Session.objects.filter(session_key=old_key).exists()
    assert response.cookies["csrftoken"].value != old_csrf_cookie


def test_logout_invalidates_replayed_cookie(signed_in):
    from django.test import Client

    stale = Client(enforce_csrf_checks=True)
    stale.cookies["sessionid"] = signed_in.cookies["sessionid"].value
    token = signed_in.get("/auth/csrf/").json()["csrfToken"]
    response = signed_in.post("/auth/logout/", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200 and response.json() == {"authenticated": False}
    assert not Session.objects.exists()
    assert stale.get("/auth/session/").status_code == 403


def test_same_owner_relogin_rotates_and_revokes_previous_cookie(signed_in):
    from django.test import Client

    old_key = signed_in.cookies["sessionid"].value
    stale = Client(enforce_csrf_checks=True)
    stale.cookies["sessionid"] = old_key
    token = signed_in.get("/auth/csrf/").json()["csrfToken"]
    response = signed_in.post("/auth/login/", {
        "username": "owner", "password": "Test-only owner passphrase 920!",
    }, content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200
    assert signed_in.cookies["sessionid"].value != old_key
    assert not Session.objects.filter(session_key=old_key).exists()
    assert stale.get("/auth/session/").status_code == 403


@pytest.mark.django_db(transaction=True)
def test_concurrent_revocation_at_response_save_is_json(signed_in, settings, caplog):
    settings.PAM_SESSION_IDLE_SECONDS = 60  # Exercise the response-save path.
    settings.ROOT_URLCONF = "tests.auth_urls"
    signed_in.raise_request_exception = False
    response = signed_in.get("/api/v1/revoke-during-request/")
    assert response.status_code == 403
    assert response.json()["code"] == "SESSION_EXPIRED"
    assert response["Cache-Control"] == "no-store"
    assert not Session.objects.exists()
    assert "Traceback" not in caplog.text


@pytest.mark.django_db(transaction=True)
def test_session_save_write_lock_is_bounded_json_and_recovers(signed_in, settings, caplog):
    from tests.auth_urls import held_writers

    settings.PAM_SESSION_IDLE_SECONDS = 60  # Exercise the response-save path.

    settings.ROOT_URLCONF = "tests.auth_urls"
    signed_in.raise_request_exception = False
    try:
        response = signed_in.get("/api/v1/lock-during-request/")
        assert response.status_code == 503
        assert response.json()["code"] == "AUTH_UNAVAILABLE"
        assert response["Cache-Control"] == "no-store"
        assert "Traceback" not in caplog.text
    finally:
        for writer in held_writers:
            writer.rollback()
            writer.close()
        held_writers.clear()
    assert signed_in.get("/auth/session/").status_code == 200


@pytest.mark.parametrize("elapsed,want", [(9, 200), (10, 403)])
def test_idle_expiry_is_checked_on_server(signed_in, settings, monkeypatch, elapsed, want):
    settings.PAM_SESSION_IDLE_SECONDS = 10
    settings.PAM_SESSION_ABSOLUTE_SECONDS = 100
    from pam.authentication.middleware import time

    monkeypatch.setattr("pam.authentication.middleware.time", lambda: time() + elapsed)
    response = signed_in.get("/auth/session/")
    assert response.status_code == want
    if want == 403:
        assert response.json()["code"] == "SESSION_EXPIRED"
        assert not Session.objects.exists()


def test_activity_extends_idle_but_not_absolute_lifetime(signed_in, settings, monkeypatch):
    settings.PAM_SESSION_IDLE_SECONDS = 10
    settings.PAM_SESSION_ABSOLUTE_SECONDS = 20
    from pam.authentication.middleware import time

    start = time()
    for elapsed in [8, 16, 19]:
        monkeypatch.setattr("pam.authentication.middleware.time", lambda: start + elapsed)
        assert signed_in.get("/auth/session/").status_code == 200
    monkeypatch.setattr("pam.authentication.middleware.time", lambda: start + 20)
    response = signed_in.get("/auth/session/")
    assert response.status_code == 403
    assert response.json()["code"] == "SESSION_EXPIRED"


def test_missing_timeout_metadata_fails_closed(signed_in):
    session = signed_in.session
    del session["_pam_started_at"]
    session.save()
    assert signed_in.get("/auth/session/").status_code == 403


def test_builtin_password_change_invalidates_old_session(signed_in, owner):
    owner.set_password("Changed independently test-only passphrase!")
    owner.save(update_fields=["password"])
    assert signed_in.get("/auth/session/").status_code == 403


def test_database_expiry_rejects_replayed_cookie(signed_in):
    Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))
    assert signed_in.get("/auth/session/").status_code == 403


def test_alive_stays_constant_even_with_invalid_or_expired_cookie(browser):
    browser.cookies["sessionid"] = "bogus-session-key"
    response = browser.get("/alive/")
    assert response.status_code == 200 and response.json() == {"status": "alive"}


@pytest.mark.django_db
def test_sqlite_auth_database_is_a_real_file_in_delete_mode():
    from pathlib import Path
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    assert Path(connection.settings_dict["NAME"]).is_file()
    assert ":memory:" not in str(connection.settings_dict["NAME"])
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode")
        assert cursor.fetchone()[0] == "delete"
        cursor.execute("PRAGMA foreign_keys")
        assert cursor.fetchone()[0] == 1
    migration_apps = MigrationExecutor(connection).loader.project_state().apps
    expected_tables = {
        model._meta.db_table
        for model in migration_apps.get_models(include_auto_created=True)
        if model._meta.can_migrate(connection)
    }
    assert set(connection.introspection.table_names()) == expected_tables | {"django_migrations"}


def test_read_heartbeat_boundary(signed_in, settings, monkeypatch):
    settings.PAM_SESSION_IDLE_SECONDS = 120
    seen = signed_in.session['_pam_last_seen']
    for elapsed in (0, 29, 30):
        monkeypatch.setattr('pam.authentication.middleware.time', lambda: seen + elapsed)
        response = signed_in.get('/auth/session/')
        assert response.status_code == 200
        assert ('sessionid' in response.cookies) == (elapsed == 30)
        assert signed_in.session['_pam_last_seen'] == (seen + 30 if elapsed == 30 else seen)
