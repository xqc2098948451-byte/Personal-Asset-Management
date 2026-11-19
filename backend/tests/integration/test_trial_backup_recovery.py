"""Real disk/lock regression for abandoned leases; crypto remains fake-age only."""
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import pytest
from django.utils import timezone

from tests.integration.test_trial_v2 import runtime_profile, history_env, env, market_template, fake_age


def test_timed_out_restore_requires_exact_drained_operation_and_reuses_pair(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord, RestoreTestRecord
    from pam.config.trial_lifecycle import atomic_private_json

    profile = runtime_profile
    publish = b.publish_verified_market_current
    def interrupt(pair, *args, owner, **kwargs):
        personal = RestoreTestRecord.objects.create(backup=pair.personal_record, owner=owner,
            status='PASS', finished_at=timezone.now(), started_at=timezone.now()-timedelta(seconds=1),
            integrity={'snapshot_id': pair.snapshot_id, 'personal_hash': pair.personal_hash,
                       'source_snapshot_sha256': pair.source_snapshot_sha256})
        market = RestoreTestRecord.objects.create(backup=pair.market_record, owner=owner)
        operation = uuid4()
        out = Path(profile.monitor['report_root']) / ('backup-native-' + operation.hex)
        out.mkdir()
        finished = timezone.now().isoformat()
        worker = dict(kind='PAMTrialBackupBridgeResultV2', mode='daily', operation_id=str(operation),
            profile_sha256=profile.profile_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
            exit_code=1, finished_at=finished,
            diagnostic=dict(phase='RUN_APPLICATION', category='BACKUP_APPLICATION_TIMEOUT', elapsed_ms=1770000))
        atomic_private_json(out/'result.json', worker)
        atomic_private_json(out/'supervisor-result.json', dict(operation_id=str(operation), exit_code=1,
            own_scope_drained=True, own_window_removed=True, finished_at=timezone.now().isoformat()))
        proof.update(kind='PAMTrialRestoreInterruptionV1', restore_id=str(market.pk), operation_id=str(operation),
            personal_backup_id=str(personal.backup_id), market_backup_id=str(market.backup_id),
            personal_restore_id=str(personal.pk), worker_sha256=sha256((out/'result.json').read_bytes()).hexdigest(),
            supervisor_sha256=sha256((out/'supervisor-result.json').read_bytes()).hexdigest())
        raise RuntimeError('interrupted')
    proof = {}
    monkeypatch.setattr(b, 'publish_verified_market_current', interrupt)
    with pytest.raises(b.TrialBackupError):
        b.run_trial_backup_v2(profile)
    monkeypatch.setattr(b, 'publish_verified_market_current', publish)
    path = profile.config_root/'backup-restore-interruption'/(proof['restore_id'] + '.json')
    path.parent.mkdir(parents=True)
    original_day = b.local_day()
    monkeypatch.setattr(b, 'local_day', lambda: '2099-01-03')
    for bad in (None, dict(proof, supervisor_sha256='0' * 64), dict(proof, personal_restore_id=str(uuid4()))):
        if bad:
            atomic_private_json(path, bad)
        with pytest.raises(b.TrialBackupError, match='TRIAL_RESTORE_OWNERSHIP_UNPROVEN'):
            b.run_trial_backup_v2(profile)
        assert BackupRecord.objects.count() == 2
        assert RestoreTestRecord.objects.get(pk=proof['restore_id']).status == 'RUNNING'
    atomic_private_json(path, proof)
    monkeypatch.setattr(b, 'local_day', lambda: original_day)
    recovered = b.run_trial_backup_v2(profile)
    assert recovered['current']['backup_id'] == proof['market_backup_id']
    orphan = RestoreTestRecord.objects.get(pk=proof['restore_id'])
    assert (orphan.status, orphan.error_category, orphan.integrity) == ('FAILED', 'INTERRUPTED_BACKUP_TIMEOUT', {})
    assert orphan.finished_at is not None
    assert RestoreTestRecord.objects.get(pk=proof['personal_restore_id']).status == 'PASS'
    assert BackupRecord.objects.count() == 2


def test_v2_reaches_existing_abandoned_lease_recovery(runtime_profile, fake_age):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord, BackupLease
    from pam.backup.package import acquire_lease
    old = BackupRecord.objects.create(status='RUNNING')
    acquire_lease(old)
    partial = Path(runtime_profile.backup['package_root']) / ('.partial-' + old.pk.hex + '-retained')
    partial.mkdir(mode=0o700)
    (partial / 'diagnostic').write_bytes(b'original interrupted staging')
    report = b.run_trial_backup_v2(runtime_profile)
    assert report['status'] == 'BACKUP_ENCRYPTED_LOCAL_ONLY'
    old.refresh_from_db()
    assert old.status == 'FAILED'
    assert old.error_category == 'INTERRUPTED_STAGING_RETAINED'
    assert (partial / 'diagnostic').read_bytes() == b'original interrupted staging'
    assert not BackupLease.objects.get(pk=1).active


@pytest.mark.parametrize('actor', ['scheduler_lease', 'run', 'attempt'])
def test_v2_never_reclaims_lease_with_live_execution(runtime_profile, fake_age, actor):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord, BackupLease
    from pam.backup.package import acquire_lease
    from pam.jobs.models import SchedulerLease, JobDefinition, JobRun, JobAttempt
    old = BackupRecord.objects.create(status='RUNNING')
    acquire_lease(old)
    if actor == 'scheduler_lease':
        SchedulerLease.objects.create(owner='live', expires_at=timezone.now()+timedelta(seconds=30))
    else:
        job = JobDefinition.objects.create(job_key='live', handler_key='live', start_at=timezone.now(), interval_seconds=60)
        run = JobRun.objects.create(definition=job, scheduled_slot=timezone.now(), config_version=1,
            status='RUNNING' if actor == 'run' else 'SUCCEEDED')
        if actor == 'attempt':
            JobAttempt.objects.create(run=run, number=1, owner='live', fencing_generation=1,
                started_at=timezone.now(), status='RUNNING')
    with pytest.raises(b.TrialBackupError, match='TRIAL_EXECUTION_OWNERSHIP_ACTIVE'):
        b.run_trial_backup_v2(runtime_profile)
    old.refresh_from_db()
    assert old.status == 'RUNNING' and old.finished_at is None
    assert BackupLease.objects.get(pk=1).active
    assert BackupRecord.objects.count() == 1


def test_v2_refuses_ambiguous_lease_without_mutating_history(runtime_profile, fake_age):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord, BackupLease
    from pam.backup.package import acquire_lease
    old = BackupRecord.objects.create(status='READY')
    acquire_lease(old)
    with pytest.raises(b.TrialBackupError):
        b.run_trial_backup_v2(runtime_profile)
    old.refresh_from_db()
    assert old.status == 'READY' and BackupLease.objects.get(pk=1).active
    assert BackupRecord.objects.count() == 1


@pytest.mark.parametrize('suffix', ['.scheduler.lock', '.trial-backup.lock'])
def test_v2_cannot_reclaim_without_both_process_locks(runtime_profile, fake_age, suffix):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord, BackupLease
    from pam.backup.package import acquire_lease
    from pam.jobs.lease import ProcessLock
    old = BackupRecord.objects.create(status='RUNNING')
    acquire_lease(old)
    db = runtime_profile.db_path
    with ProcessLock(db.with_name(db.name+suffix)):
        with pytest.raises(b.TrialBackupError):
            b.run_trial_backup_v2(runtime_profile)
    old.refresh_from_db()
    assert old.status == 'RUNNING' and BackupLease.objects.get(pk=1).active
