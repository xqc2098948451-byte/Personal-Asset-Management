"""Read-only admission checks for a credential-scrubbed formal PostgreSQL backup."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys


FORMAL_ROOT = Path('/home/pamtest/pam-formal-staging')
HOST = '127.0.0.1'
PORT = 55443
DATABASE = 'pam_formal_published'
APPLICATION_ROLE = 'pam_formal_application'
BACKUP_ROLE = 'pam_formal_backup'
_GIB = 1024**3
MINIMUM_FREE_BYTES = 10 * _GIB

_FORMAL_ENVIRONMENT = {
    'DJANGO_SETTINGS_MODULE': 'pam.config.formal',
    'PAM_ENVIRONMENT': 'formal',
    'PAM_FORMAL_PG_DATABASE': DATABASE,
    'PAM_FORMAL_PG_USER': APPLICATION_ROLE,
    'PAM_FORMAL_PG_PORT': str(PORT),
}
_NO_SOURCE_ROWS = {
    ('public', 'django_session'),
    ('public', 'authentication_loginattempt'),
    ('pam_private', 'market_capability_key'),
}
_SENSITIVE_COLUMNS = {
    ('public', 'auth_user', 'password'),
    ('public', 'managed_accounts_managedaccount', 'activation_digest'),
    ('public', 'managed_accounts_managedaccount', 'activation_expires_at'),
    ('public', 'managed_accounts_managedaccount', 'reset_digest'),
    ('public', 'managed_accounts_managedaccount', 'reset_expires_at'),
}
_REQUIRED_DENIALS = _SENSITIVE_COLUMNS | {
    ('public', 'django_session', 'session_data'),
    ('public', 'django_session', 'session_key'),
    ('public', 'authentication_loginattempt', 'identifier'),
    ('pam_private', 'market_capability_key', 'key'),
}

_SOURCE_IDENTITY = '''
    SELECT host(inet_server_addr()), inet_server_port(), current_database(),
           current_user, session_user, pg_is_in_recovery()
'''
_ROLE_BOUNDARY = '''
    SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls),
           NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid),
           NOT pg_has_role(current_user, d.datdba, 'MEMBER'),
           NOT has_database_privilege(current_database(), 'CREATE,TEMP'),
           NOT has_schema_privilege('pam_private', 'USAGE'),
           NOT EXISTS (
               SELECT 1 FROM pg_namespace n
               WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                 AND (pg_has_role(n.nspowner, 'MEMBER') OR has_schema_privilege(n.oid, 'CREATE'))
           ),
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                 AND (pg_has_role(c.relowner, 'MEMBER')
                      OR (c.relkind IN ('r','p','v','m','f') AND (
                          has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                          OR has_any_column_privilege(c.oid, 'INSERT,UPDATE,REFERENCES')
                      )) OR (c.relkind='S' AND has_sequence_privilege(c.oid, 'UPDATE,USAGE')))
           ),
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
               WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                 AND (pg_has_role(p.proowner, 'MEMBER') OR (
                     p.prosecdef AND has_function_privilege(p.oid, 'EXECUTE')
                     AND p.oid <> COALESCE(to_regprocedure('public.pam_market_allowed(text,text)')::oid, 0::oid)
                 ))
           )
    FROM pg_roles r CROSS JOIN pg_database d
    WHERE r.rolname=current_user AND d.datname=current_database()
'''
_COLUMN_ACCESS = '''
    SELECT n.nspname, c.relname, a.attname, has_column_privilege(c.oid, a.attnum, 'SELECT')
    FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
    JOIN pg_attribute a ON a.attrelid=c.oid
    WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
      AND c.relkind IN ('r','p','v','m','f') AND a.attnum > 0 AND NOT a.attisdropped
'''


class PreflightRejected(ValueError):
    """Fixed reason codes suitable for a private operations log."""


def validate_environment(environment, root):
    if (root != FORMAL_ROOT or any(environment.get(key) != value for key, value in _FORMAL_ENVIRONMENT.items())
            or environment.get('PAM_MANAGED_RESTORE_DATABASE')
            or any(key.startswith('PG') and (key, value) != ('PGPORT', str(PORT))
                   for key, value in environment.items())):
        raise PreflightRejected('FORMAL_SOURCE_ENVIRONMENT_MISMATCH')


def verify_source_identity(row):
    if row != (HOST, PORT, DATABASE, BACKUP_ROLE, BACKUP_ROLE, False):
        raise PreflightRejected('FORMAL_SOURCE_IDENTITY_MISMATCH')


def verify_source_columns(rows):
    seen = set()
    for schema, table, column, readable in rows:
        binding = (schema, table, column)
        must_read = schema == 'public' and (schema, table) not in _NO_SOURCE_ROWS and binding not in _SENSITIVE_COLUMNS
        if readable is not must_read:
            raise PreflightRejected('FORMAL_SOURCE_COLUMN_PRIVILEGES_MISMATCH')
        seen.add(binding)
    if not _REQUIRED_DENIALS <= seen:
        raise PreflightRejected('FORMAL_SOURCE_CREDENTIAL_SCHEMA_MISMATCH')


def check_space(source_bytes, free_bytes):
    if type(source_bytes) is not int or source_bytes <= 0:
        raise PreflightRejected('FORMAL_SOURCE_SIZE_UNVERIFIED')
    # Estimate space for both scratch databases, working WAL and the sealed archive.
    # The executable writer will also check actual space during each active phase.
    reserve = 4 * source_bytes + 256 * 1024**2
    if free_bytes < MINIMUM_FREE_BYTES + reserve:
        raise PreflightRejected('FORMAL_BACKUP_DISK_HEADROOM_INSUFFICIENT')
    return reserve


def _no_links(path):
    if not path.is_absolute() or '..' in path.parts or any(part.is_symlink() for part in (path, *path.parents)):
        raise PreflightRejected('FORMAL_BACKUP_PATH_UNVERIFIED')


def _private_directory(path):
    _no_links(path)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PreflightRejected('FORMAL_BACKUP_DIRECTORY_NOT_PRIVATE')
    return info


def _read_private(path, limit):
    _no_links(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > limit):
            raise PreflightRejected('FORMAL_BACKUP_CONFIGURATION_NOT_PRIVATE')
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise PreflightRejected('FORMAL_BACKUP_CONFIGURATION_TOO_LARGE')
    try:
        return raw.decode('utf-8').removesuffix('\n')
    except UnicodeDecodeError:
        raise PreflightRejected('FORMAL_BACKUP_CONFIGURATION_INVALID') from None


def read_backup_password(path):
    password = _read_private(path, 257)
    if re.fullmatch(r'[^\x00-\x1f\x7f]{16,256}', password) is None:
        raise PreflightRejected('FORMAL_BACKUP_CREDENTIAL_INVALID')
    return password


def _source_size(password, expected_system_id):
    try:
        import psycopg
    except ImportError:
        raise PreflightRejected('FORMAL_BACKUP_POSTGRESQL_CLIENT_UNAVAILABLE') from None

    try:
        with psycopg.connect(host=HOST, hostaddr=HOST, port=PORT, dbname=DATABASE, user=BACKUP_ROLE,
                             password=password, sslmode='disable', gssencmode='disable', connect_timeout=5,
                             options='-c statement_timeout=10000 -c lock_timeout=3000 -c search_path=pg_catalog',
                             autocommit=True) as connection, connection.transaction():
            connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            verify_source_identity(connection.execute(_SOURCE_IDENTITY).fetchone())
            if connection.execute('SELECT system_identifier::text FROM pg_catalog.pg_control_system()').fetchone() != (expected_system_id,):
                raise PreflightRejected('FORMAL_SOURCE_CLUSTER_MISMATCH')
            if connection.execute(_ROLE_BOUNDARY).fetchone() != (True,) * 8:
                raise PreflightRejected('FORMAL_SOURCE_ROLE_PRIVILEGES_MISMATCH')
            verify_source_columns(connection.execute(_COLUMN_ACCESS))
            return connection.execute('SELECT pg_database_size(current_database())').fetchone()[0]
    except psycopg.Error:
        raise PreflightRejected('FORMAL_BACKUP_POSTGRESQL_CHECK_UNAVAILABLE') from None


def preflight():
    validate_environment(os.environ, FORMAL_ROOT)
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise PreflightRejected('FORMAL_BACKUP_REQUIRES_DEDICATED_LINUX_USER')
    _private_directory(FORMAL_ROOT)
    config = FORMAL_ROOT / 'config'
    backup_root = FORMAL_ROOT / 'backups'
    scratch_root = FORMAL_ROOT / 'backup-scratch'
    _private_directory(config)
    if _private_directory(backup_root).st_dev != _private_directory(scratch_root).st_dev:
        raise PreflightRejected('FORMAL_BACKUP_CAPACITY_DEVICE_MISMATCH')
    system_id = _read_private(config / 'native-backup.system-id', 21)
    if re.fullmatch('[1-9][0-9]{0,19}', system_id) is None:
        raise PreflightRejected('FORMAL_BACKUP_CLUSTER_CONFIG_INVALID')
    source_bytes = _source_size(read_backup_password(config / 'native-backup.password'), system_id)
    free_bytes = min(shutil.disk_usage(path).free for path in (backup_root, scratch_root))
    return {
        'kind': 'PAMFormalNativeBackupPreflightV1',
        'status': 'PRECHECK_PASSED',
        'checked_at': datetime.now(timezone.utc).isoformat(),
        'free_bytes': free_bytes,
        'planned_reserve_bytes': check_space(source_bytes, free_bytes),
        'minimum_free_bytes': MINIMUM_FREE_BYTES,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('preflight',))
    parser.parse_args()
    try:
        print(json.dumps(preflight(), sort_keys=True))
    except (PreflightRejected, OSError) as exc:
        reason = str(exc) if isinstance(exc, PreflightRejected) else 'FORMAL_BACKUP_CONFIGURATION_UNAVAILABLE'
        print(json.dumps({'status': 'PRECHECK_REFUSED', 'reason': reason}), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
