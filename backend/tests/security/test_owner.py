"""Operator commands, single-owner boundary, and real Django password storage."""

from io import StringIO

import pytest
from django.core.management import call_command, CommandError


@pytest.mark.django_db
def test_first_owner_bootstrap_is_argon2id_without_secret_output(monkeypatch, caplog):
    from django.contrib.auth import get_user_model

    password = "Operator test-only passphrase 994!"
    monkeypatch.setattr("getpass.getpass", lambda prompt: password)
    output = StringIO()
    call_command("bootstrap_owner", stdout=output)
    owner = get_user_model().objects.get()
    assert owner.username == "owner"
    assert owner.is_active and not owner.is_staff and not owner.is_superuser
    assert owner.password.startswith("argon2$argon2id$")
    assert owner.check_password(password)
    assert not owner.check_password("wrong-test-password")
    assert password not in output.getvalue() + caplog.text
    assert owner.password not in output.getvalue() + caplog.text


def test_second_owner_creation_is_rejected(owner):
    from django.contrib.auth import get_user_model

    with pytest.raises(CommandError):
        call_command("bootstrap_owner")
    assert get_user_model().objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("command", ["bootstrap_owner", "recover_owner"])
def test_commands_do_not_accept_plaintext_password_arguments(command):
    with pytest.raises((TypeError, CommandError)):
        call_command(command, password="must-never-be-a-cli-option")


@pytest.mark.django_db
def test_recovery_requires_an_existing_single_owner():
    with pytest.raises(CommandError):
        call_command("recover_owner")


@pytest.mark.django_db
def test_mismatching_interactive_confirmation_creates_no_user(monkeypatch):
    from django.contrib.auth import get_user_model

    answers = iter(["Test-only good passphrase 581!", "different-passphrase"])
    monkeypatch.setattr("getpass.getpass", lambda prompt: next(answers))
    with pytest.raises(CommandError):
        call_command("bootstrap_owner")
    assert not get_user_model().objects.exists()


@pytest.mark.django_db
def test_weak_password_creates_no_user(monkeypatch):
    from django.contrib.auth import get_user_model

    monkeypatch.setattr("getpass.getpass", lambda prompt: "123")
    with pytest.raises(CommandError):
        call_command("bootstrap_owner")
    assert not get_user_model().objects.exists()


@pytest.mark.django_db
def test_owner_bootstrap_requires_explicit_stable_key(settings, monkeypatch):
    settings.PAM_AUTH_KEY_CONFIGURED = False
    monkeypatch.setattr("getpass.getpass", lambda prompt: "Synthetic bootstrap test-only passphrase!")
    with pytest.raises(CommandError, match="PAM_SECRET_KEY"):
        call_command("bootstrap_owner")


def test_recovery_invalidates_all_sessions_even_for_same_password(signed_in, monkeypatch):
    from django.contrib.sessions.models import Session
    from django.test import Client

    other = Client(enforce_csrf_checks=True)
    token = other.get("/auth/csrf/").json()["csrfToken"]
    assert other.post("/auth/login/", {
        "username": "owner", "password": "Test-only owner passphrase 920!",
    }, content_type="application/json", HTTP_X_CSRFTOKEN=token).status_code == 200
    assert Session.objects.count() == 2
    monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
    call_command("recover_owner")
    assert Session.objects.count() == 0
    assert signed_in.get("/auth/session/").status_code == 403
    assert other.get("/auth/session/").status_code == 403


def test_changed_password_rejects_old_password_and_accepts_new(owner, monkeypatch):
    monkeypatch.setattr("getpass.getpass", lambda prompt: "Replacement test-only passphrase 770!")
    call_command("recover_owner")
    owner.refresh_from_db()
    assert owner.check_password("Replacement test-only passphrase 770!")
    assert not owner.check_password("Test-only owner passphrase 920!")


@pytest.mark.django_db(transaction=True)
def test_concurrent_bootstrap_creates_exactly_one_owner(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections
    from django.contrib.auth import get_user_model

    barrier = Barrier(2)
    monkeypatch.setattr("getpass.getpass", lambda prompt: "Parallel test-only passphrase 488!")

    def bootstrap():
        close_old_connections()
        barrier.wait(timeout=10)
        try:
            call_command("bootstrap_owner", stdout=StringIO())
            return "created"
        except CommandError:
            return "rejected"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: bootstrap(), range(2)))
    assert sorted(outcomes) == ["created", "rejected"]
    assert get_user_model().objects.count() == 1
