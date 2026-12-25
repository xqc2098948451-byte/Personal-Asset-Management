"""Authenticated adapters, public/account composition and conditional reads."""
import re
from copy import deepcopy
from datetime import datetime, timedelta

from django.http import HttpResponse
from django.utils import timezone

from pam.core.transactions import read_transaction

from .common import json_response, page
from .metrics import compact_input_dates
from .display_snapshot_registry import get_spec, resolve_spec
from .display_snapshots import digest, enabled, read_snapshot


def display_get(decorator, *, cache_version, **kwargs):
    """Apply the process-local cache only in legacy mode."""
    return decorator(cache_version=cache_version, legacy_cache_only=True, **kwargs)


def bind_public(data, ctx, kind):
    if kind == 'fund_pool':
        for row in data.get('members', []):
            identity = row.get('constraint_observation_id')
            used = bool(identity and any(ctx.used(model, identity) for model in ('purchase_constraint', 'fund_disclosure')))
            row['valuation_input_binding'].update(purchase_constraint_used_in_current_run=used,
                purchase_constraint_identity=identity if used else None)
            nav = row.get('candidate_nav')
            if nav:
                nav['used_in_current_run'] = nav.get('observation_id') in ctx.manifest['selected_observation_ids']
    elif kind == 'quotes':
        for row in data:
            sides = []
            for label in ('client_buy', 'client_sell'):
                price, metric = row[label + '_price'], row[label + '_ytm']
                used = bool(price['quote_id'] and ctx.used('bond_quote_side', price['quote_id']))
                price.update(used_in_current_run=used,
                    valuation_input_binding='IN_CURRENT_RUN' if used else 'NOT_IN_CURRENT_RUN')
                if price['quote_id']:
                    sides.append(used)
                metric['used_in_current_run'] = bool(metric['metric_snapshot_id'] and
                    ctx.used('bond_metric_snapshot', metric['metric_snapshot_id']))
            row['used_in_current_run'] = bool(sides) and all(sides)
    return data


_ENTITY_TAG = re.compile(r'(?:W/)?"([!#-~\x80-\xff]*)"')


def etag_matches(header_value, etag):
    """Compare opaque tags weakly, tolerating a proxy's encoding suffix."""
    expected = _ENTITY_TAG.fullmatch(etag)
    if not header_value or not expected:
        return False
    value = header_value.strip(' \t')
    if value == '*':
        return False
    token = expected[1]
    accepted = (token, token + '-gzip', token + '-zstd')
    # Commas within a quoted opaque tag are data, not list separators.
    matched = False
    while value:
        tag = _ENTITY_TAG.match(value)
        if tag:
            matched |= tag[1] in accepted
            value = value[tag.end():].lstrip(' \t')
        if value and not value.startswith(','):
            return False
        value = value.lstrip(', \t')
    return matched


def _session_matches(request, etag):
    return (not getattr(request, 'pam_session_changed', False)
            and not getattr(getattr(request, 'session', None), 'modified', False)
            and etag_matches(request.headers.get('If-None-Match'), etag))


