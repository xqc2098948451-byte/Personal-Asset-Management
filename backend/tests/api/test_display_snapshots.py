"""Synthetic persistent display reads; never contact a source or real account."""
from datetime import timedelta

import pytest
from django.db import transaction
from django.test import Client
from django.utils import timezone

from tests.collector.test_purchase_constraints import publish as publish_constraints


def test_pre_warmed_dates_compact_before_etag_without_changing_evidence(monkeypatch):
    from types import SimpleNamespace
    from pam.api import display_snapshot_response as adapter

    refs = [dict(entity_type='market_source', id=str(i), version=None) for i in range(3)]
    first = dict(kind='NAV', as_of_date='2026-10-01', reference=refs[0])
    other = dict(first, kind='PRICE', reference=refs[1])
    later = dict(first, as_of_date='2026-10-02')
    dates = [first, other, dict(first, reference=refs[2]), later]
    metric = dict(input_dates=dates, provenance=refs, source_refs=refs)
    payload = dict(input_dates=dates, data=dict(valuation_date_vector=dates, equity=metric))
    found = SimpleNamespace(payload=payload, metadata=dict(state='CURRENT', valid_until=(timezone.now() + timedelta(minutes=1)).isoformat()))
    monkeypatch.setattr(adapter, 'enabled', lambda: True)
    monkeypatch.setattr(adapter, 'read_snapshot', lambda *args: found)
    request = SimpleNamespace(path='/api/v1/overview/', user=SimpleNamespace(pk=1), request_id='test', headers={})
    response = adapter.cached_response(request, {})
    body = response.data
    assert body['input_dates'] == body['data']['valuation_date_vector'] == [first, other, later]
    assert body['data']['equity'] == dict(metric, input_dates=[first, other, later])
    assert len(payload['data']['equity']['input_dates']) == 4
    request.headers['If-None-Match'] = response['ETag']
    dates.pop(2)
    assert adapter.cached_response(request, {}).status_code == 304
    tag = response['ETag']
    assert tag.startswith('W/"')
    for candidate in (tag[2:], tag[:-1] + '-gzip"', '"a,b", ' + tag[:-1] + '-zstd"'):
        request.headers['If-None-Match'] = candidate
        assert adapter.cached_response(request, {}).status_code == 304
    request.headers['If-None-Match'] = '*'
    assert adapter.cached_response(request, {}).status_code == 200
    request.headers['If-None-Match'] = tag
    request.session = SimpleNamespace(modified=True)
    assert adapter.cached_response(request, {}).status_code == 200
    request.session.modified = False
    request.pam_session_changed = True
    assert adapter.cached_response(request, {}).status_code == 200
    request.pam_session_changed = False
    for state in ('STALE', 'ERROR'):
        found.metadata['state'] = state
        assert adapter.cached_response(request, {}).status_code == 200
    found.metadata.update(state='CURRENT', valid_until=timezone.now().isoformat())
    assert adapter.cached_response(request, {}).status_code == 200


def test_refresh_round_isolates_locked_owner_lookup(settings, monkeypatch):
    import sqlite3
    from django.db import OperationalError
    from pam.api import display_snapshot_worker as worker

    settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = True
    native = sqlite3.OperationalError('synthetic lock')
    native.sqlite_errorcode = sqlite3.SQLITE_BUSY

    def locked():
        raise OperationalError('synthetic lock') from native

    monkeypatch.setattr(worker, 'get_owner', locked)
    monkeypatch.setattr(worker, 'specs', lambda: [])
    assert worker.refresh_round(scopes=['ACCOUNT']) == {'DB_LOCKED': 1}
    assert worker.refresh_round(scopes=['PUBLIC']) == {}


def test_postgresql_display_projection_ignores_imported_sqlite_cache_key(monkeypatch):
    from pam.api import display_snapshots
    from pam.api.display_snapshot_registry import get_spec

    route = get_spec('/api/v1/market-references/')
    sqlite_key, _, _ = display_snapshots.identity(route, None, {})
    monkeypatch.setattr(display_snapshots.connection, 'vendor', 'postgresql')
    postgres_key, _, _ = display_snapshots.identity(route, None, {})
    assert sqlite_key != postgres_key


@pytest.fixture
def snapshots(asset_env, settings):
    settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = True
    from pam.api.display_snapshot_registry import get_spec
    from pam.api.display_snapshots import refresh_one, read_snapshot
    return asset_env, get_spec, refresh_one, read_snapshot


