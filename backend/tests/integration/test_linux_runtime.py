"""WU-040 limited runtime must fail closed before any server is started."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


BACKEND = Path(__file__).resolve().parents[2]


def load_settings(tmp_path, **overrides):
    data = tmp_path / "data"
    release = tmp_path / "release"
    config = tmp_path / "config"
    data.mkdir(exist_ok=True)
    release.mkdir(exist_ok=True)
    config.mkdir(exist_ok=True)
    db = data / "test.sqlite3"
    db.touch(exist_ok=True)
    env = dict(os.environ, DJANGO_SETTINGS_MODULE="pam.config.production",
               PAM_ENVIRONMENT="isolated_linux_test",
               PAM_SECRET_KEY="synthetic-runtime-key-" + "x" * 48,
               PAM_DB_PATH=str(db), PAM_DATA_ROOT=str(data), PAM_RELEASE_ROOT=str(release),
               PAM_CONFIG_ROOT=str(config),
               PAM_TEST_ORIGIN="https://localhost:8443")
    env.update(overrides)
    return subprocess.run([sys.executable, "-c",
                           "from django.conf import settings; print(settings.ALLOWED_HOSTS, settings.SESSION_COOKIE_SECURE, settings.CSRF_TRUSTED_ORIGINS)"],
                          cwd=BACKEND, env=env, text=True, capture_output=True)


def test_limited_settings_require_explicit_https_origin_and_secret(tmp_path):
    assert load_settings(tmp_path).returncode == 0
    assert load_settings(tmp_path, PAM_TEST_ORIGIN="http://localhost:8443").returncode != 0
    assert load_settings(tmp_path, PAM_TEST_ORIGIN="https://user@localhost:8443").returncode != 0
    assert load_settings(tmp_path, PAM_SECRET_KEY="short").returncode != 0


def test_limited_settings_reject_missing_or_relative_database(tmp_path):
    assert load_settings(tmp_path, PAM_DB_PATH="relative.sqlite3").returncode != 0
    assert load_settings(tmp_path, PAM_DB_PATH=str(tmp_path / "data" / "missing.sqlite3")).returncode != 0


def test_limited_settings_reject_config_colocated_with_release(tmp_path):
    assert load_settings(tmp_path, PAM_CONFIG_ROOT=str(tmp_path / "release")).returncode != 0


def test_limited_settings_use_secure_same_origin_configuration(tmp_path):
    result = load_settings(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "['localhost'] True ['https://localhost:8443']" in result.stdout


def test_isolated_profile_cannot_load_development_settings(tmp_path):
    result = load_settings(tmp_path, DJANGO_SETTINGS_MODULE="pam.config.settings")
    assert result.returncode != 0


def test_runtime_preflight_rejects_database_inside_release(tmp_path):
    from pam.config.runtime import validate_storage_layout

    release = tmp_path / "release"
    release.mkdir()
    db = release / "private.sqlite3"
    db.touch()
    with pytest.raises(ValueError, match="separate"):
        validate_storage_layout(release, release, db)


def test_runtime_preflight_rejects_symlink_database(tmp_path):
    from pam.config.runtime import validate_storage_layout

    release = tmp_path / "release"
    data = tmp_path / "data"
    release.mkdir()
    data.mkdir()
    db = data / "private.sqlite3"
    db.touch()
    link = data / "linked.sqlite3"
    try:
        link.symlink_to(db)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError, match="symlink"):
        validate_storage_layout(release, data, link)


def test_preflight_rejects_unmigrated_database_without_writing(tmp_path):
    data = tmp_path / "data"
    release = BACKEND.parent
    config = tmp_path / "config"
    data.mkdir()
    config.mkdir(mode=0o700)
    (config / "web.env").touch(mode=0o600)
    db = data / "test.sqlite3"
    db.touch()
    env = dict(os.environ, DJANGO_SETTINGS_MODULE="pam.config.production",
               PAM_ENVIRONMENT="isolated_linux_test",
               PAM_SECRET_KEY="synthetic-runtime-key-" + "x" * 48,
               PAM_DB_PATH=str(db), PAM_DATA_ROOT=str(data), PAM_RELEASE_ROOT=str(release),
               PAM_CONFIG_ROOT=str(config),
               PAM_TEST_ORIGIN="https://localhost:8443")
    result = subprocess.run([sys.executable, "-m", "pam.config.preflight",
                             "--release-root", str(release), "--config-root", str(config)],
                            cwd=BACKEND, env=env, text=True, capture_output=True)
    assert result.returncode != 0
    assert "schema" in result.stderr.lower()
    assert db.stat().st_size == 0


def test_preflight_accepts_explicitly_migrated_synthetic_database(tmp_path):
    data = tmp_path / "data"
    release = BACKEND.parent
    config = tmp_path / "config"
    data.mkdir(mode=0o700)
    config.mkdir(mode=0o700)
    (config / "web.env").touch(mode=0o600)
    db = data / "test.sqlite3"
    db.touch(mode=0o600)
    env = dict(os.environ, DJANGO_SETTINGS_MODULE="pam.config.production",
               PAM_ENVIRONMENT="isolated_linux_test",
               PAM_SECRET_KEY="synthetic-runtime-key-" + "x" * 48,
               PAM_DB_PATH=str(db), PAM_DATA_ROOT=str(data), PAM_RELEASE_ROOT=str(release),
               PAM_CONFIG_ROOT=str(config),
               PAM_TEST_ORIGIN="https://localhost:8443")
    migrated = subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"],
                              cwd=BACKEND, env=env, text=True, capture_output=True)
    assert migrated.returncode == 0, migrated.stderr
    db.chmod(0o600)
    rejected = subprocess.run([sys.executable, "-m", "pam.config.preflight",
                              "--release-root", str(release), "--config-root", str(tmp_path / "other-config")],
                             cwd=BACKEND, env=env, text=True, capture_output=True)
    assert rejected.returncode != 0
    assert "binding" in rejected.stderr.lower()
    accepted = subprocess.run([sys.executable, "-m", "pam.config.preflight",
                              "--release-root", str(release), "--config-root", str(config)],
                              cwd=BACKEND, env=env, text=True, capture_output=True)
    assert accepted.returncode == 0, accepted.stderr
    assert "accepted" in accepted.stdout
