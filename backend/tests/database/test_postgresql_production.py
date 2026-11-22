import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest


@pytest.fixture
def marker(tmp_path, monkeypatch):
    from pam.config import postgresql_production as pg

    config = tmp_path / 'config'
    config.mkdir()
    monkeypatch.setattr(pg, 'APPROVED_ROOT', str(tmp_path))
    monkeypatch.setattr(pg, 'APPROVED_UID', 1006)
    path = config / pg.MARKER_NAME
    return pg, config, path


def test_selector_never_falls_back_with_partial_postgresql_binding(marker, monkeypatch):
    pg, config, path = marker
    monkeypatch.delenv('PAM_DATABASE_BACKEND', raising=False)
    assert pg.production_postgresql_selected(config) is False
    path.touch()
    with pytest.raises(ValueError, match='selector'):
        pg.production_postgresql_selected(config)
    monkeypatch.setenv('PAM_DATABASE_BACKEND', 'postgresql')
    assert pg.production_postgresql_selected(config) is True
    path.unlink()
    with pytest.raises(ValueError, match='marker'):
        pg.production_postgresql_selected(config)


def test_marker_is_closed_and_cannot_change_database_binding(marker, monkeypatch):
    pg, config, path = marker
    monkeypatch.setenv('PAM_DATABASE_BACKEND', 'postgresql')
    value = dict(schema_version=1, kind='PAMLimitedPostgreSQLRuntime', password='s' * 32,
                 profile_sha256='a' * 64, capability_key='b' * 64, scheduler_enabled=True)
    monkeypatch.setattr(pg, '_marker_bytes', lambda candidate: json.dumps(value).encode())
    monkeypatch.setattr(pg, 'private_bytes', lambda candidate: b'original profile')
    value['profile_sha256'] = pg.sha256(b'original profile').hexdigest()
    path.touch()
    binding = pg.load_production_postgresql(config)
    assert binding.scheduler_enabled is True
    assert (binding.database_settings()['HOST'], binding.database_settings()['NAME']) == (
        '127.0.0.1', 'pam_rehearsal_live')
    assert value['password'] not in repr(binding)
    value['host'] = 'another-server'
    with pytest.raises(ValueError, match='marker'):
        pg.load_production_postgresql(config)


def test_sealed_settings_reader_exposes_only_fixed_setting_query():
    from pam.config.postgresql_production import ScopeSettingsReader

    conn = Mock()
    reader = ScopeSettingsReader(conn)
    reader.execute('PRAGMA query_only=ON')
    reader.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?', ('scope',))
    conn.execute.assert_called_once_with(
        'SELECT version, value::text FROM public.jobs_systemsetting WHERE key = %s', ('scope',))
    with pytest.raises(ValueError, match='query'):
        reader.execute('SELECT * FROM jobs_systemsetting')


def test_unix_socket_binding_rejects_tcp_identity(marker, monkeypatch):
    pg, _, _ = marker
    monkeypatch.setenv('PAM_PG_LOCAL_SOCKET', '1')
    binding = pg.ProductionPostgreSQL('a' * 64, 's' * 32, 'b' * 64, False)
    options = binding.database_settings(local_socket=pg.local_socket_selected())
    assert options['HOST'] == pg.LOCAL_SOCKET and 'hostaddr' not in options['OPTIONS']
    identity = dict(host=options['HOST'], port=options['PORT'], database=options['NAME'], user=options['USER'])
    row = (pg.DATABASE_PORT, pg.DATABASE_NAME, pg.DATABASE_USER, 160015, False)
    pg.verify_postgresql_identity((None, *row), **identity)
    with pytest.raises(ValueError, match='identity'):
        pg.verify_postgresql_identity((pg.DATABASE_HOST, *row), **identity)


def test_transient_collection_unit_carries_explicit_backend(monkeypatch):
    from pam.jobs import collection_dispatch

    spawn = Mock()
    monkeypatch.setattr(collection_dispatch.subprocess, 'Popen', spawn)
    run = dict(run_id=str(uuid4()), owner='owner', generation=1)
    supervisor = collection_dispatch.ProcessSupervisor(systemd=True)
    assert supervisor.launch('fund-nav', ['python', 'entry.py'], datetime.now(timezone.utc) + timedelta(seconds=1),
                             env={'PAM_COLLECTION_RUN': json.dumps(run), 'PAM_DATABASE_BACKEND': 'postgresql'})
    command = spawn.call_args.args[0]
    assert command[command.index('--') - 1] == '--setenv=PAM_DATABASE_BACKEND=postgresql'
    assert command[command.index('--') + 1:] == ['python', 'entry.py']

@pytest.mark.parametrize(("package", "attribute", "value"), [
    ("psycopg", "__version__", "3.3.8"),
    ("psycopg_binary", "__version__", "3.3.8"),
    ("psycopg.pq", "__impl__", "python"),
])
def test_postgresql_startup_rejects_unlocked_driver(marker, monkeypatch, package, attribute, value):
    from importlib import import_module

    pg, config, path = marker
    path.touch()
    monkeypatch.setenv("PAM_DATABASE_BACKEND", "postgresql")
    import_module("psycopg")
    monkeypatch.setattr(import_module(package), attribute, value)
    with pytest.raises(ValueError, match="driver"):
        pg.load_production_postgresql(config)
