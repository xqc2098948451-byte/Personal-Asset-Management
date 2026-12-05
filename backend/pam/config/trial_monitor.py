"""Bounded infrastructure observation; no source adapters, ORM or notifications."""
import argparse
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import subprocess
import time
from urllib.parse import quote, urlsplit
from uuid import UUID, uuid4

from .trial_lifecycle import SHANGHAI, atomic_private_json
from .trial_profile import load_trial_profile, private_bytes, strict_json
from .storage_guard import (SCHEDULER_HOLD, SCHEDULER_UNITS, STORAGE_HOLD, STORAGE_WRITERS, apply_protection,
                            log_protection, measure_capacity, storage_action)
from .trial_resource_policy import business_limits, quota_matches

UNITS = ('pam-web.service', 'pam-caddy.service', 'pam-scheduler.service',
    'pam-storage-guard.timer', 'pam-trial-monitor.timer', 'pam-test-expiry.timer')
POSTGRESQL_UNIT = 'pam-postgresql.service'
STATES = frozenset(('HEALTHY', 'UNKNOWN', 'DEGRADED', 'STOP_REQUIRED'))
METADATA_TIMEOUT_SECONDS = 1
INTEGRITY_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class ReportReceipt:
    path: Path
    sha256: str


def _date(value):
    if type(value) in (date, datetime):
        return value.isoformat()
    if type(value) is not str:
        return None
    try:
        return datetime.fromisoformat(value).isoformat() if 'T' in value or ' ' in value else date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _count(value):
    return value if type(value) is int and 0 <= value <= 2**63 - 1 else None


def _identity(value):
    return (value if isinstance(value, UUID) else UUID(value)).hex


def _restore_pair(row):
    return _identity(row[0]), _identity(row[1]), row[2]


def _database_metadata(connection, profile, now, placeholder):
    from pam.market.gold_scope import enabled as gold_enabled

    def query(sql, *parameters):
        return connection.execute(sql.replace('?', placeholder), parameters)

    return dict(
        jobs=query('SELECT job_key, enabled, next_slot, last_success_at, last_success_data_date FROM jobs_jobdefinition ORDER BY job_key LIMIT ?', 16 if gold_enabled() else 13).fetchall(),
        failed_runs=query("SELECT COUNT(*) FROM jobs_jobrun WHERE status='FAILED'").fetchone()[0],
        valuation=query('SELECT data_generation, valuation_date, valuation_at, input_hash FROM calculation_valuationrun WHERE owner_id=? ORDER BY created_at DESC LIMIT 1', profile.synthetic_owner_id).fetchone(),
        snapshots=query('SELECT period, coverage_status, captured_at FROM history_monthlysnapshot WHERE owner_id=? ORDER BY captured_at DESC LIMIT 2', profile.synthetic_owner_id).fetchall(),
        source_opportunities=query('SELECT source_id, local_date, phase, COUNT(*) FROM market_sourcerefreshattempt WHERE local_date=? GROUP BY source_id, local_date, phase LIMIT 100', now.astimezone(SHANGHAI).date()).fetchall(),
        backup_records=query('SELECT status, copy_scope, finished_at, encrypted_sha256 FROM backup_backuprecord WHERE owner_id=? ORDER BY started_at DESC LIMIT 3', profile.synthetic_owner_id).fetchall(),
        restore=query('SELECT status, finished_at FROM backup_restoretestrecord WHERE owner_id=? ORDER BY started_at DESC LIMIT 1', profile.synthetic_owner_id).fetchone(),
        backup_ids=query("SELECT id, encrypted_sha256 FROM backup_backuprecord WHERE owner_id=? AND status='READY' AND copy_scope='LOCAL_ONLY' ORDER BY started_at DESC LIMIT 3", profile.synthetic_owner_id).fetchall(),
        restore_pairs=query('SELECT id, backup_id, status FROM backup_restoretestrecord WHERE owner_id=? ORDER BY started_at DESC LIMIT 3', profile.synthetic_owner_id).fetchall(),
    )


def _postgresql_integrity_failure(error, *, catalog_started=True):
    code = getattr(error, 'sqlstate', None)
    if code in ('XX001', 'XX002') or (catalog_started and (isinstance(error, ValueError)
            or code in ('42883', '42P01', '42703'))):
        return False, None
    if code in ('57014', '55P03', '25P03'):
        return None, 'INTEGRITY_CHECK_INCOMPLETE'
    return None, 'INTEGRITY_CHECK_UNAVAILABLE'


class _PostgreSQLCatalog:
    vendor = 'postgresql'
    in_atomic_block = False

    def __init__(self, connection):
        self.cursor = connection.cursor


def _verify_postgresql_integrity(connection):
    from pam.core.postgresql_guards import verify_postgresql_guards
    from pam.market.postgresql import validate_durable_connection, verify_market_capability_function

    catalog = _PostgreSQLCatalog(connection)
    validate_durable_connection(catalog)
    verify_market_capability_function(catalog)
    verify_postgresql_guards(catalog)
    row = connection.execute('''
        SELECT NOT EXISTS (SELECT 1 FROM pg_catalog.pg_constraint c
                           JOIN pg_catalog.pg_namespace n ON n.oid=c.connamespace
                           WHERE n.nspname='public' AND NOT c.convalidated),
               NOT EXISTS (SELECT 1 FROM pg_catalog.pg_trigger t
                           JOIN pg_catalog.pg_class c ON c.oid=t.tgrelid
                           JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                           WHERE n.nspname='public' AND t.tgisinternal AND t.tgenabled<>'O'),
               NOT EXISTS (SELECT 1 FROM pg_catalog.pg_tablespace WHERE spcname NOT IN ('pg_default', 'pg_global'))
    ''').fetchone()
    if row != (True, True, True):
        raise ValueError('PostgreSQL constraints, FK triggers or tablespaces differ.')


