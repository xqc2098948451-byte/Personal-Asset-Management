"""Bounded infrastructure observation; no source adapters, ORM or notifications."""
import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import ssl
import subprocess
import time
from urllib.parse import quote, urlsplit
from uuid import UUID, uuid4

from .trial_lifecycle import SHANGHAI, atomic_private_json, request_trial_stop
from .trial_profile import load_trial_profile, private_bytes, strict_json
from .storage_guard import budget_allowed, directory_bytes

UNITS = ('pam-web.service', 'pam-caddy.service', 'pam-scheduler.service',
    'pam-storage-guard.timer', 'pam-trial-monitor.timer', 'pam-test-expiry.timer')
STATES = frozenset(('HEALTHY', 'UNKNOWN', 'DEGRADED', 'STOP_REQUIRED'))


@dataclass(frozen=True)
class ReportReceipt:
    path: Path
    sha256: str


def _date(value):
    if type(value) is not str:
        return None
    try:
        return datetime.fromisoformat(value).isoformat() if 'T' in value or ' ' in value else date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _count(value):
    return value if type(value) is int and 0 <= value <= 2**63 - 1 else None


def read_database(profile, *, now):
    """Read only selected metadata with a one-second VM and busy timeout."""
    uri = 'file:' + quote(profile.db_path.as_posix(), safe='/:') + '?mode=ro'
    deadline = time.monotonic() + 1
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as connection:
        connection.execute('PRAGMA query_only=ON')
        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        lease = connection.execute('SELECT generation, heartbeat_at, expires_at FROM jobs_schedulerlease WHERE id=1').fetchone()
        jobs = connection.execute('SELECT job_key, enabled, next_slot, last_success_at, last_success_data_date FROM jobs_jobdefinition LIMIT 13').fetchall()
        failures = connection.execute("SELECT COUNT(*) FROM jobs_jobrun WHERE status='FAILED'").fetchone()[0]
        valuation = connection.execute('SELECT data_generation, valuation_date, valuation_at, input_hash FROM calculation_valuationrun WHERE owner_id=? ORDER BY created_at DESC LIMIT 1', (profile.synthetic_owner_id,)).fetchone()
        snapshots = connection.execute('SELECT period, coverage_status, captured_at FROM history_monthlysnapshot WHERE owner_id=? ORDER BY captured_at DESC LIMIT 2', (profile.synthetic_owner_id,)).fetchall()
        opportunities = connection.execute('SELECT source_id, local_date, phase, COUNT(*) FROM market_sourcerefreshattempt WHERE local_date=? GROUP BY source_id, local_date, phase LIMIT 100', (now.astimezone(SHANGHAI).date().isoformat(),)).fetchall()
        backup_records = connection.execute('SELECT status, copy_scope, finished_at, encrypted_sha256 FROM backup_backuprecord WHERE owner_id=? ORDER BY started_at DESC LIMIT 3', (profile.synthetic_owner_id,)).fetchall()
        restore = connection.execute('SELECT status, finished_at FROM backup_restoretestrecord WHERE owner_id=? ORDER BY started_at DESC LIMIT 1', (profile.synthetic_owner_id,)).fetchone()
        backup_ids = connection.execute("SELECT id, encrypted_sha256 FROM backup_backuprecord WHERE owner_id=? AND status='READY' AND copy_scope='LOCAL_ONLY' ORDER BY started_at DESC LIMIT 3", (profile.synthetic_owner_id,)).fetchall()
        restore_pairs = connection.execute('SELECT id, backup_id, status FROM backup_restoretestrecord WHERE owner_id=? ORDER BY started_at DESC LIMIT 3', (profile.synthetic_owner_id,)).fetchall()
        # Integrity is bounded by the same deadline. A timeout is UNKNOWN.
        integrity = connection.execute('PRAGMA quick_check(1)').fetchone()[0] == 'ok'
        foreign_keys = connection.execute('PRAGMA foreign_key_check').fetchone() is None
    return dict(integrity=integrity and foreign_keys, lease=lease, jobs=jobs, failed_runs=failures,
        valuation=valuation, snapshots=snapshots, source_opportunities=opportunities, backup_records=backup_records,
        restore=restore, backup_ids=backup_ids, restore_pairs=restore_pairs)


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
    for unit in UNITS:
        result = subprocess.run(['systemctl', '--user', 'show', unit, '--property=LoadState,ActiveState,Result,NRestarts,OOMPolicy'],
            capture_output=True, text=True, check=True, timeout=2)
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        units[unit] = dict(active=fields.get('LoadState') == 'loaded' and fields.get('ActiveState') == 'active',
            failed=fields.get('Result') not in (None, '', 'success'), restarts=int(fields.get('NRestarts', '0')))
    storage = dict(code_bytes=sum(directory_bytes(profile.test_root / p) for p in ('releases', 'runtime')),
        private_bytes=sum(directory_bytes(profile.test_root / p) for p in ('data', 'config', 'secrets')),
        free_bytes=shutil.disk_usage(profile.test_root).free)
    result = subprocess.run(['systemctl', '--user', 'show', 'pam-trial.slice', '--property=MemoryCurrent,MemoryPeak,CPUUsageNSec,MemoryMax,CPUQuotaPerSecUSec'],
        capture_output=True, text=True, check=True, timeout=2)
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    resource = {key: int(fields[key]) if fields.get(key, '').isdigit() else None for key in ('MemoryCurrent', 'MemoryPeak', 'CPUUsageNSec', 'MemoryMax')}
    resource['quota_verified'] = fields.get('CPUQuotaPerSecUSec') in ('990ms', '990000us')
    try:
        tls = _tls_alive(profile)
    except (OSError, ValueError, KeyError):
        tls = {}
    return dict(units=units, storage=storage, resources=resource, tls=tls)


