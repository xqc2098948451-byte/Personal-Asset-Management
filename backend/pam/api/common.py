"""One transaction and one captured valuation authority per asset request."""
from dataclasses import dataclass
from datetime import datetime
from decimal import DecimalException
from collections import OrderedDict
from functools import wraps
import json
import re
from threading import Lock
from typing import Protocol, TypedDict

_MANIFEST_CACHE = OrderedDict()
_MANIFEST_LOCK = Lock()


def _parse_manifest(run_id, input_hash, raw):
    key = (str(run_id), input_hash)
    with _MANIFEST_LOCK:
        cached = _MANIFEST_CACHE.get(key)
        if cached is not None:
            _MANIFEST_CACHE.move_to_end(key)
            return cached
    parsed = json.loads(raw)
    with _MANIFEST_LOCK:
        _MANIFEST_CACHE[key] = parsed
        _MANIFEST_CACHE.move_to_end(key)
        while len(_MANIFEST_CACHE) > 16:
            _MANIFEST_CACHE.popitem(last=False)
    return parsed

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse
from django.urls import path, re_path
from django.views.decorators.csrf import csrf_protect
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pam.accounts.models import AccountConfirmation
from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.calculation.models import ValuationRun
from pam.calculation.publication import CurrentAssessmentView
from pam.core.audit import strict_json
from pam.core.errors import PersistenceError
from pam.core.transactions import read_transaction
from .metrics import ASSET_READ_SCHEMA_VERSION, compact_input_dates, public_value
from .schemas import DEFINITIONS

_LIMIT_SCHEMA = DEFINITIONS['Pagination']['properties']['limit']
PAGINATION_PARAMETERS = (
    ('limit', 50, _LIMIT_SCHEMA['minimum'], _LIMIT_SCHEMA['maximum']),
    ('offset', 0, 0, 2**63 - 1),
)


class EndpointHandler(Protocol):
    def __call__(self, request: Request, *args, **kwargs) -> HttpResponse: ...