def _read_postgresql_database(profile, *, now):
    from psycopg import Error
    from .postgresql_production import local_socket_selected, read_production_postgresql
    from pam.core.postgresql_diagnostics import Diagnostic

    log = Diagnostic('observation', 'trial_monitor')
    use_socket = local_socket_selected()
    try:
        with log.stage('metadata'), read_production_postgresql(
                profile.config_root, timeout_seconds=METADATA_TIMEOUT_SECONDS, local_socket=use_socket) as connection:
            metadata = _database_metadata(connection, profile, now, '%s')
    except Error:
        raise ValueError('PostgreSQL monitor metadata unavailable.') from None
    integrity, reason = True, None
    catalog_started = False
    try:
        with log.stage('wal_and_catalog'), read_production_postgresql(
                profile.config_root, timeout_seconds=INTEGRITY_TIMEOUT_SECONDS, local_socket=use_socket) as connection:
            catalog_started = True
            _verify_postgresql_integrity(connection)
    except (Error, ValueError) as error:
        integrity, reason = _postgresql_integrity_failure(error, catalog_started=catalog_started)
    # Sample the scheduler after catalog checks so a long scan cannot age it.
    try:
        pair = read_scheduler_pair(profile, now=now)
    except ValueError:
        pair = dict(lease=None, heartbeat=None)
    return dict(integrity=integrity, integrity_reason=reason, **pair, **metadata)


@contextmanager
def _open_sqlite_metadata(profile, deadline_exceeded):
    uri = 'file:' + quote(profile.db_path.as_posix(), safe='/:') + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=METADATA_TIMEOUT_SECONDS)) as connection:
        connection.execute('PRAGMA query_only=ON')
        connection.set_progress_handler(deadline_exceeded, 1000)
        yield connection