def health_response(request, body):
    """Only omit collectors after an explicit, account-bound content match."""
    data = body['data']
    headers = {'Cache-Control': 'private, no-store', 'Vary': 'Cookie, X-PAM-Collectors'}
    if 'collectors' in data and not request.GET:
        token = digest([request.user.pk, request.path, data['collectors']])
        headers['X-PAM-Collectors'] = token
        if request.headers.get('X-PAM-Collectors') == token:
            data = {k: v for k, v in data.items() if k != 'collectors'}
            body = {**body, 'data': data, 'collectors_ref': token}

    metadata = body.get('display_snapshot')
    if metadata:
        # Weak equivalence excludes only the new live check window. A 304
        # carries both instants, never a client-generated extension.
        stable = dict(metadata)
        for key in ('safety_checked_at', 'safety_valid_until'):
            headers['X-PAM-' + key.replace('_', '-')] = stable.pop(key)
        projection = {**body, 'display_snapshot': stable}
        if 'X-PAM-Collectors' in headers:
            projection.update(data={k: v for k, v in data.items() if k != 'collectors'},
                              collectors_ref=headers['X-PAM-Collectors'])
        session_key = getattr(getattr(request, 'session', None), 'session_key', None) or ''
        etag = 'W/"' + digest([request.user.pk, session_key, request.path, projection]) + '"'
        headers['ETag'] = etag
        observation = data.get('runtime_observation') or {}
        now = timezone.now()
        if (_session_matches(request, etag) and metadata['state'] == 'CURRENT'
                and observation.get('stop_requested') is False
                and observation.get('status') not in ('STOP_REQUIRED', 'STOP_REQUESTED')
                and not observation.get('reason') and observation.get('valid_until')
                and datetime.fromisoformat(metadata['safety_checked_at']) <= now
                and now < datetime.fromisoformat(metadata['valid_until'])
                and now < datetime.fromisoformat(metadata['safety_valid_until'])):
            return HttpResponse(status=304, headers=headers)
    return json_response(request, body, headers=headers)


def bind_nav_modes(path, body, owner_id):
    """Only the per-request copy may reflect a book's scheduled share codes."""
    from pam.market.nav_collection_scope import nav_mode, read_nav_codes

    active = read_nav_codes(at=timezone.now(), owner_id=owner_id)
    if path == '/api/v1/equity/fund-pool/':
        for row in body['data']['members']:
            code, nav = row['share_code'], row['candidate_nav']
            nav['nav_collection_mode'] = nav_mode(code, active)
            if nav['status'] == 'MISSING':
                nav['reason'] = 'ACCEPTED_CANDIDATE_NAV_UNAVAILABLE' if code in active else 'ON_DEMAND_NOT_HELD'
    elif path == '/api/v1/gold/fund-pool/':
        for row in body['rows']:
            code = row['code']
            row['nav_collection_mode'] = nav_mode(code, active)
            if row['nav_status'] == 'MISSING':
                row['nav_reason'] = 'OFFICIAL_NAV_NOT_COLLECTED' if code in active else 'ON_DEMAND_NOT_HELD'
    else:
        for record in body['records']:
            for share in record['shares']:
                code, live = share['code'], share.get('live_nav')
                if live:
                    share['nav_collection_mode'] = live['nav_collection_mode'] = nav_mode(code, active)
                    if live['status'] == 'MISSING':
                        live['reason'] = 'OFFICIAL_NAV_NOT_COLLECTED' if code in active else 'ON_DEMAND_NOT_HELD'


def _compact_display_dates(node):
    """Upgrade pre-warmed DTOs on the response copy only."""
    if isinstance(node, list):
        for item in node:
            _compact_display_dates(item)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key in ('input_dates', 'valuation_date_vector', 'data_date') and isinstance(value, list):
                node[key] = compact_input_dates(value)
            elif key not in ('provenance', 'source_refs') and isinstance(value, (dict, list)):
                _compact_display_dates(value)


