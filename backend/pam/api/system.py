"""Owner-only WU027 reads. No command, source client or scheduler is constructed."""
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from threading import Lock
from time import monotonic

from django.conf import settings as app_settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError, connection

from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.authentication import managed_accounts as managed
from pam.core.errors import PersistenceError
from .common import AssetReadError, envelope_response, method_not_allowed, no_store_response, validated_query
from .metrics import public_value
from .system_health import database_connections, read_system_health as read_health
from .system_settings import read_settings

SYSTEM_READ_SCHEMA_VERSION = 'system-read-v1'
FORMAL_HEALTH_TTL = 12
_formal_health_lock = Lock()
_formal_health_cache = None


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
                return method_not_allowed(request, 'GET')
            formal_environment = formal and getattr(app_settings, 'ENVIRONMENT', None) == 'formal'
            formal_health = reader is _health and formal_environment
            selectors = {'refresh'} if formal_health else {'calendar'} if reader is _settings and formal_environment else set()
            query = validated_query(request, selectors, False)
            if any(value != '1' for value in query.values()):
                raise AssetReadError('INVALID_REQUEST')
            if 'calendar' in query:
                # Formal account administrators are admitted to system settings.
                # Reuse the account-independent reader behind the personal calendar endpoint.
                from .calendars import calendar_metadata
                with operational_read():
                    return no_store_response(request, calendar_metadata._display_reader(None, {}))
            from .display_snapshot_response import cached_response, health_response
            cached = cached_response(request, {}) if account_scoped or not formal else None
            if cached is not None:
                return cached
            if formal_health:
                started = monotonic()
                body, cache_hit = _read_cached_formal_health(refresh='refresh' in query)
                # Request metadata stays outside the shared observation and its TTL.
                return health_response(request, dict(data=body, schema_version=SYSTEM_READ_SCHEMA_VERSION,
                    api_health={'elapsed_ms': round((monotonic() - started) * 1000, 2), 'cache_hit': cache_hit}))
            with operational_read():
                body = public_value(reader(request.user.pk))
            if reader is _health:
                return health_response(request, dict(data=body, schema_version=SYSTEM_READ_SCHEMA_VERSION))
            return envelope_response(request, body, SYSTEM_READ_SCHEMA_VERSION)
        except AssetReadError:
            return error(request, 'INVALID_REQUEST', 'System request rejected.', 400)
        except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError,
                KeyError, PersistenceError):
            return error(request, 'SYSTEM_' + component + '_UNAVAILABLE', 'System information unavailable.', 503)
    view._display_system_reader = reader
    return view


def clear_formal_health_cache():
    global _formal_health_cache
    with _formal_health_lock:
        _formal_health_cache = None


def _read_cached_formal_health(*, refresh):
    global _formal_health_cache
    # Share the aggregate sample across authorized administrators in this process.
    with _formal_health_lock:
        if not refresh and _formal_health_cache is not None:
            expires, body = _formal_health_cache
            # Only the unbound formal observation is safe to share. A trial
            # profile with a live stop file must be sampled on every request.
            if monotonic() < expires and body.get('runtime_observation', {}).get('stop_requested') is None:
                return body, True
        _formal_health_cache = None
        with operational_read():
            body = public_value(_health(None))
        _formal_health_cache = (monotonic() + FORMAL_HEALTH_TTL, body)
        return body, False


def _health(owner_id):
    if managed.enabled():
        formal = getattr(app_settings, 'ENVIRONMENT', None) == 'formal'
        result = read_health(None, include_account=False, include_lanes=not formal)
        result.pop('_display_runtime_binding', None)
        if formal:
            from django.utils import timezone
            from pam.jobs.formal_collection_scope import require_collection
            from pam.market.formal_reference_schedule import require_schedule
            from pam.market.formal_references import read_formal_reference_lanes, scheduled_reference_lanes
            from .collection_lane_health import LABELS
            from .formal_backup_health import read_formal_backup
            from .formal_business_health import read_formal_business, read_security_audit
            from .formal_collection_health import read_formal_collection_lanes
            from .formal_runtime_observation import read_formal_runtime

            at = timezone.now()
            result['database']['connections'] = database_connections()
            root = app_settings.PAM_FORMAL_OPERATIONS_ROOT
            result['formal_runtime'] = read_formal_runtime(root, app_settings.ORIGIN, now=at)
            result['formal_backup'] = read_formal_backup(Path(root) if root else None, origin=app_settings.ORIGIN,
                database=app_settings.DATABASES['default']['NAME'], now=at)
            result['formal_business'] = read_formal_business(at=at)
            result['security_audit'] = read_security_audit(at=at)
            from .system_health import compact_sources
            collectors = result['collectors']
            compact_sources(collectors, result['formal_runtime'].get('units', {}))
            try:
                profile = require_collection(at)
                collectors['lanes'] = read_formal_collection_lanes(profile, at=at)
            except (ValueError, OSError, TypeError, KeyError, RecursionError):
                # Pending formal admission must leave the independent reads available.
                pass
            history = read_formal_reference_lanes(at=at)
            collectors['formal_reference_history'] = [
                dict(row, name=LABELS[row['lane']]) for row in history
            ]
            try:
                active_from = require_schedule(at)
                current = {row['lane']: dict(row, name=LABELS[row['lane']])
                           for row in scheduled_reference_lanes(history, at=at, active_from=active_from)}
            except (ValueError, OSError, TypeError, RecursionError):
                pass
            else:
                other = [row for row in collectors.get('lanes') or [] if row['lane'] not in current]
                collectors['lanes'] = [*other, *current.values()]
        return result
    return read_health(owner_id)


def _settings(owner_id):
    return read_settings(owner_id)


health = system_get(_health, 'HEALTH')
settings = system_get(_settings, 'SETTINGS')
