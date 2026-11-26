"""Log final request outcomes without serializing request or response data."""

import json
import logging
from time import monotonic
from uuid import uuid4

from django.conf import settings

from .security_audit import audit_event, safe_role


logger = logging.getLogger("pam.http")
METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"})


class WaitressLogFormatter(logging.Formatter):
    def format(self, record):
        # Transport errors can embed raw paths, forwarded headers and exception messages.
        return json.dumps(dict(event="waitress_transport", level=record.levelno), separators=(",", ":"))


class RequestLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = monotonic()
        request_id = request.request_id = uuid4().hex[:16]
        response = self.get_response(request)
        elapsed_ms = int((monotonic() - started) * 1000)
        status = response.status_code
        method = request.method if request.method in METHODS else "OTHER"
        match = request.resolver_match
        # Resolver routes are defined by the application. Unmatched paths may contain arbitrary data.
        path = "/" + match.route if match and match.route else "<unresolved>"
        role = safe_role(getattr(request, "pam_user_role", None))
        if status >= 400 or elapsed_ms >= settings.PAM_HTTP_SLOW_REQUEST_MS:
            logger.info(json.dumps(dict(event="http_request", request_id=request_id,
                method=method, path=path, status=status, elapsed_ms=elapsed_ms, user_role=role),
                separators=(",", ":")))

        if method == "POST":
            if path == "/auth/login/" and (status == 200 or status >= 400):
                event = "auth_login_succeeded" if status == 200 else "auth_login_failed"
                subject_id = getattr(request, "pam_subject_id", None) if status == 200 else None
                audit_event(event, actor_role=role, subject_id=subject_id, status=status)
            elif path == "/auth/logout/" and status == 200:
                audit_event("auth_logout", actor_role=role, subject_id=getattr(request, "pam_subject_id", None),
                            status=status)
            elif path == "/api/v1/manual-confirmations/commit/" and status == 201:
                # The confirmation API returns 201 for a committed write and 200 for a replay.
                audit_event("manual_commit", actor_role=role, subject_id=getattr(request, "pam_subject_id", None),
                            status=status)
        return response
