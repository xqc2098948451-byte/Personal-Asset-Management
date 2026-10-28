"""Monitor observation gaps and database failures are never healthy evidence."""
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from contextlib import closing
import pytest
from tests.integration.test_trial_profile import trial_layout
from tests.integration.test_trial_profile import write_json


def test_monitor_unknown_on_locked_db_and_missing_units(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import collect_trial_status
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    now = datetime.now(timezone.utc)
    def locked(*args, **kwargs):
        raise sqlite3.OperationalError('secret-token account amount 999999 locked')
    status = collect_trial_status(profile, now=now, system_reader=lambda p, **kw: {}, db_reader=locked)
    assert status['status'] == 'UNKNOWN'
    assert status['database'] == 'UNKNOWN'
    assert status['notification'] == 'NOT_CONFIGURED'
    assert 'secret-token' not in json.dumps(status)
    assert '999999' not in json.dumps(status)


def test_report_counts_gaps_not_just_present_healthy_samples(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import write_daily_report
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    samples = [dict(sampled_at='2026-10-27T16:00:00+00:00', status='HEALTHY', secret='do-not-copy',
        source_dates=[dict(job='fund-nav-refresh', accepted_date='2026-10-27')], valuation=dict(input_hash='c'*64)),
        dict(sampled_at='2026-10-27T16:00:00+00:00', status='HEALTHY'),
        dict(sampled_at='2026-10-27T16:05:00+00:00', status='UNKNOWN')]
    receipt = write_daily_report(profile, samples, local_day='2026-10-28')
    report = json.loads(receipt.path.read_text())
    assert report['observed_slots'] == 2
    assert report['unknown_slots'] == 1
    assert report['missing_slots'] == 286
    assert report['status'] == 'OBSERVATION_GAPS'
    assert report['source_dates'] == [dict(job='fund-nav-refresh', accepted_date='2026-10-27')]
    assert report['valuation_input_hashes'] == ['c'*64]
    assert 'do-not-copy' not in receipt.path.read_text()


def test_monitor_log_rotation_is_bounded_and_redacted(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import append_status
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    for i in range(5):
        report_root = root / 'data/trial-reports'
        report_root.mkdir(parents=True, exist_ok=True)
        (report_root / 'samples.jsonl').write_bytes(b'x' * 1048576)
        append_status(profile, {'kind': 'TrialRuntimeStatusV1', 'sampled_at': datetime.now(timezone.utc).isoformat(), 'status': 'UNKNOWN',
            'asset_value': '987654321', 'credential': 'never-log-this'})
    files = list(report_root.glob('samples.jsonl*'))
    assert len(files) == 4
    assert (report_root / 'samples.jsonl').stat().st_size < 1048576
    assert 'never-log-this' not in (report_root / 'samples.jsonl').read_text()
    assert 'never-log-this' not in (report_root / 'latest.json').read_text()


@pytest.mark.django_db
def test_real_database_reader_is_readonly_and_returns_metadata(trial_layout):
    from django.db import connection
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import read_database
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    profile.db_path.parent.mkdir(parents=True)
    with closing(sqlite3.connect(connection.settings_dict['NAME'])) as source, closing(sqlite3.connect(profile.db_path)) as target:
        source.backup(target)
    before = profile.db_path.read_bytes()
    result = read_database(profile, now=datetime.now(timezone.utc))
    assert result['integrity'] is True
    assert result['valuation'] is None
    assert result['source_opportunities'] == []
    assert profile.db_path.read_bytes() == before
    with closing(sqlite3.connect(profile.db_path)) as locker:
        locker.execute('BEGIN EXCLUSIVE')
        with pytest.raises(sqlite3.OperationalError):
            read_database(profile, now=datetime.now(timezone.utc))


def test_monitor_consumes_actual_bound_backup_receipt(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import collect_trial_status
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    backup_id = '00000000000040008000000000000001'
    restore_id = '00000000000040008000000000000002'
    report = dict(kind='PAMTrialBackupCheck', scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, status='PASS_LOCAL_RESTORE',
        copy_scope='LOCAL_ONLY', restore_status='PASS', business_sha256_before='a'*64,
        business_sha256_after='a'*64, encrypted_sha256='b'*64, backup_id=backup_id, restore_id=restore_id,
        integrity=dict(foreign_keys=True, sqlite=True, sanitize=True))
    path = root / 'data/trial-reports' / ('trial-backup-' + backup_id + '.json')
    write_json(path, report)
    reader = lambda p, **kw: dict(integrity=True, backup_ids=[(backup_id, 'b'*64)], restore_pairs=[(restore_id, backup_id, 'PASS')])
    status = collect_trial_status(profile, now=datetime.now(timezone.utc), system_reader=lambda p, **kw: {}, db_reader=reader)
    assert status['backup'] == 'LOCAL_ONLY'
    report['rc_manifest_sha256'] = '0'*64
    write_json(path, report)
    status = collect_trial_status(profile, now=datetime.now(timezone.utc), system_reader=lambda p, **kw: {}, db_reader=reader)
    assert status['backup'] == 'UNKNOWN'


def test_incidents_preserve_both_occurrences_without_sensitive_values(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import write_incident
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    status = dict(sampled_at=datetime.now(timezone.utc).isoformat(), status='STOP_REQUIRED', reasons=['EXPIRED'], credential='secret-value')
    first = write_incident(profile, status)
    second = write_incident(profile, status)
    assert first.path != second.path
    assert first.path.exists() and second.path.exists()
    assert 'secret-value' not in first.path.read_text()
