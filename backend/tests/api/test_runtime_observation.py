"""A web read consumes bounded persisted evidence, never runs the monitor."""
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest

from pam.api.runtime_observation import read_runtime_observation

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    from pam.config import trial_profile
    # Real private file validation, with the test process' own identity.
    import os
    monkeypatch.setattr(trial_profile, 'APPROVED_UID', os.getuid() if hasattr(os, 'getuid') else 1006)
    root = tmp_path / 'reports'
    root.mkdir()
    config = tmp_path / 'config'
    config.mkdir()
    profile = SimpleNamespace(monitor={'report_root': str(root), 'interval_seconds': 300},
        config_root=config, scope_sha256='a' * 64, rc_manifest_sha256='b' * 64)
    record = dict(schema_version=1, kind='TrialRuntimeStatusV1', sampled_at=NOW.isoformat(),
        scope_sha256='a' * 64, rc_manifest_sha256='b' * 64, status='HEALTHY',
        units={'pam-web.service': {'active': True, 'failed': False, 'restarts': 0},
               'pam-caddy.service': {'active': True, 'failed': False, 'restarts': 0}},
        tls_alive='ALIVE', tls_not_after='2026-12-01T00:00:00+00:00',
        storage={'free_bytes': 8000000000}, resources={'MemoryCurrent': 1048576, 'MemoryMax': 536870912,
        'CPUUsageNSec': 100000000, 'quota_verified': True},
        backup_details={'copy_scope': 'LOCAL_ONLY', 'daily_status': 'CURRENT', 'restore_status': 'VERIFIED',
        'last_encrypted_restore_at': '2026-11-08T02:00:00+00:00', 'personal_points': 7, 'error_category': None},
        database_integrity='PASSED', reasons=[], expires_at='2026-11-29T16:08:51+00:00')
    path = root / 'latest.json'
    def save():
        path.write_text(json.dumps(record), encoding='utf-8')
        path.chmod(0o600)
    save()
    return profile, record, path, save


def test_fresh_observation_is_allowlisted_and_read_only(evidence, monkeypatch):
    profile, record, path, save = evidence
    record['secret'] = 'PRIVATE_TOKEN'
    record['units']['arbitrary-private-service'] = {'active': True}
    record['resources']['path'] = '/private/location'
    save()
    before = path.read_bytes()
    import socket, subprocess
    def forbidden(*args, **kwargs):
        pytest.fail('Monitoring GET must not run a process or network probe')
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    row = read_runtime_observation(profile, now=NOW)
    assert row['status'] == 'HEALTHY'
    assert row['sampled_at'] == NOW.isoformat()
    assert row['units'][0] == {'unit': 'pam-web.service', 'active': True, 'failed': False, 'restarts': 0}
    assert row['memory_bytes'] == 1048576 and row['memory_limit_bytes'] == 536870912
    assert row['backup']['daily_status'] == 'CURRENT'
    assert row['stop_requested'] is False
    assert 'PRIVATE_TOKEN' not in json.dumps(row) and '/private/' not in json.dumps(row)
    assert path.read_bytes() == before and list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize('mutation,reason', [
    ({'sampled_at': (NOW - timedelta(seconds=661)).isoformat()}, 'OBSERVATION_STALE'),
    ({'sampled_at': (NOW + timedelta(seconds=61)).isoformat()}, 'OBSERVATION_CLOCK_INVALID'),
    ({'sampled_at': '2026-11-08T12:00:00'}, 'OBSERVATION_INVALID'),
    ({'scope_sha256': 'c' * 64}, 'OBSERVATION_BINDING_MISMATCH'),
    ({'rc_manifest_sha256': 'c' * 64}, 'OBSERVATION_BINDING_MISMATCH'),
    ({'expires_at': '2026-11-01T00:00:00+00:00'}, 'OBSERVATION_EXPIRED'),
])
def test_unverified_observation_cannot_reuse_old_healthy_state(evidence, mutation, reason):
    profile, record, _, save = evidence
    record.update(mutation)
    save()
    row = read_runtime_observation(profile, now=NOW)
    assert row['status'] == 'UNKNOWN' and row['reason'] == reason
    assert row['units'] == [] and row['memory_bytes'] is None and row['tls_alive'] == 'UNKNOWN'
    assert row['backup'] is None