def collect_trial_status(profile, *, now, system_reader=read_system, db_reader=read_database):
    if now.utcoffset() is None:
        raise ValueError('Aware observation clock required.')
    status = dict(schema_version=1, kind='TrialRuntimeStatusV1', sampled_at=now.isoformat(),
        scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        status='UNKNOWN', database='UNKNOWN', notification='NOT_CONFIGURED', backup='UNKNOWN',
        units={unit: dict(active=None, failed=None, restarts=None) for unit in UNITS},
        jobs=[], lease='UNKNOWN', tls_alive='UNKNOWN', tls_not_after=None,
        storage=dict(code_bytes=None, private_bytes=None, free_bytes=None),
        resources=dict(MemoryCurrent=None, MemoryPeak=None, CPUUsageNSec=None, MemoryMax=None, quota_verified=False),
        failed_runs=None, authorization_remaining_seconds=None, starts_at=None, expires_at=None,
        source_calendar='UNKNOWN', source_dates=[], source_opportunities=[], valuation=None, snapshots=[],
        snapshot_eligibility='UNKNOWN', backup_records=[], restore=None, reasons=[])
    try:
        system = system_reader(profile, now=now)
        for unit in UNITS:
            raw = system.get('units', {}).get(unit, {})
            status['units'][unit] = dict(active=raw.get('active') if type(raw.get('active')) is bool else None,
                failed=raw.get('failed') if type(raw.get('failed')) is bool else None, restarts=_count(raw.get('restarts')))
        status['storage'] = {key: _count(system.get('storage', {}).get(key)) for key in ('code_bytes', 'private_bytes', 'free_bytes')}
        status['resources'] = {key: _count(system.get('resources', {}).get(key)) for key in ('MemoryCurrent', 'MemoryPeak', 'CPUUsageNSec', 'MemoryMax')}
        status['resources']['quota_verified'] = system.get('resources', {}).get('quota_verified') is True
        tls = system.get('tls', {})
        status['tls_alive'] = 'ALIVE' if tls.get('alive') is True else 'UNKNOWN'
        status['tls_not_after'] = _date(tls.get('not_after'))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        status['reasons'].append('SYSTEM_UNAVAILABLE')
    db = {}
    try:
        db = db_reader(profile, now=now)
        status['database'] = 'OK' if db.get('integrity') is True else 'INTEGRITY_FAILED'
        status['failed_runs'] = _count(db.get('failed_runs'))
        lease = db.get('lease')
        if lease and _count(lease[0]) is not None:
            heartbeat = datetime.fromisoformat(lease[1]).replace(tzinfo=timezone.utc) if '+' not in lease[1] else datetime.fromisoformat(lease[1])
            status['lease'] = 'CURRENT' if timedelta(0) <= now - heartbeat <= timedelta(seconds=15) else 'STALE'
        expected_keys = {job['key'] for job in profile.jobs}
        for job in db.get('jobs', []):
            if job[0] not in expected_keys:
                if job[1]:
                    status['reasons'].append('UNAUTHORIZED_JOB')
                continue
            status['jobs'].append(dict(key=job[0], enabled=bool(job[1]), next_slot=_date(job[2]),
                last_success_at=_date(job[3]), last_success_data_date=_date(job[4]), overdue=None))
            next_slot = datetime.fromisoformat(job[2]) if job[2] else None
            if next_slot is not None:
                if next_slot.utcoffset() is None:
                    next_slot = next_slot.replace(tzinfo=timezone.utc)
                status['jobs'][-1]['overdue'] = now > next_slot + timedelta(seconds=300)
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
    try:
        record = strict_json(private_bytes(profile.config_root / 'test-lifetime.json'))
        end = datetime.fromisoformat(record['expires_at'])
        start = datetime.fromisoformat(record['starts_at'])
        status['starts_at'], status['expires_at'] = start.isoformat(), end.isoformat()
        status['authorization_remaining_seconds'] = max(0, int((end - now).total_seconds()))
        if now < start or now >= end:
            status['reasons'].append('EXPIRED')
    except (OSError, ValueError, KeyError, TypeError):
        status['reasons'].append('LIFETIME_UNKNOWN')
    for backup_id, encrypted_hash in db.get('backup_ids', [])[:3]:
        try:
            identity = UUID(backup_id).hex
            receipt = strict_json(private_bytes(Path(profile.monitor['report_root']) / ('trial-backup-' + identity + '.json')))
            restore_pair = (UUID(receipt['restore_id']).hex, identity, 'PASS')
            if (receipt.get('kind') == 'PAMTrialBackupCheck' and receipt.get('scope_sha256') == profile.scope_sha256
                and receipt.get('rc_manifest_sha256') == profile.rc_manifest_sha256 and receipt.get('status') == 'PASS_LOCAL_RESTORE'
                and receipt.get('copy_scope') == 'LOCAL_ONLY' and receipt.get('restore_status') == 'PASS'
                and UUID(receipt['backup_id']).hex == identity and receipt.get('encrypted_sha256') == encrypted_hash
                and _hash(receipt.get('business_sha256_before')) and receipt['business_sha256_before'] == receipt.get('business_sha256_after')
                and receipt.get('integrity') == dict(foreign_keys=True, sqlite=True, sanitize=True)
                and restore_pair in db.get('restore_pairs', [])):
                status['backup'] = 'LOCAL_ONLY'
        except (OSError, ValueError, TypeError, KeyError):
            continue
    storage = status['storage']
    if storage and all(value is not None for value in storage.values()) and not budget_allowed(**storage):
        status['reasons'].append('BUDGET_EXCEEDED')
    if status['database'] == 'INTEGRITY_FAILED':
        status['reasons'].append('INTEGRITY_FAILED')
    if any(reason in status['reasons'] for reason in ('EXPIRED', 'BUDGET_EXCEEDED', 'INTEGRITY_FAILED', 'UNAUTHORIZED_JOB')):
        status['status'] = 'STOP_REQUIRED'
    elif (status['database'] == 'OK' and status['lease'] == 'CURRENT' and status['backup'] == 'LOCAL_ONLY'
        and status['tls_alive'] == 'ALIVE' and status['tls_not_after'] and status['authorization_remaining_seconds']
        and len(status['jobs']) == len(profile.jobs) and all(item['enabled'] and item['last_success_at'] and item['overdue'] is False for item in status['jobs'])
        and all(u['active'] is True and u['failed'] is False and u['restarts'] is not None for u in status['units'].values())
        and len(status['units']) == len(UNITS) and storage and all(v is not None for v in storage.values())
        and status['resources'].get('MemoryMax') == 992 * 1024**2 and status['resources'].get('quota_verified') is True):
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
    allowed = {
        'schema_version', 'kind', 'sampled_at', 'scope_sha256', 'rc_manifest_sha256', 'status', 'database',
        'notification', 'backup', 'units', 'jobs', 'lease', 'tls_alive', 'tls_not_after', 'storage', 'resources',
        'failed_runs', 'authorization_remaining_seconds', 'starts_at', 'expires_at', 'source_calendar', 'source_dates', 'reasons',
        'source_opportunities', 'valuation', 'snapshots', 'snapshot_eligibility', 'backup_records', 'restore',
        'active', 'failed', 'restarts', 'key', 'enabled', 'next_slot', 'last_success_at', 'last_success_data_date',
        'overdue', 'code_bytes', 'private_bytes', 'free_bytes', 'MemoryCurrent', 'MemoryPeak', 'CPUUsageNSec',
        'MemoryMax', 'quota_verified', 'job', 'accepted_date', 'source', 'local_date', 'phase', 'count',
        'generation', 'valuation_date', 'valuation_at', 'input_hash', 'period', 'coverage', 'captured_at',
        'scope', 'finished_at', 'encrypted_sha256', *UNITS}
    def safe(value):
        if isinstance(value, dict):
            return {key: safe(item) for key, item in value.items() if key in allowed}
        if isinstance(value, list):
            return [safe(item) for item in value[:100]]
        if value is None or type(value) in (int, bool):
            return value
        if type(value) is str and len(value) <= 100 and (re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}', value)
            or value in ('TrialRuntimeStatusV1', 'fund-nav-refresh', 'bond-contract-refresh', 'bond-quote-refresh', 'valuation-risk-refresh', 'monthly-snapshot')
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


