"""Shared HTTP policy for account-administrator monitoring reads."""
import json
from functools import wraps

from django.db import DatabaseError
from django.http import HttpResponseNotModified
from django.utils.cache import patch_vary_headers
from django.utils.crypto import salted_hmac

from pam.authentication import managed_accounts as managed
from pam.authentication.errors import error
from pam.jobs.models import JobRun
from .common import AssetReadError, method_not_allowed


def admin_get(view):
    @wraps(view)
    def guarded(request, *args, **kwargs):
        try:
            if managed.role_for(request.user) != managed.ACCOUNT_ADMIN:
                return error(request, 'ACCOUNT_ADMIN_REQUIRED', 'Administrator required.', 403)
            if request.method != 'GET':
                return method_not_allowed(request, 'GET')
            return view(request, *args, **kwargs)
        except AssetReadError as exc:
            if exc.code in ('SNAPSHOT_EXPIRED', 'NOT_FOUND'):
                return error(request, exc.code, 'Monitor snapshot unavailable.', exc.status)
            return error(request, 'INVALID_REQUEST', 'Invalid monitor request.', 400)
        except JobRun.DoesNotExist:
            return error(request, 'NOT_FOUND', 'Run unavailable.', 404)
        except (DatabaseError, ValueError, TypeError, OverflowError):
            return error(request, 'MONITOR_UNAVAILABLE', 'Monitor unavailable.', 503)
    return guarded


def monitor_response(request, response, data, salt=None):
    if salt:
        digest = salted_hmac(salt, json.dumps([str(request.user.pk), data], sort_keys=True),
                             algorithm='sha256').hexdigest()
        tag = f'"{digest}"'
        if request.headers.get('If-None-Match') == tag:
            response = HttpResponseNotModified()
        response['ETag'] = tag
    response['Cache-Control'] = 'private, no-store'
    patch_vary_headers(response, ('Cookie',))
    return response
