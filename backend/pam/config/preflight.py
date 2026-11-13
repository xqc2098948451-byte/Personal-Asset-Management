"""Read-only startup gate for the WU-040 isolated test database."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
from urllib.parse import quote

from .sqlite_probe import retry_read_probe


def check_private_file(path, *, directory=False):
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f"Private {'directory' if directory else 'file'} owner/mode rejected: {path.name}")


def verify_database(db):
    return retry_read_probe(lambda: _verify_database(db), phase='database_preflight')


def _verify_database(db):
    # mode=ro prevents an empty or stale path from becoming a new DB at startup.
    uri = "file:" + quote(db.as_posix(), safe="/:") + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn:
            conn.execute("PRAGMA foreign_keys=ON")
            if conn.execute("PRAGMA journal_mode").fetchone()[0].lower() != "delete":
                raise ValueError("SQLite journal mode must be DELETE.")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("SQLite quick_check failed.")
            if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("SQLite foreign key check failed.")
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='django_migrations'").fetchone():
                raise ValueError("Schema migration table is absent.")
            applied = set(conn.execute("SELECT app, name FROM django_migrations"))
    except sqlite3.DatabaseError as exc:
        raise ValueError("Test database schema cannot be read.") from exc

    import django
    django.setup()
    from django.db.migrations.loader import MigrationLoader
    expected = set(MigrationLoader(None).disk_migrations)
    if applied != expected:
        raise ValueError("Test database schema differs from the pinned migration set.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-root", required=True)
    parser.add_argument("--config-root", required=True)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--test-root", required=True)
    args = parser.parse_args()
    if any(not Path(value).is_absolute() for value in (args.release_root, args.config_root, args.data_root, args.test_root)):
        raise ValueError('Absolute unit binding paths required.')
    release_binding = Path(args.release_root).resolve()
    config_binding = Path(args.config_root).resolve()
    data_binding = Path(args.data_root).resolve()
    test_binding = Path(args.test_root).resolve()
    if (Path(os.environ["PAM_RELEASE_ROOT"]).resolve() != release_binding
            or Path(os.environ["PAM_CONFIG_ROOT"]).resolve() != config_binding
            or Path(os.environ['PAM_DATA_ROOT']).resolve() != data_binding
            or data_binding != test_binding / 'data'
            or config_binding != test_binding / 'config'
            or not release_binding.is_relative_to(test_binding / 'releases')
            or Path.cwd().resolve() != release_binding / "backend"):
        raise ValueError("Unit release/config binding does not match the running code and environment.")
    from .lifetime import validate_lifetime
    validate_lifetime(config_binding, test_binding)
    if os.environ.get("DJANGO_SETTINGS_MODULE") != "pam.config.production":
        raise ValueError("Limited settings module required.")
    from django.conf import settings
    from .runtime import validate_config_root, validate_storage_layout
    postgres = getattr(settings, 'PAM_PG_PRODUCTION', False)
    if postgres:
        from .trial_profile import RUNNING_RELEASE

        code_root = RUNNING_RELEASE / 'backend'
    else:
        code_root = Path(__file__).resolve().parents[2]
    if code_root != release_binding / 'backend':
        raise ValueError('Unit release binding does not match the sealed backend.')
    storage_db = settings.PAM_DB_PATH if postgres else settings.DATABASES['default']['NAME']
    release, data, db = validate_storage_layout(
        os.environ["PAM_RELEASE_ROOT"], os.environ["PAM_DATA_ROOT"], storage_db)
    config = validate_config_root(release, data, os.environ["PAM_CONFIG_ROOT"])
    config_file = config / "web.env"
    if not config_file.is_file() or config_file.is_symlink():
        raise ValueError("Private web.env file is required.")
    if os.name == "posix":
        if os.geteuid() == 0:
            raise ValueError("Root must not run the test service.")
        if release.stat().st_uid not in {0, os.getuid()} or release.stat().st_mode & 0o022:
            raise ValueError("Release owner/mode rejected.")
        check_private_file(data, directory=True)
        check_private_file(db)
        check_private_file(config, directory=True)
        check_private_file(config_file)
    if postgres:
        import django
        from .postgresql_preflight import verify_limited_database

        django.setup()
        verify_limited_database(component='startup')
    else:
        verify_database(db)
    print("PAM limited test preflight: schema and storage accepted")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError) as exc:
        print(f"PAM limited test preflight: {exc}", file=sys.stderr)
        sys.exit(1)
