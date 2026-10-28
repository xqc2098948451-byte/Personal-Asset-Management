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
        at=datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=' ')
        target.execute('INSERT OR REPLACE INTO jobs_schedulerlease (id,owner,generation,expires_at,heartbeat_at) VALUES (1,?,?,?,?)',
            ('actual-reader',7,at,at))
        target.execute('INSERT OR REPLACE INTO jobs_schedulerheartbeat (lease_id,owner,generation,observed_at,status) VALUES (1,?,?,?,?)',
            ('actual-reader',7,at,'DEGRADED'))
        target.commit()
    before = profile.db_path.read_bytes()
    result = read_database(profile, now=datetime.now(timezone.utc))
    assert result['integrity'] is True
    assert result['valuation'] is None
    assert result['source_opportunities'] == []
    assert result['lease'][3]=='actual-reader'
    assert result['heartbeat']==('actual-reader',7,at,'DEGRADED')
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


@pytest.fixture
def healthy_monitor(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_monitor import UNITS
    root, _ = trial_layout
    p = load_trial_profile(root / 'config', root)
    now = datetime.now(timezone.utc)
    bid, rid = '00000000000040008000000000000001', '00000000000040008000000000000002'
    write_json(root / 'data/trial-reports' / ('trial-backup-' + bid + '.json'),
        dict(kind='PAMTrialBackupCheck', scope_sha256=p.scope_sha256, rc_manifest_sha256=p.rc_manifest_sha256,
            status='PASS_LOCAL_RESTORE', copy_scope='LOCAL_ONLY', restore_status='PASS', backup_id=bid, restore_id=rid,
            encrypted_sha256='b'*64, business_sha256_before='a'*64, business_sha256_after='a'*64,
            integrity=dict(foreign_keys=True, sqlite=True, sanitize=True)))
    write_json(root / 'config/test-lifetime.json', dict(starts_at=(now-timedelta(days=1)).isoformat(),
        expires_at=(now+timedelta(days=1)).isoformat()))
    system = dict(units={u:dict(active=True,failed=False,restarts=0) for u in UNITS},
        storage=dict(code_bytes=100,private_bytes=100,free_bytes=20*1024**3),
        resources=dict(MemoryCurrent=100,MemoryPeak=100,CPUUsageNSec=100,MemoryMax=992*1024**2,quota_verified=True),
        tls=dict(alive=True,not_after=(now+timedelta(days=2)).isoformat()))
    db = dict(integrity=True, failed_runs=0, lease=(4,now.isoformat(),(now+timedelta(seconds=30)).isoformat(),'worker-1'),
        heartbeat=('worker-1',4,now.isoformat(),'HEALTHY'), backup_ids=[(bid,'b'*64)], restore_pairs=[(rid,bid,'PASS')],
        jobs=[(j['key'],1,(now+timedelta(minutes=5)).isoformat(),now.isoformat(),now.date().isoformat()) for j in p.jobs])
    return p, now, system, db


@pytest.mark.parametrize('fault',['expired','released','missing','degraded','owner','generation','future','stale'])
def test_monitor_never_calls_broken_scheduler_health_healthy(healthy_monitor, fault):
    from pam.config.trial_monitor import collect_trial_status
    p, now, system, db = healthy_monitor
    collect = lambda: collect_trial_status(p, now=now, system_reader=lambda *a,**kw:system, db_reader=lambda *a,**kw:db)
    assert collect()['status'] == 'HEALTHY'
    if fault in ('expired','released'):
        db['lease'] = (4,now.isoformat(),(now-timedelta(seconds=1 if fault=='expired' else 0)).isoformat(),'worker-1')
    elif fault == 'missing': db['heartbeat'] = None
    elif fault == 'degraded': db['heartbeat'] = ('worker-1',4,now.isoformat(),'DEGRADED')
    elif fault == 'owner': db['heartbeat'] = ('other-worker',4,now.isoformat(),'HEALTHY')
    elif fault == 'generation': db['heartbeat'] = ('worker-1',5,now.isoformat(),'HEALTHY')
    elif fault == 'future': db['heartbeat'] = ('worker-1',4,(now+timedelta(seconds=1)).isoformat(),'HEALTHY')
    else: db['heartbeat'] = ('worker-1',4,(now-timedelta(seconds=16)).isoformat(),'HEALTHY')
    result = collect()
    assert result['lease'] != 'CURRENT'
    assert result['status'] != 'HEALTHY'


def _month_profile(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_lifecycle import commit_trial_start
    from tests.integration.test_trial_lifecycle import acceptance
    root, _ = trial_layout
    p = load_trial_profile(root / 'config', root)
    start = datetime(2026,1,1,4,2,tzinfo=timezone.utc)  # Shanghai 12:02; end Feb 1 12:02.
    window = commit_trial_start(p,acceptance(root,p),clock=lambda:start)
    return p,window


def test_final_report_counts_gaps_even_when_every_daily_file_exists(trial_layout):
    from pam.config.trial_monitor import write_daily_report,write_final_report
    p,w = _month_profile(trial_layout)
    day = w.starts_at.date()
    while day <= w.expires_at.date():
        write_daily_report(p,[],local_day=day.isoformat())
        day += timedelta(days=1)
    report = json.loads(write_final_report(p,stopped_at=w.expires_at+timedelta(days=10)).path.read_text())
    assert report['status'] == 'OBSERVATION_GAPS'
    assert report['observed_slots'] == 0
    assert report['missing_slots'] == report['expected_slots']
    assert report['expected_slots'] == 31*288+1  # Two partially covered local five-minute slots.
    assert report['window_expires_at'] == w.expires_at.isoformat()
    assert report['days_in_window'] == 32


def test_final_report_rejects_corrupt_or_other_rc_days_and_completes_partial_end(trial_layout):
    from pam.config.trial_monitor import write_daily_report,write_final_report,append_status
    p,w = _month_profile(trial_layout)
    root = p.test_root / 'data/trial-reports'
    first = write_daily_report(p,[],local_day='2026-01-01')
    wrong = json.loads(first.path.read_text()); wrong['rc_manifest_sha256']='0'*64
    write_json(first.path,wrong)
    (root/'2026-01-02.json').write_text('broken')
    for instant in (w.expires_at-timedelta(minutes=1),w.expires_at,w.expires_at+timedelta(minutes=1)):
        append_status(p,dict(schema_version=1,kind='TrialRuntimeStatusV1',scope_sha256=p.scope_sha256,
            rc_manifest_sha256=p.rc_manifest_sha256,sampled_at=instant.isoformat(),status='HEALTHY'))
    final = json.loads(write_final_report(p,stopped_at=w.expires_at+timedelta(days=9)).path.read_text())
    assert final['observed_slots'] == 1
    assert final['invalid_or_missing_days'] >= 2
    last = json.loads((root/'2026-02-01.json').read_text())
    assert last['observed_slots'] == 1
    assert last['expected_slots'] == 145
    assert last['window_expires_at'] == w.expires_at.isoformat()