def test_missing_file_does_not_initialize_monitor_directory(evidence):
    profile, _, path, _ = evidence
    path.unlink()
    path.parent.rmdir()
    row = read_runtime_observation(profile, now=NOW)
    assert row['status'] == 'UNKNOWN'
    assert not path.parent.exists()


@pytest.mark.parametrize('content', ['{bad', '{"kind":1,"kind":2}', ' ' * 65537], ids=['malformed', 'duplicate-key', 'oversized'])
def test_malformed_or_oversized_record_is_unknown_without_reflection(evidence, content):
    profile, _, path, _ = evidence
    path.write_text(content, encoding='utf-8')
    row = read_runtime_observation(profile, now=NOW)
    assert row['status'] == 'UNKNOWN' and row['reason'] == 'OBSERVATION_UNAVAILABLE'


def test_live_stop_is_reported_even_when_observation_is_stale(evidence):
    profile, record, _, save = evidence
    record['sampled_at'] = (NOW - timedelta(hours=1)).isoformat()
    save()
    (profile.config_root / 'STOP_REQUESTED').write_text('PRIVATE_REASON')
    row = read_runtime_observation(profile, now=NOW)
    assert row['stop_requested'] is True and row['status'] == 'UNKNOWN'
    assert 'PRIVATE_REASON' not in json.dumps(row)


def test_postgresql_observation_never_reuses_the_sqlite_health_receipt(evidence, monkeypatch):
    profile, record, _, save = evidence
    monkeypatch.setenv('PAM_DATABASE_BACKEND', 'postgresql')
    (profile.config_root / 'postgresql-runtime.json').touch()
    assert read_runtime_observation(profile, now=NOW)['reason'] == 'OBSERVATION_BINDING_MISMATCH'
    record.update(database_backend='postgresql')
    save()
    assert read_runtime_observation(profile, now=NOW)['database_integrity'] == 'UNKNOWN'
    record.update(database_integrity_basis='POSTGRESQL_WAL_AND_CATALOG')
    record['units']['pam-postgresql.service'] = {'active': True, 'failed': False, 'restarts': 0}
    save()
    row = read_runtime_observation(profile, now=NOW)
    assert row['status'] == 'HEALTHY'
    assert row['database_integrity'] == 'PASSED'
    assert row['database_integrity_basis'] == 'POSTGRESQL_WAL_AND_CATALOG'
    assert row['database_service'] == {'active': True, 'failed': False, 'restarts': 0}
    assert all(unit['unit'] != 'pam-postgresql.service' for unit in row['units'])


def test_absent_profile_cannot_claim_current_services_or_stop_state():
    row = read_runtime_observation(None, now=NOW)
    assert row['status'] == 'UNKNOWN' and row['stop_requested'] is None
    assert row['reason'] == 'OBSERVATION_PROFILE_UNVERIFIED'


def test_deep_json_is_isolated_to_observation_unknown(evidence):
    profile, _, path, _ = evidence
    path.write_text('{"nested":' + '[' * 10000 + '0' + ']' * 10000 + '}', encoding='utf-8')
    assert read_runtime_observation(profile, now=NOW)['reason'] == 'OBSERVATION_UNAVAILABLE'


from tests.api.test_system_contracts import system_env, system_browser  # noqa: E402,F401


def test_corrupt_observer_cannot_break_the_authenticated_health_endpoint(evidence, system_browser, monkeypatch):
    from pam.api import system_health
    from pam.api import collection_lane_health
    profile, _, path, _ = evidence
    path.write_text('{"nested":' + '[' * 10000 + '0' + ']' * 10000 + '}', encoding='utf-8')
    def capture():
        system_health._collection_evidence.get()['profile'] = profile
        return None
    monkeypatch.setattr(system_health, '_confirmed_collection', capture)
    monkeypatch.setattr(collection_lane_health, 'read_lanes', lambda *args, **kwargs: None)
    response = system_browser.get('/api/v1/system/health/')
    assert response.status_code == 200
    body = response.json()['data']
    assert body['database']['status'] == 'HEALTHY'
    assert body['runtime_observation']['status'] == 'UNKNOWN'
