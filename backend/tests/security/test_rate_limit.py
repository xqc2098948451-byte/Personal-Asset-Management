"""Credential throttling persists both dimensions and serializes concurrent writers."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.test import Client
from django.utils import timezone


def attempt(browser, token, *, ip="127.0.0.1", username="owner", password="wrong", **extra):
    return browser.post("/auth/login/", {"username": username, "password": password},
                        content_type="application/json", HTTP_X_CSRFTOKEN=token, REMOTE_ADDR=ip, **extra)


def test_account_limit_cannot_be_bypassed_by_ip_or_username(owner, browser, csrf, settings):
    settings.PAM_LOGIN_ACCOUNT_LIMIT = 2
    settings.PAM_LOGIN_IP_LIMIT = 10
    assert attempt(browser, csrf, ip="192.0.2.1").status_code == 403
    assert attempt(browser, csrf, ip="192.0.2.2", username="unknown").status_code == 403
    response = attempt(browser, csrf, ip="192.0.2.3", password="Test-only owner passphrase 920!")
    assert response.status_code == 429 and response.json()["code"] == "LOGIN_COOLDOWN"
    assert int(response["Retry-After"]) > 0
    from pam.authentication.models import LoginAttempt

    assert LoginAttempt.objects.get(dimension="account").failures == 2


def test_ip_limit_ignores_untrusted_forwarding_headers(owner, browser, csrf, settings):
    settings.PAM_LOGIN_ACCOUNT_LIMIT = 10
    settings.PAM_LOGIN_IP_LIMIT = 2
    for forwarded in ["192.0.2.11", "192.0.2.12"]:
        assert attempt(browser, csrf, HTTP_X_FORWARDED_FOR=forwarded,
                       HTTP_FORWARDED=f"for={forwarded}").status_code == 403
    assert attempt(browser, csrf, HTTP_X_FORWARDED_FOR="192.0.2.13").status_code == 429
    from pam.authentication.models import LoginAttempt

    assert LoginAttempt.objects.filter(dimension="ip").count() == 1
    assert attempt(browser, csrf, ip="192.0.2.14").status_code == 403


def test_cooldown_expires_and_success_resets_matching_buckets(owner, browser, csrf, settings, monkeypatch):
    settings.PAM_LOGIN_ACCOUNT_LIMIT = settings.PAM_LOGIN_IP_LIMIT = 2
    settings.PAM_LOGIN_COOLDOWN_SECONDS = 10
    start = timezone.now()
    monkeypatch.setattr("pam.authentication.views.now", lambda: start)
    assert attempt(browser, csrf).status_code == 403
    assert attempt(browser, csrf).status_code == 403
    assert attempt(browser, csrf).status_code == 429
    monkeypatch.setattr("pam.authentication.views.now", lambda: start + timedelta(seconds=10))
    assert attempt(browser, csrf, password="Test-only owner passphrase 920!").status_code == 200
    from pam.authentication.models import LoginAttempt

    assert list(LoginAttempt.objects.values_list("failures", flat=True)) == [0, 0]
    assert not LoginAttempt.objects.filter(cooldown_until__isnull=False).exists()


def test_success_does_not_clear_another_ip_cooldown(owner, browser, csrf, settings):
    settings.PAM_LOGIN_ACCOUNT_LIMIT = 10
    settings.PAM_LOGIN_IP_LIMIT = 1
    assert attempt(browser, csrf, ip="192.0.2.21").status_code == 403
    assert attempt(browser, csrf, ip="192.0.2.22", password="Test-only owner passphrase 920!").status_code == 200
    csrf = browser.get("/auth/csrf/").json()["csrfToken"]
    assert attempt(browser, csrf, ip="192.0.2.21").status_code == 429


def test_failure_window_allows_recovery_without_permanent_lock(owner, browser, csrf, settings, monkeypatch):
    settings.PAM_LOGIN_ACCOUNT_LIMIT = 2
    settings.PAM_LOGIN_FAILURE_WINDOW_SECONDS = 10
    start = timezone.now()
    monkeypatch.setattr("pam.authentication.views.now", lambda: start)
    assert attempt(browser, csrf).status_code == 403
    monkeypatch.setattr("pam.authentication.views.now", lambda: start + timedelta(seconds=10))
    assert attempt(browser, csrf).status_code == 403
    from pam.authentication.models import LoginAttempt

    assert LoginAttempt.objects.get(dimension="account").failures == 1


def test_attempt_records_contain_no_raw_password_username_or_ip(owner, browser, csrf):
    raw_username, raw_password, raw_ip = "nonexistent-user", "wrong-password-private", "192.0.2.31"
    assert attempt(browser, csrf, username=raw_username, password=raw_password, ip=raw_ip).status_code == 403
    from pam.authentication.models import LoginAttempt

    stored = str(list(LoginAttempt.objects.values()))
    for private_value in [raw_username, raw_password, raw_ip]:
        assert private_value not in stored


def test_stale_ip_records_are_pruned(owner, browser, csrf, monkeypatch):
    from pam.authentication.models import LoginAttempt

    start = timezone.now()
    LoginAttempt.objects.create(dimension="ip", identifier="old", failures=1,
                                last_attempt_at=start - timedelta(days=2))
    monkeypatch.setattr("pam.authentication.views.now", lambda: start)
    assert attempt(browser, csrf).status_code == 403
    assert not LoginAttempt.objects.filter(identifier="old").exists()


def test_account_cooldown_does_not_allocate_unbounded_new_ip_buckets(owner, browser, csrf, settings):
    from pam.authentication.models import LoginAttempt

    settings.PAM_LOGIN_ACCOUNT_LIMIT = 1
    assert attempt(browser, csrf).status_code == 403
    for index in range(10):
        assert attempt(browser, csrf, ip=f"192.0.2.{index + 60}").status_code == 429
    assert LoginAttempt.objects.filter(dimension="ip").count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_failures_never_overshoot_account_threshold(owner, settings):
    from django.db import close_old_connections
    from pam.authentication.models import LoginAttempt

    settings.PAM_LOGIN_ACCOUNT_LIMIT = 2
    settings.PAM_LOGIN_IP_LIMIT = 10
    barrier = Barrier(4)

    def worker(index):
        close_old_connections()
        browser = Client(enforce_csrf_checks=True)
        token = browser.get("/auth/csrf/").json()["csrfToken"]
        barrier.wait(timeout=10)
        try:
            return attempt(browser, token, ip=f"192.0.2.{index + 40}").status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(worker, range(4)))
    assert sorted(statuses) == [403, 403, 429, 429]
    assert LoginAttempt.objects.get(dimension="account").failures == 2


@pytest.mark.django_db(transaction=True)
def test_ip_cooldown_survives_fresh_processes_with_stable_key(owner, settings):
    from pathlib import Path
    import json
    import os
    import subprocess
    import sys
    from django.db import connection

    code = (
        # Keep Django's HTTP and audit logs off the response channel.
        "import django,json,sys; output=sys.stdout; sys.stdout=sys.stderr; django.setup(); "
        "from django.test import Client; password=sys.stdin.read(); "
        "c=Client(enforce_csrf_checks=True); "
        "token=c.get('/auth/csrf/',HTTP_HOST='localhost').json()['csrfToken']; "
        "r=c.post('/auth/login/',{'username':'owner','password':password},"
        "content_type='application/json',HTTP_X_CSRFTOKEN=token,HTTP_HOST='localhost',REMOTE_ADDR='192.0.2.99'); "
        "print(json.dumps({'status':r.status_code,'code':r.json().get('code')}),file=output)"
    )
    environment = dict(os.environ, DJANGO_SETTINGS_MODULE="pam.config.settings",
                       PAM_DB_PATH=str(connection.settings_dict["NAME"]),
                       PAM_SECRET_KEY=settings.SECRET_KEY, PAM_LOGIN_ACCOUNT_LIMIT="100", PAM_LOGIN_IP_LIMIT="1")
    environment.pop("PAM_AUTH_DB_PATH", None)
    def child(password, configured=True):
        child_environment = dict(environment)
        if not configured:
            child_environment.pop("PAM_SECRET_KEY")
        result = subprocess.run([sys.executable, "-c", code], input=password, env=child_environment,
                                cwd=Path(__file__).resolve().parents[2],
                                capture_output=True, text=True, timeout=15, check=True)
        return json.loads(result.stdout)

    assert child("Synthetic-wrong-password") == {"status": 403, "code": "INVALID_CREDENTIALS"}
    assert child("Test-only owner passphrase 920!") == {"status": 429, "code": "LOGIN_COOLDOWN"}
    assert child("Test-only owner passphrase 920!", configured=False) == {"status": 503, "code": "AUTH_UNAVAILABLE"}


@pytest.mark.django_db(transaction=True)
def test_login_writer_lock_returns_safe_503_without_partial_counters(owner, browser, csrf, caplog):
    import sqlite3
    from django.db import connection
    from pam.authentication.models import LoginAttempt

    with connection.cursor() as cursor:
        cursor.execute("PRAGMA busy_timeout=50")
    writer = sqlite3.connect(connection.settings_dict["NAME"])
    try:
        writer.execute("BEGIN IMMEDIATE")
        response = attempt(browser, csrf)
        assert response.status_code == 503
        assert response.json()["code"] == "AUTH_UNAVAILABLE"
        assert "Traceback" not in caplog.text
    finally:
        writer.rollback()
        writer.close()
    assert not LoginAttempt.objects.exists()
    assert attempt(browser, csrf, password="Test-only owner passphrase 920!").status_code == 200
