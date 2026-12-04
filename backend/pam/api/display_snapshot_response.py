"""Authenticated adapters, public/account composition and conditional reads."""
from copy import deepcopy
from datetime import datetime, timedelta
from functools import wraps

from django.http import HttpResponse, JsonResponse
from django.utils import timezone

from pam.core.transactions import read_transaction

from .display_snapshot_registry import get_spec, resolve_spec
from .display_snapshots import digest, enabled, read_snapshot


def display_get(decorator, *, cache_version, **kwargs):
    """Apply the process-local cache only in legacy mode."""
    def decorate(reader):
        snapshot_view = decorator(**kwargs)(reader)
        legacy_view = decorator(cache_version=cache_version, **kwargs)(reader)

        @wraps(snapshot_view)
        def view(request):
            return (snapshot_view if enabled() else legacy_view)(request)

        return view
    return decorate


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


def cached_response(request, query, *, daily_scope=None, require_current=False):
    if not enabled():
        return None
    spec = resolve_spec(request.path)
    if spec is None or spec.normalize(query) is None:
        return None
    if spec.path == '/api/v1/market-references/':
        from .daily_references import formal_references_enabled
        # The formal reference timer publishes receipts directly. The formal
        # account worker does not rebuild this shared display snapshot.
        if formal_references_enabled():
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
            ctx = CurrentAssetReadContext.load(request.user.pk)
            data = bind_public(body['data'], ctx, spec.mixed)
            body = {**body, **ctx.envelope(data)}
    if spec.page_field:
        parent = body
        for key in spec.page_field[:-1]:
            parent = parent[key]
        key = spec.page_field[-1]
        rows = parent[key]
        limit, offset = query['limit'], query['offset']
        parent[key] = rows[offset:offset + limit]
        body['pagination'] = dict(count=len(rows), limit=limit, offset=offset)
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
    if daily_scope is not None:
        from .daily_assets import add_daily_assets
        add_daily_assets(body, request.user.pk, daily_scope)
    body['display_snapshot'] = metadata
    # Scope, query, account bindings and stale/error state are all hashed. Never
    # hash request_id or emit 304 for an expired/failed projection.
    etag = '"' + digest([request.user.pk, request.path, query, body]) + '"'
    if metadata['state'] == 'CURRENT' and request.headers.get('If-None-Match') == etag:
        response = HttpResponse(status=304)
    else:
        body['request_id'] = request.request_id
        response = JsonResponse(body)
    response['ETag'] = etag
    response['Cache-Control'] = 'private, no-cache, must-revalidate'
    response['Vary'] = 'Cookie'
    return response