def write_daily_report(profile, status_samples, *, local_day):
    day = date.fromisoformat(local_day)
    slots = {}
    source_dates, input_hashes = set(), set()
    for sample in status_samples:
        value = _sample_summary(sample)
        try:
            instant = datetime.fromisoformat(value['sampled_at'])
            if instant.utcoffset() is None:
                continue
            local = instant.astimezone(SHANGHAI)
            if local.date() != day:
                continue
            slot = (local.hour * 3600 + local.minute * 60 + local.second) // 300
            # Conflicting duplicate observations count conservatively.
            previous = slots.get(slot)
            slots[slot] = value['status'] if previous in (None, value['status']) else 'UNKNOWN'
            for item in sample.get('source_dates', [])[:12]:
                if item.get('job') in ('fund-nav-refresh', 'bond-contract-refresh', 'bond-quote-refresh') and _date(item.get('accepted_date')):
                    source_dates.add((item['job'], item['accepted_date']))
            valuation = sample.get('valuation')
            if isinstance(valuation, dict) and _hash(valuation.get('input_hash')):
                input_hashes.add(valuation['input_hash'])
        except (TypeError, ValueError):
            continue
    missing = 288 - len(slots)
    unknown = sum(value != 'HEALTHY' for value in slots.values())
    report = dict(schema_version=1, kind='TrialDailyReportV1', local_day=local_day,
        scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        observed_slots=len(slots), unknown_slots=unknown, missing_slots=missing,
        source_dates=[dict(job=job, accepted_date=day) for job, day in sorted(source_dates)[:100]],
        valuation_input_hashes=sorted(input_hashes)[:288],
        status='OBSERVATION_GAPS' if missing or unknown else 'OBSERVED_HEALTHY',
        backup_scope='LOCAL_ONLY', notification='NOT_CONFIGURED', formal_gate5='BLOCKED_INDEPENDENT_COPY')
    path = _report_root(profile) / (local_day + '.json')
    atomic_private_json(path, report)
    return ReportReceipt(path, sha256(path.read_bytes()).hexdigest())


