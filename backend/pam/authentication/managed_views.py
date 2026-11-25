"""Same-origin account administration and one-time activation."""

import json
import re

from django.core.exceptions import RequestDataTooBig
from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.debug import sensitive_variables

from pam.core.errors import PersistenceError
from . import managed_accounts as managed
from .errors import error
from .views import require_method


def _https(request):
    if not managed.enabled():
        raise managed.AccountRejected('NOT_FOUND', 404)
    if not request.is_secure():
        raise managed.AccountRejected('HTTPS_REQUIRED', 403)


@sensitive_variables('value')
def _body(request, keys):
    if request.content_type != 'application/json':
        raise managed.AccountRejected('INVALID_CONTENT_TYPE', 415)
    try:
        value = json.loads(request.body)
    except (ValueError, UnicodeError, RequestDataTooBig, RecursionError):
        raise managed.AccountRejected('INVALID_REQUEST') from None
    if not isinstance(value, dict) or set(value) != keys:
        raise managed.AccountRejected('INVALID_REQUEST')
    return value


def _failure(request, exc):
    if isinstance(exc, managed.AccountRejected):
        return error(request, exc.code, 'Account request rejected.', exc.status)
    return error(request, 'AUTH_UNAVAILABLE', 'Account service temporarily unavailable.', 503)


def accounts(request):
    try:
        _https(request)
        managed.administrator(request.user)
        if request.method == 'POST':
            result = managed.open_account(request.user, _body(request, {'username'})['username'])
            return JsonResponse(result, status=201)
        rejected = require_method(request, 'GET')
        if rejected is not None:
            rejected['Allow'] = 'GET, POST'
            return rejected
        if set(request.GET) - {'after', 'q', 'status'} or any(len(values) != 1 for _, values in request.GET.lists()):
            raise managed.AccountRejected('INVALID_REQUEST')
        after = request.GET.get('after', '0')
        query = request.GET.get('q', '')
        status = request.GET.get('status', '')
        if (not re.fullmatch(r'[0-9]{1,19}', after) or int(after) >= 2**63
                or not re.fullmatch(r'[A-Za-z0-9._-]{0,150}', query)
                or status not in ('', 'PENDING', 'ACTIVE', 'DISABLED')):
            raise managed.AccountRejected('INVALID_REQUEST')
        return JsonResponse(managed.list_accounts(request.user, int(after), query=query.lower(), status=status))
    except (managed.AccountRejected, DatabaseError, PersistenceError) as exc:
        return _failure(request, exc)


def change_account(request, identity, *, reissue):
    try:
        _https(request)
        managed.administrator(request.user)
        rejected = require_method(request, 'POST')
        if rejected is not None:
            return rejected
        _body(request, set())
        if not 0 < identity < 2**63:
            raise managed.AccountRejected('ACCOUNT_NOT_FOUND', 404)
        return JsonResponse(managed.change_pending_account(request.user, identity, reissue=reissue))
    except (managed.AccountRejected, DatabaseError, PersistenceError) as exc:
        return _failure(request, exc)


@sensitive_variables('credentials')
def activate(request):
    try:
        _https(request)
        rejected = require_method(request, 'POST')
        if rejected is not None:
            return rejected
        credentials = _body(request, {'token', 'password'})
        managed.activate_account(**credentials)
        return JsonResponse({'activated': True})
    except (managed.AccountRejected, DatabaseError, PersistenceError) as exc:
        return _failure(request, exc)