def test_account_snapshot_survives_new_read_and_is_owner_bound(snapshots):
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/equity/')
    owner = env['owner'].pk
    assert refresh(route, owner, {}, builder=lambda: {'data': {'example': 'account'}}) == 'PUBLISHED'
    assert read(route, owner, {}).payload['data'] == {'example': 'account'}
    assert read(route, owner + 100, {}) is None


def test_public_snapshot_reused_without_owner_in_stored_data(snapshots):
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/market-references/')
    assert refresh(route, None, {}, builder=lambda: {'data': {'example': 'public'}}) == 'PUBLISHED'
    assert read(route, env['owner'].pk, {}).payload == read(route, 999, {}).payload
    from pam.core.models import DisplaySnapshot
    assert DisplaySnapshot.objects.get(resource=route.path).owner_id is None


def test_unchanged_refresh_reuses_verified_payload(snapshots):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    env, spec, refresh, read = snapshots
    route = spec('/api/v1/market-references/')
    at = timezone.now()
    payload = {'data': {'value': 'same'}}
    assert refresh(route, None, {}, at=at, builder=lambda: payload) == 'PUBLISHED'

    later = at + timedelta(seconds=route.max_age)
    with CaptureQueriesContext(connection) as queries:
        assert refresh(route, None, {}, at=later, builder=lambda: payload) == 'PUBLISHED'
    snapshot_queries = [q['sql'].lower() for q in queries if 'core_displaysnapshot' in q['sql'].lower()]
    assert sum(sql.startswith('select') and '"payload"' in sql for sql in snapshot_queries) == 1
    assert not any(sql.startswith('update') and '"payload"' in sql for sql in snapshot_queries)
    assert read(route, env['owner'].pk, {}, at=later).metadata['state'] == 'CURRENT'


def test_refresh_replaces_payload_that_fails_hash_verification(snapshots):
    from pam.core.models import DisplaySnapshot

    env, spec, refresh, read = snapshots
    route = spec('/api/v1/market-references/')
    payload = {'data': {'value': 'verified'}}
    assert refresh(route, None, {}, builder=lambda: payload) == 'PUBLISHED'
    DisplaySnapshot.objects.filter(resource=route.path).update(payload={'data': {'value': 'corrupt'}})

    assert refresh(route, None, {}, builder=lambda: payload, force=True) == 'PUBLISHED'
    assert read(route, env['owner'].pk, {}).payload == payload


def test_query_and_schema_are_distinct(snapshots):
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/gold/fund-pool/')
    refresh(route, None, {'kind': 'quarter'}, builder=lambda: {'data': {'kind': 'quarter'}})
    assert read(route, env['owner'].pk, {'kind': 'annual'}) is None
    assert read(route, env['owner'].pk, {'kind': 'quarter'}).payload['data']['kind'] == 'quarter'


def test_expired_snapshot_keeps_content_with_explicit_stale_state(snapshots):
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/market-references/')
    at = timezone.now()
    refresh(route, None, {}, builder=lambda: {'data': {'value': 'old'}}, at=at)
    found = read(route, env['owner'].pk, {}, at=at + timedelta(seconds=route.max_age + 1))
    assert found.payload['data']['value'] == 'old'
    assert found.metadata['state'] == 'STALE'


def test_failed_refresh_does_not_discard_previous_or_store_exception(snapshots):
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/market-references/')
    refresh(route, None, {}, builder=lambda: {'data': {'value': 'old'}})
    def broken():
        raise ValueError('private upstream body must never be stored')
    assert refresh(route, None, {}, builder=broken, force=True) == 'FAILED'
    found = read(route, env['owner'].pk, {})
    assert found.payload['data']['value'] == 'old'
    assert found.metadata['state'] == 'ERROR'
    assert 'private upstream' not in str(found.metadata)


def test_rolled_back_invalidation_does_not_change_snapshot(snapshots):
    env, spec, refresh, read = snapshots
    from pam.api.display_snapshots import mark_scopes
    route = spec('/api/v1/market-references/')
    refresh(route, None, {}, builder=lambda: {'data': {}})
    with pytest.raises(RuntimeError), transaction.atomic():
        mark_scopes('PUBLIC')
        raise RuntimeError('rollback')
    assert read(route, env['owner'].pk, {}).metadata['state'] == 'CURRENT'


def test_change_during_generation_cannot_publish_obsolete_data(snapshots):
    env, spec, refresh, read = snapshots
    from pam.api.display_snapshots import mark_scopes
    route = spec('/api/v1/market-references/')
    refresh(route, None, {}, builder=lambda: {'data': {'value': 'old'}})
    def changed():
        mark_scopes('PUBLIC')
        return {'data': {'value': 'obsolete'}}
    assert refresh(route, None, {}, builder=changed, force=True) == 'OBSOLETE'
    assert read(route, env['owner'].pk, {}).payload['data']['value'] == 'old'