def write_incident(profile, status):
    # An incident is retained evidence, not a rotating operational log.
    path = _report_root(profile) / ('incident-' + uuid4().hex + '.json')
    atomic_private_json(path, dict(schema_version=1, kind='TrialIncidentV1',
        scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        observation=_public_status(status), notification='NOT_CONFIGURED'))
    return ReportReceipt(path, sha256(path.read_bytes()).hexdigest())


def write_final_report(profile, *, stopped_at):
    root = _report_root(profile)
    record = strict_json(private_bytes(profile.config_root / 'trial-start.json'))
    start = datetime.fromisoformat(record['starts_at']).astimezone(SHANGHAI).date()
    end = stopped_at.astimezone(SHANGHAI).date()
    days, missing = 0, 0
    while start <= end:
        if (root / (start.isoformat() + '.json')).is_file():
            days += 1
        else:
            missing += 1
        start += timedelta(days=1)
    report = dict(schema_version=1, kind='TrialFinalReportV1', scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, stopped_at=stopped_at.isoformat(),
        daily_reports=days, missing_days=missing, status='OBSERVATION_GAPS' if missing else 'REPORTS_AVAILABLE',
        formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False, notification='NOT_CONFIGURED')
    target = root / 'final.json'
    atomic_private_json(target, report)
    return ReportReceipt(target, sha256(target.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-root', required=True)
    parser.add_argument('--test-root', required=True)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    profile = load_trial_profile(args.config_root, args.test_root, now=now, allow_expired=True)
    status = collect_trial_status(profile, now=now)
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
    day = (now.astimezone(SHANGHAI) - timedelta(days=1)).date().isoformat()
    write_daily_report(profile, samples(), local_day=day)
    if status['status'] == 'STOP_REQUIRED':
        write_incident(profile, status)
        request_trial_stop(profile, reason='MONITOR_FAILED', observed_at=now)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
