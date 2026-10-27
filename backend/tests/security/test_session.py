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

    assert Path(connection.settings_dict["NAME"]).is_file()
    assert ":memory:" not in str(connection.settings_dict["NAME"])
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode")
        assert cursor.fetchone()[0] == "delete"
        cursor.execute("PRAGMA foreign_keys")
        assert cursor.fetchone()[0] == 1
    assert set(connection.introspection.table_names()) == {
        "django_migrations", "django_content_type", "auth_user", "auth_group",
        "auth_permission", "auth_group_permissions", "auth_user_groups", "auth_user_user_permissions",
        "django_session", "authentication_loginattempt",
        "core_systemstate", "core_coreaudit", "core_apimutationreceipt",
        "history_monthlysnapshot", "history_monthlysnapshotitem",
        "history_historicalreport", "history_historicalreportitem", "history_historycorrectionrun",
        "history_snapshotamendment", "history_reportamendment",
        "history_historicalreplayevidence", "history_historicalevidencerelease",
        "calculation_inputcapture", "calculation_captureclosure", "calculation_valuationrun",
        "calculation_calculatedmetric", "calculation_riskassessment", "calculation_finding",
        "calculation_resolvedriskevent", "calculation_currentassessment", "calculation_exactreplayevidence",
        "strategy_strategyversion", "strategy_strategyparameter",
        "strategy_strategyactivation", "strategy_goaldefinition",
        "accounts_fundinstrument", "accounts_holding", "accounts_holdingrevision",
        "accounts_dcaplan", "accounts_dcaplanrevision", "accounts_accountconfirmation",
        "accounts_bondinstrument", "accounts_bondholding", "accounts_bondholdingrevision",
        "accounts_cashposition", "accounts_cashpositionrevision",
        "market_marketsource", "market_retentionpolicy", "market_marketstate",
        "market_rawbody", "market_rawmarketevidence", "market_observation",
        "market_rawbodywriteintent",
        "market_evidenceparse", "market_bodyreference", "market_protectionowner",
        "market_retentionpin", "market_pinrelease", "market_activescope",
        "market_sourcevalidationrecord",
        "market_sourceadmission", "market_fundmetadatarevision",
        "market_bondsourceadmission", "market_bondinstrumentrevision",
        "market_bondrevisionevidence", "market_bondenrichmentrequest",
        "market_bondcollectionfailure",
        "market_bondquotesnapshot", "market_bondquoteside", "market_bondquotepublication",
        "market_bondquotecurrent", "market_bondquoterefreshstate",
        "market_funduniversesnapshot", "market_funduniversemember",
        "market_funduniverseartifact", "market_funduniversepublication",
        "market_funduniversecurrent", "market_funduniversevalidationwindow",
        "market_funduniversevalidationclosure",
        "market_purchaseconstraintobservation", "market_purchaseconstraintartifact",
        "market_purchaseconstraintvalidationwindow", "market_purchaseconstraintvalidationclosure",
        "market_sourcerefreshpolicy", "market_sourcerefreshstate", "market_sourcerefreshattempt",
        "jobs_jobdefinition", "jobs_jobrun", "jobs_jobattempt", "jobs_jobbatch",
        "jobs_schedulerlease", "jobs_schedulerheartbeat", "jobs_maintenancerecord", "jobs_systemsetting",
            "backup_backuprecord", "backup_backuplease", "backup_restoretestrecord",
    }
