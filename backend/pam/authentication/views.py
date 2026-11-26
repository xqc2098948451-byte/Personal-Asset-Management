"""Same-origin Django views: anonymous login is covered by CsrfViewMiddleware."""

import json
from time import time

from django.conf import settings
from django.contrib.auth import login as django_login, logout as django_logout
from django.core.exceptions import RequestDataTooBig
from django.db import OperationalError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.timezone import now
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables

from pam.authentication.errors import error
from pam.authentication.middleware import STARTED_AT, LAST_SEEN
from . import managed_accounts as managed


def require_method(request, allowed):
    if request.method == allowed:
        return None
    response = error(request, "METHOD_NOT_ALLOWED", "Method not allowed.", 405)
    response["Allow"] = allowed
    return response


@ensure_csrf_cookie
def csrf(request):
    rejected = require_method(request, "GET")
    return rejected if rejected is not None else JsonResponse({"csrfToken": get_token(request)})


@csrf_protect
@sensitive_post_parameters("password")
@sensitive_variables("credentials", "password")
def login(request):
    rejected = require_method(request, "POST")
    if rejected is not None:
        return rejected
    if managed.enabled() and not request.is_secure():
        return error(request, 'HTTPS_REQUIRED', 'HTTPS required.', 403)
    if request.content_type != "application/json":
        return error(request, "INVALID_CONTENT_TYPE", "JSON request required.", 415)
    try:
        credentials = json.loads(request.body)
    except (ValueError, UnicodeDecodeError, RequestDataTooBig):
        return error(request, "INVALID_REQUEST", "Invalid login request.", 400)
    if (not isinstance(credentials, dict) or set(credentials) != {"username", "password"}
            or not isinstance(credentials.get("username"), str)
            or not 1 <= len(credentials["username"]) <= 150
            or not isinstance(credentials.get("password"), str)
            or not 1 <= len(credentials["password"]) <= 1024):
        return error(request, "INVALID_REQUEST", "Invalid login request.", 400)
    from pam.authentication.rate_limit import authenticate_attempt

    try:
        user, role, retry_after = authenticate_attempt(
            request, credentials["username"], credentials["password"], now(),
        )
        if retry_after:
            response = error(request, "LOGIN_COOLDOWN", "Login temporarily unavailable; retry later.", 429)
            response["Retry-After"] = str(retry_after)
            return response
        if user is None:
            return error(request, "INVALID_CREDENTIALS", "Invalid credentials.", 403)
        # Django preserves the key when the same user logs in again; always revoke it here.
        if request.user.is_authenticated and request.user.pk == user.pk:
            request.session.cycle_key()
        django_login(request, user)
        current = time()
        request.session[STARTED_AT] = request.session[LAST_SEEN] = current
        request.session.set_expiry(min(settings.PAM_SESSION_IDLE_SECONDS, settings.PAM_SESSION_ABSOLUTE_SECONDS))
    except OperationalError:
        return error(request, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable.", 503)
    request.pam_user_role = role
    request.pam_subject_id = user.pk
    return JsonResponse({"authenticated": True})


@csrf_protect
def logout(request):
    rejected = require_method(request, "POST")
    if rejected is not None:
        return rejected
    django_logout(request)
    return JsonResponse({"authenticated": False})


def session(request):
    rejected = require_method(request, "GET")
    if rejected is not None:
        return rejected
    if managed.enabled():
        role = managed.role_for(request.user)
        if role is None:
            django_logout(request)
            return error(request, 'OWNER_REQUIRED', 'Account access required.', 403)
        return JsonResponse({'authenticated': True, 'role': role, 'account_id': request.user.pk})
    return JsonResponse({'authenticated': True})
