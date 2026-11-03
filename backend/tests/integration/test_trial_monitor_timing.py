"""Observation decisions use the final clock and one scheduler row snapshot."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import inspect
import json
import sqlite3
import sys

import pytest

from tests.integration.test_trial_monitor import healthy_monitor
from tests.integration.test_trial_profile import trial_layout, write_json


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)


def collect(profile, clock, system, db, *, system_reader=None, db_reader=None):
    from pam.config.trial_monitor import collect_trial_status
    # Also exercise the pre-fix frozen-now contract, so RED exposes the wrong
    # classification rather than stopping at an unsupported clock keyword.
    timing = {'clock': clock} if 'clock' in inspect.signature(collect_trial_status).parameters else {'now': clock()}
    return collect_trial_status(profile, **timing,
        system_reader=system_reader or (lambda p, **kw: system),
        db_reader=db_reader or (lambda p, **kw: db))


def heartbeat(db, at, *, expires_at=None):
    db['lease'] = (4, at.isoformat(), (expires_at or at + timedelta(seconds=30)).isoformat(), 'worker-1')
    db['heartbeat'] = ('worker-1', 4, at.isoformat(), 'HEALTHY')


def test_monitor_uses_clock_after_slow_system_read(healthy_monitor):
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    def slow_system(p, **kw):
        clock.advance(seconds=60)
        heartbeat(db, clock() - timedelta(seconds=2))
        return system
    result = collect(p, clock, system, db, system_reader=slow_system)
    assert result['lease'] == 'CURRENT'
    assert result['status'] == 'HEALTHY'
    assert result['sampled_at'] == (start + timedelta(seconds=60)).isoformat()
    assert result['authorization_remaining_seconds'] == 86340


def test_monitor_samples_after_database_reader_returns(healthy_monitor):
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    def slow_database(p, **kw):
        clock.advance(seconds=1)
        heartbeat(db, start + timedelta(microseconds=500000))
        return db
    result = collect(p, clock, system, db, db_reader=slow_database)
    assert result['lease'] == 'CURRENT'
    assert result['sampled_at'] == (start + timedelta(seconds=1)).isoformat()


@pytest.mark.parametrize('expiry', ['lease', 'authorization'])
def test_monitor_rejects_expiry_crossed_inside_database_read(healthy_monitor, expiry):
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    if expiry == 'lease':
        heartbeat(db, start, expires_at=start + timedelta(seconds=1))
    else:
        write_json(p.config_root / 'test-lifetime.json', dict(
            starts_at=(start - timedelta(days=1)).isoformat(),
            expires_at=(start + timedelta(seconds=1)).isoformat()))
    def slow_database(p, **kw):
        clock.advance(seconds=1)
        return db
    result = collect(p, clock, system, db, db_reader=slow_database)
    if expiry == 'lease':
        assert result['lease'] == 'STALE'
        assert result['status'] == 'UNKNOWN'
    else:
        assert result['authorization_remaining_seconds'] == 0
        assert 'EXPIRED' in result['reasons']
        assert result['status'] == 'STOP_REQUIRED'


@pytest.mark.parametrize('expiry', [False, True])
def test_monitor_samples_after_bound_receipt_read(healthy_monitor, monkeypatch, expiry):
    from pam.config import trial_monitor as module
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    if expiry:
        write_json(p.config_root / 'test-lifetime.json', dict(
            starts_at=(start - timedelta(days=1)).isoformat(),
            expires_at=(start + timedelta(seconds=16)).isoformat()))
    original = module.private_bytes
    def delayed_receipt(path, **kw):
        value = original(path, **kw)
        if path.name.startswith('trial-backup-'):
            clock.advance(seconds=16)
        return value
    monkeypatch.setattr(module, 'private_bytes', delayed_receipt)
    result = collect(p, clock, system, db)
    assert result['sampled_at'] == (start + timedelta(seconds=16)).isoformat()
    assert result['lease'] == 'STALE'
    assert result['status'] == ('STOP_REQUIRED' if expiry else 'UNKNOWN')
    if expiry:
        assert 'EXPIRED' in result['reasons']


@pytest.mark.parametrize(('age_us', 'lease'), [(0, 'CURRENT'), (15000000, 'CURRENT'),
    (15000001, 'STALE'), (-1, 'STALE')])
def test_monitor_keeps_exact_heartbeat_age_boundaries(healthy_monitor, age_us, lease):
    p, now, system, db = healthy_monitor
    heartbeat(db, now - timedelta(microseconds=age_us), expires_at=now + timedelta(seconds=30))
    result = collect(p, Clock(now), system, db)
    assert result['lease'] == lease
    assert result['status'] == ('HEALTHY' if lease == 'CURRENT' else 'UNKNOWN')


def test_monitor_overdue_uses_final_sample_time(healthy_monitor):
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    db['jobs'] = [(key, enabled, (start - timedelta(seconds=299)).isoformat(), success, day)
        for key, enabled, slot, success, day in db['jobs']]
    def slow_database(p, **kw):
        clock.advance(seconds=2)
        return db
    result = collect(p, clock, system, db, db_reader=slow_database)
    assert all(job['overdue'] is True for job in result['jobs'])
    assert result['status'] == 'UNKNOWN'


@pytest.mark.parametrize('recover', [False, True])
def test_monitor_clock_regression_stays_unknown_after_recovery(healthy_monitor, recover):
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    def backwards_system(p, **kw):
        clock.advance(seconds=-1)
        return system
    def database(p, **kw):
        if recover:
            clock.now = start + timedelta(seconds=1)
        return db
    result = collect(p, clock, system, db, system_reader=backwards_system, db_reader=database)
    assert result['status'] == 'UNKNOWN'
    assert result['lease'] != 'CURRENT'
    assert 'SYSTEM_UNAVAILABLE' in result['reasons']
    assert result['sampled_at'] == clock().isoformat()


def test_monitor_clock_regression_preserves_stop_priority(healthy_monitor):
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    system['storage']['private_bytes'] = 3 * 1024**3
    def backwards_system(p, **kw):
        clock.advance(seconds=-1)
        return system
    result = collect(p, clock, system, db, system_reader=backwards_system)
    assert result['status'] == 'STOP_REQUIRED'
    assert 'SYSTEM_UNAVAILABLE' in result['reasons']
    assert 'BUDGET_EXCEEDED' in result['reasons']


@pytest.mark.parametrize('boundary', ['start', 'database', 'sample'])
def test_monitor_requires_aware_clock_at_each_boundary(healthy_monitor, boundary):
    p, now, system, db = healthy_monitor
    clock = Clock(now.replace(tzinfo=None) if boundary == 'start' else now)
    def system_reader(p, **kw):
        if boundary == 'database':
            clock.now = now.replace(tzinfo=None)
        return system
    def db_reader(p, **kw):
        if boundary == 'sample':
            clock.now = now.replace(tzinfo=None)
        return db
    with pytest.raises(ValueError, match='Aware observation clock required'):
        collect(p, clock, system, db, system_reader=system_reader, db_reader=db_reader)


def test_monitor_crosses_shanghai_midnight_and_report_slot(healthy_monitor):
    from pam.config.trial_monitor import write_daily_report
    p, _, system, db = healthy_monitor
    start = datetime(2026, 10, 29, 15, 59, 59, tzinfo=timezone.utc)
    clock = Clock(start)
    write_json(p.config_root / 'test-lifetime.json', dict(
        starts_at=(start - timedelta(days=1)).isoformat(), expires_at=(start + timedelta(days=1)).isoformat()))
    db['jobs'] = [(key, 1, (start + timedelta(minutes=5)).isoformat(), start.isoformat(), '2026-10-29')
        for key, *_ in db['jobs']]
    def slow_system(p, **kw):
        clock.advance(seconds=2)
        heartbeat(db, clock())
        return system
    def database(p, *, now):
        from pam.config.trial_lifecycle import SHANGHAI
        db['source_opportunities'] = [('SOURCE01', now.astimezone(SHANGHAI).date().isoformat(), 'COMPLETED', 1)]
        return db
    result = collect(p, clock, system, db, system_reader=slow_system, db_reader=database)
    assert result['source_opportunities'][0]['local_date'] == '2026-10-30'
    report = json.loads(write_daily_report(p, [result], local_day='2026-10-30').path.read_text())
    assert report['slots'] == {'0': 'HEALTHY'}
    assert report['missing_slots'] == 287


def test_monitor_main_uses_final_sample_for_daily_and_stop(healthy_monitor, monkeypatch):
    from pam.config import trial_monitor as module
    p, _, _, _ = healthy_monitor
    start = datetime(2026, 10, 29, 15, 59, 59, tzinfo=timezone.utc)
    final = start + timedelta(seconds=2)
    class StartDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return start
    monkeypatch.setattr(module, 'datetime', StartDatetime)
    monkeypatch.setattr(sys, 'argv', ['trial_monitor', '--config-root', str(p.config_root), '--test-root', str(p.test_root)])
    monkeypatch.setattr(module, 'load_trial_profile', lambda *a, **kw: p)
    seen = {}
    def collector(p, **kw):
        seen['clock'] = kw.get('clock')
        return dict(status='STOP_REQUIRED', sampled_at=final.isoformat())
    monkeypatch.setattr(module, 'collect_trial_status', collector)
    monkeypatch.setattr(module, 'append_status', lambda *a: None)
    monkeypatch.setattr(module, 'write_incident', lambda *a: None)
    monkeypatch.setattr(module, 'write_daily_report', lambda p, samples, *, local_day: seen.update(day=local_day))
    monkeypatch.setattr(module, 'request_trial_stop', lambda p, *, reason, observed_at: seen.update(stopped_at=observed_at))
    assert module.main() == 1
    assert seen['day'] == '2026-10-29'
    assert seen['stopped_at'] == final
    assert callable(seen['clock'])


def test_database_lease_pair_survives_atomic_writer_between_reads(healthy_monitor, monkeypatch):
    from pam.config import trial_monitor as module
    p, now, _, _ = healthy_monitor
    p.db_path.parent.mkdir(parents=True)
    original_connect = sqlite3.connect
    with closing(original_connect(p.db_path)) as setup:
        setup.execute('PRAGMA journal_mode=WAL')
        for statement in (
            'CREATE TABLE jobs_schedulerlease (id, generation, heartbeat_at, expires_at, owner)',
            'CREATE TABLE jobs_schedulerheartbeat (lease_id, owner, generation, observed_at, status)',
            'CREATE TABLE jobs_jobdefinition (job_key, enabled, next_slot, last_success_at, last_success_data_date)',
            'CREATE TABLE jobs_jobrun (status)',
            'CREATE TABLE calculation_valuationrun (owner_id, data_generation, valuation_date, valuation_at, input_hash, created_at)',
            'CREATE TABLE history_monthlysnapshot (owner_id, period, coverage_status, captured_at)',
            'CREATE TABLE market_sourcerefreshattempt (source_id, local_date, phase)',
            'CREATE TABLE backup_backuprecord (id, owner_id, status, copy_scope, finished_at, encrypted_sha256, started_at)',
            'CREATE TABLE backup_restoretestrecord (id, owner_id, backup_id, status, finished_at, started_at)',
        ):
            setup.execute(statement)
        setup.execute('INSERT INTO jobs_schedulerlease VALUES (1, 4, ?, ?, ?)',
            (now.isoformat(), (now + timedelta(seconds=30)).isoformat(), 'worker-1'))
        setup.execute('INSERT INTO jobs_schedulerheartbeat VALUES (1, ?, 4, ?, ?)', ('worker-1', now.isoformat(), 'HEALTHY'))
        setup.commit()
    updates = []
    class Cursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def fetchone(self):
            row = self.cursor.fetchone()
            if not updates:
                with closing(original_connect(p.db_path)) as writer:
                    at = (now + timedelta(seconds=1)).isoformat()
                    writer.execute('UPDATE jobs_schedulerlease SET heartbeat_at=?', (at,))
                    writer.execute('UPDATE jobs_schedulerheartbeat SET observed_at=?', (at,))
                    writer.commit()
                updates.append(True)
            return row
    class Connection:
        def __init__(self, *a, **kw):
            self.connection = original_connect(*a, **kw)

        def execute(self, statement, *a):
            cursor = self.connection.execute(statement, *a)
            return Cursor(cursor) if 'FROM jobs_schedulerlease' in statement else cursor

        def __getattr__(self, name):
            return getattr(self.connection, name)
    monkeypatch.setattr(module.sqlite3, 'connect', Connection)
    result = module.read_database(p, now=now)
    assert updates == [True]
    assert result['lease'][1] == result['heartbeat'][2]
    assert result['lease'][0] == result['heartbeat'][1]


@pytest.mark.django_db
@pytest.mark.parametrize('interrupted', [False, True])
def test_database_samples_atomic_scheduler_pair_after_slow_integrity_scan(healthy_monitor, monkeypatch, interrupted):
    from django.db import connection
    from pam.config import trial_monitor as module
    p, start, system, db = healthy_monitor
    clock = Clock(start)
    p.db_path.parent.mkdir(parents=True)
    original_connect = sqlite3.connect
    with closing(original_connect(connection.settings_dict['NAME'])) as source, closing(original_connect(p.db_path)) as target:
        source.backup(target)
        target.execute('PRAGMA journal_mode=WAL')
        target.execute('INSERT INTO jobs_schedulerlease (id, generation, heartbeat_at, expires_at, owner) VALUES (1, 4, ?, ?, ?)',
            (start.isoformat(), (start + timedelta(seconds=30)).isoformat(), 'worker-1'))
        target.execute('INSERT INTO jobs_schedulerheartbeat (lease_id, owner, generation, observed_at, status) VALUES (1, ?, 4, ?, ?)',
            ('worker-1', start.isoformat(), 'HEALTHY'))
        target.commit()
    class SlowIntegrityConnection:
        def __init__(self, *args, **kwargs):
            self.connection = original_connect(*args, **kwargs)

        def execute(self, statement, *args):
            if statement == 'PRAGMA quick_check(1)':
                clock.advance(seconds=20)
                with closing(original_connect(p.db_path)) as writer:
                    at, expiry = clock().isoformat(), (clock() + timedelta(seconds=30)).isoformat()
                    writer.execute('UPDATE jobs_schedulerlease SET heartbeat_at=?, expires_at=?', (at, expiry))
                    writer.execute('UPDATE jobs_schedulerheartbeat SET observed_at=?', (at,))
                    writer.commit()
                if interrupted:
                    self.connection.set_progress_handler(lambda: 1, 1)
            return self.connection.execute(statement, *args)

        def __getattr__(self, name):
            return getattr(self.connection, name)
    monkeypatch.setattr(module.sqlite3, 'connect', SlowIntegrityConnection)
    result = module.read_database(p, now=start)
    assert result['lease'][1] == result['heartbeat'][2] == clock().isoformat()
    assert result['lease'][0] == result['heartbeat'][1] == 4
    assert result['integrity'] is (None if interrupted else True)
    # Use the actual pair in the full classifier while retaining the injected
    # non-scheduler metadata. Injection-only timing tests never open this DB.
    db.update({key: result[key] for key in ('lease', 'heartbeat', 'integrity', 'integrity_reason')})
    status = collect(p, clock, system, db)
    assert status['lease'] == 'CURRENT'
    assert status['status'] == ('UNKNOWN' if interrupted else 'HEALTHY')