def cached_response(request, query, *, daily_scope=None, require_current=False):
    if not enabled():
        return None
    spec = resolve_spec(request.path)
    if spec is None or spec.normalize(query) is None:
        return None
    if spec.path == '/api/v1/market-references/':
        # Legacy snapshots may still carry the retired intraday schema.
        return None
    found = read_snapshot(spec, request.user.pk, query)
    if found is None:
        return None
    # Mixed projections carry live quote and fee fields. Re-read their accepted
    # sources when the stored projection is no longer current.
    if (require_current or spec.mixed) and found.metadata['state'] != 'CURRENT':
        return None
    body = deepcopy(found.payload)
    if spec.mixed == 'fund_pool' and any('comprehensive_rate' not in row for row in body['data']['members']):
        return None
    metadata = dict(found.metadata)
    if spec.mixed:
        from .common import CurrentAssetReadContext
        with read_transaction():
            ctx = CurrentAssetReadContext.load(request.user.pk, include_metrics=False,
                                               include_confirmations=False)
            data = bind_public(body['data'], ctx, spec.mixed)
            body = {**body, **ctx.envelope(data)}
    if spec.page_field:
        parent = body
        for key in spec.page_field[:-1]:
            parent = parent[key]
        key = spec.page_field[-1]
        parent[key], body['pagination'] = page(parent[key], query)
    if spec.path in ('/api/v1/equity/fund-pool/', '/api/v1/gold/fund-pool/', '/api/v1/equity/dividend-research/'):
        bind_nav_modes(spec.path, body, request.user.pk)
    if spec.path == '/api/v1/system/health/':
        from .system import operational_read
        from .system_health import live_health_overlay, account_health
        private = read_snapshot(get_spec('/_display/account-health/'), request.user.pk, {})
        binding = body['data'].pop('_display_runtime_binding', None)
        with operational_read():
            body['data'].update(live_health_overlay(binding))
            body['data'].update(deepcopy(private.payload['data']) if private else account_health(request.user.pk))
        if private:
            body['account_display_snapshot'] = private.metadata
            if private.metadata['state'] != 'CURRENT':
                metadata.update(state='STALE', reason='ACCOUNT_DISPLAY_REFRESH_PENDING')
        checked = timezone.now()
        metadata.update(safety_checked_at=checked.isoformat(),
            safety_valid_until=(checked + timedelta(seconds=15)).isoformat())
        deadlines = [datetime.fromisoformat(metadata['valid_until'])]
        if private:
            deadlines.append(datetime.fromisoformat(private.metadata['valid_until']))
        scheduler = body['data']['scheduler']
        if scheduler.get('status') == 'HEALTHY':
            for key in ('lease_expires_at', 'observed_at'):
                value = scheduler.get(key)
                if isinstance(value, str):
                    value = datetime.fromisoformat(value.replace('Z', '+00:00'))
                if value:
                    deadlines.append(value + timedelta(seconds=scheduler['heartbeat_deadline_seconds']) if key == 'observed_at' else value)
        observation = body['data'].get('runtime_observation', {})
        if not observation.get('reason') and observation.get('valid_until'):
            value = observation['valid_until']
            deadlines.append(datetime.fromisoformat(value.replace('Z', '+00:00')) if isinstance(value, str) else value)
        metadata['valid_until'] = min(deadlines).isoformat()
        if min(deadlines) <= checked:
            metadata.update(state='STALE', reason='DISPLAY_SAFETY_EVIDENCE_EXPIRED')
    if 'input_dates' in body:
        body['input_dates'] = compact_input_dates(body['input_dates'])
        # Risk detail must match the full persisted rule evidence.
        if spec.path != '/api/v1/risk/':
            _compact_display_dates(body.get('data'))
    if daily_scope is not None:
        from .daily_assets import add_daily_assets
        with read_transaction():
            add_daily_assets(body, request.user.pk, daily_scope)
    body['display_snapshot'] = metadata
    if spec.path == '/api/v1/system/health/':
        return health_response(request, body)
    # Scope, query, account bindings and stale/error state are all hashed. Never
    # hash request_id or emit 304 for an expired/failed projection.
    session_key = getattr(getattr(request, 'session', None), 'session_key', None) or ''
    etag = 'W/"' + digest([request.user.pk, session_key, request.path, query, body]) + '"'
    headers = {'ETag': etag, 'Cache-Control': 'private, no-cache, must-revalidate', 'Vary': 'Cookie'}
    if (metadata['state'] == 'CURRENT' and _session_matches(request, etag)
            and timezone.now() < datetime.fromisoformat(metadata['valid_until'])):
        return HttpResponse(status=304, headers=headers)
    return json_response(request, body, headers=headers)
