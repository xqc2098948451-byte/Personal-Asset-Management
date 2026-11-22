"""PERSONAL imports into trusted fresh schema with native FK and immutable guards."""
import hashlib
import importlib.util
import json
import sqlite3

import pytest

from tests.integration.test_split_backup import env, market_template, history_env, personal_env, api


def restore_api():
    assert importlib.util.find_spec('pam.backup.split_restore') is not None, 'PERSONAL restore feature missing'
    from pam.backup.split_restore import restore_personal
    return restore_personal


def create_package(e, tmp_path):
    packages, root = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    root.mkdir(mode=0o700)
    record = api()(e['store'], packages, owner=e['owner'])
    return record, packages, root


def test_personal_only_restores_exact_history_archive_carry_and_safe_execution(personal_env, tmp_path, monkeypatch):
    restore = restore_api()
    e = personal_env
    record, packages, root = create_package(e, tmp_path)
    from django.db import connection
    from pam.backup.split_restore import _FreshDatabase
    traced = []
    original_connect = _FreshDatabase.get_new_connection
    def traced_connect(self, params):
        raw = original_connect(self, params)
        raw.set_trace_callback(traced.append)
        return raw
    monkeypatch.setattr(_FreshDatabase, 'get_new_connection', traced_connect)
    import pam.backup.split_restore as module
    original_import_connect = module.sqlite3.connect
    def traced_import_connect(*args, **kwargs):
        raw = original_import_connect(*args, **kwargs)
        raw.set_trace_callback(traced.append)
        return raw
    monkeypatch.setattr(module.sqlite3, 'connect', traced_import_connect)
    def live_write_boundary(action, table, column, dbname, origin):
        if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
            return sqlite3.SQLITE_OK if table == 'backup_restoretestrecord' else sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    connection.connection.set_authorizer(live_write_boundary)
    try:
        receipt = restore(record, packages, root, 'personal', owner=e['owner'])
    finally:
        connection.connection.set_authorizer(None)
    assert not any(s.upper().replace(' ', '').startswith(('PRAGMAFOREIGN_KEYS=OFF',
        'PRAGMAFOREIGN_KEYS=0')) for s in traced)
    # Current trusted historical migrations atomically rebuild/replace some
    # guards. No business import can perform that bootstrap-only DDL.
    import_start = next(i for i, s in enumerate(traced)
        if s.startswith('UPDATE core_systemstate SET created_at='))
    assert not any(s.upper().lstrip().startswith('DROP TRIGGER') for s in traced[import_start:])
    assert traced, 'real trusted migrations must execute on the fresh connection'
    assert receipt.status == 'PASS'
    assert receipt.integrity['market_state'] == 'MISSING'
    assert receipt.integrity['history_verified'] is True
    database = root / 'personal' / 'database.sqlite3'
    payload = json.loads((packages / record.package_name / 'personal.json').read_bytes())
    with sqlite3.connect(database) as restored:
        for table, value in payload['tables'].items():
            if table in receipt.integrity['sanitized_tables']:
                continue
            actual = list(restored.execute('SELECT ' + ','.join('"'+c+'"' for c in value['columns']) +
                ' FROM "'+table+'"'))
            assert sorted(map(list, actual), key=repr) == sorted(value['rows'], key=repr), table
        assert restored.execute('SELECT COUNT(*) FROM market_observation').fetchone() == (0,)
        assert restored.execute('SELECT COUNT(*) FROM market_rawbody').fetchone() == (0,)
        assert restored.execute('SELECT COUNT(*) FROM django_session').fetchone() == (0,)
        assert restored.execute('SELECT enabled,config_version FROM jobs_jobdefinition').fetchone() == (0, 8)
        assert restored.execute('SELECT COUNT(*) FROM jobs_schedulerheartbeat').fetchone() == (0,)
        assert restored.execute('SELECT owner,generation FROM jobs_schedulerlease').fetchone() == ('', 6)
        assert restored.execute('SELECT active FROM backup_backuplease').fetchone() == (0,)
        assert restored.execute('SELECT archived_at FROM accounts_holding WHERE id=?',
            (e['archived'].pk.hex,)).fetchone()[0] is not None
        assert restored.execute('SELECT COUNT(*) FROM accounts_accountconfirmation WHERE carry_from_id IS NOT NULL').fetchone() == (1,)
        assert restored.execute('SELECT payload_hash FROM history_monthlysnapshot WHERE id=?',
            (e['original'].pk.hex,)).fetchone() == (e['original'].payload_hash,)
        assert restored.execute('SELECT corrected_payload_hash FROM history_reportamendment WHERE id=?',
            (e['report_amendment'].pk.hex,)).fetchone() == (e['report_amendment'].corrected_payload_hash,)
        assert restored.execute('PRAGMA foreign_key_check').fetchall() == []
        restored.execute('PRAGMA foreign_keys=ON')
        restored.execute('PRAGMA recursive_triggers=ON')
        for statement in ['UPDATE history_monthlysnapshot SET payload=payload',
                'DELETE FROM accounts_holdingrevision',
                'INSERT OR REPLACE INTO strategy_strategyversion SELECT * FROM strategy_strategyversion']:
            with pytest.raises(sqlite3.IntegrityError):
                restored.execute(statement)
        with pytest.raises(sqlite3.IntegrityError):
            restored.execute("INSERT INTO calculation_currentassessment(owner_id,assessment_id) VALUES(999,'missing')")
    fence = json.loads((database.parent / 'RESTORE_DISABLED.json').read_bytes())
    assert fence == dict(scheduler=False, collectors=False, external_requests=False,
        backup_publication=False, market_state='MISSING')