def read_database(profile, *, now):
    """Read selected metadata; a separate bounded integrity scan cannot erase it."""
    from .postgresql_production import production_postgresql_selected

    if production_postgresql_selected(profile.config_root):
        return _read_postgresql_database(profile, now=now)
    deadline = time.monotonic() + METADATA_TIMEOUT_SECONDS

    def deadline_exceeded():
        return int(time.monotonic() > deadline)

    with _open_sqlite_metadata(profile, deadline_exceeded) as connection:
        metadata = _database_metadata(connection, profile, now, '?')
        # Expensive scans receive their own bounded budget after the metadata.
        # In particular, low CPU quota can interrupt a healthy database scan.
        deadline = time.monotonic() + INTEGRITY_TIMEOUT_SECONDS
        integrity, integrity_reason = None, None
        try:
            integrity = connection.execute('PRAGMA quick_check(1)').fetchone()[0] == 'ok'
            if integrity:
                integrity = connection.execute('PRAGMA foreign_key_check').fetchone() is None
        except sqlite3.DatabaseError as exc:
            code = getattr(exc, 'sqlite_errorcode', None)
            integrity = False if code in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB) else None
            integrity_reason = (None if integrity is False else 'INTEGRITY_CHECK_INCOMPLETE'
                if code in (sqlite3.SQLITE_INTERRUPT, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
                else 'INTEGRITY_CHECK_UNAVAILABLE')
        # Scheduler evidence must be observed after the expensive scan. Keep
        # the original metadata budget and a single atomic join for the pair;
        # an interrupted integrity VM must not interrupt this new observation.
        deadline = time.monotonic() + METADATA_TIMEOUT_SECONDS
        connection.set_progress_handler(deadline_exceeded, 1000)
        scheduler = _scheduler_pair(connection)
    return dict(integrity=integrity, integrity_reason=integrity_reason, **scheduler, **metadata)


_DEFAULT_DATABASE_READER = read_database


def _scheduler_pair(connection):
    pair = connection.execute('SELECT l.generation, l.heartbeat_at, l.expires_at, l.owner, '
        'h.lease_id, h.owner, h.generation, h.observed_at, h.status '
        'FROM jobs_schedulerlease AS l LEFT JOIN jobs_schedulerheartbeat AS h ON h.lease_id=l.id WHERE l.id=1').fetchone()
    return dict(lease=pair[:4] if pair else None,
        heartbeat=pair[5:] if pair and pair[4] is not None else None)


def read_scheduler_pair(profile, *, now):
    """One fresh, read-only atomic pair; no integrity, file hashes or profile reload."""
    from .postgresql_production import local_socket_selected, production_postgresql_selected, read_production_postgresql

    if production_postgresql_selected(profile.config_root):
        from psycopg import Error
        try:
            with read_production_postgresql(profile.config_root, timeout_seconds=METADATA_TIMEOUT_SECONDS,
                                            local_socket=local_socket_selected()) as connection:
                return _scheduler_pair(connection)
        except Error:
            raise ValueError('PostgreSQL scheduler evidence unavailable.') from None
    deadline = time.monotonic() + METADATA_TIMEOUT_SECONDS
    with _open_sqlite_metadata(profile, lambda: int(time.monotonic() > deadline)) as connection:
        return _scheduler_pair(connection)


def _tls_alive(profile):
    host = urlsplit(profile.https_origin).hostname
    context = ssl.create_default_context()
    with socket.create_connection(('127.0.0.1', 443), timeout=2) as tcp:
        with context.wrap_socket(tcp, server_hostname=host) as tls:
            certificate = tls.getpeercert()
            tls.sendall(('GET /alive/ HTTP/1.1\r\nHost: ' + host + '\r\nConnection: close\r\n\r\n').encode('ascii'))
            chunks = bytearray()
            while len(chunks) < 4096:
                chunk = tls.recv(4096 - len(chunks))
                if not chunk:
                    break
                chunks.extend(chunk)
    alive = bytes(chunks).startswith(b'HTTP/1.1 200') and b'{"status":"alive"}' in chunks
    expiry = datetime.fromtimestamp(ssl.cert_time_to_seconds(certificate['notAfter']), timezone.utc).isoformat()
    return dict(alive=alive, not_after=expiry)


def read_system(profile, *, now):
    units = {}
    for unit in _units(profile):
        result = subprocess.run(['systemctl', '--user', 'show', unit, '--property=LoadState,ActiveState,Result,NRestarts,OOMPolicy'],
            capture_output=True, text=True, check=True, timeout=2)
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        units[unit] = dict(active=fields.get('LoadState') == 'loaded' and fields.get('ActiveState') == 'active',
            failed=fields.get('Result') not in (None, '', 'success'), restarts=int(fields.get('NRestarts', '0')))
    try:
        storage = measure_capacity(profile.test_root)
    except (OSError, ValueError):
        from shutil import disk_usage

        storage = {}
        try:
            storage['free_bytes'] = disk_usage(profile.test_root).free
        except OSError:
            pass
    result = subprocess.run(['systemctl', '--user', 'show', 'pam-trial.slice', '--property=MemoryCurrent,MemoryPeak,CPUUsageNSec,MemoryMax,CPUQuotaPerSecUSec'],
        capture_output=True, text=True, check=True, timeout=2)
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    resource = {key: int(fields[key]) if fields.get(key, '').isdigit() else None for key in ('MemoryCurrent', 'MemoryPeak', 'CPUUsageNSec', 'MemoryMax')}
    resource['quota_verified'] = quota_matches(fields.get('CPUQuotaPerSecUSec'), business_limits(profile)['cpu_percent'])
    try:
        tls = _tls_alive(profile)
    except (OSError, ValueError, KeyError):
        tls = {}
    return dict(units=units, storage=storage, resources=resource, tls=tls)


def utc_now():
    return datetime.now(timezone.utc)


def _units(profile):
    from pam.market.intraday_reference_scope import enabled as intraday_enabled
    return (UNITS + (('pam-trial-backup-check.timer',) if getattr(profile, 'schema_version', 1) == 2 else ())
        + (('pam-intraday-reference.timer',) if intraday_enabled() else ())
        + ((POSTGRESQL_UNIT,) if os.environ.get('PAM_DATABASE_BACKEND') == 'postgresql' else ()))


def collect_trial_status(profile, *, now=None, clock=utc_now, system_reader=read_system, db_reader=read_database, lease_reader=None):
    # Explicit now remains a fixed-clock compatibility contract for callers.
    # The runtime entry point passes the clock itself through slow observations.
    if now is not None:
        clock = lambda: now
    observed = []
    clock_untrusted = False
    def observe():
        nonlocal clock_untrusted
        instant = clock()
        if instant.utcoffset() is None:
            raise ValueError('Aware observation clock required.')
        instant = instant.astimezone(timezone.utc)
        if observed and instant < observed[-1]:
            clock_untrusted = True
        observed.append(instant)
        return instant
    started_at = observe()
    status = dict(schema_version=1, kind='TrialRuntimeStatusV1', sampled_at=started_at.isoformat(),
        scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        status='UNKNOWN', database='UNKNOWN', notification='NOT_CONFIGURED', backup='UNKNOWN',
        database_integrity='INCOMPLETE', database_integrity_reason=None,
        units={unit: dict(active=None, failed=None, restarts=None) for unit in _units(profile)},
        jobs=[], lease='UNKNOWN', tls_alive='UNKNOWN', tls_not_after=None,
        storage=dict(code_bytes=None, private_bytes=None, free_bytes=None),
        resources=dict(MemoryCurrent=None, MemoryPeak=None, CPUUsageNSec=None, MemoryMax=None, quota_verified=False),
        failed_runs=None, authorization_remaining_seconds=None, starts_at=None, expires_at=None,
        source_calendar='UNKNOWN', source_dates=[], source_opportunities=[], valuation=None, snapshots=[],
        snapshot_eligibility='UNKNOWN', backup_records=[], restore=None, reasons=[])
    if os.environ.get('PAM_DATABASE_BACKEND') == 'postgresql':
        from .trial_resource_policy import install_postgresql_storage_policy

        install_postgresql_storage_policy(profile.config_root)
        status['database_backend'] = 'postgresql'
    try:
        system = system_reader(profile, now=started_at)
        for unit in _units(profile):
            raw = system.get('units', {}).get(unit, {})
            status['units'][unit] = dict(active=raw.get('active') if type(raw.get('active')) is bool else None,
                failed=raw.get('failed') if type(raw.get('failed')) is bool else None, restarts=_count(raw.get('restarts')))
        status['storage'] = {key: _count(system.get('storage', {}).get(key)) for key in ('code_bytes', 'private_bytes', 'free_bytes')}
        if any(value is None for value in status['storage'].values()):
            status['reasons'].append('SYSTEM_UNAVAILABLE')
        status['resources'] = {key: _count(system.get('resources', {}).get(key)) for key in ('MemoryCurrent', 'MemoryPeak', 'CPUUsageNSec', 'MemoryMax')}
        status['resources']['quota_verified'] = system.get('resources', {}).get('quota_verified') is True
        tls = system.get('tls', {})
        status['tls_alive'] = 'ALIVE' if tls.get('alive') is True else 'UNKNOWN'
        status['tls_not_after'] = _date(tls.get('not_after'))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        status['reasons'].append('SYSTEM_UNAVAILABLE')
    if storage_action(status['storage'], profile=profile) == 'STOP_SITE':
        status.update(status='STOP_REQUIRED', sampled_at=observe().isoformat())
        status['reasons'].append('BUDGET_EXCEEDED')
        return status
    db = {}
    job_instants = []
    db_requested_at = observe()
    try:
        db = db_reader(profile, now=db_requested_at)
        status['database'] = 'OK'
        integrity = db.get('integrity')
        status['database_integrity'] = 'PASSED' if integrity is True else 'FAILED' if integrity is False else 'INCOMPLETE'
        status['database_integrity_reason'] = (db.get('integrity_reason') if db.get('integrity_reason')
            in ('INTEGRITY_CHECK_INCOMPLETE', 'INTEGRITY_CHECK_UNAVAILABLE') else None)
        if status.get('database_backend') == 'postgresql':
            status['database_integrity_basis'] = 'POSTGRESQL_WAL_AND_CATALOG'
        if integrity is None:
            status['reasons'].append(status['database_integrity_reason'] or 'INTEGRITY_CHECK_INCOMPLETE')
        status['failed_runs'] = _count(db.get('failed_runs'))
        from pam.market.fund_product_summary_scope import effective_jobs
        from pam.jobs import collection_scope
        if collection_scope.enabled(profile):
            expected_keys={row['job_key']for row in collection_scope.expected_rows()if row['enabled']}
        else:expected_keys = {job['key'] for job in effective_jobs(profile)}
        for job in db.get('jobs', []):
            if job[0] not in expected_keys:
                if job[1] and 'UNAUTHORIZED_JOB' not in status['reasons']:
                    status['reasons'].append('UNAUTHORIZED_JOB')
                continue
            status['jobs'].append(dict(key=job[0], enabled=bool(job[1]), next_slot=_date(job[2]),
                last_success_at=_date(job[3]), last_success_data_date=_date(job[4]), overdue=None))
            next_slot = datetime.fromisoformat(_date(job[2])) if job[2] else None
            if next_slot is not None:
                if next_slot.utcoffset() is None:
                    next_slot = next_slot.replace(tzinfo=timezone.utc)
                job_instants.append((status['jobs'][-1], next_slot))
            if job[0] in ('fund-nav-refresh', 'bond-contract-refresh', 'bond-quote-refresh'):
                status['source_dates'].append(dict(job=job[0], accepted_date=_date(job[4])))
        valuation = db.get('valuation')
        if valuation:
            status['valuation'] = dict(generation=_count(valuation[0]), valuation_date=_date(valuation[1]),
                valuation_at=_date(valuation[2]), input_hash=_hash(valuation[3]))
        for source, day, phase, count in db.get('source_opportunities', []):
            if re.fullmatch(r'SOURCE(?:01|05|06)(?:[-_][A-Za-z0-9_-]{1,40})?', source) and phase in ('RESERVED', 'CLAIMED', 'COMPLETED', 'ABANDONED'):
                status['source_opportunities'].append(dict(source=source, local_date=_date(day), phase=phase, count=_count(count)))
        for period, coverage, captured in db.get('snapshots', []):
            if re.fullmatch(r'\d{4}-\d{2}', period) and coverage in ('COMPLETE', 'INCOMPLETE'):
                status['snapshots'].append(dict(period=period, coverage=coverage, captured_at=_date(captured)))
        status['snapshot_eligibility'] = 'DISABLED_BY_PROFILE' if not any(job['key'] == 'monthly-snapshot' for job in profile.jobs) else 'UNKNOWN'
        for state, scope, finished, encrypted in db.get('backup_records', []):
            if state in ('READY', 'RUNNING', 'FAILED') and scope == 'LOCAL_ONLY':
                status['backup_records'].append(dict(status=state, scope=scope, finished_at=_date(finished), encrypted_sha256=_hash(encrypted)))
        restore = db.get('restore')
        if restore and restore[0] in ('RUNNING', 'PASS', 'FAILED'):
            status['restore'] = dict(status=restore[0], finished_at=_date(restore[1]))
    except (OSError, ValueError, TypeError, IndexError, sqlite3.DatabaseError):
        status['database'] = 'UNKNOWN'
        status['reasons'].append('DATABASE_UNAVAILABLE')
    observe()
    lifetime = None
    try:
        record = strict_json(private_bytes(profile.config_root / 'test-lifetime.json'))
        end = datetime.fromisoformat(record['expires_at'])
        start = datetime.fromisoformat(record['starts_at'])
        if start.utcoffset() is None or end.utcoffset() is None:
            raise ValueError('Aware lifetime clock required.')
        status['starts_at'], status['expires_at'] = start.isoformat(), end.isoformat()
        lifetime = start, end
    except (OSError, ValueError, KeyError, TypeError):
        status['reasons'].append('LIFETIME_UNKNOWN')
    for backup_id, encrypted_hash in (db.get('backup_ids', [])[:3] if 'database_backend' not in status else []):
        try:
            identity = _identity(backup_id)
            receipt = strict_json(private_bytes(Path(profile.monitor['report_root']) / ('trial-backup-' + identity + '.json')))
            restore_pair = (UUID(receipt['restore_id']).hex, identity, 'PASS')
            if (receipt.get('kind') == 'PAMTrialBackupCheck' and receipt.get('scope_sha256') == profile.scope_sha256
                and receipt.get('rc_manifest_sha256') == profile.rc_manifest_sha256 and receipt.get('status') == 'PASS_LOCAL_RESTORE'
                and receipt.get('copy_scope') == 'LOCAL_ONLY' and receipt.get('restore_status') == 'PASS'
                and UUID(receipt['backup_id']).hex == identity and receipt.get('encrypted_sha256') == encrypted_hash
                and _hash(receipt.get('business_sha256_before')) and receipt['business_sha256_before'] == receipt.get('business_sha256_after')
                and receipt.get('integrity') == dict(foreign_keys=True, sqlite=True, sanitize=True)
                and restore_pair in map(_restore_pair, db.get('restore_pairs', []))):
                status['backup'] = 'LOCAL_ONLY'
        except (OSError, ValueError, TypeError, KeyError):
            continue
    # Receipt and configuration reads can also cross freshness or expiry limits.
    sampled_at = observe()
    status['sampled_at'] = sampled_at.isoformat()
    # Slow optional backup checks must not delay an already proven hard failure.
    hard_failure = (status['database_integrity'] == 'FAILED' or storage_action(status['storage'], profile=profile) == 'STOP_SITE'
                    or (lifetime is not None and any(not lifetime[0] <= instant < lifetime[1] for instant in observed)))
    if getattr(profile, 'schema_version', 1) == 2 and not hard_failure:
        from .trial_backup_status import read_backup_status
        status['backup_details'] = read_backup_status(profile, now=sampled_at)
        status['backup'] = 'LOCAL_ONLY' if (status['backup_details']['daily_status'] == 'CURRENT'
            and status['backup_details']['restore_status'] == 'VERIFIED') else 'UNKNOWN'
        # Backup reads can cross a strict heartbeat/expiry boundary as well.
        sampled_at = observe()
        status['sampled_at'] = sampled_at.isoformat()
    # V2 backup verification hashes retained ciphertext and can outlive a
    # heartbeat. Sample only the pair again after all slow I/O, then classify
    # it against the actual clock. Injected metadata readers remain isolated
    # unless their caller explicitly supplies a terminal lease reader.
    scheduler = db
    if lease_reader is None and db_reader is _DEFAULT_DATABASE_READER:
        lease_reader = read_scheduler_pair
    if lease_reader is not None and not hard_failure:
        try:
            scheduler = lease_reader(profile, now=sampled_at)
        except (OSError, ValueError, TypeError, IndexError, sqlite3.DatabaseError):
            scheduler = {}
            status['reasons'].append('SCHEDULER_EVIDENCE_UNAVAILABLE')
        sampled_at = observe()
        status['sampled_at'] = sampled_at.isoformat()
    if clock_untrusted and 'SYSTEM_UNAVAILABLE' not in status['reasons']:
        status['reasons'].append('SYSTEM_UNAVAILABLE')
    try:
        lease, heartbeat = scheduler.get('lease'), scheduler.get('heartbeat')
        if lease and heartbeat and not clock_untrusted:
            status['lease'] = 'STALE'
            def instant(value):
                parsed = datetime.fromisoformat(_date(value))
                return parsed.replace(tzinfo=timezone.utc) if parsed.utcoffset() is None else parsed
            lease_at, expires_at, heartbeat_at = instant(lease[1]), instant(lease[2]), instant(heartbeat[2])
            if (_count(lease[0]) is not None and lease[0] > 0 and type(lease[3]) is str and lease[3]
                and heartbeat[0] == lease[3] and heartbeat[1] == lease[0] and heartbeat[3] == 'HEALTHY'
                and expires_at > sampled_at and timedelta(0) <= sampled_at - lease_at <= timedelta(seconds=15)
                and timedelta(0) <= sampled_at - heartbeat_at <= timedelta(seconds=15) and lease_at == heartbeat_at):
                status['lease'] = 'CURRENT'
    except (ValueError, TypeError, IndexError):
        status['lease'] = 'UNKNOWN'
        if 'SCHEDULER_EVIDENCE_UNAVAILABLE' not in status['reasons']:
            status['reasons'].append('SCHEDULER_EVIDENCE_UNAVAILABLE')
    for job, next_slot in job_instants:
        job['overdue'] = sampled_at > next_slot + timedelta(seconds=300)
    if lifetime is not None:
        start, end = lifetime
        status['authorization_remaining_seconds'] = max(0, int((end - sampled_at).total_seconds()))
        # A detected rollback must not erase an already observed expiry.
        if any(instant < start or instant >= end for instant in observed):
            status['reasons'].append('EXPIRED')
    storage = status['storage']
    capacity_action = storage_action(storage, profile=profile)
    if capacity_action != 'OBSERVE':
        status['reasons'].append('BUDGET_EXCEEDED')
    if status['database_integrity'] == 'FAILED':
        status['reasons'].append('INTEGRITY_FAILED')
    if capacity_action == 'STOP_SITE' or any(reason in status['reasons'] for reason in ('EXPIRED', 'INTEGRITY_FAILED')):
        status['status'] = 'STOP_REQUIRED'
    elif capacity_action == 'PAUSE_STORAGE_WRITERS' or 'UNAUTHORIZED_JOB' in status['reasons']:
        status['status'] = 'DEGRADED'
    elif (status['database'] == 'OK' and status['database_integrity'] == 'PASSED'
        and status['lease'] == 'CURRENT' and status['backup'] == 'LOCAL_ONLY'
        and status['tls_alive'] == 'ALIVE' and status['tls_not_after'] and status['authorization_remaining_seconds']
        and len(status['jobs']) == len(expected_keys) and all(item['enabled'] and item['last_success_at'] and item['overdue'] is False for item in status['jobs'])
        and all(u['active'] is True and u['failed'] is False and u['restarts'] is not None for u in status['units'].values())
        and len(status['units']) == len(_units(profile)) and storage and all(v is not None for v in storage.values())
        and status['resources'].get('MemoryMax') == business_limits(profile)['memory_mib'] * 1024**2
        and status['resources'].get('quota_verified') is True):
        status['status'] = 'HEALTHY'
    return status


def _report_root(profile):
    root = Path(profile.monitor['report_root'])
    if any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError('Report symlink rejected.')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def _sample_summary(status):
    # Only typed classes, dates, and hashes leave the collector. No raw dict copy.
    return dict(sampled_at=_date(status.get('sampled_at')), status=status.get('status') if status.get('status') in STATES else 'UNKNOWN')


def _hash(value):
    return value if type(value) is str and re.fullmatch('[0-9a-f]{64}', value) else None


def _public_status(status):
    """Drop arbitrary caller fields recursively, including exception text."""
    from pam.jobs.collection_schedule import JOB_LANES

    job_keys = {*JOB_LANES, 'bond-contract-refresh', 'monthly-snapshot'}
    allowed = {
        'schema_version', 'kind', 'sampled_at', 'scope_sha256', 'rc_manifest_sha256', 'status', 'database',
        'database_backend', 'database_integrity', 'database_integrity_reason', 'database_integrity_basis',
        'notification', 'backup', 'units', 'jobs', 'lease', 'tls_alive', 'tls_not_after', 'storage', 'resources',
        'failed_runs', 'authorization_remaining_seconds', 'starts_at', 'expires_at', 'source_calendar', 'source_dates', 'reasons',
        'source_opportunities', 'valuation', 'snapshots', 'snapshot_eligibility', 'backup_records', 'restore',
        'active', 'failed', 'restarts', 'key', 'enabled', 'next_slot', 'last_success_at', 'last_success_data_date',
        'overdue', 'code_bytes', 'private_bytes', 'free_bytes', 'MemoryCurrent', 'MemoryPeak', 'CPUUsageNSec',
        'MemoryMax', 'quota_verified', 'job', 'accepted_date', 'source', 'local_date', 'phase', 'count',
        'generation', 'valuation_date', 'valuation_at', 'input_hash', 'period', 'coverage', 'captured_at',
        'scope', 'finished_at', 'encrypted_sha256', 'backup_details', 'copy_scope', 'daily_status', 'restore_status',
        'last_encrypted_restore_at', 'personal_points', 'error_category', 'pam-trial-backup-check.timer',
        'pam-intraday-reference.timer', POSTGRESQL_UNIT, *UNITS}
    def safe(value):
        if isinstance(value, dict):
            return {key: safe(item) for key, item in value.items() if key in allowed}
        if isinstance(value, list):
            return [safe(item) for item in value[:100]]
        if value is None or type(value) in (int, bool):
            return value
        if type(value) is str and len(value) <= 100 and (re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}', value)
            or value in job_keys or value in ('postgresql', 'TrialRuntimeStatusV1')
            or re.fullmatch(r'\d{4}-\d{2}', value) or _date(value) or _hash(value)):
            return value
        return None
    return safe(status)


