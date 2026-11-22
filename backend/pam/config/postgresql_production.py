"""Private PostgreSQL binding for the existing limited Linux trial only."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
import os
from pathlib import Path
import re
import stat

from .trial_profile import APPROVED_ROOT, APPROVED_UID, closed, digest, private_bytes, strict_json
from pam.core.postgresql_diagnostics import SESSION_NAMES


MARKER_NAME = 'postgresql-runtime.json'
DATABASE_NAME = 'pam_rehearsal_live'
DATABASE_USER = 'pam_rehearsal_app'
DATABASE_HOST = '127.0.0.1'
DATABASE_PORT = 55432
LOCAL_SOCKET = '/home/pamtest/pam-wu040/data/postgresql-16.15/socket'
IDENTITY_SQL = '''
    SELECT host(inet_server_addr()), COALESCE(inet_server_port(), current_setting('port')::integer),
           current_database(), current_user, current_setting('server_version_num')::integer, pg_is_in_recovery()
'''


def production_postgresql_selected(config_root):
    marker = Path(config_root) / MARKER_NAME
    try:
        marker.lstat()
    except FileNotFoundError:
        present = False
    else:
        present = True
    selector = os.environ.get('PAM_DATABASE_BACKEND')
    if selector not in (None, 'sqlite', 'postgresql') or (present and selector != 'postgresql'):
        raise ValueError('Limited PostgreSQL backend selector rejected.')
    if selector == 'postgresql' and not present:
        raise ValueError('Limited PostgreSQL marker is required.')
    return selector == 'postgresql'


def local_socket_selected():
    selector = os.environ.get('PAM_PG_LOCAL_SOCKET')
    if selector not in (None, '1'):
        raise ValueError('Limited PostgreSQL local transport rejected.')
    return selector == '1'


def _marker_bytes(path):
    if (os.name != 'posix' or os.geteuid() != APPROVED_UID or path.parent != Path(APPROVED_ROOT) / 'config'
            or any(part.is_symlink() for part in path.parents)):
        raise ValueError('Limited PostgreSQL marker path or runtime user rejected.')
    directory = path.parent.stat()
    if directory.st_uid != APPROVED_UID or stat.S_IMODE(directory.st_mode) & 0o077:
        raise ValueError('Limited PostgreSQL marker directory must be private.')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != APPROVED_UID or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
            raise ValueError('Limited PostgreSQL marker must be a private regular file.')
        raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError('Limited PostgreSQL marker exceeds its size limit.')
        return raw


@dataclass(frozen=True)
class ProductionPostgreSQL:
    profile_sha256: str
    password: str = field(repr=False)
    capability_key: str = field(repr=False)
    scheduler_enabled: bool

    def database_settings(self, *, local_socket=False, session_name="pam-runtime"):
        if session_name not in SESSION_NAMES:
            raise ValueError("Invalid PostgreSQL runtime session name.")
        options = {'connect_timeout': 3, 'options':
                   '-c search_path=public -c lock_timeout=5000 -c statement_timeout=30000',
                   'application_name': session_name}
        if not local_socket:
            options['hostaddr'] = DATABASE_HOST
        return {'ENGINE': 'django.db.backends.postgresql', 'NAME': DATABASE_NAME, 'USER': DATABASE_USER,
                'PASSWORD': self.password, 'HOST': LOCAL_SOCKET if local_socket else DATABASE_HOST,
                'PORT': str(DATABASE_PORT), 'OPTIONS': options}


def load_production_postgresql(config_root):
    if not production_postgresql_selected(config_root):
        raise ValueError('Limited PostgreSQL backend selector is required.')
    try:
        import psycopg
        import psycopg_binary
    except ImportError as exc:
        raise ValueError('The locked binary PostgreSQL driver is required.') from exc
    if (psycopg.__version__, psycopg_binary.__version__, psycopg.pq.__impl__) != ('3.3.9', '3.3.9', 'binary'):
        raise ValueError('The installed PostgreSQL driver differs from the role lock.')
    config_root = Path(config_root)
    try:
        value = strict_json(_marker_bytes(config_root / MARKER_NAME))
        closed(value, 'schema_version kind profile_sha256 password capability_key scheduler_enabled')
        digest(value['profile_sha256'])
        digest(value['capability_key'])
        if (type(value['schema_version']) is not int or value['schema_version'] != 1
                or value['kind'] != 'PAMLimitedPostgreSQLRuntime' or type(value['scheduler_enabled']) is not bool
                or type(value['password']) is not str or not re.fullmatch(r'[^\x00\r\n]{16,256}', value['password'])):
            raise ValueError('Invalid limited PostgreSQL marker field.')
        if sha256(private_bytes(config_root / 'trial-profile.json')).hexdigest() != value['profile_sha256']:
            raise ValueError('Limited PostgreSQL profile hash differs.')
    except (OSError, ValueError, UnicodeError, RecursionError):
        raise ValueError('Limited PostgreSQL marker or trial profile rejected.') from None
    return ProductionPostgreSQL(value['profile_sha256'], value['password'], value['capability_key'],
                                value['scheduler_enabled'])


def verify_postgresql_identity(row, *, host, port, database, user):
    address, connected_port, connected_database, connected_user, version, standby = row
    expected_address = None if host == LOCAL_SOCKET else DATABASE_HOST
    if (host not in {DATABASE_HOST, LOCAL_SOCKET} or address != expected_address or connected_port != int(port)
            or connected_database != database or connected_user != user or version < 160000 or standby):
        raise ValueError('The PostgreSQL runtime database identity differs.')


@contextmanager
def read_production_postgresql(config_root, *, timeout_seconds=1, local_socket=False):
    """Bind a non-Django reader to the same primary in a read-only snapshot."""
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 30:
        raise ValueError('Invalid PostgreSQL reader timeout.')
    binding = load_production_postgresql(config_root)
    import psycopg

    host = LOCAL_SOCKET if local_socket else DATABASE_HOST
    timeout_ms = timeout_seconds * 1000
    options = ('-c search_path=public -c timezone=UTC -c default_transaction_read_only=on '
               f'-c lock_timeout={timeout_ms} -c statement_timeout={timeout_ms}')
    connection_address = {'hostaddr': DATABASE_HOST} if host == DATABASE_HOST else {}
    with psycopg.connect(host=host, port=DATABASE_PORT, **connection_address,
                         dbname=DATABASE_NAME, user=DATABASE_USER, password=binding.password,
                         connect_timeout=timeout_seconds, options=options, application_name="pam-observer") as conn:
        conn.read_only = True
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        verify_postgresql_identity(conn.execute(IDENTITY_SQL).fetchone(), host=host, port=DATABASE_PORT,
                                   database=DATABASE_NAME, user=DATABASE_USER)
        yield conn


class ScopeSettingsReader:
    """Read sealed scope settings with the old validators' exact row shape."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        if query == 'PRAGMA query_only=ON' and not params:
            return None
        query = query.replace(', ', ',')
        if query == "SELECT version,value FROM jobs_systemsetting WHERE key='fund-live-cny'" and not params:
            params = ('fund-live-cny',)
        elif (query != 'SELECT version,value FROM jobs_systemsetting WHERE key=?'
              or len(params) != 1 or type(params[0]) is not str):
            raise ValueError('Unrecognized sealed scope query.')
        result = self.connection.execute(
            'SELECT version, value::text FROM public.jobs_systemsetting WHERE key = %s', params)
        return result if result is not None else self.connection


@contextmanager
def read_production_scope_settings(config_root):
    with read_production_postgresql(config_root, timeout_seconds=3, local_socket=local_socket_selected()) as connection:
        yield ScopeSettingsReader(connection)
