"""Precise TEST-06 gaps: real scheduler faults and snapshot body protection."""
from datetime import date, timedelta
import hashlib
import json
import os
from queue import Queue
import sqlite3
import subprocess
import sys
from threading import Thread

import pytest
from django.utils import timezone

from tests.api.conftest import asset_env
from tests.calculation.test_publication import publication_env, calculate_publish, capture
from tests.collector.test_retention_foundation import env, market_template, add, NOW


@pytest.mark.parametrize('failure', [PermissionError, OSError], ids=['permission', 'io'])
def test_K_cleanup_failure_retains_rows_and_only_changes_maintenance(asset_env, monkeypatch, tmp_path, failure):
    from pam.api.system_retention import retention_health
    from pam.calculation.models import CurrentAssessment, ValuationRun, RiskAssessment
    from pam.jobs.lease import acquire
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.jobs.models import JobDefinition, JobRun
    from pam.jobs.scheduler import SchedulerRuntime, reconcile_slots
    e = asset_env
    _, _, published = calculate_publish(e)
    pointer = CurrentAssessment.objects.get(owner=e['owner']).assessment_id
    run = ValuationRun.objects.get(pk=published.run_id)
    assessment = RiskAssessment.objects.get(pk=pointer)
    before = (run.compact_manifest, run.compact_hash, assessment.investment_risk_status,
              assessment.data_status, assessment.aggregate_manifest, assessment.aggregate_hash)
    obsolete = add(e, date(2020, 1, 2), body=b'synthetic-obsolete-only')
    def denied(*args): raise failure('synthetic cleanup refusal')
    monkeypatch.setattr(e['service'], '_delete_observation_in_transaction', denied)
    now = timezone.now()
    definition = JobDefinition.objects.create(job_key='market-data-retention', handler_key='synthetic-retention',
        enabled=True, start_at=now, interval_seconds=60, config={'cleanup_enabled': True})
    runtime = SchedulerRuntime(handlers={'synthetic-retention': MarketDataRetentionJob(e['service'], clock=lambda: NOW)},
        log_path=tmp_path / 'synthetic-retention.log')
    runtime.token = acquire('synthetic-release-K', ttl_seconds=300)
    try:
        reconcile_slots(runtime.token, now=now, startup=False)
        runtime._execute_pending(definition.pk)
        result = JobRun.objects.get(definition=definition)
        assert result.status == 'FAILED' and result.error_category == 'IO_ERROR'
        health = retention_health()
        assert health['status'] == 'FAILED' and health['reason'] == 'IO_ERROR'
        assert health['last_run']['failure_reason'] == 'IO_ERROR'
        assert e['m'].Observation.objects.filter(pk=obsolete.pk).exists()
        assert e['m'].RawBody.objects.get(pk=obsolete.evidence.body_id).availability == 'PRESENT'
        assert e['store'].read(obsolete.evidence.body_id) == b'synthetic-obsolete-only'
        run.refresh_from_db(); assessment.refresh_from_db()
        assert CurrentAssessment.objects.get(owner=e['owner']).assessment_id == pointer
        assert (run.compact_manifest, run.compact_hash, assessment.investment_risk_status,
                assessment.data_status, assessment.aggregate_manifest, assessment.aggregate_hash) == before
    finally:
        runtime.close()


def _line(process, timeout=15):
    output = Queue()
    reader = Thread(target=lambda: output.put(process.stdout.readline().strip()), daemon=True)
    reader.start()
    return output.get(timeout=timeout)


