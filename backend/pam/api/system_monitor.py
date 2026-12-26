"""Account-administrator operational reads, separate from display snapshots."""
import re
from uuid import UUID

from django.core import signing

from . import monitor_timeline, monitor_trace
from .common import AssetReadError, envelope_response, single_query
from .monitor_http import admin_get, monitor_response
from .metrics import public_value
from .system import operational_read

SCHEMA = 'system-monitor-v1'


def source_page(query, account):
    from pam.market.models import MarketSource
    from .system_health import CHANNELS, _market_sources, source_channel

    channel = query.get('channel', 'all')
    mode = query.get('filter', 'all')
    size = query.get('limit', '50')
    if (channel not in CHANNELS | {'all', 'unmapped'} or mode not in {'all', 'unhealthy', 'unmapped'}
            or not re.fullmatch(r'[1-9][0-9]?|100', size)):
        raise AssetReadError('INVALID_REQUEST')
    limit = int(size)
    signer = signing.Signer(salt=f'monitor-sources:{account}:{channel}:{mode}')
    catalog = MarketSource.objects.only('id', 'identifier', 'version', 'validation_status').order_by('pk')
    after = None
    if 'cursor' in query:
        try:
            if len(query['cursor']) > 160:
                raise ValueError
            after = UUID(signer.unsign(query['cursor']))
        except (ValueError, signing.BadSignature):
            raise AssetReadError('INVALID_REQUEST') from None
    selected = []
    # Bound each ledger projection even when a sparse filter spans multiple pages.
    while True:
        rows = catalog.filter(pk__gt=after) if after else catalog
        batch = list(rows[:256])
        if not batch:
            break
        for row in _market_sources(batch):
            group = source_channel(row)
            if channel != 'all' and group != channel:
                continue
            if mode == 'unmapped' and group != 'unmapped':
                continue
            if mode == 'unhealthy' and (row['enabled'] is False or row['status'] in ('HEALTHY', 'SUCCEEDED')):
                continue
            if len(selected) == limit:
                return dict(sources=selected, next_cursor=signer.sign(selected[-1]['source_id']))
            selected.append(row)
        if len(batch) < 256:
            break
        after = batch[-1].pk
    return dict(sources=selected, next_cursor=None)


@admin_get
def _read(request, run_id=None, *, history=False, sources=False):
    allowed = set() if run_id else {'job_key', 'window', 'limit', 'cursor'}
    if sources:
        allowed = {'cursor', 'limit', 'channel', 'filter'}
    query = single_query(request, monitor_timeline.PARAMS if history else allowed)
    with operational_read():
        if sources:
            data = public_value(source_page(query, request.user.pk))
        elif history:
            data = public_value(monitor_timeline.build(query))
        else:
            data = public_value(monitor_trace.detail(run_id) if run_id else
                                monitor_trace.page(query, request.user.pk))
    rows = [data['run']] if run_id else data.get('runs', [])
    schema = SCHEMA
    if history and query.get('v') in ('2', '3'):
        schema = 'system-monitor-v' + query['v']
    terminal = rows and all(row['status'] in monitor_trace.TERMINAL for row in rows)
    salt = schema if schema == 'system-monitor-v3' else SCHEMA
    return monitor_response(request, envelope_response(request, data, schema), data, salt if history or terminal else None)


def sources(request):
    return _read(request, sources=True)


def timeline(request):
    return _read(request, history=True)


def runs(request):
    return _read(request)


def run_detail(request, run_id):
    return _read(request, run_id)
