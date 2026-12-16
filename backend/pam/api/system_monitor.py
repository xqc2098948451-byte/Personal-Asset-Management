"""Account-administrator operational reads, separate from display snapshots."""
import json

from django.db import DatabaseError
from django.http import HttpResponseNotModified
from django.utils.cache import patch_vary_headers
from django.utils.crypto import salted_hmac

from pam.authentication import managed_accounts as managed
from pam.authentication.errors import error
from pam.jobs.models import JobRun
from . import monitor_timeline, monitor_trace
from .common import AssetReadError, envelope_response, method_not_allowed, single_query
from .metrics import public_value
from .system import operational_read

SCHEMA = 'system-monitor-v1'


def _read(request, run_id=None, *, history=False):
    try:
        if managed.role_for(request.user) != managed.ACCOUNT_ADMIN:
            return error(request, 'ACCOUNT_ADMIN_REQUIRED', 'Administrator required.', 403)
        if request.method != 'GET':
            return method_not_allowed(request, 'GET')
        allowed = set() if run_id else {'job_key', 'window', 'limit', 'cursor'}
        query = single_query(request, monitor_timeline.PARAMS if history else allowed)
        with operational_read():
            if history:
                data = public_value(monitor_timeline.build(query))
            else:
                data = public_value(monitor_trace.detail(run_id) if run_id else
                                    monitor_trace.page(query, request.user.pk))
    except AssetReadError:
        return error(request, 'INVALID_REQUEST', 'Invalid monitor request.', 400)
    except JobRun.DoesNotExist:
        return error(request, 'NOT_FOUND', 'Run unavailable.', 404)
    except (DatabaseError, ValueError, TypeError, OverflowError):
        return error(request, 'MONITOR_UNAVAILABLE', 'Monitor unavailable.', 503)
    rows = [data['run']] if run_id else data.get('runs', [])
    response = envelope_response(request, data, SCHEMA)
    if history or (rows and all(row['status'] in monitor_trace.TERMINAL for row in rows)):
        digest = salted_hmac(SCHEMA, json.dumps([str(request.user.pk), data], sort_keys=True),
                             algorithm='sha256').hexdigest()
        tag = f'"{digest}"'
        if request.headers.get('If-None-Match') == tag:
            response = HttpResponseNotModified()
        response['ETag'] = tag
    response['Cache-Control'] = 'private, no-store'
    patch_vary_headers(response, ('Cookie',))
    return response


def timeline(request):
    return _read(request, history=True)


def runs(request):
    return _read(request)


def run_detail(request, run_id):
    return _read(request, run_id)
