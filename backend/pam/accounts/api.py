"""Only the five frozen routes; reuse owner sessions, real CSRF and error envelope."""

from functools import wraps
import json
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import IntegrityError, OperationalError
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_protect
from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.core.errors import PersistenceError, StaleGeneration
from pam.core.transactions import read_generation
from pam.strategy.service import current_activation
from .confirmation import ARCHIVE, commit, context, preview, serialize_confirmation
from .errors import ConfirmationError

PREVIEW_KEYS = {"candidate", "base_revisions", "base_generation"}
COMMIT_KEYS = PREVIEW_KEYS | {"preview_id", "content_hash", "preview_binding", "challenge"}


def endpoint(method):
    def decorate(view):
        @csrf_protect
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method != method:
                response = error(request, "METHOD_NOT_ALLOWED", "Method not allowed.", 405)
                response["Allow"] = method
                return response
            try:
                if not is_owner(request.user):
                    return error(request, "OWNER_REQUIRED", "Owner access required.", 403)
                return view(request, *args, **kwargs)
            except ConfirmationError as exc:
                return error(request, exc.code, "Account confirmation rejected.", exc.status)
            except StaleGeneration as exc:
                return error(request, exc.code, "Account generation is stale.", 409)
            except PersistenceError as exc:
                return error(request, exc.code, "Account storage temporarily unavailable.", 503)
            except (ValidationError, IntegrityError, OperationalError):
                return error(request, "CONFIRMATION_UNAVAILABLE", "Account storage temporarily unavailable.", 503)
        return wrapped
    return decorate


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError()


def _body(request, keys):
    if request.content_type != "application/json":
        raise ConfirmationError("INVALID_CONTENT_TYPE", 415)
    try:
        if len(request.body) > 32768:
            raise ValueError()
        body = json.loads(request.body, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
        if not isinstance(body, dict) or set(body) != keys:
            raise ValueError()
        return body
    except (ValueError, UnicodeError, RecursionError, RequestDataTooBig):
        raise ConfirmationError() from None


def _response(request, data, *, generation=None, status=200, **extra):
    response = JsonResponse({"data": data, "request_id": request.request_id,
        "strategy_version_id": str(current_activation().strategy_version_id),
        "data_generation": read_generation() if generation is None else generation, **extra}, status=status)
    response["Cache-Control"] = "no-store"
    return response


@endpoint("GET")
def confirmation_context(request):
    if set(request.GET) != {"module", "period"} or any(len(request.GET.getlist(key)) != 1 for key in request.GET):
        raise ConfirmationError()
    result = context(module=request.GET["module"], period=request.GET["period"], actor=request.user)
    return _response(request, result, generation=result["data_generation"])


@endpoint("POST")
def confirmation_preview(request):
    result = preview(**_body(request, PREVIEW_KEYS), actor=request.user, session_key=request.session.session_key)
    return _response(request, result, generation=result["base_generation"])


def _commit_response(request, body, purpose=None):
    extra = {"purpose": purpose} if purpose else {}
    result = commit(**body, **extra, idempotency_key=request.headers.get("Idempotency-Key"),
        actor=request.user, session_key=request.session.session_key)
    return _response(request, serialize_confirmation(result.confirmation), status=200 if result.replayed else 201,
        replayed=result.replayed)


@endpoint("POST")
def confirmation_commit(request):
    return _commit_response(request, _body(request, COMMIT_KEYS))


def _archive_body(request, keys, holding_id):
    body = _body(request, keys)
    value = body["candidate"]
    if (not isinstance(value, dict) or value.get("changes") != [{"operation": "ARCHIVE", "holding_id": str(holding_id)}]):
        raise ConfirmationError("ARCHIVE_ID_MISMATCH")
    return body


@endpoint("POST")
def archive_preview(request, holding_id):
    result = preview(**_archive_body(request, PREVIEW_KEYS, holding_id), purpose=ARCHIVE,
        actor=request.user, session_key=request.session.session_key)
    return _response(request, result, generation=result["base_generation"])


@endpoint("POST")
def archive_commit(request, holding_id):
    return _commit_response(request, _archive_body(request, COMMIT_KEYS, holding_id), ARCHIVE)


urlpatterns = [
    path("manual-confirmations/context/", confirmation_context),
    path("manual-confirmations/preview/", confirmation_preview),
    path("manual-confirmations/commit/", confirmation_commit),
    path("holdings/<uuid:holding_id>/archive/preview/", archive_preview),
    path("holdings/<uuid:holding_id>/archive/commit/", archive_commit),
]