@pytest.mark.parametrize('publisher', ['v1', 'personal'])
def test_restored_personal_refuses_backup_publication(history_env, tmp_path, publisher):
    from django.db import connection
    from pam.backup.models import BackupLease, BackupRecord
    from pam.backup.package import BackupInvalid, create_local_backup
    e = history_env
    record, packages, root = create_package(e, tmp_path)
    restore_api()(record, packages, root, 'disabled', owner=e['owner'])
    disabled_packages = tmp_path / 'disabled-packages'
    disabled_packages.mkdir(mode=0o700)
    original = connection.settings_dict['NAME']
    connection.close()
    connection.settings_dict['NAME'] = str(root / 'disabled' / 'database.sqlite3')
    try:
        before = list(BackupRecord.objects.order_by('pk').values())
        before_lease = list(BackupLease.objects.order_by('pk').values())
        with pytest.raises(BackupInvalid, match='disabled'):
            create = create_local_backup if publisher == 'v1' else api()
            create(e['store'], disabled_packages, owner=e['owner'])
        assert list(BackupRecord.objects.order_by('pk').values()) == before
        assert list(BackupLease.objects.order_by('pk').values()) == before_lease
    finally:
        connection.close()
        connection.settings_dict['NAME'] = original
    assert list(disabled_packages.iterdir()) == []


def test_migration_routing_is_historical_only_context_and_thread_scoped():
    from concurrent.futures import ThreadPoolExecutor
    from django.apps import apps
    from django.db.migrations.state import ProjectState
    from pam.backup.split_restore import _HistoricalMigrationRouter, _migration_target
    router = _HistoricalMigrationRouter()
    runtime = apps.get_model('market', 'MarketState')
    historical = ProjectState.from_apps(apps).apps.get_model('market', 'MarketState')
    assert router.db_for_write(historical) is None
    token = _migration_target.set('controlled-fresh-alias')
    try:
        assert router.db_for_write(historical) == 'controlled-fresh-alias'
        assert router.db_for_read(historical) == 'controlled-fresh-alias'
        assert router.db_for_write(runtime) is None
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(router.db_for_write, historical).result() is None
    finally:
        _migration_target.reset(token)
    assert router.db_for_write(historical) is None


