"""Fail-closed checks shared by the limited test settings and preflight."""

from pathlib import Path
import re
from urllib.parse import urlsplit


def test_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment or parsed.netloc.endswith(":")
            or "*" in parsed.netloc or parsed.hostname.startswith(".")
            or parsed.hostname.endswith(".")):
        raise ValueError("PAM_TEST_ORIGIN must be one explicit HTTPS origin.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("PAM_TEST_ORIGIN has an invalid port.") from exc
    if port is not None and port < 1:
        raise ValueError("PAM_TEST_ORIGIN has an invalid port.")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", parsed.hostname):
        raise ValueError("PAM_TEST_ORIGIN has an invalid host.")
    if any(not label or label.startswith("-") or label.endswith("-") for label in parsed.hostname.split(".")):
        raise ValueError("PAM_TEST_ORIGIN has an invalid host.")
    return parsed.hostname


def validate_storage_layout(release_root, data_root, database_path):
    release, data, db = map(Path, (release_root, data_root, database_path))
    if not all(path.is_absolute() for path in (release, data, db)):
        raise ValueError("Runtime paths must be absolute.")
    if not release.is_dir() or not data.is_dir() or not db.is_file():
        raise ValueError("Release, data root and existing test database are required.")
    if release.is_symlink() or data.is_symlink() or db.is_symlink():
        raise ValueError("Runtime paths must not be symlinks.")
    release, data, db = release.resolve(), data.resolve(), db.resolve()
    if data == release or data.is_relative_to(release) or release.is_relative_to(data):
        raise ValueError("Release and data must be separate.")
    if not db.is_relative_to(data):
        raise ValueError("Test database must stay within the data root.")
    return release, data, db


def validate_config_root(release_root, data_root, config_root):
    release, data, config = map(Path, (release_root, data_root, config_root))
    if not config.is_absolute() or not config.is_dir() or config.is_symlink():
        raise ValueError("Private config root must be an absolute real directory.")
    release, data, config = release.resolve(), data.resolve(), config.resolve()
    if (config == release or config == data or config.is_relative_to(release)
            or config.is_relative_to(data) or release.is_relative_to(config)
            or data.is_relative_to(config)):
        raise ValueError("Config, release and data must be separate.")
    return config
