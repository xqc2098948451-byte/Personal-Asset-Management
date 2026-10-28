"""Synthetic SQLite coverage; fake age is an explicit test-only boundary."""
from contextlib import closing, ExitStack
from datetime import timedelta
from io import StringIO
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import pytest
from django.core.management import call_command, CommandError
from django.db import connection
from django.utils import timezone
from tests.collector.test_retention_foundation import env, market_template, add


@pytest.fixture
def trial(env, tmp_path, tmp_path_factory, monkeypatch):
    from pam.backup import trial as module
    from django.contrib.auth import get_user_model
    # Keep Windows development paths below MAX_PATH, including restored body hashes.
    root = tmp_path_factory.mktemp('tb')
    data = root / 'data'
    packages, restores, reports = [data / name for name in ('trial-backups', 'trial-restores', 'trial-reports')]
    for path in (packages, restores, reports):
        path.mkdir(parents=True, mode=0o700)
    from pam.market.evidence import BodyStore
    env['store'] = BodyStore(data / 'raw-bodies')
    owner = get_user_model().objects.create_user(username='trial-synthetic-fixture')
    profile = SimpleNamespace(db_path=env['db'], data_root=data, test_root=root,
        config_root=root / 'config', profile_sha256='a'*64, scope_sha256='b'*64,
        rc_manifest_sha256='c'*64, synthetic_owner_id=owner.pk,
        backup=dict(package_root=str(packages), restore_root=str(restores),
            recipient='age1' + 'q'*58, max_ready_packages=3, max_backup_bytes=128*1024*1024),
        monitor=dict(report_root=str(reports)), limits=dict(minimum_free_bytes=0))
    monkeypatch.setattr(module, 'assert_trial_operation_allowed', lambda profile, **kwargs: None)
    executable = tmp_path / 'fake-age-test-only'
    executable.write_bytes(b'Explicit fake age fixture; never executed')
    executable.chmod(0o700)
    monkeypatch.setattr(module, 'AGE_EXECUTABLE', executable)
    # Test transport only: archive bytes stay intact; this proves no cryptography.
    def fake_age(executable, arguments):
        args = list(map(str, arguments))
        destination = Path(args[args.index('-o') + 1])
        source = Path(args[-1])
        if args[0] == '-r':
            destination.write_bytes(b'age-encryption.org/v1\n' + source.read_bytes())
        else:
            if Path(args[args.index('-i') + 1]).read_text() != 'TEST IDENTITY':
                from pam.backup.encryption import EncryptionError
                raise EncryptionError('test-only wrong identity')
            destination.write_bytes(source.read_bytes().split(b'\n', 1)[1])
    monkeypatch.setattr('pam.backup.encryption._age', fake_age)
    return SimpleNamespace(module=module, profile=profile, packages=packages, restores=restores,
        reports=reports, env=env)


def test_backup_without_identity_publishes_cipher_and_never_claims_restore(trial):
    from pam.backup.models import BackupRecord
    add(trial.env, body=b'trial synthetic immutable market evidence')
    report = trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'])
    record = BackupRecord.objects.get(pk=report['backup_id'])
    assert record.owner_id == trial.profile.synthetic_owner_id
    assert report['synthetic_owner_id'] == trial.profile.synthetic_owner_id
    assert report['status'] == 'BACKUP_ENCRYPTED_LOCAL_ONLY'
    assert report['restore_status'] == 'NOT_RUN_IDENTITY_NOT_PROVIDED'
    assert report['copy_scope'] == 'LOCAL_ONLY'
    assert report['failure_domain'] == 'NO_INDEPENDENT_FAILURE_DOMAIN'
    assert report['formal_gate5'] == 'BLOCKED_INDEPENDENT_COPY'
    assert report['intentional_scheduler_outage'] is True
    assert report['snapshot_row_counts']['market_observation'] == 1
    assert (trial.packages / (record.pk.hex + '.age')).is_file()
    assert not list(trial.restores.iterdir())
    saved = json.loads(next(trial.reports.glob('trial-backup-*.json')).read_bytes())
    assert saved == report
    assert 'identity_path' not in json.dumps(report)


