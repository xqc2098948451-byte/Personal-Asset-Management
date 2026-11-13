from datetime import date, datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest

from pam.config import trial_monitor


def test_monitor_metadata_accepts_native_postgresql_rows():
    at = datetime(2026, 11, 13, 2, tzinfo=timezone.utc)
    backup_id = UUID('00000000-0000-4000-8000-000000000001')
    restore_id = UUID('00000000-0000-4000-8000-000000000002')
    assert trial_monitor._date(at) == at.isoformat()
    assert trial_monitor._date(date(2026, 11, 13)) == '2026-11-13'
    assert trial_monitor._identity(backup_id) == backup_id.hex
    assert trial_monitor._restore_pair((restore_id, backup_id, 'PASS')) == (restore_id.hex, backup_id.hex, 'PASS')


def test_postgresql_integrity_failure_distinguishes_bad_evidence_from_timeout():
    class Cancelled(Exception):
        sqlstate = '57014'

    class Corrupt(Exception):
        sqlstate = 'XX001'

    assert trial_monitor._postgresql_integrity_failure(Cancelled()) == (None, 'INTEGRITY_CHECK_INCOMPLETE')
    assert trial_monitor._postgresql_integrity_failure(Corrupt()) == (False, None)
    assert trial_monitor._postgresql_integrity_failure(ValueError()) == (False, None)


def test_monitor_receipt_preserves_known_independent_job_keys():
    output = trial_monitor._public_status({'jobs': [{'key': 'gold-return-refresh'}, {'key': 'private-unrecognized-job'}]})
    assert output['jobs'] == [{'key': 'gold-return-refresh'}, {'key': None}]


def test_storage_accounts_for_postgresql_data_and_wal(tmp_path, monkeypatch):
    from pam.config.storage_guard import POSTGRESQL_ROOT, measure_capacity

    for name in ('config', 'secrets', 'releases', 'runtime', 'data'):
        (tmp_path / name).mkdir()
    cluster = tmp_path / POSTGRESQL_ROOT / 'cluster'
    (cluster / 'pg_wal').mkdir(parents=True)
    (cluster / 'pg_tblspc').mkdir()
    (cluster.parent / 'socket').mkdir()
    (cluster / 'pg_wal' / 'wal').write_bytes(b'wal')
    (cluster / 'data').write_bytes(b'database')
    (tmp_path / 'config' / 'postgresql-runtime.json').touch()
    monkeypatch.setenv('PAM_DATABASE_BACKEND', 'postgresql')
    assert measure_capacity(tmp_path)['private_bytes'] == len(b'waldatabase')
    (cluster / 'pg_tblspc' / 'unexpected').mkdir()
    with pytest.raises(ValueError, match='tablespaces'):
        measure_capacity(tmp_path)


def test_postgresql_backup_status_rejects_imported_sqlite_success(tmp_path, monkeypatch):
    from pam.config.trial_backup_status import read_backup_status

    (tmp_path / 'postgresql-runtime.json').touch()
    (tmp_path / 'trial-backup-v2.json').write_text('{"kind":"PAMTrialBackupCheckV2","status":"PASS_LOCAL_RESTORE"}')
    profile = SimpleNamespace(config_root=tmp_path, monitor={'report_root': str(tmp_path)})
    monkeypatch.setenv('PAM_DATABASE_BACKEND', 'postgresql')
    status = read_backup_status(profile, now=datetime.now(timezone.utc))
    assert (status['daily_status'], status['restore_status']) == ('UNKNOWN', 'UNKNOWN')
