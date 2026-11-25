"""Frozen five-route contract; reuse the established owner, CSRF and error envelope."""

from functools import wraps
import json
import re

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import IntegrityError, OperationalError
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_protect

from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.core.errors import PersistenceError, StaleGeneration
from pam.core.transactions import read_generation, read_transaction
from .errors import StrategyError
from .models import StrategyVersion
from .service import (create_version, current_activation, preview, serialize_activation,
                      serialize_version, visible_versions)

MAX_REQUEST_BYTES = 32768


def endpoint(*methods):
    def decorate(view):
        @csrf_protect
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                response = error(request, "METHOD_NOT_ALLOWED", "Method not allowed.", 405)
                response["Allow"] = ", ".join(methods)
                return response
            try:
                if not is_owner(request.user):
                    return error(request, "OWNER_REQUIRED", "Owner access required.", 403)
                return view(request, *args, **kwargs)
            except StrategyError as exc:
                return error(request, exc.code, "Strategy request rejected.", exc.status)
            except StaleGeneration as exc:
                return error(request, exc.code, "Strategy generation is stale.", 409)
            except PersistenceError as exc:
                return error(request, exc.code, "Strategy storage temporarily unavailable.", 503)
            except (ValidationError, IntegrityError, OperationalError):
                return error(request, "STRATEGY_UNAVAILABLE", "Strategy storage temporarily unavailable.", 503)
        return wrapped
    return decorate


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError("Non-finite JSON value.")


def _body(request, keys):
    if request.content_type != "application/json":
        raise StrategyError("INVALID_CONTENT_TYPE", 415)
    try:
        if len(request.body) > MAX_REQUEST_BYTES:
            raise ValueError()
        body = json.loads(request.body, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
    except (ValueError, UnicodeError, RecursionError, RequestDataTooBig):
        raise StrategyError("INVALID_REQUEST") from None
    if not isinstance(body, dict) or set(body) != set(keys):
        raise StrategyError("INVALID_REQUEST")
    return body


def _response(request, data, *, strategy_version_id=None, generation=None, status=200, **extra):
    response = JsonResponse({"data": data, "request_id": request.request_id,
        "strategy_version_id": str(strategy_version_id) if strategy_version_id else None,
        "data_generation": read_generation() if generation is None else generation, **extra}, status=status)
    response["Cache-Control"] = "no-store"
    return response


@endpoint("POST")
def strategy_preview(request):
    body = _body(request, {"candidate", "base_version", "base_generation"})
    result = preview(**body, actor=request.user, session_key=request.session.session_key)
    return _response(request, result, strategy_version_id=result["base_version"], generation=result["base_generation"])


@endpoint("GET", "POST")
def strategies(request):
    if request.method == "POST":
        body = _body(request, {"candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge"})
        result = create_version(**body, idempotency_key=request.headers.get("Idempotency-Key"),
                                actor=request.user, session_key=request.session.session_key)
        return _response(request, serialize_version(result.version), strategy_version_id=result.version.pk,
                         status=200 if result.replayed else 201, replayed=result.replayed)
    if set(request.GET) - {"limit", "offset"} or any(len(request.GET.getlist(key)) != 1 for key in request.GET):
        raise StrategyError("INVALID_REQUEST")
    values = [request.GET.get("limit", "20"), request.GET.get("offset", "0")]
    if any(not re.fullmatch(r"[0-9]{1,10}", value) for value in values):
        raise StrategyError("INVALID_REQUEST")
    limit, offset = map(int, values)
    if not 1 <= limit <= 100:
        raise StrategyError("INVALID_REQUEST")
    # A short consistent DB read snapshot; no generation or domain records are changed.
    with read_transaction():
        versions = visible_versions(request.user.pk).select_related("goal").prefetch_related("parameters", "activations")
        data = [serialize_version(version) for version in versions[offset:offset + limit]]
        return _response(request, data, generation=read_generation(),
                         pagination={"limit": limit, "offset": offset, "count": versions.count()})


@endpoint("GET")
def strategy_current(request):
    with read_transaction():
        activation = current_activation(request.user.pk)
        return _response(request, serialize_version(activation.strategy_version),
            strategy_version_id=activation.strategy_version_id, generation=read_generation(),
            activation=serialize_activation(activation))


@endpoint("GET")
def strategy_detail(request, version_id):
    with read_transaction():
        try:
            version = visible_versions(request.user.pk).get(pk=version_id)
        except StrategyVersion.DoesNotExist:
            raise StrategyError("NOT_FOUND", 404) from None
        return _response(request, serialize_version(version), strategy_version_id=version.pk, generation=read_generation())


urlpatterns = [
    path("", strategies, name="strategies"),
    path("preview/", strategy_preview, name="strategy-preview"),
    path("current/", strategy_current, name="strategy-current"),
    path("<uuid:version_id>/", strategy_detail, name="strategy-detail"),
]