def test_encrypted_restore_checks_sanitize_and_all_business_table_hashes(trial, tmp_path):
    from pam.backup.models import RestoreTestRecord
    from pam.jobs.models import JobDefinition
    from django.contrib.sessions.models import Session
    observation = add(trial.env, body=b'trial synthetic preserved body')
    job = JobDefinition.objects.create(job_key='fixture', handler_key='fixture',
        enabled=True, start_at=timezone.now(), interval_seconds=600)
    Session.objects.create(session_key='test-synthetic-session', session_data='secret-fixture',
        expire_date=timezone.now() + timedelta(hours=1))
    identity = tmp_path / 'ephemeral-test-key'
    identity.write_text('TEST IDENTITY')
    identity.chmod(0o600)
    report = trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'], identity_path=identity)
    assert report['status'] == 'PASS_LOCAL_RESTORE'
    assert report['restore_status'] == 'PASS'
    assert RestoreTestRecord.objects.get(pk=report['restore_id']).owner_id == trial.profile.synthetic_owner_id
    assert report['business_sha256_before'] == report['business_sha256_after']
    body_hash = observation.evidence.body_id
    assert (trial.restores / report['restore_target'] / 'bodies' / body_hash[:2] / body_hash).read_bytes() == b'trial synthetic preserved body'
    assert report['restored_row_counts']['market_observation'] == 1
    assert report['integrity'] == {'foreign_keys': True, 'sqlite': True, 'sanitize': True}
    target = trial.restores / report['restore_target']
    assert json.loads((target / 'RESTORE_DISABLED.json').read_bytes()) == {
        'collectors': False, 'external_requests': False, 'scheduler': False}
    with closing(sqlite3.connect(target / 'database.sqlite3')) as restored:
        assert restored.execute('SELECT COUNT(*) FROM django_session').fetchone() == (0,)
        assert restored.execute('SELECT enabled FROM jobs_jobdefinition').fetchone() == (0,)
        assert restored.execute('SELECT config_version FROM jobs_jobdefinition').fetchone() == (2,)
        assert restored.execute('SELECT COUNT(*) FROM backup_backuplease WHERE active != 0').fetchone() == (0,)
    job.refresh_from_db()
    assert job.enabled is True
    assert Session.objects.count() == 1
    assert str(identity) not in json.dumps(report)
    assert 'secret-fixture' not in json.dumps(report)


def test_restore_refuses_enabled_job_at_configuration_version_limit(trial, tmp_path):
    from pam.backup.models import RestoreTestRecord
    from pam.jobs.models import JobDefinition
    JobDefinition.objects.create(job_key='limit-fixture', handler_key='fixture',
        enabled=True, config_version=9223372036854775807,
        start_at=timezone.now(), interval_seconds=600)
    identity = tmp_path / 'ephemeral-test-key'
    identity.write_text('TEST IDENTITY')
    identity.chmod(0o600)
    with pytest.raises(trial.module.TrialBackupError):
        trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'], identity_path=identity)
    assert RestoreTestRecord.objects.get().status == 'FAILED'
    assert not list(trial.restores.glob('trial-*'))


def test_restore_keeps_disabled_job_configuration_version(trial, tmp_path):
    from pam.jobs.models import JobDefinition
    JobDefinition.objects.create(job_key='disabled-fixture', handler_key='fixture',
        enabled=False, config_version=7, start_at=timezone.now(), interval_seconds=600)
    identity = tmp_path / 'ephemeral-test-key'
    identity.write_text('TEST IDENTITY')
    identity.chmod(0o600)
    report = trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'], identity_path=identity)
    with closing(sqlite3.connect(trial.restores / report['restore_target'] / 'database.sqlite3')) as restored:
        assert restored.execute('SELECT enabled,config_version FROM jobs_jobdefinition').fetchone() == (0, 7)