def test_get_snapshot_read_has_no_database_writes(snapshots):
    env, spec, refresh, read = snapshots
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    route = spec('/api/v1/equity/')
    refresh(route, env['owner'].pk, {}, builder=lambda: {'data': {}})
    with CaptureQueriesContext(connection) as queries:
        assert read(route, env['owner'].pk, {}) is not None
    assert not any(q['sql'].lstrip().split()[0].upper() in {'INSERT', 'UPDATE', 'DELETE', 'REPLACE'} for q in queries)


def test_registry_excludes_history_and_command_bases():
    from pam.api.display_snapshot_registry import get_spec
    for path in ('/api/v1/history/', '/api/v1/cash/calibration-context/',
                 '/api/v1/finance/state/', '/api/v1/bonds/trial/'):
        assert get_spec(path) is None


def test_daily_asset_changes_invalidate_only_the_owners_snapshot(snapshots, asset_publication, asset_browser):
    from django.contrib.auth import get_user_model
    from pam.history.models import DailyAssetSnapshot

    env, spec, refresh, read = snapshots
    route = spec('/api/v1/overview/')
    owner = env['owner']
    assert asset_browser.get(route.path).status_code == 200  # Seed the current daily row.
    valuation_date = DailyAssetSnapshot.objects.get(owner=owner).business_date
    assert refresh(route, owner.pk, {}) == 'PUBLISHED'
    first = asset_browser.get(route.path)
    assert first.json()['display_snapshot']['state'] == 'CURRENT'
    prior_date = valuation_date - timedelta(days=1)
    with transaction.atomic():
        other = get_user_model().objects.create(username='other-daily-snapshot-owner')
        DailyAssetSnapshot.objects.create(owner=other, business_date=prior_date, equity='100')
        assert read(route, owner.pk, {}).metadata['state'] == 'CURRENT'
        transaction.set_rollback(True)  # Restore the single-owner API fixture.

    DailyAssetSnapshot.objects.create(owner=owner, business_date=prior_date, equity='100')
    changed = asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag'])
    assert changed.status_code == 200
    assert changed.json()['display_snapshot']['state'] == 'STALE'
    assert changed.json()['data']['previous_day_delta']['business_date'] == prior_date.isoformat()
    assert refresh(route, owner.pk, {}) == 'PUBLISHED'
    assert read(route, owner.pk, {}).metadata['state'] == 'CURRENT'


def test_quote_refresh_stamp_invalidates_without_an_epoch_change(snapshots, asset_publication, asset_browser):
    from django.test import override_settings
    from pam.core.models import DisplayEpoch
    from pam.market.bond_quote_store import BondQuoteStore
    from pam.market.models import MarketSource, MarketState
    from pam.market.registry import source05_raw_evidence_spec

    env, spec, refresh, read = snapshots
    route = spec('/api/v1/bonds/quotes/')
    source = source05_raw_evidence_spec()
    MarketSource.objects.create(identifier=source['identifier'], version=source['version'], spec=source)
    store = BondQuoteStore(env['store'], env['owners'])
    attempted_at = timezone.now().replace(microsecond=100)
    store.failed_refresh(attempted_at=attempted_at)
    assert refresh(route, None, {}) == 'PUBLISHED'
    first = asset_browser.get(route.path)
    assert first.json()['display_snapshot']['state'] == 'CURRENT'
    epoch = DisplayEpoch.objects.get(pk='PUBLIC').revision
    market = MarketState.objects.filter(pk=1)
    generation = market.get().data_generation
    # Isolate the source stamp from the two existing invalidation signals.
    with override_settings(PAM_DISPLAY_SNAPSHOTS_ENABLED=False):
        store.failed_refresh(attempted_at=attempted_at + timedelta(microseconds=1))
    market.update(data_generation=generation)
    assert DisplayEpoch.objects.get(pk='PUBLIC').revision == epoch

    assert read(route, None, {}).metadata['state'] == 'STALE'
    live = asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag'])
    assert live.status_code == 200
    assert 'display_snapshot' not in live.json()
    assert refresh(route, None, {}) == 'PUBLISHED'
    assert asset_browser.get(route.path).json()['display_snapshot']['state'] == 'CURRENT'


