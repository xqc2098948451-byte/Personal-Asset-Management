"""Global owner boundary, server-side session time limits, and shell response headers."""

import math
from time import time
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.exceptions import SessionInterrupted
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.exceptions import DisallowedHost
from django.db import OperationalError
from django.middleware.csrf import CsrfViewMiddleware
from django.utils.cache import patch_vary_headers
from django.utils.deprecation import MiddlewareMixin

from pam.authentication.errors import error
from pam.authentication.owner import is_owner

PUBLIC_PATHS = frozenset({"/alive/", "/auth/csrf/", "/auth/login/"})
STARTED_AT = "_pam_started_at"
LAST_SEEN = "_pam_last_seen"


class AuthenticationSessionMiddleware(SessionMiddleware):
    """Keep Django DB sessions; translate response-save races at their actual boundary."""

    def process_response(self, request, response):
        try:
            return super().process_response(request, response)
        except OperationalError:
            response = error(request, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable.", 503)
        except SessionInterrupted as exc:
            # Django 5.2 DB save wraps DatabaseError -> UpdateError -> SessionInterrupted.
            update_error = exc.__context__
            database_error = update_error.__context__ if isinstance(update_error, UpdateError) else None
            if isinstance(database_error, OperationalError):
                response = error(request, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable.", 503)
            else:
                response = error(request, "SESSION_EXPIRED", "Session expired.", 403)
                response.delete_cookie(settings.SESSION_COOKIE_NAME, path=settings.SESSION_COOKIE_PATH,
                                       domain=settings.SESSION_COOKIE_DOMAIN,
                                       samesite=settings.SESSION_COOKIE_SAMESITE)
        patch_vary_headers(response, ("Cookie",))
        return response


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = uuid4().hex
        try:
            request.get_host()
        except DisallowedHost:
            response = error(request, "INVALID_HOST", "Request host rejected.", 400)
        else:
            response = self.get_response(request)
        response["Cache-Control"] = "no-store"
        response["X-Frame-Options"] = "DENY"
        # Inline styles accommodate Vue/Element Plus/ECharts; scripts still default to self only.
        response["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        return response


def valid_session_times(session, current):
    started, last_seen = session.get(STARTED_AT), session.get(LAST_SEEN)
    if not all(type(value) in (int, float) and math.isfinite(value) for value in (started, last_seen)):
        return False
    return (0 <= started <= last_seen <= current
            and current - last_seen < settings.PAM_SESSION_IDLE_SECONDS
            and current - started < settings.PAM_SESSION_ABSOLUTE_SECONDS)


class OwnerSessionMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        # /alive/ does not resolve request.user/session, even when a cookie is supplied.
        if request.path_info == "/alive/":
            return None
        # DRF marks APIView callbacks csrf_exempt. Enforce Django's standard check
        # against this non-exempt callback, so every resolved write stays protected.
        rejected = CsrfViewMiddleware(self.get_response).process_view(
            request, self.process_view, view_args, view_kwargs,
        )
        if rejected is not None:
            return rejected
        if request.path_info != "/auth/csrf/" and not settings.PAM_AUTH_KEY_CONFIGURED:
            return error(request, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable.", 503)
        try:
            authenticated = request.user.is_authenticated
            if authenticated:
                if not is_owner(request.user):
                    logout(request)
                    return error(request, "OWNER_REQUIRED", "Owner access required.", 403)
                current = time()
                if not valid_session_times(request.session, current):
                    logout(request)
                    if request.path_info not in PUBLIC_PATHS:
                        return error(request, "SESSION_EXPIRED", "Session expired.", 403)
                    return None
                request.session[LAST_SEEN] = current
                request.session.set_expiry(max(1, math.ceil(min(
                    settings.PAM_SESSION_IDLE_SECONDS,
                    settings.PAM_SESSION_ABSOLUTE_SECONDS - (current - request.session[STARTED_AT]),
                ))))
            elif request.path_info not in PUBLIC_PATHS:
                return error(request, "AUTH_REQUIRED", "Authentication required.", 403)
        except OperationalError:
            return error(request, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable.", 503)
        return None