def test_import_phase_refuses_guard_ddl_and_disabling_foreign_keys(personal_env, tmp_path, monkeypatch):
    import pam.backup.split_restore as module
    record, packages, root = create_package(personal_env, tmp_path)
    original = module._import_rows
    def bounded_import(database, tables, seed_rows):
        for statement in ('DROP TRIGGER accounts_confirmation_guard', 'PRAGMA foreign_keys=OFF',
                'PRAGMA recursive_triggers=OFF', 'ALTER TABLE auth_user ADD COLUMN injected TEXT'):
            with pytest.raises(sqlite3.DatabaseError, match='not authorized'):
                database.execute(statement)
        return original(database, tables, seed_rows)
    monkeypatch.setattr(module, '_import_rows', bounded_import)
    receipt = restore_api()(record, packages, root, 'guarded', owner=personal_env['owner'])
    assert receipt.status == 'PASS'


def rebind(record, package, payload, manifest):
    """Adversarially repair transport hashes so semantic checks must do the work."""
    for value in payload['tables'].values():
        value['rows'].sort(key=lambda r: json.dumps(r, sort_keys=True, separators=(',', ':')).encode())
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
    (package / 'personal.json').write_bytes(raw)
    manifest['personal_hash'] = hashlib.sha256(raw).hexdigest()
    manifest['files']['personal.json'] = dict(sha256=manifest['personal_hash'], size=len(raw))
    manifest['row_counts'] = {t: len(v['rows']) for t, v in payload['tables'].items()}
    manifest['table_hashes'] = {t: hashlib.sha256(json.dumps(v, sort_keys=True,
        separators=(',', ':')).encode()).hexdigest() for t, v in payload['tables'].items()}
    raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    (package / 'manifest.json').write_bytes(raw)
    record.manifest_sha256 = hashlib.sha256(raw).hexdigest()
    record.save(update_fields=['manifest_sha256'])


def test_legacy_personal_sessions_verify_then_clear_in_isolated_restore(personal_env, tmp_path):
    record, packages, root = create_package(personal_env, tmp_path)
    package = packages / record.package_name
    payload = json.loads((package / 'personal.json').read_bytes())
    manifest = json.loads((package / 'manifest.json').read_bytes())
    with sqlite3.connect(personal_env['db']) as live:
        session = live.execute('SELECT session_key,session_data,expire_date FROM django_session').fetchone()
    assert session is not None
    payload['tables']['django_session']['rows'] = [list(session)]
    rebind(record, package, payload, manifest)
    raw = (package / 'personal.json').read_bytes()
    receipt = restore_api()(record, packages, root, 'legacy-session', owner=personal_env['owner'])
    assert receipt.status == 'PASS'
    assert (package / 'personal.json').read_bytes() == raw
    with sqlite3.connect(root / 'legacy-session' / 'database.sqlite3') as restored:
        assert restored.execute('SELECT count(*) FROM django_session').fetchone() == (0,)


@pytest.mark.parametrize('fault', ['extra_seed', 'incompatible_seed', 'seed_goal', 'seed_time',
    'correction_cycle', 'history_payload'])
def test_restore_rejects_rebound_seed_or_history_semantics(personal_env, tmp_path, fault):
    from pam.backup.restore import RestoreInvalid
    restore = restore_api()
    record, packages, root = create_package(personal_env, tmp_path)
    package = packages / record.package_name
    payload = json.loads((package / 'personal.json').read_bytes())
    manifest = json.loads((package / 'manifest.json').read_bytes())
    table = payload['tables']['strategy_strategyversion']
    row = next(r for r in table['rows'] if r[table['columns'].index('source')] == 'INITIAL')
    if fault == 'extra_seed':
        row = list(row)
        row[0] = '1'*32
        table['rows'].append(row)
    elif fault == 'incompatible_seed':
        row[table['columns'].index('content_hash')] = '1'*64
    elif fault == 'seed_time':
        row[table['columns'].index('effective_at')] = '2026-10-02 00:00:00'
    elif fault == 'seed_goal':
        table = payload['tables']['strategy_goaldefinition']
        row = next(r for r in table['rows'] if r[table['columns'].index('strategy_version_id')] ==
            'ec2e96e145035e47b6dbb3f43e40df28')
        row[table['columns'].index('enabled')] = 1
    elif fault == 'correction_cycle':
        table = payload['tables']['history_snapshotamendment']
        table['rows'][0][table['columns'].index('previous_amendment_id')] = table['rows'][0][0]
    else:
        table = payload['tables']['history_monthlysnapshot']
        row = table['rows'][0]
        p = json.loads(row[table['columns'].index('payload')])
        p['unreviewed_field'] = True
        text = json.dumps(p, sort_keys=True, separators=(',', ':'))
        row[table['columns'].index('payload')] = text
        row[table['columns'].index('payload_hash')] = hashlib.sha256(text.encode()).hexdigest()
    rebind(record, package, payload, manifest)
    with pytest.raises(RestoreInvalid):
        restore(record, packages, root, 'invalid-semantic', owner=personal_env['owner'])
    assert not (root / 'invalid-semantic').exists()