class WireJSONRenderer(JSONRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        # Keep the Django JSON encoding used by the existing wire contracts.
        return json.dumps(data, cls=DjangoJSONEncoder).encode('utf-8')


class TypedEndpoint(APIView):
    renderer_classes = (WireJSONRenderer,)
    parser_classes = ()
    authentication_classes = ()
    permission_classes = ()
    throttle_classes = ()
    handler: EndpointHandler | None = None

    def perform_authentication(self, request):
        # Django's owner-session middleware supplies the session identity.
        # Endpoint handlers retain their distinct owner and administrator rules.
        request.user = request._request.user

    def perform_content_negotiation(self, request, force=False):
        # v1 always emits JSON for all Accept headers.
        renderer, = self.get_renderers()
        return renderer, renderer.media_type

    @property
    def default_response_headers(self):
        return {}

    def get(self, request, *args, **kwargs):
        return self.handler(request, *args, **kwargs)

    post = get
    # Existing guards determine method rejection order and the exact Allow header.
    http_method_not_allowed = get


def endpoint_path(route, handler: EndpointHandler, *, name, methods=('get',), regex=False):
    route_factory = re_path if regex else path
    view = TypedEndpoint.as_view(handler=handler, http_method_names=methods)
    view.csrf_exempt = False
    view.endpoint_handler = handler
    return route_factory(route, csrf_protect(view), name=name)


class PaginationDTO(TypedDict):
    limit: int
    offset: int
    count: int


@dataclass(frozen=True)
class AssetEnvelope:
    schema_version: str
    run_id: str
    strategy_version_id: str
    data_generation: int
    calculated_at: str
    valuation_date: str
    input_dates: list

    def payload(self, data, pagination: PaginationDTO | None):
        body = {'data': public_value(data), **self.__dict__}
        if pagination is not None:
            body['pagination'] = pagination
        return body


class AssetReadError(Exception):
    def __init__(self, code, status=400):
        self.code, self.status = code, status


@dataclass(frozen=True)
class CurrentAssetReadContext:
    run_id: str
    strategy_version_id: str
    data_generation: int
    calculated_at: str
    valuation_date: str
    valuation_at: datetime
    input_dates: list
    manifest: dict
    metrics: dict
    assessment: dict
    confirmations: dict

    @classmethod
    def load(cls, owner_id, *, include_metrics=True, include_confirmations=True):
        """Caller holds one read snapshot through all materialization/serialization."""
        runs = ValuationRun.objects.select_related('capture', 'assessment', 'strategy_version').only(
            'id', 'owner_id', 'data_generation', 'created_at', 'valuation_date', 'valuation_at',
            'context_hash', 'context_manifest', 'input_hash', 'input_manifest', 'calculator_version',
            'compact_manifest', 'compact_hash', 'capture', 'assessment__strategy_version_id',
            'strategy_version__content_hash')
        if include_metrics:
            view = CurrentAssessmentView(owner_id).get()
            if view is None:
                raise AssetReadError('CURRENT_ASSESSMENT_UNAVAILABLE', 503)
            run = runs.get(pk=view['run_id'], owner_id=owner_id)
        else:
            run = runs.filter(owner_id=owner_id, assessment__currentassessment__owner_id=owner_id).first()
            if run is None:
                raise AssetReadError('CURRENT_ASSESSMENT_UNAVAILABLE', 503)
            view = dict(strategy_version_id=str(run.strategy_version_id), metrics=[],
                        valuation_date_vector=json.loads(run.compact_manifest)['date_vector'])
        run.clean()
        run.capture.clean()
        assessment = run.assessment
        if (assessment.strategy_version_id != run.strategy_version_id
                or view['strategy_version_id'] != str(run.strategy_version_id)
                or run.capture.manifest != run.input_manifest):
            raise ValueError('Inconsistent publication.')
        manifest = _parse_manifest(run.pk, run.input_hash, run.input_manifest)
        if (manifest['owner_id'] != owner_id or manifest['strategy_id'] != str(run.strategy_version_id)
                or manifest['strategy_hash'] != run.strategy_version.content_hash):
            raise ValueError('Inconsistent captured owner or strategy.')
        rows = view['metrics']
        if len({r['metric_key'] for r in rows}) != len(rows) or any(
                r['context_hash'] != run.context_hash or r['calculator_version'] != run.calculator_version
                for r in rows):
            raise ValueError('Inconsistent metric context.')
        # Only immutable exact confirmation IDs from this capture, never latest.
        confirmations = {}
        if include_confirmations:
            identities = {a['data']['confirmation_id'] for a in manifest['accounts']}
            identities.update(c['id'] for c in manifest['confirmations'])
            confirmations = {str(c.pk): dict(id=str(c.pk), module=c.module,
                as_of_date=c.as_of_date.isoformat(), confirmed_at=c.confirmed_at.isoformat())
                for c in AccountConfirmation.objects.filter(owner_id=owner_id, pk__in=identities)
                    .only('module', 'as_of_date', 'confirmed_at')}
            if identities != set(confirmations):
                raise ValueError('Inconsistent confirmation ownership.')
        for item in manifest['accounts']:
            if item['entity'].get('owner_id', owner_id) != owner_id:
                raise ValueError('Inconsistent captured owner.')
        return cls(str(run.pk), str(run.strategy_version_id), run.data_generation,
            run.created_at.isoformat(), run.valuation_date.isoformat(), run.capture.valuation_at,
            compact_input_dates(public_value(view['valuation_date_vector'])), manifest,
            {r['metric_key']: r for r in rows}, view, confirmations)

    def envelope(self, data, pagination: PaginationDTO | None = None):
        return AssetEnvelope(ASSET_READ_SCHEMA_VERSION, self.run_id, self.strategy_version_id,
            self.data_generation, self.calculated_at, self.valuation_date, self.input_dates).payload(data, pagination)

    def used(self, model, identity):
        return any(l['model'] == model and l['identity'] == str(identity) for l in self.manifest['market'])

    def target(self, prefix):
        parameters = self.manifest['strategy_configuration']['parameters']
        return {key: public_value(parameters.get(prefix + '.' + key, {}).get('value'))
            for key in ('lower', 'upper', 'lower_tolerance', 'upper_tolerance')}

    def confirmation(self, module):
        return [self.confirmations[c['id']] for c in self.manifest['confirmations'] if c['module'] == module]


def queryset_page(rows, query):
    limit, offset = query['limit'], query['offset']
    pagination = PaginationDTO(limit=limit, offset=offset, count=rows.count())
    return list(rows[offset:offset + limit]), pagination


def page[T](items: list[T], query, *, prefix='') -> tuple[list[T], PaginationDTO]:
    limit, offset = (query[prefix + key] for key in ('limit', 'offset'))
    return items[offset:offset + limit], PaginationDTO(limit=limit, offset=offset, count=len(items))


def pagination_query(query, *, prefix=''):
    query = dict(query)
    for name, default, minimum, maximum in PAGINATION_PARAMETERS:
        key = prefix + name
        value = query.get(key, str(default))
        if not re.fullmatch(r'[0-9]{1,19}', value) or not minimum <= int(value) <= maximum:
            raise AssetReadError('INVALID_REQUEST')
        query[key] = int(value)
    return query


def json_response(request: HttpRequest | Request, body: dict, *, status=200, headers=None):
    renderer = WireJSONRenderer()
    response = Response({**body, 'request_id': request.request_id}, status=status,
                        headers=headers if headers is not None else {'Cache-Control': 'no-store'})
    response.accepted_renderer = renderer
    response.accepted_media_type = renderer.media_type
    response.renderer_context = {}
    # Some callers gzip or inspect the response before returning to APIView.
    return response.render()


def no_store_response(request, body, *, status=200):
    return json_response(request, body, status=status)


def envelope_response(request, data, schema_version, *, status=200, **metadata):
    return no_store_response(request, dict(data=data, schema_version=schema_version, **metadata), status=status)


def strict_json_object(request: HttpRequest | Request, *, max_bytes: int, forbid_floats=False) -> dict:
    if request.content_type != 'application/json':
        raise ValueError()
    raw = request.body
    if len(raw) > max_bytes:
        raise ValueError()
    data = strict_json(raw, forbid_floats=forbid_floats)
    if type(data) is not dict:
        raise ValueError()
    return data


def query_values(request: HttpRequest | Request):
    return request.query_params if isinstance(request, Request) else request.GET


def single_query(request: HttpRequest | Request, allowed) -> dict[str, str]:
    query = {}
    for key, values in query_values(request).lists():
        if key not in allowed or len(values) != 1:
            raise AssetReadError('INVALID_REQUEST')
        query[key] = values[0]
    return query


def method_not_allowed(request, allow):
    response = error(request, 'METHOD_NOT_ALLOWED', 'Method not allowed.', 405)
    response['Allow'] = allow
    return response


def validated_query(request, allowed, paginated):
    query = single_query(request, allowed)
    if paginated:
        query = pagination_query(query)
    if 'archived' in query and query['archived'] not in ('true', 'false'):
        raise AssetReadError('INVALID_REQUEST')
    if 'bucket' in query:
        if query['bucket'] == 'china_low_vol_dividend':
            raise AssetReadError('FUND_POOL_NOT_APPLICABLE')
        if query['bucket'] not in ('sp500', 'nasdaq100'):
            raise AssetReadError('INVALID_REQUEST')
    if 'instrument_code' in query and not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', query['instrument_code']):
        raise AssetReadError('INVALID_REQUEST')
    return query


def owner_get(*, selectors=(), paginated=False, cache_version=None, daily_scope=None, legacy_cache_only=False):
    """Reuse the existing session/owner/error boundary, including direct calls."""
    def decorate(reader):
        @wraps(reader)
        def view(request):
            if not request.user.is_authenticated:
                return error(request, 'AUTH_REQUIRED', 'Authentication required.', 403)
            try:
                if not is_owner(request.user):
                    return error(request, 'OWNER_REQUIRED', 'Owner access required.', 403)
            except DatabaseError:
                return error(request, 'CURRENT_ASSESSMENT_UNAVAILABLE', 'Current assessment unavailable.', 503)
            if request.method != 'GET':
                return method_not_allowed(request, 'GET')
            try:
                allowed = set(selectors) | ({'limit', 'offset'} if paginated else set())
                query = validated_query(request, allowed, paginated)
                from .display_snapshot_response import cached_response, enabled
                cached = cached_response(request, query, daily_scope=daily_scope)
                if cached is not None:
                    return cached
                with read_transaction():
                    owner_id = request.user.pk
                    if cache_version is None or (legacy_cache_only and enabled()):
                        body = reader(owner_id, query)
                    else:
                        from .read_cache import response_cache
                        key = (reader.__module__, reader.__name__, owner_id, tuple(sorted(query.items())),
                            cache_version(owner_id, query))
                        body = response_cache.get_or_build(key, lambda: reader(owner_id, query))
                    if daily_scope is not None:
                        from .daily_assets import add_daily_assets
                        add_daily_assets(body, owner_id, daily_scope)
                return no_store_response(request, body)
            except AssetReadError as exc:
                return error(request, exc.code, 'Asset request rejected.', exc.status)
            except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError, KeyError, DecimalException, PersistenceError):
                return error(request, 'CURRENT_ASSESSMENT_UNAVAILABLE', 'Current assessment unavailable.', 503)
        view._display_reader = reader
        return view
    return decorate


def asset_get(*, selectors=(), paginated=False, cache_version=None, daily_scope=None, legacy_cache_only=False):
    """Retain WU024's mandatory single-current-context semantics unchanged."""
    def decorate(serializer):
        @wraps(serializer)
        def reader(owner_id, query):
            ctx = CurrentAssetReadContext.load(owner_id)
            data, pagination = serializer(ctx, query)
            return ctx.envelope(data, pagination)
        view = owner_get(selectors=selectors, paginated=paginated, cache_version=cache_version,
            daily_scope=daily_scope, legacy_cache_only=legacy_cache_only)(reader)
        view.__wrapped__ = serializer
        view._display_serializer = serializer
        return view
    return decorate
