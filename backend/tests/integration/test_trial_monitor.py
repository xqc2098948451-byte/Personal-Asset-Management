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


@pytest.mark.parametrize('integrity,expected,state', [(None, 'INCOMPLETE', 'UNKNOWN'),
    (False, 'FAILED', 'STOP_REQUIRED')])
def test_integrity_result_is_separate_from_available_metadata(healthy_monitor, integrity, expected, state):
    from pam.config.trial_monitor import collect_trial_status, append_status
    profile, now, system, db = healthy_monitor
    db['integrity'] = integrity
    db['integrity_reason'] = 'INTEGRITY_CHECK_INCOMPLETE' if integrity is None else None
    status = collect_trial_status(profile, now=now,
        system_reader=lambda *a, **kw: system, db_reader=lambda *a, **kw: db)
    assert status['database'] == 'OK'
    assert status['database_integrity'] == expected
    assert status['status'] == state
    assert status['lease'] == 'CURRENT' and len(status['jobs']) == len(profile.jobs)
    assert ('INTEGRITY_FAILED' in status['reasons']) is (integrity is False)
    append_status(profile, status)
    saved = json.loads((profile.test_root / 'data/trial-reports/latest.json').read_text())
    assert saved['database_integrity'] == expected
    if integrity is None:
        assert saved['database_integrity_reason'] == 'INTEGRITY_CHECK_INCOMPLETE'


def test_unauthorized_job_isolated_from_web(healthy_monitor):
    from pam.config.trial_monitor import collect_trial_status

    profile, now, system, db = healthy_monitor
    db['jobs'].append(('unapproved-job', True, None, None, None))
    status = collect_trial_status(profile, now=now,
        system_reader=lambda *a, **kw: system, db_reader=lambda *a, **kw: db)
    assert 'UNAUTHORIZED_JOB' in status['reasons']
    assert status['status'] == 'DEGRADED'


@pytest.mark.django_db
@pytest.mark.parametrize('interrupted_statement', ['PRAGMA quick_check(1)', 'PRAGMA foreign_key_check'])
def test_integrity_interruption_keeps_readonly_database_metadata(trial_layout, monkeypatch, interrupted_statement):
    from django.db import connection
    from pam.config import trial_monitor as module
    from pam.config.trial_profile import load_trial_profile
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    profile.db_path.parent.mkdir(parents=True)
    original_connect = sqlite3.connect
    with closing(original_connect(connection.settings_dict['NAME'])) as source, closing(original_connect(profile.db_path)) as target:
        source.backup(target)
    before = profile.db_path.read_bytes()
    class BoundedConnection:
        def __init__(self, *args, **kwargs):
            self.connection = original_connect(*args, **kwargs)

        def execute(self, statement, *args):
            if statement == interrupted_statement:
                # A real SQLite VM interruption, deterministically at the
                # expensive integrity boundary rather than a wall-clock sleep.
                self.connection.set_progress_handler(lambda: 1, 1)
            return self.connection.execute(statement, *args)

        def __getattr__(self, name):
            return getattr(self.connection, name)
    monkeypatch.setattr(module.sqlite3, 'connect', BoundedConnection)
    result = module.read_database(profile, now=datetime.now(timezone.utc))
    assert result['integrity'] is None
    assert result['integrity_reason'] == 'INTEGRITY_CHECK_INCOMPLETE'
    assert result['failed_runs'] == 0 and result['valuation'] is None
    assert result['source_opportunities'] == []
    assert profile.db_path.read_bytes() == before


@pytest.mark.django_db
@pytest.mark.parametrize('scan_raises', [False, True])
def test_integrity_corruption_is_not_reported_as_an_incomplete_scan(trial_layout, monkeypatch, scan_raises):
    from django.db import connection
    from pam.config import trial_monitor as module
    from pam.config.trial_monitor import read_database
    from pam.config.trial_profile import load_trial_profile
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    profile.db_path.parent.mkdir(parents=True)
    with closing(sqlite3.connect(connection.settings_dict['NAME'])) as source, closing(sqlite3.connect(profile.db_path)) as target:
        source.backup(target)
        target.execute('CREATE TABLE integrity_probe (value TEXT)')
        target.execute("INSERT INTO integrity_probe VALUES ('probe')")
        page = target.execute("SELECT rootpage FROM sqlite_master WHERE name='integrity_probe'").fetchone()[0]
        page_size = target.execute('PRAGMA page_size').fetchone()[0]
        target.commit()
    # Corrupt an unrelated table's b-tree page. Selected operational metadata
    # remains readable, while quick_check must detect the actual damaged page.
    with profile.db_path.open('r+b') as damaged:
        damaged.seek((page - 1) * page_size)
        damaged.write(b'\x00')
    if scan_raises:
        original_connect = sqlite3.connect
        class CorruptScanConnection:
            def __init__(self, *args, **kwargs):
                self.connection = original_connect(*args, **kwargs)

            def execute(self, statement, *args):
                # Some corrupt page layouts return diagnostics, others raise
                # SQLITE_CORRUPT. Exercise a real error from the damaged page.
                if statement == 'PRAGMA quick_check(1)':
                    statement = 'SELECT * FROM integrity_probe'
                return self.connection.execute(statement, *args)

            def __getattr__(self, name):
                return getattr(self.connection, name)
        monkeypatch.setattr(module.sqlite3, 'connect', CorruptScanConnection)
    result = read_database(profile, now=datetime.now(timezone.utc))
    assert result['failed_runs'] == 0
    assert result['integrity'] is False


@pytest.mark.django_db
@pytest.mark.parametrize('scan_elapsed,expected', [(5, True), (11, None)])
def test_integrity_scan_has_a_separate_bounded_low_cpu_budget(trial_layout, monkeypatch, scan_elapsed, expected):
    from django.db import connection
    from pam.config import trial_monitor as module
    from pam.config.trial_profile import load_trial_profile
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    profile.db_path.parent.mkdir(parents=True)
    original_connect = sqlite3.connect
    with closing(original_connect(connection.settings_dict['NAME'])) as source, closing(original_connect(profile.db_path)) as target:
        source.backup(target)
    elapsed = [0]
    monkeypatch.setattr(module.time, 'monotonic', lambda: elapsed[0])
    class TimedScanConnection:
        def __init__(self, *args, **kwargs):
            self.connection = original_connect(*args, **kwargs)

        def set_progress_handler(self, callback, instructions):
            self.connection.set_progress_handler(callback, 1)

        def execute(self, statement, *args):
            if statement == 'PRAGMA quick_check(1)':
                elapsed[0] = scan_elapsed
            return self.connection.execute(statement, *args)

        def __getattr__(self, name):
            return getattr(self.connection, name)
    monkeypatch.setattr(module.sqlite3, 'connect', TimedScanConnection)
    result = module.read_database(profile, now=datetime.now(timezone.utc))
    assert result['integrity'] is expected
    assert result['failed_runs'] == 0
    if expected is None:
        assert result['integrity_reason'] == 'INTEGRITY_CHECK_INCOMPLETE'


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