@pytest.mark.parametrize('fault', ['version', 'extra_table', 'extra_column', 'float', 'sql', 'path',
    'personal_hash', 'row_count', 'schema', 'noncanonical', 'extra_file'])
def test_restore_rejects_invalid_closed_contract_without_publishing(personal_env, tmp_path, fault):
    from pam.backup.restore import RestoreInvalid
    restore = restore_api()
    record, packages, root = create_package(personal_env, tmp_path)
    package = packages / record.package_name
    payload = json.loads((package / 'personal.json').read_bytes())
    manifest = json.loads((package / 'manifest.json').read_bytes())
    if fault == 'version':
        manifest['format'] = 'pam-split-backup-v999'
    elif fault == 'extra_table':
        payload['tables']['market_observation'] = {'columns': [], 'rows': []}
    elif fault == 'extra_column':
        payload['tables']['auth_user']['columns'].append('unreviewed')
    elif fault == 'float':
        payload['tables']['auth_user']['rows'][0][0] = 1.5
    elif fault == 'sql':
        payload['sql'] = 'DROP TABLE auth_user'
    elif fault == 'path':
        manifest['files']['../outside'] = manifest['files']['personal.json']
    elif fault == 'row_count':
        manifest['row_counts']['auth_user'] += 1
    elif fault == 'schema':
        manifest['schema_hash'] = 'f'*64
    elif fault == 'extra_file':
        (package / 'database.sqlite3').write_bytes(b'SQLite format 3\0')
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
    if fault == 'noncanonical':
        raw += b' '
    (package / 'personal.json').write_bytes(raw)
    manifest['files']['personal.json'] = dict(sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
    if fault != 'personal_hash':
        manifest['personal_hash'] = hashlib.sha256(raw).hexdigest()
    else:
        manifest['personal_hash'] = 'f'*64
    manifest_raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    (package / 'manifest.json').write_bytes(manifest_raw)
    record.manifest_sha256 = hashlib.sha256(manifest_raw).hexdigest()
    record.save(update_fields=['manifest_sha256'])
    from django.db import connections, router
    from pam.backup.split_restore import _migration_target
    aliases, routers = set(connections.databases), list(router.routers)
    with pytest.raises(RestoreInvalid):
        restore(record, packages, root, 'invalid', owner=personal_env['owner'])
    assert not (root / 'invalid').exists()
    assert set(connections.databases) == aliases and router.routers == routers
    assert _migration_target.get() is None


def test_restore_rejects_existing_target_owner_and_keeps_live_database(personal_env, tmp_path):
    from pam.backup.restore import RestoreInvalid
    restore = restore_api()
    record, packages, root = create_package(personal_env, tmp_path)
    (root / 'exists').mkdir()
    with pytest.raises(RestoreInvalid):
        restore(record, packages, root, 'exists', owner=personal_env['owner'])
    with pytest.raises(RestoreInvalid):
        restore(record, packages, root, 'wrong-owner')
    with sqlite3.connect(personal_env['db']) as live:
        assert live.execute('SELECT enabled,config_version FROM jobs_jobdefinition').fetchone() == (1, 7)
        assert live.execute('SELECT COUNT(*) FROM market_observation').fetchone() == (1,)