def append_status(profile, status):
    root = _report_root(profile)
    target = root / 'samples.jsonl'
    public = _public_status(status) if status.get('kind') == 'TrialRuntimeStatusV1' else _sample_summary(status)
    encoded = (json.dumps(public, separators=(',', ':')) + '\n').encode()
    for index in range(4):
        path = target if index == 0 else root / ('samples.jsonl.' + str(index))
        if path.is_symlink():
            raise ValueError('Monitor log symlink rejected.')
    if target.exists() and target.stat().st_size + len(encoded) > 1048576:
        for index in (3, 2, 1):
            old = target if index == 1 else root / ('samples.jsonl.' + str(index - 1))
            if old.exists():
                os.replace(old, root / ('samples.jsonl.' + str(index)))
    with target.open('ab') as output:
        os.chmod(target, 0o600)
        output.write(encoded)
    # Full safe collector result is bounded; never persist a caller's extra keys.
    if status.get('kind') == 'TrialRuntimeStatusV1':
        atomic_private_json(root / 'latest.json', _public_status(status))


def _observation_window(profile):
    from .trial_lifecycle import _window
    path = profile.config_root / 'trial-start.json'
    return _window(profile, strict_json(private_bytes(path))) if path.exists() else None


def _day_slots(day, window):
    midnight = datetime.combine(day, datetime.min.time(), tzinfo=SHANGHAI)
    return {slot for slot in range(288) if window is None or
        (midnight + timedelta(seconds=(slot+1)*300) > window.starts_at
         and midnight + timedelta(seconds=slot*300) < window.expires_at)}


