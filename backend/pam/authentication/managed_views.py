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
def _body(request, keys, *, optional=()):
    if request.content_type != 'application/json':
        raise managed.AccountRejected('INVALID_CONTENT_TYPE', 415)
    try:
        value = json.loads(request.body)
    except (ValueError, UnicodeError, RequestDataTooBig, RecursionError):
        raise managed.AccountRejected('INVALID_REQUEST') from None
    if not isinstance(value, dict) or not keys <= value.keys() <= keys.union(optional):
        raise managed.AccountRejected('INVALID_REQUEST')
    return value


def _failure(request, exc):
    if isinstance(exc, managed.AccountRejected):
        return error(request, exc.code, 'Account request rejected.', exc.status)
    return error(request, 'AUTH_UNAVAILABLE', 'Account service temporarily unavailable.', 503)


@sensitive_variables('result')
def accounts(request):
    try:
        _https(request)
        managed.administrator(request.user)
        if request.method == 'POST':
            result = managed.open_account(request.user, **_body(request, {'username'}, optional=('note',)))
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
                or len(query) > 150 or any(not (char.isalnum() or char in ' ._-') for char in query)
                or status not in ('', 'PENDING', 'ACTIVE', 'DISABLED')):
            raise managed.AccountRejected('INVALID_REQUEST')
        return JsonResponse(managed.list_accounts(request.user, int(after), query=query, status=status))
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


@sensitive_variables('result')
def administer_account(request, identity, *, operation):
    try:
        _https(request)
        managed.administrator(request.user)
        rejected = require_method(request, 'POST')
        if rejected is not None:
            return rejected
        if not 0 < identity < 2**63:
            raise managed.AccountRejected('ACCOUNT_NOT_FOUND', 404)
        if operation == 'note':
            result = managed.update_account_note(request.user, identity, _body(request, {'note'})['note'])
        elif operation == 'delete':
            username = _body(request, {'username'})['username']
            result = managed.delete_account(request.user, identity, username)
        else:
            _body(request, set())
            action = {'enable': managed.enable_account, 'reset-password': managed.issue_password_reset}[operation]
            result = action(request.user, identity)
        return JsonResponse(result)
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


@sensitive_variables('credentials')
def reset_password(request):
    try:
        _https(request)
        rejected = require_method(request, 'POST')
        if rejected is not None:
            return rejected
        credentials = _body(request, {'token', 'password'})
        result = managed.complete_password_reset(**credentials)
        # A signed-in recipient's session may have just been revoked. Prevent
        # SessionMiddleware from trying to save that key on the response.
        key = request.session.session_key
        if key is not None and not request.session.exists(key):
            request.session.flush()
        return JsonResponse(result)
    except (managed.AccountRejected, DatabaseError, PersistenceError) as exc:
        return _failure(request, exc)