def test_successful_fund_summary_replaces_stale_inline_fee(
        snapshots, asset_publication, asset_browser, monkeypatch):
    from django.test import override_settings
    from pam.jobs.models import SystemSetting
    from pam.market import fund_product_summary_runtime as runtime, fund_product_summary_scope as scope
    from tests.integration.test_fund_product_summary_collection import AT, CODE, Wire, collector, run

    env, spec, refresh, read = snapshots
    route = spec('/api/v1/equity/fund-pool/')
    publish_constraints(asset_publication)
    monkeypatch.setattr(scope, '_sealed', None)
    manifest = scope.expected_manifest()
    scope.install_scope(manifest)
    SystemSetting.objects.create(key=scope.SETTING_KEY, version=1, value=manifest)
    monkeypatch.setattr(runtime, 'utc_now', lambda: AT)
    params = {'limit': 100}

    def rate(response):
        assert response.status_code == 200, response.content
        return next(row['comprehensive_rate'] for row in response.json()['data']['members']
                    if row['share_code'] == CODE)

    assert refresh(route, None, {}) == 'PUBLISHED'
    first = asset_browser.get(route.path, params)
    assert rate(first) != '0.77'

    def collect(code, **kwargs):
        payload, evidence = collector(code, **kwargs)
        return {**payload, 'comprehensive_rate': '0.77'}, evidence

    # The new result has to invalidate the projection even without save signals.
    with override_settings(PAM_DISPLAY_SNAPSHOTS_ENABLED=False):
        assert run((env, [AT]), Wire([AT]), collect=collect)['succeeded'] == 1
    assert read(route, None, {}).metadata['state'] == 'STALE'
    live = asset_browser.get(route.path, params, HTTP_IF_NONE_MATCH=first['ETag'])
    assert rate(live) == '0.77'
    assert 'display_snapshot' not in live.json()
    assert refresh(route, None, {}) == 'PUBLISHED'
    current = asset_browser.get(route.path, params)
    assert rate(current) == '0.77'
    assert current.json()['display_snapshot']['state'] == 'CURRENT'


@pytest.mark.parametrize(('path', 'scope', 'query', 'params'), [
    ('overview', 'ACCOUNT', {}, {}),
    ('overview/bootstrap', 'ACCOUNT', {}, {}),
    ('bonds/quotes', 'PUBLIC', {}, {'limit': 1}),
    ('equity/fund-pool', 'PUBLIC', {'bucket': 'nasdaq100'}, {'bucket': 'nasdaq100', 'limit': 2}),
    ('gold/fund-pool', 'PUBLIC', {'kind': 'quarter'}, {}),
    ('bonds/trial/context', 'ACCOUNT', {}, {}),
])
def test_enabled_snapshot_routes_bypass_ttl_cache_and_preserve_response(
        snapshots, asset_publication, asset_browser, monkeypatch, path, scope, query, params):
    from pam.api import bonds, read_cache

    def unexpected_cache(*args, **kwargs):
        pytest.fail('DisplaySnapshot mode accessed the process-local TTL cache')

    for cache in (read_cache.response_cache, bonds._QUOTES_CACHE):
        monkeypatch.setattr(cache, 'get', unexpected_cache)
        monkeypatch.setattr(cache, 'put', unexpected_cache)
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/' + path + '/')
    assert route.scope == scope
    owner = env['owner'].pk if scope == 'ACCOUNT' else None
    if path == 'equity/fund-pool':
        publish_constraints(asset_publication)

    cold = asset_browser.get(route.path, params)
    assert cold.status_code == 200, cold.content
    assert refresh(route, owner, query) == 'PUBLISHED'
    assert 'request_id' not in read(route, owner, query).payload
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as queries:
        hot = asset_browser.get(route.path, params)
    assert hot.status_code == 200, hot.content
    if route.mixed:
        sql = ' '.join(q['sql'].lower() for q in queries)
        for unused in ('calculation_calculatedmetric', 'calculation_finding', 'aggregate_manifest',
                       'accounts_accountconfirmation'):
            assert unused not in sql
        assert sum('from "auth_user"' in q['sql'].lower() for q in queries) <= 2
    cold_body, hot_body = cold.json(), hot.json()
    metadata = hot_body.pop('display_snapshot')
    assert metadata['scope'] == scope and metadata['state'] == 'CURRENT'
    assert hot_body.pop('request_id') != cold_body.pop('request_id')
    assert hot_body == cold_body
    assert asset_browser.get(route.path, params, HTTP_IF_NONE_MATCH=hot['ETag']).status_code == 304
    assert Client().get(route.path, params, HTTP_IF_NONE_MATCH=hot['ETag']).status_code == 403