def retained_samples(profile):
    root = _report_root(profile)
    for name in ('samples.jsonl.3','samples.jsonl.2','samples.jsonl.1','samples.jsonl'):
        try:
            raw = private_bytes(root / name, max_bytes=1048576)
        except (OSError, ValueError):
            continue
        for line in raw.splitlines():
            try:
                record = strict_json(line)
                if isinstance(record, dict):
                    yield record
            except (TypeError, ValueError):
                continue


def write_daily_report(profile, status_samples, *, local_day, _prior_slots=None):
    day = date.fromisoformat(local_day)
    window = _observation_window(profile)
    expected = _day_slots(day, window)
    slots = dict(_prior_slots or {})
    source_dates, input_hashes = set(), set()
    for sample in status_samples:
        try:
            if not isinstance(sample, dict):
                continue
            value = _sample_summary(sample)
            instant = datetime.fromisoformat(value['sampled_at'])
            if instant.utcoffset() is None:
                continue
            if window and (not window.starts_at <= instant < window.expires_at
                or sample.get('kind') != 'TrialRuntimeStatusV1' or sample.get('schema_version') != 1
                or sample.get('scope_sha256') != profile.scope_sha256
                or sample.get('rc_manifest_sha256') != profile.rc_manifest_sha256):
                continue
            local = instant.astimezone(SHANGHAI)
            if local.date() != day:
                continue
            slot = (local.hour*3600 + local.minute*60 + local.second)//300
            if slot not in expected:
                continue
            previous = slots.get(slot)
            slots[slot] = value['status'] if previous in (None,value['status']) else 'UNKNOWN'
            for item in sample.get('source_dates', [])[:12]:
                if item.get('job') in ('fund-nav-refresh','bond-contract-refresh','bond-quote-refresh') and _date(item.get('accepted_date')):
                    source_dates.add((item['job'],item['accepted_date']))
            valuation = sample.get('valuation')
            if isinstance(valuation,dict) and _hash(valuation.get('input_hash')):
                input_hashes.add(valuation['input_hash'])
        except (TypeError, ValueError, AttributeError):
            continue
    missing = len(expected)-len(slots)
    unknown = sum(value != 'HEALTHY' for value in slots.values())
    report = dict(schema_version=1,kind='TrialDailyReportV1',local_day=local_day,
        scope_sha256=profile.scope_sha256,rc_manifest_sha256=profile.rc_manifest_sha256,
        window_starts_at=window.starts_at.isoformat() if window else None,
        window_expires_at=window.expires_at.isoformat() if window else None,
        expected_slots=len(expected),slots={str(k):v for k,v in sorted(slots.items())},
        observed_slots=len(slots),unknown_slots=unknown,missing_slots=missing,
        source_dates=[dict(job=job,accepted_date=value) for job,value in sorted(source_dates)[:100]],
        valuation_input_hashes=sorted(input_hashes)[:288],
        status='OBSERVATION_GAPS' if missing or unknown else 'OBSERVED_HEALTHY',
        backup_scope='LOCAL_ONLY',notification='NOT_CONFIGURED',formal_gate5='BLOCKED_INDEPENDENT_COPY')
    path = _report_root(profile)/(local_day+'.json')
    atomic_private_json(path,report)
    return ReportReceipt(path,sha256(path.read_bytes()).hexdigest())


