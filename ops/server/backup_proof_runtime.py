"""Explicit nonproduction backup proof overlay and one allocated-point completion.

The sealed base stays intact. No network source, backup allocation, encryption,
or caller-supplied restore proof is performed by the fixed completion role.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from uuid import UUID, uuid4

ROOT = Path('/home/pamtest/pam-wu040')
BASE = ROOT / 'releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800'
PROFILE = 'a50ee89f5a461326778fa06522c69399171c22303d631e3b2f3c3c47150774d6'
MONTH = '452499bcba447fce4c15df5e8af7583ed5bc6449d8df194174d678627ba19208'
COMPLETE_UNIT = 'pam-backup-publication-complete-20261031.service'
REPAIR = dict(personal='bfcfee257ec741a8b7dca028b72b28e5', market='02022bb336a74d3682f4e34972a2048c',
    personal_manifest='5c1e830e2d93c06983b0eab7532bcaf268bb301f948b68193915d75aaf7ead5d',
    market_manifest='c4efd2c395eb4d278d3bf311e7124202d1ec66a69b3a3905fb50682c9cd96c5d',
    personal_cipher='e66d333233d53ca1810b9b51c89ac41f0eb839721df55e218d75b9d0a956c6ac',
    market_cipher='6baf4046c1ce222a462624cdea3f49dfcf3b11447067e339e429f1f79d612f85',
    restore='c1637777520143f8bb585d59325f5987', target='daily-fed02ff304874c529d5b9ee3c57b680e',
    previous='6a5b42a4e359026126692eae1c923cb5648ea38d75645bf672812abf629bb5ee',
    good_report='d076c10f2506ac075ef9c401336d223e34ee0ba61fbe3ac0ddefb35150f706e4',
    failure='fc1627b5965e671b9f1b0b78b53a6b0c0187975a739d42088c8f7f0c92e08d70',
    original_daily_invocation='da0909fb729e4d72a27d9d900a78ba0f')


def need(ok, code):
    if not ok:
        raise ValueError(code)


def private(path):
    need(not any(p.is_symlink() for p in (path, *path.parents)), 'PROVIDER_LINK')
    s = path.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_uid == 1006 and s.st_nlink == 1 and s.st_size <= 512 * 1024,
         'PROVIDER_PRIVATE_FILE')
    return path.read_bytes()


def verify_manifest(digest):
    provider = Path(__file__).parent
    need(provider.parent == ROOT / 'releases' and re.fullmatch('backup-proof-[0-9a-f]{40}', provider.name), 'PROVIDER_ROOT')
    raw = private(provider / 'manifest.json')
    need(sha256(raw).hexdigest() == digest, 'PROVIDER_MANIFEST_CHANGED')
    m = json.loads(raw)
    need(set(m) == {'kind', 'source_commit', 'base_release', 'profile_sha256', 'month_sha256', 'files', 'base_files', 'repair', 'control_root', 'expires_at', 'backup_reservation_limit_bytes'}, 'PROVIDER_FIELDS')
    need(m['kind'] == 'PAMBackupProofOverlayV1' and m['source_commit'] == provider.name.removeprefix('backup-proof-')
         and m['base_release'] == str(BASE) and m['profile_sha256'] == PROFILE and m['month_sha256'] == MONTH
         and m['repair'] == REPAIR and m['control_root'] == str(ROOT / 'config/backup-proof-complete-20261031-0c643f20')
         and m['expires_at'] == '2026-11-29T16:08:51.590327+00:00'
         and m['backup_reservation_limit_bytes'] == 3 * 1024**3, 'PROVIDER_SCOPE')
    need(datetime.now(timezone.utc) < datetime.fromisoformat(m['expires_at']), 'PROVIDER_EXPIRED')
    need(set(m['files']) == {'runtime.py', 'retirement.py'}, 'PROVIDER_FILE_SET')
    for name, info in m['files'].items():
        value = private(provider / name)
        need(set(info) == {'sha256', 'size'} and len(value) == info['size'] and sha256(value).hexdigest() == info['sha256'], 'PROVIDER_FILE_CHANGED')
    need(set(m['base_files']) == {'backend/pam/config/trial_backup_bridge.py', 'backend/pam/config/trial_backup_finish.py',
         'backend/pam/backup/trial_v2.py', 'backend/pam/backup/retirement.py'}, 'PROVIDER_BASE_FILE_SET')
    for name, expected in m['base_files'].items():
        need(sha256(private(BASE / name)).hexdigest() == expected, 'SEALED_BASE_CHANGED')
    for name, expected in [('trial-profile.json', PROFILE), ('test-lifetime.json', MONTH)]:
        need(sha256(private(ROOT / 'config' / name)).hexdigest() == expected, 'PROVIDER_BINDING_CHANGED')
    return m


def load_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def reserved_capacity(original, profile, packages, restores, *, reserve, new_point=False):
    # Keep the original actual-occupancy, point-count and replacement checks.
    # Only the conservative preflight reservation envelope is raised by Owner.
    used = original(profile, packages, restores, reserve=0, new_point=new_point)
    if reserve:
        from pam.backup.trial import TrialBackupError
        if type(reserve) is not int or reserve <= 0 or used + reserve > 3 * 1024**3:
            raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
        if not all(shutil.disk_usage(path).free >= reserve + profile.limits['minimum_free_bytes'] for path in (packages, restores)):
            raise TrialBackupError('TRIAL_MINIMUM_FREE_CAPACITY')
    return used


def install_proof():
    sys.path.insert(0, str(BASE / 'backend'))
    import django
    django.setup()
    need('pam.backup.retirement' not in sys.modules, 'PROOF_ALREADY_IMPORTED')
    module = load_file('pam.backup.retirement', Path(__file__).parent / 'retirement.py')
    import pam.backup
    pam.backup.retirement = module
    from pam.backup import trial_v2
    original = trial_v2._capacity
    trial_v2._capacity = lambda profile, packages, restores, *, reserve, new_point=False: reserved_capacity(
        original, profile, packages, restores, reserve=reserve, new_point=new_point)


def redirect(argv, old, replacement):
    need(argv.count(str(old)) == 1, 'BASE_BACKUP_ARGV_CHANGED')
    i = argv.index(str(old))
    return [*argv[:i], *replacement, *argv[i + 1:]]


def bridge(digest, args):
    base = load_file('_pam_original_backup_bridge', BASE / 'backend/pam/config/trial_backup_bridge.py')
    base.UNITS = dict(base.UNITS, complete=COMPLETE_UNIT)
    child, worker, application = base.child_argv, base.worker_argv, base.application_env
    runtime = str(Path(__file__))
    def child_argv(mode, operation, parent):
        return redirect(child(mode, operation, parent), BASE / 'backend/pam/config/trial_backup_bridge.py',
                        [runtime, '--manifest-sha', digest, 'bridge'])
    def worker_argv(mode):
        if mode == 'complete':
            return [str(base.PYTHON), '-I', '-B', runtime, '--manifest-sha', digest, 'complete']
        return redirect(worker(mode), BASE / 'backend/manage.py', [runtime, '--manifest-sha', digest, 'manage'])
    def application_env():
        env = application()
        if '--worker' in args and args[args.index('--mode') + 1] == 'complete':
            env['PAM_TEST_CGROUP_VIEW_PID'] = str(int(args[args.index('--supervisor-pid') + 1]))
            env['PAM_BACKUP_COMPLETION_OPERATION'] = str(UUID(args[args.index('--operation') + 1]))
        return env
    base.child_argv, base.worker_argv = child_argv, worker_argv
    base.application_env = application_env
    sys.argv = [runtime, *args]
    return base.main()


def manage(args):
    allowed = ['trial_backup_check', '--trial-profile', str(ROOT / 'config/trial-profile.json')]
    weekly = [*allowed, '--verify-existing', '--identity-path', str(ROOT / 'data/trial-exercise/keys/wu042-test-identity.txt')]
    need(args in (allowed, weekly), 'FIXED_BACKUP_COMMAND_ONLY')
    install_proof()
    from django.core.management import execute_from_command_line
    execute_from_command_line([str(BASE / 'backend/manage.py'), *args])
    return 0


def seal_original_restore(result, packages, restores, target_name, restore_id, owner, previous):
    """Finish this producer's interrupted proof, then use its normal CAS path.

    The operator wrapper fixes all identities to the recorded failed daily run.
    Every package/native proof/target byte is reverified before sealing; no SQL
    restore or substitute proof is accepted. The normal producer rechecks it.
    """
    from pam.backup import retirement as r
    from pam.market.body_intents import storage_lock
    from pam.backup.package import _require_backup_publication_allowed
    from django.db import connection
    from django.utils import timezone as django_time
    with storage_lock():
        _require_backup_publication_allowed(Path(connection.settings_dict['NAME']))
        r._busy()
        primary, record, mm, files, cipher, primary_cipher, selected = r._pair(result.market_record.pk, packages, owner.pk)
        before, old = r._head(r._journal(packages))
        need(before == previous, 'ORIGINAL_PUBLICATION_HEAD_CHANGED')
        if old is not None:
            r._verify_revision(old, packages, owner.pk)
        native, target_files = r._proof(restore_id, restores / target_name, primary, record, mm)
        value = dict(format='pam-market-current-v2', backup_id=str(record.pk), personal_backup_id=str(primary.pk),
            owner_id=owner.pk, personal_manifest_sha256=primary.manifest_sha256, market_manifest_sha256=record.manifest_sha256,
            files=files, cipher=cipher, personal_cipher=primary_cipher, selected=selected,
            previous_revision_sha256=before, published_at=django_time.now().isoformat(),
            verification_kind='PLAINTEXT_COMBINED', encrypted_check=None, restore=native.integrity,
            restore_receipt_id=str(native.pk), target=str(restores / target_name), target_files=target_files, personal_check=None)
        for key in ('snapshot_id', 'snapshot_at', 'source_snapshot_sha256', 'schema_hash', 'personal_hash',
                    'market_hash', 'date_vector', 'bodies', 'projection', 'exceptions'):
            value[key] = mm[key]
        checked = r._verify_revision(value, packages, owner.pk)
        r._put(packages, r._journal(packages) / (checked['revision_sha256'] + '.json'), value)
    return r.publish_verified_market_current(result, packages, restores, target_name, owner=owner, expected_previous=previous)


def complete(m):
    need(datetime.now(timezone.utc) < datetime(2026, 10, 31, 15, 59, tzinfo=timezone.utc), 'COMPLETION_DEADLINE')
    need(Path('/proc/self/ns/net').stat().st_ino == 4026532223, 'COMPLETION_EXISTING_NETNS')
    install_proof()
    from django.contrib.auth import get_user_model
    from django.utils import timezone as django_time
    from pam.config.trial_profile import load_trial_profile, assert_trial_operation_allowed
    from pam.config.trial_lifecycle import atomic_private_json
    from pam.backup import trial_v2 as policy
    from pam.backup.models import BackupRecord
    from pam.backup.split_market import SplitBackupResult
    probe = load_file('_pam_completion_kernel', BASE / 'backend/pam/config/trial_backup_bridge.py')
    probe.UNITS = dict(probe.UNITS, complete=COMPLETE_UNIT)
    native_kernel = probe.worker_isolation('complete', UUID(os.environ['PAM_BACKUP_COMPLETION_OPERATION']), int(os.environ['PAM_TEST_CGROUP_VIEW_PID']))
    profile = load_trial_profile(ROOT / 'config', ROOT, require_observation=True)
    assert_trial_operation_allowed(profile, operation='backup')
    database = policy._database_binding(profile)
    started = django_time.now()
    need(policy.local_day() == '2026-10-31', 'ORIGINAL_BACKUP_DAY_CHANGED')
    control = Path(m['control_root'])
    with (control / 'completion-attempt.json').open('x', encoding='utf-8') as f:
        os.chmod(control / 'completion-attempt.json', 0o600)
        json.dump(dict(started_at=started.isoformat(), repair=REPAIR, no_new_backup_or_encryption=True), f)
        f.flush(); os.fsync(f.fileno())
    atomic_private_json(control / 'completion-kernel.json', native_kernel)
    with policy.ProcessLock(database.with_name(database.name + '.trial-backup.lock')), policy.ProcessLock(database.with_name(database.name + '.scheduler.lock')):
        policy._quiescent()
        need(sha256(private(Path(profile.monitor['report_root']) / 'trial-backup-v2.json')).hexdigest() == REPAIR['good_report'], 'GOOD_REPORT_CHANGED')
        need(sha256(private(Path(profile.monitor['report_root']) / 'trial-backup-v2-failure.json')).hexdigest() == REPAIR['failure'], 'DAILY_FAILURE_CHANGED')
        previous = policy._load_report(profile)
        check = policy.verified_encrypted_history(profile, previous.get('last_encrypted_check'))
        packages, restores = (policy._safe_root(profile.backup[k]) for k in ('package_root', 'restore_root'))
        owner = get_user_model().objects.get(pk=profile.synthetic_owner_id)
        current = policy._existing(packages, owner)
        need(current['revision_sha256'] == REPAIR['previous'], 'GOOD_CURRENT_CHANGED')
        primary, market = (BackupRecord.objects.get(pk=REPAIR[k]) for k in ('personal', 'market'))
        for key, record in [('personal', primary), ('market', market)]:
            need(record.owner_id == owner.pk and record.status == 'READY' and record.manifest_sha256 == REPAIR[key + '_manifest']
                 and record.encrypted_sha256 == REPAIR[key + '_cipher'] and record.snapshot_at.astimezone(policy.SHANGHAI).date().isoformat() == '2026-10-31', 'ALLOCATED_PAIR_CHANGED')
        mm = json.loads(private(packages / market.package_name / 'manifest.json'))
        result = SplitBackupResult(primary, market, mm['snapshot_id'], mm['source_snapshot_sha256'], mm['personal_hash'], mm['market_hash'])
        # Existing encrypted components and existing native target are retained;
        # only bounded metadata is written by this exact completion operation.
        policy._capacity(profile, packages, restores, reserve=4 * 1024 * 1024)
        atomic_private_json(control / 'completion-progress.json', dict(phase='EXACT_ALLOCATED_PAIR_VERIFIED', at=django_time.now().isoformat()))
        old = current
        current = seal_original_restore(result, packages, restores, REPAIR['target'], REPAIR['restore'], owner, REPAIR['previous'])
        atomic_private_json(control / 'completion-progress.json', dict(phase='CURRENT_PUBLISHED', revision=current['revision_sha256'], at=django_time.now().isoformat()))
        policy.retire_market_package(BackupRecord.objects.get(pk=old['backup_id']), packages,
            expected_current=current['revision_sha256'], owner=owner)
        policy._reclaim_retired_target(old, restores, packages, current, owner)
        if check and check['market_backup_id'] == old['backup_id']:
            policy._reclaim_retired_target(dict(backup_id=old['backup_id'], target=check['combined_target'], target_files=check['target_files']), restores, packages, current, owner)
        atomic_private_json(control / 'completion-progress.json', dict(phase='ORIGINAL_MARKET_RETIREMENT_COMPLETED', at=django_time.now().isoformat()))
        restore_status = ('VERIFIED' if check and django_time.now() < datetime.fromisoformat(check['checked_at']) + timedelta(seconds=profile.backup['encrypted_restore_interval_seconds']) else 'OVERDUE_IDENTITY_REQUIRED' if check else 'DUE_IDENTITY_REQUIRED')
        report = dict(schema_version=2, kind='PAMTrialBackupCheckV2', operation_id=str(uuid4()), started_at=started.isoformat(),
            completed_at=django_time.now().isoformat(), exit_code=0, scope_sha256=profile.scope_sha256,
            contract_sha256=profile.contract_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
            profile_sha256=profile.profile_sha256, synthetic_owner_id=owner.pk, local_day=policy.local_day(),
            status='BACKUP_ENCRYPTED_LOCAL_ONLY', copy_scope='LOCAL_ONLY', formal_gate5='BLOCKED_INDEPENDENT_COPY',
            current=current, restore_status=restore_status, last_encrypted_check=check,
            personal_points=policy._personal_count(packages), storage_bytes=policy._capacity(profile, packages, restores, reserve=0), error_category=None)
        assert_trial_operation_allowed(profile, operation='backup')
        reports = Path(profile.monitor['report_root'])
        atomic_private_json(reports / ('trial-backup-v2-' + report['operation_id'] + '.json'), report)
        atomic_private_json(reports / 'trial-backup-v2.json', report)
        atomic_private_json(control / 'completion-result.json', dict(exit_code=0, original_failed_daily_invocation=REPAIR['original_daily_invocation'],
            original_personal_backup=REPAIR['personal'], original_market_backup=REPAIR['market'], no_new_backup_allocation=True,
            no_new_encryption_or_decryption=True, no_new_restore=True, original_failure_retained=True,
            current_revision_sha256=current['revision_sha256'], report_operation_id=report['operation_id'], completed_at=report['completed_at']))
    print(json.dumps(dict(status='ALLOCATED_POINT_PUBLICATION_COMPLETED', exit_code=0, personal_points=report['personal_points'])))
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest-sha', required=True)
    parser.add_argument('role', choices=('bridge', 'manage', 'complete'))
    args, remaining = parser.parse_known_args()
    m = verify_manifest(args.manifest_sha)
    if args.role == 'bridge':
        return bridge(args.manifest_sha, remaining)
    if args.role == 'manage':
        return manage(remaining)
    need(not remaining, 'COMPLETION_ARGUMENTS')
    return complete(m)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps(dict(status='BACKUP_PROOF_OVERLAY_FAILED', category=type(exc).__name__)), file=sys.stderr)
        raise SystemExit(1)
