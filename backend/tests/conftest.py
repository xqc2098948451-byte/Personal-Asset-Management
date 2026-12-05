"""Isolate ORM tests from application data and preserve immutable seed rows."""

import os
from pathlib import Path
import shutil
import stat

import pytest

pytest_plugins = ["tests.strategy_conftest"]


_scratch_lifecycle = pytest.StashKey[dict]()


def _scratch_owner(path):
    if os.name == "posix":
        owner = path.lstat().st_uid
        if owner != os.getuid():
            raise OSError("temporary directory is not owned by this test user")
        return owner
    # Windows st_uid is always zero. Read the real owner SID instead.
    import ctypes
    from ctypes import wintypes

    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    security.GetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p)]
    security.GetNamedSecurityInfoW.restype = wintypes.DWORD
    security.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    security.ConvertSidToStringSidW.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    owner, descriptor, text = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.LPWSTR()
    try:
        error = security.GetNamedSecurityInfoW(str(path), 1, 1, ctypes.byref(owner),
            None, None, None, ctypes.byref(descriptor))
        if error:
            raise OSError(error, "cannot read temporary directory owner")
        if not security.ConvertSidToStringSidW(owner, ctypes.byref(text)):
            raise ctypes.WinError(ctypes.get_last_error())
        return text.value
    finally:
        if text:
            kernel.LocalFree(ctypes.cast(text, ctypes.c_void_p))
        if descriptor:
            kernel.LocalFree(descriptor)


def _scratch_directory_identity(path):
    metadata = path.lstat()
    if (path == Path(path.anchor) or path.resolve(strict=True) != path
            or not stat.S_ISDIR(metadata.st_mode) or not metadata.st_ino):
        raise OSError("temporary directory is not a canonical ordinary directory")
    return metadata.st_dev, metadata.st_ino, _scratch_owner(path)


@pytest.fixture
def tmp_path(tmp_path, tmp_path_factory, request):
    """Delegate creation to pytest; retain diagnostics until the final report."""
    base = tmp_path_factory.getbasetemp()
    try:
        base_identity = _scratch_directory_identity(base)
        identity = _scratch_directory_identity(tmp_path)
        if tmp_path.parent != base or identity[2] != base_identity[2]:
            raise OSError("temporary directory is outside its owned pytest base")
    except OSError:
        yield tmp_path
        return
    state = dict(path=tmp_path, base=base, identity=identity, base_identity=base_identity,
                 released=False, reports={})
    request.node.stash[_scratch_lifecycle] = state
    try:
        yield tmp_path
    finally:
        state["released"] = True


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    report = yield
    state = item.stash.get(_scratch_lifecycle, None)
    if state is not None:
        state["reports"][report.when] = report.passed and not hasattr(report, "wasxfail")
        if report.when == "teardown":
            del item.stash[_scratch_lifecycle]
            if state["released"] and state["reports"] == dict(setup=True, call=True, teardown=True):
                try:
                    if (_scratch_directory_identity(state["base"]) == state["base_identity"]
                            and state["path"].parent == state["base"]
                            and _scratch_directory_identity(state["path"]) == state["identity"]):
                        shutil.rmtree(state["path"])
                except OSError:
                    pass  # Uncertain identity or cleanup failure retains the private scratch.
    return report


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

    default = settings.DATABASES["default"]
    if default["ENGINE"] == "django.db.backends.postgresql":
        from uuid import uuid4

        if settings.SETTINGS_MODULE != "pam.config.postgresql_settings":
            raise pytest.UsageError("Select pam.config.postgresql_settings for PostgreSQL ORM tests.")
        # The dedicated rehearsal already contains the native guard graph and
        # migration history. pytest-django owns only this disposable clone.
        default["TEST"].update(NAME=f"pam_test_{uuid4().hex}", TEMPLATE=default["NAME"], MIGRATE=False)
        return

    database = tmp_path_factory.mktemp("auth-db") / "auth-test.scratch.sqlite3"
    default["TEST"]["NAME"] = str(database)


@pytest.fixture
def trial_collection_calendar(monkeypatch):
    """Load the trial's forward schedule for tests of its actual collection slots."""
    from pam.jobs import calendar_collection_policy

    monkeypatch.setattr(calendar_collection_policy, "_value", None)
    calendar_collection_policy.install_policy(
        calendar_collection_policy.expected_manifest("2026-11-07T12:00:00+00:00")
    )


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