def test_trial_context_with_new_market_inputs_uses_live_command_basis(snapshots, asset_publication, asset_browser):
    from pam.api.display_snapshots import mark_scopes

    env, spec, refresh, read = snapshots
    route = spec('/api/v1/bonds/trial/context/')
    owner = env['owner'].pk
    assert refresh(route, owner, {}) == 'PUBLISHED'
    first = asset_browser.get(route.path)
    assert first.json()['display_snapshot']['state'] == 'CURRENT'

    mark_scopes('PUBLIC')
    assert read(route, owner, {}).metadata['state'] == 'STALE'
    second = asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag'])
    assert second.status_code == 200
    assert 'display_snapshot' not in second.json()
    assert second.json()['data']['context_hash']


def test_authenticated_get_uses_persisted_result_without_builder(snapshots, asset_browser, monkeypatch):
    env, spec, refresh, _ = snapshots
    from pam.api import calendars
    route = spec('/api/v1/calendars/')
    body = {'schema_version': 'example-snapshot-v1', 'data': {'value': 'cached'}}
    refresh(route, None, {}, builder=lambda: body)
    monkeypatch.setattr(calendars, 'get_calendar', lambda *_: pytest.fail('cold builder ran'))
    response = asset_browser.get(route.path)
    assert response.status_code == 200
    assert response.json()['data'] == body['data']
    assert response.json()['display_snapshot']['scope'] == 'PUBLIC'
    assert Client().get(route.path).status_code == 403


def test_conditional_get_and_invalid_query_keep_auth_boundary(snapshots, asset_browser):
    env, spec, refresh, _ = snapshots
    route = spec('/api/v1/calendars/')
    refresh(route, None, {}, builder=lambda: {'schema_version': 'example-v1', 'data': {}})
    first = asset_browser.get(route.path)
    assert first.has_header('ETag')
    assert asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag']).status_code == 304
    session = asset_browser.session
    session.cycle_key()
    asset_browser.cookies['sessionid'] = session.session_key
    rotated = asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag'])
    assert rotated.status_code == 200 and rotated['ETag'] != first['ETag']
    assert asset_browser.get(route.path + '?unknown=yes', HTTP_IF_NONE_MATCH=first['ETag']).status_code == 400
    assert Client().get(route.path, HTTP_IF_NONE_MATCH=first['ETag']).status_code == 403


def test_real_worker_builds_public_without_loading_an_account(snapshots, monkeypatch):
    _, spec, refresh, read = snapshots
    from pam.api import daily_references
    monkeypatch.setattr(daily_references, 'read_daily_references', lambda **kw: {'example': 'ready'})
    route = spec('/api/v1/market-references/')
    assert refresh(route, None, {}) == 'PUBLISHED'
    assert read(route, None, {}).payload['data'] == {'example': 'ready'}


def test_shared_health_rejects_private_account_fields(snapshots):
    _, spec, refresh, read = snapshots
    route = spec('/api/v1/system/health/')
    assert refresh(route, None, {}, builder=lambda: {'data': {'account_confirmations': {'private': True}}}) == 'FAILED'
    assert read(route, None, {}) is None


def test_expired_healthy_snapshot_cannot_return_304(snapshots, asset_browser):
    _, spec, refresh, _ = snapshots
    route = spec('/api/v1/calendars/')
    refresh(route, None, {}, builder=lambda: {'data': {}})
    first = asset_browser.get(route.path)
    from pam.core.models import DisplaySnapshot
    DisplaySnapshot.objects.filter(resource=route.path).update(generated_at=timezone.now() - timedelta(hours=1))
    second = asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag'])
    assert second.status_code == 200
    assert second.json()['display_snapshot']['state'] == 'STALE'


def test_system_expiry_stops_at_window_boundary(snapshots):
    _, spec, refresh, read = snapshots
    route = spec('/api/v1/system/health/')
    at = timezone.now()
    boundary = at + timedelta(seconds=3)
    body = {'data': {'collectors': {'lanes': [{'today': {'window_end': boundary.isoformat()}}]}}}
    assert refresh(route, None, {}, builder=lambda: body, at=at) == 'PUBLISHED'
    assert read(route, None, {}, at=boundary).metadata['state'] == 'STALE'


