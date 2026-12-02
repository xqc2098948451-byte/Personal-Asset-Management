"""Small authentication error contract; framework internals never become the message."""

from uuid import uuid4

from django.http import JsonResponse
from rest_framework.response import Response
from rest_framework.views import exception_handler


def payload(request, code, message):
    return {"code": code, "message": message, "field_errors": {},
            "request_id": getattr(request, "request_id", None) or uuid4().hex}


def error(request, code, message, status, *, details=None):
    data = payload(request, code, message)
    if status in (400, 409) and details:
        data["details"] = details
    response = JsonResponse(data, status=status)
    response["Cache-Control"] = "no-store"
    return response


def csrf_failure(request, reason=""):
    return error(request, "CSRF_FAILED", "CSRF validation failed.", 403)


def api_exception_handler(exc, context):
    handled = exception_handler(exc, context)
    if handled is None:
        return None
    codes = {400: "INVALID_REQUEST", 403: "PERMISSION_DENIED", 404: "NOT_FOUND",
             405: "METHOD_NOT_ALLOWED", 415: "INVALID_CONTENT_TYPE", 429: "LOGIN_COOLDOWN"}
    response = Response(payload(context["request"], codes.get(handled.status_code, "REQUEST_REJECTED"),
                                "Request rejected."), status=handled.status_code, headers=handled.headers)
    response["Cache-Control"] = "no-store"
    return response
