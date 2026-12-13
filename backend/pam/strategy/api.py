"""Versioned strategy routes; reuse the established owner, CSRF and error envelope."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime
from functools import wraps
from uuid import UUID
import json
import re

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import IntegrityError, OperationalError
from django.db.models import Q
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


def _body(request, keys, *, reserve_keys=None):
    if request.content_type != "application/json":
        raise StrategyError("INVALID_CONTENT_TYPE", 415)
    try:
        if len(request.body) > MAX_REQUEST_BYTES:
            raise ValueError()
        body = json.loads(request.body, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
    except (ValueError, UnicodeError, RecursionError, RequestDataTooBig):
        raise StrategyError("INVALID_REQUEST") from None
    if reserve_keys and isinstance(body, dict) and body.get('action') == 'RESERVE':
        keys = keys | reserve_keys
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


def _encode_cursor(created_at, version_id):
    payload = f"{created_at.isoformat(timespec='microseconds')}|{version_id}"
    return urlsafe_b64encode(payload.encode("ascii")).decode("ascii").rstrip("=")


def _decode_cursor(token):
    # UTC ISO timestamp (32), separator (1), UUID (36): 69 bytes, 92 unpadded characters.
    if not re.fullmatch(r"[A-Za-z0-9_-]{92}", token):
        raise StrategyError("INVALID_REQUEST")
    try:
        timestamp, identifier = urlsafe_b64decode(token).decode("ascii").split("|")
        created_at, version_id = datetime.fromisoformat(timestamp), UUID(identifier)
    except ValueError as exc:
        raise StrategyError("INVALID_REQUEST") from exc
    if not timestamp.endswith("+00:00") or token != _encode_cursor(created_at, version_id):
        raise StrategyError("INVALID_REQUEST")
    return created_at, version_id


@endpoint("GET", "POST")
def strategies(request):
    if request.method == "POST":
        body = _body(request, {"candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge"})
        result = create_version(**body, idempotency_key=request.headers.get("Idempotency-Key"),
                                actor=request.user, session_key=request.session.session_key)
        return _response(request, serialize_version(result.version), strategy_version_id=result.version.pk,
                         status=200 if result.replayed else 201, replayed=result.replayed)
    if (set(request.GET) - {"limit", "offset", "cursor"}
            or {"cursor", "offset"} <= set(request.GET)
            or any(len(request.GET.getlist(key)) != 1 for key in request.GET)):
        raise StrategyError("INVALID_REQUEST")
    values = [request.GET.get("limit", "20"), request.GET.get("offset", "0")]
    if any(not re.fullmatch(r"[0-9]{1,10}", value) for value in values):
        raise StrategyError("INVALID_REQUEST")
    limit, offset = map(int, values)
    if not 1 <= limit <= 100:
        raise StrategyError("INVALID_REQUEST")
    cursor = _decode_cursor(request.GET["cursor"]) if "cursor" in request.GET else None
    # A short consistent DB read snapshot; no generation or domain records are changed.
    with read_transaction():
        versions = visible_versions(request.user.pk).select_related("goal").prefetch_related("parameters", "activations")
        count = versions.count()
        if cursor:
            timestamp, version_id = cursor
            versions = versions.filter(Q(created_at__lt=timestamp) | Q(created_at=timestamp, id__lt=version_id))
        page = list(versions.order_by("-created_at", "-id")[offset:offset + limit + 1])
        has_more = len(page) > limit
        page = page[:limit]
        pagination = {
            "limit": limit, "offset": None if cursor else offset, "count": count,
            "has_more": has_more,
            "next_cursor": _encode_cursor(page[-1].created_at, page[-1].pk) if has_more else None,
        }
        return _response(request, [serialize_version(version) for version in page],
                         generation=read_generation(), pagination=pagination)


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


@endpoint("GET")
def strategy_presets(request):
    from .presets import PRESETS, preset
    return _response(request, dict(default='BALANCED', presets={key: preset(key) for key in PRESETS}))


@endpoint("POST")
def capital_command(request):
    from pam.calculation.capital_state import command
    from pam.core.transactions import run_short_write
    body = _body(request, {'action', 'assessment_id'}, reserve_keys={'event_id', 'net_minor'})
    return _response(request, run_short_write(lambda: command(request.user.pk, body)))


@endpoint("GET")
def capital_status(request):
    from pam.calculation.capital_state import snapshot
    with read_transaction():
        run, data = snapshot(request.user.pk)
        return _response(request, data, strategy_version_id=run.strategy_version_id,
            run_id=str(run.pk), generation=run.data_generation)


urlpatterns = [
    path("capital/", capital_status, name="capital-status"),
    path("capital/command/", capital_command, name="capital-command"),
    path("presets/", strategy_presets, name="strategy-presets"),
    path("", strategies, name="strategies"),
    path("preview/", strategy_preview, name="strategy-preview"),
    path("current/", strategy_current, name="strategy-current"),
    path("<uuid:version_id>/", strategy_detail, name="strategy-detail"),
]