def test_public_binding_reconstituted_per_account_without_mutating_snapshot():
    from copy import deepcopy
    from types import SimpleNamespace
    from pam.api.display_snapshot_response import bind_public
    data = {'members': [dict(constraint_observation_id='source1', candidate_nav={'observation_id': 'nav1',
        'used_in_current_run': False}, valuation_input_binding={'purchase_constraint_used_in_current_run': False})]}
    ctx = SimpleNamespace(used=lambda model, identity: model == 'fund_disclosure' and identity == 'source1',
        manifest={'selected_observation_ids': ['nav1']})
    bound = bind_public(deepcopy(data), ctx, 'fund_pool')
    assert bound['members'][0]['valuation_input_binding']['purchase_constraint_used_in_current_run']
    assert bound['members'][0]['candidate_nav']['used_in_current_run']
    assert not data['members'][0]['candidate_nav']['used_in_current_run']


def test_transaction_invalidation_never_registers_commit_hooks(snapshots):
    from django.db import connection
    from pam.core.models import DisplayEpoch
    from pam.core.transactions import run_short_write
    from pam.api.display_snapshots import mark_scopes
    before = DisplayEpoch.objects.get(pk='PUBLIC').revision
    def operation():
        mark_scopes('PUBLIC')
        assert not connection.run_on_commit
    run_short_write(operation)
    assert DisplayEpoch.objects.get(pk='PUBLIC').revision == before + 1


def test_real_account_builder_keeps_formal_run_binding(snapshots, asset_publication, asset_browser):
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/equity/')
    cold = asset_browser.get(route.path).json()
    assert refresh(route, env['owner'].pk, {}) == 'PUBLISHED'
    hot = asset_browser.get(route.path).json()
    assert hot['run_id'] == cold['run_id']
    assert hot['data'] == cold['data']
    assert hot['display_snapshot']['scope'] == 'ACCOUNT'


def test_paginated_snapshot_is_one_bounded_base(snapshots):
    env, spec, refresh, _ = snapshots
    from pam.api.display_snapshot_response import cached_response
    from django.test import RequestFactory
    real = spec('/api/v1/holdings/')
    request = RequestFactory().get(real.path)
    request.user, request.request_id = env['owner'], 'fixture'
    refresh(real, request.user.pk, {}, builder=lambda: {'data': [{'id': i} for i in range(6)]})
    response = cached_response(request, {'limit': 2, 'offset': 2})
    import json
    value = json.loads(response.content)
    assert value['data'] == [{'id': 2}, {'id': 3}]
    assert value['pagination'] == {'limit': 2, 'offset': 2, 'count': 6}


def test_private_health_bulk_backup_change_invalidates_and_rejects_old_build(snapshots):
    env, spec, refresh, read = snapshots
    from pam.backup.models import BackupRecord
    route = spec('/_display/account-health/')
    backup = BackupRecord.objects.create(owner=env['owner'], status='RUNNING')
    assert refresh(route, env['owner'].pk, {}) == 'PUBLISHED'
    def changed():
        BackupRecord.objects.filter(pk=backup.pk).update(status='FAILED')
        return {'data': {'example': 'old'}}
    assert refresh(route, env['owner'].pk, {}, builder=changed, force=True) == 'OBSOLETE'
    assert read(route, env['owner'].pk, {}).metadata['state'] == 'STALE'


def test_public_worker_does_not_hold_writer_reservation(snapshots, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connection, close_old_connections
    from pam.core.transactions import run_short_write, bump_generation
    from pam.api import daily_references
    from pam.api.display_snapshot_worker import build
    _, spec, _, _ = snapshots
    def reader(owner, query):
        assert not connection.in_atomic_block
        with connection.cursor() as cursor:
            assert cursor.execute('PRAGMA query_only').fetchone()[0] == 1
        def writer():
            try:
                run_short_write(bump_generation)
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=1) as executor:
            executor.submit(writer).result(timeout=3)
        return {'data': {'example': 'readonly'}}
    monkeypatch.setattr(daily_references.daily_references, '_display_reader', reader)
    assert build(spec('/api/v1/market-references/'), None, {})['data']['example'] == 'readonly'


def test_calendar_snapshot_expires_at_its_market_midnight(snapshots):
    from datetime import datetime, UTC
    _, spec, refresh, read = snapshots
    route = spec('/api/v1/calendars/')
    at = datetime(2026, 11, 10, 4, 59, 59, tzinfo=UTC) # 23:59:59 New York
    body = {'data': {'groups': [{'calendars': [{'timezone': 'America/New_York'}]}]}}
    refresh(route, None, {}, builder=lambda: body, at=at)
    assert read(route, None, {}, at=at + timedelta(seconds=1)).metadata['state'] == 'STALE'


def test_implicit_fund_return_period_keeps_original_latest_available_semantics():
    from pam.api.display_snapshot_registry import get_spec, queries
    route = get_spec('/api/v1/equity/fund-returns/')
    assert route.normalize({}) == {}
    assert route.normalize({'index': 'NASDAQ100'}) == {'index': 'NASDAQ100'}


