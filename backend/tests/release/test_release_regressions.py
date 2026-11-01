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

from tests.api.conftest import asset_env, asset_browser
from tests.calculation.test_publication import publication_env, calculate_publish, capture
from tests.collector.test_retention_foundation import env, market_template, add, NOW


@pytest.fixture
def china_dividend_publication(asset_env):
    """Real held bucket/DCA and admitted official adapter; public bytes are synthetic."""
    from pam.accounts.models import (AccountConfirmation, DCAPlan, DCAPlanRevision, FundInstrument,
        Holding, HoldingRevision)
    from pam.core.transactions import run_short_write, bump_generation
    from pam.market.adapters.fund_nav import FundNAVAdapter
    from tests.collector.test_fund_nav import Client, html
    e = asset_env
    def seed():
        confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='equity')
        holding = Holding.objects.create(owner=e['owner'], module='equity', bucket='china_low_vol_dividend',
            fund=FundInstrument.objects.create(fund_code='020602'))
        held = HoldingRevision.objects.create(holding=holding, confirmation=confirmation,
            logical_entity_type='holding', logical_entity_id=holding.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', units_scaled=100000000, total_cost_minor=10000,
            pending_kind='NONE', conflict_status='CLEAR', operation='CREATE')
        plan = DCAPlan.objects.create(holding=holding, owner=holding.owner,
            module=holding.module, fund=holding.fund)
        DCAPlanRevision.objects.create(plan=plan, confirmation=confirmation,
            logical_entity_type='dca_plan', logical_entity_id=plan.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', amount_minor=12345, frequency_kind='MONTHLY',
            active=True, effective_date=date(2026, 10, 1))
        candidate = FundInstrument.objects.create(fund_code='UNHELD-DIVIDEND')
        bump_generation()
        return held, candidate
    held, candidate = run_short_write(seed)
    nav = FundNAVAdapter(e['store'], e['owners'], client=Client(
        html('020602', day='2026-10-09', unit='1.25', cumulative='1.75'), fetched_at=NOW)).refresh('020602', now=NOW)
    assert nav.rows and nav.nav.as_of_date == date(2026, 10, 9)
    _, _, publication = calculate_publish(e, observation_ids=(nav.rows[0].pk,))
    return dict(e, held_china=held, unheld_candidate=candidate, official_nav=nav.rows[0], publication=publication)


def test_EQ004_held_china_dividend_has_active_dca_and_dated_official_nav(china_dividend_publication, asset_browser):
    e = china_dividend_publication
    response = asset_browser.get('/api/v1/equity/')
    assert response.status_code == 200
    envelope = response.json(); data = envelope['data']
    held = next(row for row in data['holdings'] if row['asset_code'] == '020602')
    assert held['holding_id'] == str(e['held_china'].holding_id)
    assert held['classification'] == 'china_low_vol_dividend' and held['units'] == '100'
    plans = [p for p in data['dca_plans'] if p['holding_id'] == held['holding_id']]
    assert len(plans) == 1 and plans[0]['active'] is True
    assert plans[0]['amount'] == '123.45' and plans[0]['frequency_kind'] == 'MONTHLY'
    assert plans[0]['effective_date'] == '2026-10-01' and plans[0]['as_of_date'] == '2026-10-12'
    nav = held['nav']
    assert nav['value'] == '1.25' and nav['currency'] == 'CNY' and nav['as_of_date'] == '2026-10-09'
    assert nav['observation_id'] == str(e['official_nav'].pk) and nav['valuation_binding'] == 'IN_CURRENT_RUN'
    assert nav['source_refs'] == [{'id': str(e['official_nav'].source_id),
        'identifier': 'official-nav-020602', 'version': 'SOURCE01-WU013-v1'}]
    assert held['market_value']['value'] == '125' and held['market_value']['provenance']
    assert envelope['valuation_date'] == '2026-10-12' and envelope['run_id'] == str(e['publication'].run_id)


