"""Read committed authorities into disposable UI projections, off the GET path."""
from collections import Counter

from django.db import OperationalError
from django.urls import resolve

from pam.authentication import managed_accounts
from pam.authentication.owner import get_owner
from pam.jobs.collection_diagnostics import error_code
from .display_snapshot_registry import queries, specs
from .display_snapshots import enabled, refresh_one, source_token
from .metrics import public_value


class PublicContext:
    manifest = {'selected_observation_ids': []}

    def used(self, model, identity):
        return False


def build(spec, owner_id, query):
    from .system import operational_read
    if spec.path == '/_display/account-health/':
        from .system_health import account_health
        with operational_read():
            return dict(data=public_value(account_health(owner_id)))
    if spec.path == '/api/v1/system/health/':
        from .system import operational_read, SYSTEM_READ_SCHEMA_VERSION
        from .system_health import read_system_health
        with operational_read():
            data = read_system_health(None, include_account=False)
        return dict(data=public_value(data), schema_version=SYSTEM_READ_SCHEMA_VERSION)
    callback = resolve(spec.path).func
    view = getattr(callback, 'endpoint_handler', callback)
    query = {**query, **({'limit': 10000, 'offset': 0} if spec.page_field else {})}
    if spec.mixed:
        with operational_read():
            data, pagination = view._display_serializer(PublicContext(), query)
        if pagination and pagination['count'] > query['limit']:
            raise ValueError('DISPLAY_ROWS_EXCEEDED')
        return dict(data=public_value(data), pagination=pagination)
    if hasattr(view, '_display_system_reader'):
        from .system import operational_read, SYSTEM_READ_SCHEMA_VERSION
        with operational_read():
            data = view._display_system_reader(owner_id)
        return dict(data=public_value(data), schema_version=SYSTEM_READ_SCHEMA_VERSION)
    # Immutable captured rows plus source-token CAS permit short autocommit
    # reads; never hold SQLite's IMMEDIATE writer reservation during projection.
    with operational_read():
        body = public_value(view._display_reader(owner_id, query))
    if spec.page_field and body.get('pagination', {}).get('count', 0) > query['limit']:
        raise ValueError('DISPLAY_ROWS_EXCEEDED')
    return body


def refresh_round(*, scopes=None):
    """Finite keys only. Failures remain closed and do not stop sibling resources."""
    if not enabled():
        return {'DISABLED': 1}
    outcomes = Counter()
    owner_id = None
    if not scopes or 'ACCOUNT' in scopes:
        if managed_accounts.enabled():
            outcomes['ACCOUNT_SCHEDULER_MANAGED'] += 1
        else:
            try:
                owner = get_owner()
                owner_id = owner.pk if owner else None
            except OperationalError as exc:
                if error_code(exc) != 'DB_LOCKED':
                    raise
                outcomes['DB_LOCKED'] += 1
    return _refresh_specs(scopes, owner_id, outcomes)


def refresh_account(owner_id):
    """Build projections for one eligible formal account selected by the scheduler."""
    from pam.jobs.formal_inputs import investors

    if not enabled():
        return {'DISABLED': 1}
    if not investors().filter(pk=owner_id).exists():
        return {'ACCOUNT_INACTIVE': 1}
    return _refresh_specs(('ACCOUNT',), owner_id, Counter())


def _refresh_specs(scopes, owner_id, outcomes):
    # Monitoring first; public resources never need an account to exist.
    ordered = sorted(specs(), key=lambda s: (s.scope != 'SYSTEM', s.scope == 'ACCOUNT'))
    public_token = None
    for spec in ordered:
        if scopes and spec.scope not in scopes or spec.scope == 'ACCOUNT' and owner_id is None:
            continue
        for query in queries(spec):
            try:
                if spec.scope == 'PUBLIC' and public_token is None:
                    public_token = source_token(spec, None)
                result = refresh_one(spec, owner_id if spec.scope == 'ACCOUNT' else None, query,
                    _round_token=public_token if spec.scope == 'PUBLIC' else None)
                outcomes[result] += 1
            except Exception as exc:
                outcome = 'DB_LOCKED' if error_code(exc) == 'DB_LOCKED' else 'WORKER_UNAVAILABLE'
                outcomes[outcome] += 1
    return dict(outcomes)