@pytest.mark.parametrize('fault', ['db_mismatch', 'ready_cap', 'byte_cap', 'free_space', 'scheduler_lease', 'backup_lease', 'running_job', 'running_attempt', 'scheduler_process', 'check_process', 'stop_scope'])
def test_preflight_refuses_without_new_backup_record_or_deleting_good_data(trial, fault, monkeypatch):
    from pam.backup.models import BackupRecord
    from pam.backup.package import acquire_lease
    from pam.jobs.models import JobDefinition, JobRun, JobAttempt, SchedulerLease
    from pam.jobs.lease import ProcessLock
    good = trial.packages / 'previous-good.txt'
    good.write_bytes(b'retain this exact backup')
    lock = None
    if fault == 'db_mismatch':
        trial.profile.db_path = trial.profile.data_root / 'wrong.sqlite3'
    elif fault == 'ready_cap':
        for index in range(3):
            BackupRecord.objects.create(status='READY', package_name=str(index))
    elif fault == 'byte_cap':
        trial.profile.backup['max_backup_bytes'] = 1024
    elif fault == 'free_space':
        trial.profile.limits['minimum_free_bytes'] = 2**63
    elif fault == 'scheduler_lease':
        SchedulerLease.objects.create(owner='fixture-live', expires_at=timezone.now()+timedelta(seconds=30))
    elif fault == 'backup_lease':
        acquire_lease(BackupRecord.objects.create(status='RUNNING'))
    elif fault in ('running_job', 'running_attempt'):
        job = JobDefinition.objects.create(job_key='fixture', handler_key='fixture',
            enabled=True, start_at=timezone.now(), interval_seconds=600)
        run = JobRun.objects.create(definition=job, scheduled_slot=timezone.now(),
            config_version=1, status='RUNNING' if fault == 'running_job' else 'SUCCEEDED')
        if fault == 'running_attempt':
            JobAttempt.objects.create(run=run, number=1, owner='live', fencing_generation=1,
                started_at=timezone.now(), status='RUNNING')
    elif fault in ('scheduler_process', 'check_process'):
        suffix = '.scheduler.lock' if fault == 'scheduler_process' else '.trial-backup.lock'
        lock = ProcessLock(Path(str(connection.settings_dict['NAME']) + suffix))
    else:
        def stopped(*args, **kwargs):
            raise ValueError('synthetic STOP')
        monkeypatch.setattr(trial.module, 'assert_trial_operation_allowed', stopped)
    before = BackupRecord.objects.count()
    with ExitStack() as stack:
        if lock:
            stack.enter_context(lock)
        with pytest.raises(trial.module.TrialBackupError):
            trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'])
    assert BackupRecord.objects.count() == before
    assert good.read_bytes() == b'retain this exact backup'
    assert not list(trial.restores.iterdir())


def test_restore_wrong_key_is_failed_and_reports_do_not_leak_identity(trial, tmp_path):
    identity = tmp_path / 'wrong-key-secret-name'
    identity.write_text('WRONG')
    identity.chmod(0o600)
    with pytest.raises(trial.module.TrialBackupError) as error:
        trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'], identity_path=identity)
    assert str(identity) not in str(error.value)
    assert not list(trial.restores.glob('trial-*'))


def test_command_rejects_noncanonical_profile_without_touching_backup(tmp_path):
    output = StringIO()
    with pytest.raises(CommandError):
        call_command('trial_backup_check', trial_profile=str(tmp_path / 'not-profile.json'), stdout=output)
    assert not list(tmp_path.iterdir())


