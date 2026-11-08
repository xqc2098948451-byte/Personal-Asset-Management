"""Real disk/lock regression for abandoned leases; crypto remains fake-age only."""
from datetime import timedelta
from pathlib import Path

import pytest
from django.utils import timezone

from tests.integration.test_trial_v2 import runtime_profile, history_env, env, market_template, fake_age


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
