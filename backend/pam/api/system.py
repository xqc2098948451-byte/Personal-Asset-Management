"""Owner-only WU027 reads. No command, source client or scheduler is constructed."""
from contextlib import contextmanager
from functools import wraps

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError, connection
from django.http import JsonResponse

from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.authentication import managed_accounts as managed
from pam.core.errors import PersistenceError
from .common import AssetReadError, validated_query
from .metrics import public_value
from .system_health import read_system_health as read_health
from .system_settings import read_settings

SYSTEM_READ_SCHEMA_VERSION = 'system-read-v1'


@contextmanager
def operational_read():
    """Sample metadata without holding a transaction across independent checks.

    These are operational observations, not a captured financial publication.
    Each SQL statement retains SQLite's own read snapshot; CPU/file validation
    between statements must not reserve the writer or block heartbeat commits.
    Restore this thread's connection mode before session middleware can write.
    """
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValueError('Operational reads require autocommit.')
    if connection.vendor == 'postgresql':
        with connection.cursor() as cursor:
            cursor.execute("SHOW default_transaction_read_only")
            previous = cursor.fetchone()[0]
            cursor.execute("SET default_transaction_read_only = on")
        try:
            yield
        finally:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET default_transaction_read_only = on" if previous == "on"
                                   else "SET default_transaction_read_only = off")
            except DatabaseError:
                connection.close()
                raise
        return
    if connection.vendor != 'sqlite':
        raise ValueError('Unsupported operational database.')
    with connection.cursor() as cursor:
        previous = cursor.execute('PRAGMA query_only').fetchone()[0]
        cursor.execute('PRAGMA query_only=ON')
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA query_only=ON' if previous else 'PRAGMA query_only=OFF')


def system_get(reader, component, *, account_scoped=False):
    @wraps(reader)
    def view(request):
        try:
            if not request.user.is_authenticated:
                return error(request, 'AUTH_REQUIRED', 'Authentication required.', 403)
            formal = managed.enabled()
            allowed = (is_owner(request.user) if account_scoped or not formal
                       else managed.role_for(request.user) == managed.ACCOUNT_ADMIN)
            if not allowed:
                return error(request, 'OWNER_REQUIRED', 'Owner access required.', 403)
            if request.method != 'GET':
                response = error(request, 'METHOD_NOT_ALLOWED', 'Method not allowed.', 405)
                response['Allow'] = 'GET'
                return response
            validated_query(request, set(), False)
            from .display_snapshot_response import cached_response
            cached = cached_response(request, {}) if account_scoped or not formal else None
            if cached is not None:
                return cached
            with operational_read():
                body = public_value(reader(request.user.pk))
            response = JsonResponse(dict(data=body, schema_version=SYSTEM_READ_SCHEMA_VERSION,
                request_id=request.request_id))
            response['Cache-Control'] = 'no-store'
            return response
        except AssetReadError:
            return error(request, 'INVALID_REQUEST', 'System request rejected.', 400)
        except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError,
                KeyError, PersistenceError):
            return error(request, 'SYSTEM_' + component + '_UNAVAILABLE', 'System information unavailable.', 503)
    view._display_system_reader = reader
    return view


def _health(owner_id):
    if managed.enabled():
        result = read_health(None, include_account=False)
        result.pop('_display_runtime_binding', None)
        return result
    return read_health(owner_id)


def _settings(owner_id):
    return read_settings(owner_id)


health = system_get(_health, 'HEALTH')
settings = system_get(_settings, 'SETTINGS')