def test_command_uses_central_loader_and_emits_private_sanitized_result(trial, monkeypatch):
    from pam.jobs.management.commands import trial_backup_check as command
    monkeypatch.setattr(command, 'load_trial_profile', lambda config_root, test_root: trial.profile
        if config_root == trial.profile.config_root and test_root == trial.profile.test_root else None)
    output = StringIO()
    call_command('trial_backup_check', trial_profile=str(trial.profile.config_root / 'trial-profile.json'), stdout=output)
    result = json.loads(output.getvalue())
    assert result['status'] == 'BACKUP_ENCRYPTED_LOCAL_ONLY'
    assert result['rc_manifest_sha256'] == 'c'*64


@pytest.mark.parametrize('fault', ['identity_inside_trial', 'identity_oversized', 'body_root_mismatch', 'age_missing', 'roots_overlap'])
def test_unapproved_paths_fail_before_creating_backup(trial, tmp_path, fault):
    from pam.backup.models import BackupRecord
    identity = None
    if fault.startswith('identity_'):
        identity = (trial.profile.test_root if fault == 'identity_inside_trial' else tmp_path) / 'ephemeral-key'
        identity.write_bytes(b'x' * (4097 if fault == 'identity_oversized' else 1))
        identity.chmod(0o600)
    elif fault == 'body_root_mismatch':
        from pam.market.evidence import BodyStore
        trial.env['store'] = BodyStore(tmp_path / 'other-root')
    elif fault == 'age_missing':
        trial.module.AGE_EXECUTABLE.unlink()
    else:
        trial.profile.backup['restore_root'] = str(trial.packages)
    with pytest.raises(trial.module.TrialBackupError):
        trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'], identity_path=identity)
    assert BackupRecord.objects.count() == 0


def test_scope_is_rechecked_before_encryption_and_preserves_ready_package(trial, monkeypatch):
    from pam.backup.models import BackupRecord
    # Once the primitive publishes a package, emulate a STOP/scope revocation.
    def gate(profile, **kwargs):
        if BackupRecord.objects.filter(status='READY').exists():
            raise ValueError('revoked fixture')
    monkeypatch.setattr(trial.module, 'assert_trial_operation_allowed', gate)
    with pytest.raises(trial.module.TrialBackupError):
        trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'])
    record = BackupRecord.objects.get()
    assert record.status == 'READY'
    assert (trial.packages / record.package_name / 'database.sqlite3').is_file()
    assert not list(trial.packages.glob('*.age'))
    assert not list(trial.reports.iterdir())


def test_business_mutation_after_restore_is_detected(trial, tmp_path, monkeypatch):
    from pam.backup.models import BackupRecord
    original = trial.module.restore_encrypted_package
    def mutate_after_verified_restore(record, packages, restores, target, identity, **kwargs):
        result = original(record, packages, restores, target, identity, **kwargs)
        with closing(sqlite3.connect(restores / target / 'database.sqlite3')) as copied:
            copied.execute('UPDATE core_systemstate SET data_generation=data_generation+1')
            copied.commit()
        return result
    monkeypatch.setattr(trial.module, 'restore_encrypted_package', mutate_after_verified_restore)
    identity = tmp_path / 'ephemeral-test-key'
    identity.write_text('TEST IDENTITY')
    identity.chmod(0o600)
    with pytest.raises(trial.module.TrialBackupError, match='BUSINESS_HASH_MISMATCH'):
        trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'], identity_path=identity)
    assert BackupRecord.objects.get().status == 'READY'
    assert not list(trial.reports.iterdir())


def test_unreadable_existing_storage_is_not_counted_as_free_capacity(trial, monkeypatch):
    from pam.backup.models import BackupRecord
    def unreadable_walk(root, **kwargs):
        handler = kwargs.get('onerror')
        if handler:
            handler(PermissionError('test private inaccessible directory'))
        return iter(())
    monkeypatch.setattr(trial.module.os, 'walk', unreadable_walk)
    with pytest.raises(trial.module.TrialBackupError):
        trial.module.run_trial_backup_check(trial.profile, store=trial.env['store'])
    assert BackupRecord.objects.count() == 0