def test_M_backup_lease_gc_and_same_hash_collector_use_actual_process_lock(publication_env, tmp_path, monkeypatch):
    import pam.backup.package as packages
    from pam.backup.restore import restore_local_backup
    from pam.backup.models import BackupLease
    from pam.calculation.inputs import HistoryWindow
    env = publication_env
    predecessor = add(env, date(2020,1,1), '100')
    row = add(env, date(2020,1,2), '90')
    last = add(env, date(2020,1,3), '95')
    window = HistoryWindow(env['source'].pk, row.semantic_key, row.as_of_date, last.as_of_date,
        row.calendar_id, (predecessor.pk,row.pk,last.pk), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    calculate_publish(env, windows=(window,))
    env['r'].activate_scope('test-owner', row.source_id, row.semantic_key, 'release-M-active-fallback')
    env['r'].pin_inputs('test-owner', 'release-M-required-evidence', [row.pk], pin_class='SOURCE_VALIDATION',
        reason='Synthetic release M proof', durable=True, require_body=True)
    root = tmp_path / 'packages'; root.mkdir(mode=0o700)
    original = packages._snapshot
    child = None
    worker = r'''
import os,sys,django
from datetime import date,datetime,timezone
django.setup()
from pam.backup.models import BackupLease
from pam.market.models import MarketSource
from pam.market.evidence import archive,BodyStore
from pam.market.retention import OwnerRegistry,RetentionService
assert BackupLease.objects.get(pk=1).active
owners=OwnerRegistry(); owners.register('test-owner',lambda reference:False)
decision=RetentionService(BodyStore(sys.argv[1]),owners).candidate(sys.argv[3],datetime(2026,10,12,tzinfo=timezone.utc))
assert not decision.eligible and decision.reason=='BACKUP_LEASE_ACTIVE'
print('GC_BLOCKED_BY_BACKUP_LEASE',flush=True)
seen=False
if os.name=='posix':
 import fcntl
 original=fcntl.flock
 def checked(*args):
  global seen
  try:return original(*args)
  except BlockingIOError:
   if not seen:print('ACTUAL_STORAGE_LOCK_CONTENDED',flush=True);seen=True
   raise
 fcntl.flock=checked
else:
 import msvcrt
 original=msvcrt.locking
 def checked(*args):
  global seen
  try:return original(*args)
  except OSError:
   if not seen:print('ACTUAL_STORAGE_LOCK_CONTENDED',flush=True);seen=True
   raise
 msvcrt.locking=checked
source=MarketSource.objects.get(pk=sys.argv[2])
archive(source,BodyStore(sys.argv[1]),b'official-fixture',fetched_at=datetime(2026,10,12,tzinfo=timezone.utc),
 mime_type='text/xml',request_path='/fixture',parser_version='fixture-v1',as_of_date=date(2020,1,2))
assert seen
print('SAME_HASH_PUBLISHED_AFTER_UNLOCK',flush=True)
'''
    def snapshot_and_compete(source, destination):
        nonlocal child
        original(source, destination)
        child = subprocess.Popen([sys.executable, '-c', worker, str(env['store'].root), str(row.source_id), str(row.pk)],
            env={**os.environ, 'PAM_DB_PATH': str(env['db']), 'PAM_AUTH_DB_PATH': '',
                 'PAM_ENVIRONMENT': 'test', 'DJANGO_SETTINGS_MODULE': 'pam.config.settings'},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        assert _line(child) == 'GC_BLOCKED_BY_BACKUP_LEASE'
        # This event comes from the failed native lock syscall, never a guessed delay.
        assert _line(child) == 'ACTUAL_STORAGE_LOCK_CONTENDED'
        assert child.poll() is None
    monkeypatch.setattr(packages, '_snapshot', snapshot_and_compete)
    try:
        record = packages.create_local_backup(env['store'], root)
        output, error = child.communicate(timeout=20)
        assert child.returncode == 0 and 'SAME_HASH_PUBLISHED_AFTER_UNLOCK' in output, error
        assert not BackupLease.objects.get(pk=1).active
        package = root / record.package_name
        manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
        assert set(manifest['bodies']) == {row.evidence.body_id}
        assert set(manifest['files']) == {'database.sqlite3', f'bodies/{row.evidence.body_id[:2]}/{row.evidence.body_id}'}
        with sqlite3.connect(package / 'database.sqlite3') as snapshot:
            assert snapshot.execute('SELECT COUNT(*) FROM market_rawmarketevidence').fetchone() == (3,)
            assert snapshot.execute('SELECT COUNT(*) FROM market_observation').fetchone() == (3,)
            assert snapshot.execute('SELECT COUNT(*) FROM calculation_currentassessment').fetchone() == (1,)
            assert snapshot.execute('PRAGMA integrity_check').fetchone() == ('ok',)
            assert snapshot.execute('PRAGMA foreign_key_check').fetchall() == []
        assert env['m'].RawMarketEvidence.objects.count() == 4
        assert env['m'].RawBody.objects.count() == 1
        restored = tmp_path / 'restored'; restored.mkdir(mode=0o700)
        assert restore_local_backup(record, root, restored, 'snapshot').status == 'PASS'
        assert (restored / 'snapshot/bodies' / row.evidence.body_id[:2] / row.evidence.body_id).read_bytes() == b'official-fixture'
        # Immutable financial/config/protection rows survive sanitization exactly.
        tables = ('market_observation','market_rawbody','market_retentionpolicy','market_retentionpin',
                  'market_activescope','strategy_strategyversion','calculation_valuationrun',
                  'calculation_riskassessment','calculation_currentassessment','calculation_calculatedmetric')
        with sqlite3.connect(package / 'database.sqlite3') as snapshot, sqlite3.connect(restored / 'snapshot/database.sqlite3') as recovered:
            for table in tables:
                assert snapshot.execute(f'SELECT * FROM {table} ORDER BY rowid').fetchall() == recovered.execute(f'SELECT * FROM {table} ORDER BY rowid').fetchall(), table
    finally:
        if child is not None and child.poll() is None:
            child.kill(); child.communicate(timeout=10)


def test_N_aggressive_policy_preserves_window_boundary_and_strategy(publication_env):
    from pam.calculation.inputs import HistoryWindow
    from pam.strategy.service import configuration
    e = publication_env
    previous = add(e, date(2020, 1, 1), '100')
    first = add(e, date(2020, 1, 2), '90')
    last = add(e, date(2020, 1, 3), '95')
    baseline = configuration(e['strategy'])
    window = HistoryWindow(e['source'].pk, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (previous.pk, first.pk, last.pk), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    captured = capture(e, windows=(window,))
    e['r'].configure_policy(e['r'].Policy('release-aggressive-N', observation_days=1, raw_body_days=1))
    for row in (previous, first, last):
        decision = e['service'].candidate(row.pk, NOW)
        assert not decision.eligible
        assert decision.reason in ('CURRENT_CALCULATION', 'REQUIRED_HISTORY_WINDOW')
        assert not e['service'].delete_observation(decision)
        assert e['m'].Observation.objects.filter(pk=row.pk, as_of_date=row.as_of_date).exists()
    assert captured.input_hash and configuration(e['strategy']) == baseline
    assert window.start == date(2020, 1, 2) and window.end == date(2020, 1, 3)
    assert window.boundary_ids == (previous.pk, first.pk, last.pk)
    assert window.required_complete is True and window.calculator == 'maximum_drawdown'


@pytest.mark.parametrize('protection', ['required', 'pinned', 'present'])
@pytest.mark.parametrize('fault', ['missing_file', 'rebound_file_set', 'rebound_pruned'])
def test_T_hash_rebound_missing_required_pinned_present_body_is_not_legal_pruning(env, tmp_path, protection, fault):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid
    from pam.backup.models import RestoreTestRecord
    from tests.integration.test_backup_restore import write_rebound_manifest
    row = add(env, body_required=protection == 'required')
    identity = row.evidence.body_id
    if protection == 'pinned':
        env['r'].pin_inputs('test-owner', 'release-required-body', [row.pk], pin_class='SOURCE_VALIDATION',
            reason='Synthetic release T', durable=True, require_body=True)
    root = tmp_path / 'packages'; root.mkdir(mode=0o700)
    record = create_local_backup(env['store'], root)
    package = root / record.package_name
    manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
    relative = f'bodies/{identity[:2]}/{identity}'
    (package / relative).unlink()
    if fault != 'missing_file':
        manifest['files'].pop(relative)
        (package / relative).parent.rmdir()
    if fault == 'rebound_pruned': manifest['bodies'][identity]['availability'] = 'PRUNED'
    # Rebind the durable manifest hash so restoration must check body semantics.
    write_rebound_manifest(record, package, manifest)
    rebound_hash = record.manifest_sha256
    restored = tmp_path / 'restored'; restored.mkdir(mode=0o700)
    with pytest.raises(RestoreInvalid): restore_local_backup(record, root, restored, 'must-refuse')
    assert RestoreTestRecord.objects.get(backup=record).status == 'FAILED'
    assert not (restored / 'must-refuse').exists()
    assert env['m'].RawBody.objects.get(pk=identity).availability == 'PRESENT'
    assert env['store'].read(identity) == b'official-fixture'
    assert record.manifest_sha256 == rebound_hash == hashlib.sha256((package / 'manifest.json').read_bytes()).hexdigest()
    with sqlite3.connect(package / 'database.sqlite3') as snapshot:
        assert snapshot.execute('SELECT availability FROM market_rawbody WHERE content_hash=?', (identity,)).fetchone() == ('PRESENT',)


@pytest.mark.parametrize('protection', ['required','pinned'])
def test_T_rebound_database_and_manifest_cannot_erase_required_body_protection(env, tmp_path, protection):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest
    row = add(env, body_required=protection == 'required')
    identity = row.evidence.body_id
    if protection == 'pinned':
        env['r'].pin_inputs('test-owner','release-T-protection',[row.pk],pin_class='SOURCE_VALIDATION',
            reason='Synthetic package corruption',durable=True,require_body=True)
    root = tmp_path / 'packages'; root.mkdir(mode=0o700)
    record = create_local_backup(env['store'],root)
    package = root / record.package_name
    relative = f'bodies/{identity[:2]}/{identity}'
    (package / relative).unlink()
    (package / relative).parent.rmdir()
    with sqlite3.connect(package / 'database.sqlite3') as corrupt:
        # Explicit corruption of the disposable backup only, including both
        # legal state-transition shapes, to reach the independent protection check.
        corrupt.create_function('pam_market_allowed',2,lambda *args:1)
        corrupt.execute("UPDATE market_rawbody SET availability='PRUNING',prune_intent=? WHERE content_hash=?", ('a'*32,identity))
        corrupt.execute("UPDATE market_rawbody SET availability='PRUNED' WHERE content_hash=?", (identity,))
    manifest = rebind_manifest(record,package)
    manifest['files'].pop(relative)
    manifest['bodies'][identity]['availability']='PRUNED'
    write_rebound_manifest(record,package,manifest)
    restored=tmp_path/'restored'; restored.mkdir(mode=0o700)
    with pytest.raises(RestoreInvalid,match='PRUNED evidence conflicts with required protection'):
        restore_local_backup(record,root,restored,'must-refuse')
    assert not (restored/'must-refuse').exists()
    assert env['m'].RawBody.objects.get(pk=identity).availability=='PRESENT'
    assert env['store'].read(identity)==b'official-fixture'