def test_oversize_page_builder_does_not_publish_a_truncated_account(snapshots, monkeypatch):
    from pam.api import holdings
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/holdings/')
    monkeypatch.setattr(holdings.holdings, '_display_reader', lambda owner, query:
        {'data': [], 'pagination': {'count': 10001}})
    assert refresh(route, env['owner'].pk, {}) == 'FAILED'
    assert read(route, env['owner'].pk, {}) is None


def test_health_response_deadline_includes_live_heartbeat(snapshots, asset_browser, monkeypatch):
    from datetime import datetime
    from pam.api import system_health
    _, spec, refresh, _ = snapshots
    route = spec('/api/v1/system/health/')
    at = timezone.now()
    refresh(route, None, {}, builder=lambda: {'data': {}}, at=at)
    monkeypatch.setattr(system_health, 'live_health_overlay', lambda binding: dict(
        scheduler=dict(status='HEALTHY', observed_at=at - timedelta(seconds=14),
            lease_expires_at=at + timedelta(seconds=40), heartbeat_deadline_seconds=15),
        runtime_observation=dict(reason=None, stop_requested=False, valid_until=at + timedelta(seconds=600))))
    response = asset_browser.get(route.path)
    assert response.status_code == 200
    until = datetime.fromisoformat(response.json()['display_snapshot']['valid_until'])
    assert until == at + timedelta(seconds=1)


def test_fresh_browser_login_reuses_persisted_public_snapshot(snapshots, asset_browser, monkeypatch):
    from time import time
    env, spec, refresh, _ = snapshots
    from pam.api import calendars
    route = spec('/api/v1/calendars/')
    refresh(route, None, {}, builder=lambda: {'data': {'example': 'persistent'}})
    monkeypatch.setattr(calendars, 'get_calendar', lambda *_: pytest.fail('first-paint builder ran'))
    other = Client(enforce_csrf_checks=True)
    other.force_login(env['owner'])
    session = other.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    assert asset_browser.get(route.path).json()['data'] == other.get(route.path).json()['data']


