"""Global owner boundary, server-side session time limits, and shell response headers."""

import math
from time import time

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
from pam.authentication.owner import is_owner, owner_request
from . import managed_accounts as managed

PUBLIC_PATHS = frozenset({"/alive/", "/auth/csrf/", "/auth/login/"})
MONITOR_PATHS = frozenset({'system-monitor-sources', 'system-monitor-runs', 'system-monitor-run-detail',
                           'system-monitor-timeline', 'system-monitor-lineage'})
ADMIN_PATHS = MONITOR_PATHS | frozenset({'csrf', 'login', 'logout', 'session', 'managed-accounts',
    'managed-account-activate', 'managed-account-reset-complete', 'managed-account-reissue',
    'managed-account-disable', 'managed-account-note', 'managed-account-enable',
    'managed-account-reset-password', 'managed-account-delete', 'system-health', 'system-settings'})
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
        try:
            request.get_host()
        except DisallowedHost:
            response = error(request, "INVALID_HOST", "Request host rejected.", 400)
        else:
            response = self.get_response(request)
        monitor = getattr(getattr(request, 'resolver_match', None), 'url_name', None) in MONITOR_PATHS
        disclosure = (getattr(getattr(request, 'resolver_match', None), 'url_name', None)
                      == 'equity-portfolio-disclosures' and response.status_code in (200, 304)
                      and response.has_header('ETag'))
        if not disclosure:
            response["Cache-Control"] = "private, no-store" if monitor else "no-store"
        if monitor:
            patch_vary_headers(response, ('Cookie',))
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
    async_capable = False

    def __call__(self, request):
        token = owner_request.set(request)
        try:
            return super().__call__(request)
        finally:
            owner_request.reset(token)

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
            formal = managed.enabled()
            public_path = request.path_info in PUBLIC_PATHS or (formal and request.path_info in ('/auth/activate/', '/auth/reset-password/'))
            if authenticated:
                role = managed.role_for(request.user) if formal else None
                valid = role in (managed.ACCOUNT_ADMIN, managed.INVESTOR) if formal else is_owner(request.user)
                if not valid:
                    logout(request)
                    return error(request, "OWNER_REQUIRED", "Owner access required.", 403)
                current = time()
                if not valid_session_times(request.session, current):
                    logout(request)
                    if not public_path:
                        return error(request, "SESSION_EXPIRED", "Session expired.", 403)
                    return None
                request.pam_user_role = role if formal else "OWNER"
                request.pam_subject_id = request.user.pk
                if formal and request.path_info.startswith('/api/v1/'):
                    expected_account = request.headers.get('X-PAM-Account-ID')
                    mutation = request.method not in ('GET', 'HEAD', 'OPTIONS')
                    if ((expected_account is not None or mutation) and expected_account != str(request.user.pk)):
                        return error(request, 'ACCOUNT_SESSION_CHANGED', 'Account session changed.', 409)
                if role == managed.ACCOUNT_ADMIN and request.resolver_match.url_name not in ADMIN_PATHS:
                    return error(request, 'ACCOUNT_ACCESS_REQUIRED', 'Personal account access required.', 403)
                if role == managed.INVESTOR and request.resolver_match.url_name in ('system-health', 'system-settings', *MONITOR_PATHS):
                    return error(request, 'ACCOUNT_ADMIN_REQUIRED', 'Account administrator required.', 403)
                request._pam_checked_user = request.user
                request.pam_session_changed = request.session.modified
                if (request.method in ('GET', 'HEAD') and not request.session.modified
                        and settings.PAM_SESSION_IDLE_SECONDS > 60
                        and current - request.session[LAST_SEEN] < 30):
                    request._pending_heartbeat = current
                    return None
                self._heartbeat(request, current)
            elif not public_path:
                return error(request, "AUTH_REQUIRED", "Authentication required.", 403)
        except OperationalError:
            return error(request, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable.", 503)
        return None

    def process_response(self, request, response):
        current = getattr(request, '_pending_heartbeat', None)
        if current is not None and response.status_code not in (200, 304) and not request.session.modified:
            self._heartbeat(request, current)
        return response

    @staticmethod
    def _heartbeat(request, current):
        request.session[LAST_SEEN] = current
        request.session.set_expiry(max(1, math.ceil(min(
            settings.PAM_SESSION_IDLE_SECONDS,
            settings.PAM_SESSION_ABSOLUTE_SECONDS - (current - request.session[STARTED_AT]),
        ))))
