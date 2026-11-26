"""Owner-only WU027 reads. No command, source client or scheduler is constructed."""
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from django.conf import settings as app_settings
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
        if getattr(app_settings, 'ENVIRONMENT', None) == 'formal':
            from django.utils import timezone
            from pam.jobs.formal_collection_scope import require_collection
            from pam.market.formal_reference_schedule import require_schedule
            from pam.market.formal_references import read_formal_reference_lanes, scheduled_reference_lanes
            from .collection_lane_health import LABELS
            from .formal_backup_health import read_formal_backup
            from .formal_business_health import read_formal_business
            from .formal_collection_health import read_formal_collection_lanes
            from .formal_runtime_observation import read_formal_runtime

            at = timezone.now()
            root = app_settings.PAM_FORMAL_OPERATIONS_ROOT
            result['formal_runtime'] = read_formal_runtime(root, app_settings.ORIGIN, now=at)
            result['formal_backup'] = read_formal_backup(Path(root) if root else None, origin=app_settings.ORIGIN,
                database=app_settings.DATABASES['default']['NAME'], now=at)
            result['formal_business'] = read_formal_business(at=at)
            collectors = result['collectors']
            collectors.pop('lanes', None)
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
            except (ValueError, OSError, TypeError, RecursionError):
                pass
            else:
                current = {row['lane']: dict(row, name=LABELS[row['lane']])
                           for row in scheduled_reference_lanes(history, at=at, active_from=active_from)}
                other = [row for row in collectors.get('lanes') or [] if row['lane'] not in current]
                collectors['lanes'] = [*other, *current.values()]
        return result
    return read_health(owner_id)


def _settings(owner_id):
    return read_settings(owner_id)


health = system_get(_health, 'HEALTH')
settings = system_get(_settings, 'SETTINGS')
