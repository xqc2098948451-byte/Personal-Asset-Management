"""Synthetic persistent display reads; never contact a source or real account."""
from datetime import timedelta

import pytest
from django.db import transaction
from django.test import Client
from django.utils import timezone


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
                 '/api/v1/finance/state/', '/api/v1/bonds/trial/context/'):
        assert get_spec(path) is None


def test_authenticated_get_uses_persisted_result_without_builder(snapshots, asset_browser, monkeypatch):
    env, spec, refresh, _ = snapshots
    from pam.api import daily_references
    route = spec('/api/v1/market-references/')
    body = {'schema_version': 'example-snapshot-v1', 'data': {'value': 'cached'}}
    refresh(route, None, {}, builder=lambda: body)
    monkeypatch.setattr(daily_references, 'read_daily_references', lambda **kw: pytest.fail('cold builder ran'))
    response = asset_browser.get(route.path)
    assert response.status_code == 200
    assert response.json()['data'] == body['data']
    assert response.json()['display_snapshot']['scope'] == 'PUBLIC'
    assert Client().get(route.path).status_code == 403


def test_conditional_get_and_invalid_query_keep_auth_boundary(snapshots, asset_browser):
    env, spec, refresh, _ = snapshots
    route = spec('/api/v1/market-references/')
    refresh(route, None, {}, builder=lambda: {'schema_version': 'example-v1', 'data': {}})
    first = asset_browser.get(route.path)
    assert first.has_header('ETag')
    assert asset_browser.get(route.path, HTTP_IF_NONE_MATCH=first['ETag']).status_code == 304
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
    route = spec('/api/v1/market-references/')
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
    from pam.api import daily_references
    route = spec('/api/v1/market-references/')
    refresh(route, None, {}, builder=lambda: {'data': {'example': 'persistent'}})
    monkeypatch.setattr(daily_references, 'read_daily_references', lambda **kw: pytest.fail('first-paint builder ran'))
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
    assert sum('MAX(' in row['sql'].upper() for row in trace) == 1