def test_EQ004_unheld_dividend_candidate_never_enters_holdings_nav_dca_or_whole_market_pool(china_dividend_publication, asset_browser):
    e = china_dividend_publication
    from pam.accounts.models import FundInstrument, Holding, DCAPlan
    assert FundInstrument.objects.filter(pk=e['unheld_candidate'].pk).exists()
    assert not Holding.objects.filter(fund=e['unheld_candidate']).exists()
    assert not DCAPlan.objects.filter(holding__fund=e['unheld_candidate']).exists()
    data = asset_browser.get('/api/v1/equity/').json()['data']
    assert 'UNHELD-DIVIDEND' not in {h['asset_code'] for h in data['holdings']}
    assert str(e['unheld_candidate'].pk) not in {h['asset_id'] for h in data['holdings']}
    assert {p['holding_id'] for p in data['dca_plans']} <= {h['holding_id'] for h in data['holdings']}
    assert {n['holding_id'] for n in data['nav']} == {h['holding_id'] for h in data['holdings']}
    response = asset_browser.get('/api/v1/equity/fund-pool/?bucket=china_low_vol_dividend')
    assert response.status_code == 400 and response.json()['code'] == 'FUND_POOL_NOT_APPLICABLE'
    pool = asset_browser.get('/api/v1/equity/fund-pool/').json()['data']
    assert all(row['target_index'] in ('sp500', 'nasdaq100') for row in pool['members'])
    assert not {'020602', 'UNHELD-DIVIDEND'} & {row['share_code'] for row in pool['members']}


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


def test_N_aggressive_policy_preserves_window_boundary_and_strategy(asset_env, asset_browser):
    from pam.calculation.inputs import HistoryWindow
    from pam.calculation.publication import CurrentAssessmentView
    from pam.api.system_retention import retention_policy
    from pam.strategy.service import configuration
    e = asset_env
    previous = add(e, date(2020, 1, 1), '100')
    first = add(e, date(2020, 1, 2), '90')
    last = add(e, date(2020, 1, 5), '95')
    baseline = configuration(e['strategy'])
    window = HistoryWindow(e['source'].pk, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (previous.pk, first.pk, last.pk), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    captured, _, _ = calculate_publish(e, windows=(window,))
    before = CurrentAssessmentView(e['owner'].pk).get()
    pins = list(e['m'].RetentionPin.objects.order_by('pk').values())
    observations = list(e['m'].Observation.objects.order_by('pk').values())
    e['r'].configure_policy(e['r'].Policy('release-aggressive-N', observation_days=1, raw_body_days=1))
    current = retention_policy()
    assert current['status'] == 'DEGRADED' and current['reason'] == 'RETENTION_WINDOW_CONFLICT'
    for route in ('health', 'settings'):
        response = asset_browser.get('/api/v1/system/' + route + '/')
        assert response.status_code == 200 and response['Cache-Control'] == 'no-store'
        data = response.json()['data']
        actual = data['retention_maintenance']['current_policy'] if route == 'health' else data['retention_policy']
        assert actual == current and actual['config']['observation_days'] == 1
    for row in (previous, first, last):
        decision = e['service'].candidate(row.pk, NOW)
        assert not decision.eligible
        assert decision.reason in ('CURRENT_CALCULATION', 'REQUIRED_HISTORY_WINDOW')
        assert not e['service'].delete_observation(decision)
        assert e['m'].Observation.objects.filter(pk=row.pk, as_of_date=row.as_of_date).exists()
    assert captured.input_hash and configuration(e['strategy']) == baseline
    assert window.start == date(2020, 1, 2) and window.end == date(2020, 1, 5)
    assert window.boundary_ids == (previous.pk, first.pk, last.pk)
    assert window.required_complete is True and window.calculator == 'maximum_drawdown'
    assert list(e['m'].RetentionPin.objects.order_by('pk').values()) == pins
    assert list(e['m'].Observation.objects.order_by('pk').values()) == observations
    assert CurrentAssessmentView(e['owner'].pk).get() == before


@pytest.mark.parametrize('days,overrides,released,status', [
    (3, None, False, 'HEALTHY'), (1, {'nav': 3}, False, 'HEALTHY'),
    (3, {'nav': 1}, False, 'DEGRADED'), (1, None, True, 'HEALTHY')])
def test_N_policy_diagnostic_honors_category_boundary_and_released_window(publication_env, days, overrides, released, status):
    from pam.calculation.inputs import HistoryWindow, release_capture
    from pam.api.system_retention import retention_policy
    e = publication_env
    first = add(e, date(2020, 1, 2), '90'); last = add(e, date(2020, 1, 5), '95')
    window = HistoryWindow(e['source'].pk, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (first.pk, last.pk), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    captured = capture(e, windows=(window,))
    if released: release_capture(captured.id, e['owners'], reason='Synthetic closed release window')
    e['r'].configure_policy(e['r'].Policy('release-N-boundary', observation_days=days, observation_overrides=overrides))
    current = retention_policy()
    assert current['status'] == status
    assert current['reason'] == ('RETENTION_WINDOW_CONFLICT' if status == 'DEGRADED' else None)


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