def test_runtime_binding_keeps_exact_verified_profile_hash(snapshots, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from hashlib import sha256
    from django.conf import settings
    from pam.api.system_health import runtime_binding, runtime_profile
    path = tmp_path / 'trial-profile.json'
    original = b'{"example":"old verified profile"}'
    path.write_bytes(original)
    profile = SimpleNamespace(config_root=tmp_path, data_root=tmp_path,
        db_path=settings.DATABASES['default']['NAME'], monitor={'report_root': tmp_path},
        scope_sha256='a' * 64, rc_manifest_sha256='b' * 64, profile_sha256=sha256(original).hexdigest())
    monkeypatch.setenv('PAM_CONFIG_ROOT', str(tmp_path))
    monkeypatch.setenv('PAM_DATA_ROOT', str(tmp_path))
    path.write_bytes(b'{"example":"new unverified profile"}')
    binding = runtime_binding(profile)
    assert binding['profile_sha256'] == sha256(original).hexdigest()
    assert runtime_profile(binding) is None


def test_warm_health_never_walks_or_revalidates_release_tree(snapshots, asset_browser, monkeypatch):
    from pam.api import system_health
    _, spec, refresh, _ = snapshots
    route = spec('/api/v1/system/health/')
    refresh(route, None, {}, builder=lambda: {'data': {'_display_runtime_binding': None}})
    monkeypatch.setattr(system_health, '_collection_profile', lambda: pytest.fail('full release validation on warm GET'))
    response = asset_browser.get(route.path)
    assert response.status_code == 200
    assert '_display_runtime_binding' not in response.json()['data']
    assert response.json()['data']['runtime_observation']['reason'] == 'OBSERVATION_PROFILE_UNVERIFIED'


def test_health_composition_never_outlives_private_snapshot(snapshots, asset_browser):
    from datetime import datetime
    env, spec, refresh, _ = snapshots
    at = timezone.now()
    refresh(spec('/_display/account-health/'), env['owner'].pk, {}, at=at - timedelta(seconds=119))
    refresh(spec('/api/v1/system/health/'), None, {}, builder=lambda: {'data': {}}, at=at)
    response = asset_browser.get('/api/v1/system/health/')
    assert response.status_code == 200
    assert datetime.fromisoformat(response.json()['display_snapshot']['valid_until']) <= at + timedelta(seconds=1)


def test_warm_public_variants_share_one_token_per_round(snapshots, monkeypatch):
    from django.test.utils import CaptureQueriesContext
    from django.db import connection
    from pam.api import display_snapshot_worker as worker
    _, get_spec, refresh, _ = snapshots
    spec = get_spec('/api/v1/gold/fund-pool/')
    variants = [{'kind': 'annual'}, {'kind': 'quarter'}]
    for query in variants:
        assert refresh(spec, None, query, builder=lambda: {'data': {}}) == 'PUBLISHED'
    monkeypatch.setattr(worker, 'specs', lambda: [spec])
    monkeypatch.setattr(worker, 'queries', lambda _: variants)
    with CaptureQueriesContext(connection) as trace:
        assert worker.refresh_round(scopes=['PUBLIC']) == {'UNCHANGED': 2}
    for table in ('jobs_jobrun', 'market_bondquoterefreshstate', 'market_fundproductsummaryresult'):
        assert sum('MAX(' in row['sql'].upper() and table in row['sql'] for row in trace) == 1


def test_health_revalidates_safety_and_reuses_only_matching_collectors(snapshots, asset_browser, monkeypatch):
    from pam.api import system_health
    _, spec, refresh, _ = snapshots
    route = spec('/api/v1/system/health/')
    at = timezone.now()
    refresh(route, None, {}, builder=lambda: {'data': {'collectors': {'jobs': []}}}, at=at)
    observation = dict(status='HEALTHY', reason=None, stop_requested=False, valid_until=at + timedelta(minutes=1))
    monkeypatch.setattr(system_health, 'live_health_overlay', lambda binding: dict(
        scheduler=dict(status='UNKNOWN'), runtime_observation=observation))
    first = asset_browser.get(route.path)
    assert first.status_code == 200
    headers = dict(HTTP_IF_NONE_MATCH=first['ETag'], HTTP_X_PAM_COLLECTORS=first['X-PAM-Collectors'])
    same = asset_browser.get(route.path, **headers)
    assert same.status_code == 304
    assert same['X-PAM-Safety-Checked-At'] >= first.json()['display_snapshot']['safety_checked_at']
    assert first['ETag'].startswith('W/"')
    for suffix in ('-gzip', '-zstd'):
        headers['HTTP_IF_NONE_MATCH'] = first['ETag'][:-1] + suffix + '"'
        assert asset_browser.get(route.path, **headers).status_code == 304
    session = asset_browser.session
    session.cycle_key()
    asset_browser.cookies['sessionid'] = session.session_key
    rotated = asset_browser.get(route.path, **headers)
    assert rotated.status_code == 200 and rotated['ETag'] != first['ETag']
    headers['HTTP_IF_NONE_MATCH'] = '*'
    assert asset_browser.get(route.path, **headers).status_code == 200
    for status, requested in [('HEALTHY', True), ('STOP_REQUIRED', False)]:
        observation.update(status=status, stop_requested=requested)
        stopped = asset_browser.get(route.path, **headers)
        assert stopped.status_code == 200
        assert 'collectors' not in stopped.json()['data']
        assert stopped.json()['collectors_ref'] == first['X-PAM-Collectors']
        assert stopped.json()['data']['runtime_observation']['status'] == status
        assert asset_browser.get(route.path, HTTP_IF_NONE_MATCH=stopped['ETag']).status_code == 200
    observation.update(status='HEALTHY', valid_until=at)
    expired = asset_browser.get(route.path, **headers)
    assert expired.status_code == 200
    assert expired.json()['display_snapshot']['state'] == 'STALE'


def test_dividend_public_snapshot_rebinds_private_schedule(snapshots, asset_browser, monkeypatch):
    from pam.market import nav_collection_scope
    env, spec, refresh, read = snapshots
    route = spec('/api/v1/equity/dividend-research/')

    def active(*, at, owner_id):
        assert owner_id == env['owner'].pk
        return {code}

    monkeypatch.setattr(nav_collection_scope, 'read_nav_codes', active)
    assert refresh(route, None, {}) == 'PUBLISHED'

    def first(body):
        return next(share for record in body['records'] for share in record['shares'] if share.get('live_nav'))

    stored = first(read(route, None, {}).payload)
    code = stored['code']
    assert stored['nav_collection_mode'] == 'ON_DEMAND'
    body = asset_browser.get(route.path).json()
    assert body['display_snapshot']['scope'] == 'PUBLIC'
    assert first(body)['nav_collection_mode'] == 'SCHEDULED'
    assert first(read(route, None, {}).payload)['nav_collection_mode'] == 'ON_DEMAND'