def _read_daily(profile, day, window):
    from .trial_profile import closed
    record = strict_json(private_bytes(_report_root(profile)/(day.isoformat()+'.json')))
    closed(record,'schema_version kind local_day scope_sha256 rc_manifest_sha256 window_starts_at window_expires_at expected_slots slots observed_slots unknown_slots missing_slots source_dates valuation_input_hashes status backup_scope notification formal_gate5')
    expected = _day_slots(day,window)
    if (type(record['schema_version']) is not int or record['schema_version'] != 1
        or record['kind'] != 'TrialDailyReportV1' or record['local_day'] != day.isoformat()
        or record['scope_sha256'] != profile.scope_sha256 or record['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or record['window_starts_at'] != window.starts_at.isoformat() or record['window_expires_at'] != window.expires_at.isoformat()
        or record['backup_scope'] != 'LOCAL_ONLY' or record['notification'] != 'NOT_CONFIGURED'
        or record['formal_gate5'] != 'BLOCKED_INDEPENDENT_COPY' or type(record['slots']) is not dict or len(record['slots']) > 288):
        raise ValueError('Daily report binding rejected.')
    slots = {}
    for key,value in record['slots'].items():
        if not re.fullmatch(r'0|[1-9][0-9]{0,2}',key) or int(key) not in expected or value not in STATES:
            raise ValueError('Daily observation slot rejected.')
        slots[int(key)] = value
    counts = dict(expected_slots=len(expected),observed_slots=len(slots),
        unknown_slots=sum(v != 'HEALTHY' for v in slots.values()),missing_slots=len(expected)-len(slots))
    if any(type(record[key]) is not int or record[key] != value for key,value in counts.items()):
        raise ValueError('Daily observation counts rejected.')
    expected_status = 'OBSERVATION_GAPS' if counts['missing_slots'] or counts['unknown_slots'] else 'OBSERVED_HEALTHY'
    if record['status'] != expected_status:
        raise ValueError('Daily observation status rejected.')
    return record,slots


def write_incident(profile, status):
    # An incident is retained evidence, not a rotating operational log.
    path = _report_root(profile) / ('incident-' + uuid4().hex + '.json')
    atomic_private_json(path, dict(schema_version=1, kind='TrialIncidentV1',
        scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        observation=_public_status(status), notification='NOT_CONFIGURED'))
    return ReportReceipt(path, sha256(path.read_bytes()).hexdigest())


def write_final_report(profile, *, stopped_at):
    root = _report_root(profile)
    window = _observation_window(profile)
    if window is None or stopped_at.utcoffset() is None or stopped_at < window.expires_at:
        raise ValueError('Final report requires the completed actual observation window.')
    first = window.starts_at.astimezone(SHANGHAI).date()
    last = (window.expires_at-timedelta(microseconds=1)).astimezone(SHANGHAI).date()
    # The terminal partial day is not produced by the normal yesterday-only job.
    prior = {}
    try:
        _,prior = _read_daily(profile,last,window)
    except (OSError,ValueError,TypeError,KeyError):
        path = root/(last.isoformat()+'.json')
        if path.is_file() and not path.is_symlink():
            # Preserve an invalid artifact instead of replacing its evidence.
            # Rename also preserves oversized/unreadable artifacts without
            # loading unbounded data or copying it under the private budget.
            path.replace(root/('invalid-daily-'+uuid4().hex+'.json'))
    write_daily_report(profile,retained_samples(profile),local_day=last.isoformat(),_prior_slots=prior)
    totals = dict(expected_slots=0,observed_slots=0,unknown_slots=0,missing_slots=0)
    valid_days = invalid_days = days = 0
    day = first
    while day <= last:
        days += 1
        expected = len(_day_slots(day,window))
        try:
            record,_ = _read_daily(profile,day,window)
            for key in totals:
                totals[key] += record[key]
            valid_days += 1
        except (OSError,ValueError,TypeError,KeyError):
            invalid_days += 1
            totals['expected_slots'] += expected
            totals['missing_slots'] += expected
        day += timedelta(days=1)
    report = dict(schema_version=1,kind='TrialFinalReportV1',scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256,stopped_at=stopped_at.isoformat(),
        window_starts_at=window.starts_at.isoformat(),window_expires_at=window.expires_at.isoformat(),
        days_in_window=days,daily_reports=valid_days,invalid_or_missing_days=invalid_days,
        healthy_slots=totals['observed_slots']-totals['unknown_slots'],**totals,
        status='OBSERVATION_GAPS' if totals['missing_slots'] or totals['unknown_slots'] else 'OBSERVED_HEALTHY',
        formal_gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False,notification='NOT_CONFIGURED')
    target = root/'final.json'
    atomic_private_json(target,report)
    return ReportReceipt(target,sha256(target.read_bytes()).hexdigest())


def main(argv=None, *, clock=utc_now):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-root', required=True)
    parser.add_argument('--test-root', required=True)
    args = parser.parse_args(argv)
    profile = load_trial_profile(args.config_root, args.test_root, now=clock(), allow_expired=True)
    status = collect_trial_status(profile, clock=clock)
    sampled_at = datetime.fromisoformat(status['sampled_at'])
    reasons = status['reasons']
    action, reason, affected = 'OBSERVE', None, ()
    if status['status'] == 'STOP_REQUIRED':
        action = 'STOP_SITE'
        reason = next((item for item in ('EXPIRED', 'INTEGRITY_FAILED') if item in reasons), 'DISK_FREE_BELOW_FLOOR')
    elif 'BUDGET_EXCEEDED' in reasons:
        action, reason, affected = 'PAUSE_STORAGE_WRITERS', 'BUDGET_EXCEEDED', STORAGE_WRITERS
    elif 'UNAUTHORIZED_JOB' in reasons:
        action, reason, affected = 'PAUSE_SCHEDULER', 'UNAUTHORIZED_JOB', SCHEDULER_UNITS
    operation = os.environ.get('INVOCATION_ID') or uuid4().hex
    if reasons or action != 'OBSERVE':
        from .trial_resource_policy import storage_limits

        log_protection(dict(event='TRIAL_MONITOR_DECISION', operation_id=operation, observed_at=sampled_at.isoformat(),
                            state=status['status'], action=action, reasons=reasons, affected=affected,
                            observed=status['storage'], limits=storage_limits(profile)), journal=True)
    if action != 'OBSERVE':
        marker = {'PAUSE_STORAGE_WRITERS': STORAGE_HOLD, 'PAUSE_SCHEDULER': SCHEDULER_HOLD,
                  'STOP_SITE': 'STOP_REQUESTED'}[action]
        incident = not (profile.config_root / marker).exists()
        if action == 'PAUSE_STORAGE_WRITERS' and 'UNAUTHORIZED_JOB' in reasons:
            apply_protection(profile.test_root, 'PAUSE_SCHEDULER', reason='UNAUTHORIZED_JOB', operation=operation,
                             observed_at=sampled_at, affected=SCHEDULER_UNITS)
        apply_protection(profile.test_root, action, reason=reason, operation=operation,
                         observed_at=sampled_at, affected=affected)
        if incident:
            write_incident(profile, status)
    append_status(profile, status)
    root = _report_root(profile)
    def samples():
        for path in (root / 'samples.jsonl.3', root / 'samples.jsonl.2', root / 'samples.jsonl.1', root / 'samples.jsonl'):
            if path.is_file():
                for line in private_bytes(path, max_bytes=1048576).splitlines():
                    try:
                        yield strict_json(line)
                    except ValueError:
                        continue
    day = (sampled_at.astimezone(SHANGHAI) - timedelta(days=1)).date().isoformat()
    write_daily_report(profile, samples(), local_day=day)
    return 1 if action == 'STOP_SITE' else 0


if __name__ == '__main__':
    raise SystemExit(main())
