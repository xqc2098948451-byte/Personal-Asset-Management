"""Core V2 wiring, synthetic Windows/fake-age only; no native admission claim."""
import copy
from datetime import date, datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tests.integration.test_trial_profile import trial_layout, write_json
from tests.integration.test_split_market import env, market_template, history_env, nav
from tests.integration.test_split_encryption import fake_age


def test_v2_contract_is_an_explicit_dispatch():
    assert importlib.util.find_spec('pam.config.trial_v2'), 'V2 sealed contract missing'


@pytest.fixture
def v2_layout(trial_layout, monkeypatch):
    from pam.config import trial_profile as old
    root, p = trial_layout
    release = root / 'releases' / ('wu042-v2-' + 'a' * 40)
    Path(p['binding']['release_root']).rename(release)
    monkeypatch.setattr(old, 'RUNNING_RELEASE', release)
    policy_path = Path('ops/server/trial-authority-v2-policy.json')
    policy_raw = (Path(__file__).resolve().parents[3] / policy_path).read_bytes()
    (release / policy_path).write_bytes(policy_raw)
    from pam.config import trial_v2 as v

    p['binding']['release_root'] = str(release)
    policy = copy.deepcopy(v.POLICY)
    for index, entry in enumerate(policy['entries']):
        raw = ('synthetic governance ' + str(index)).encode()
        entry.update(sha256=hashlib.sha256(raw).hexdigest(), size=len(raw),
            blob_sha=hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest())
        target = root / 'config/governance-v2' / entry['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        target.chmod(0o600)
    monkeypatch.setattr(v, 'POLICY', policy)
    seal_path = release / 'rc-manifest.json'
    seal = json.loads(seal_path.read_bytes())
    seal.update(schema_version=2, kind='PAMTrialCodeSealV2', governance_commit=v.GOVERNANCE_COMMIT)
    seal['files'].append(dict(path=policy_path.as_posix(), sha256=hashlib.sha256(policy_raw).hexdigest()))
    p['binding']['rc_manifest_sha256'] = write_json(seal_path, seal)
    p.update(schema_version=2, kind='PAMTrialProfileV2', profile_id='synthetic-v2')
    p['sources']['source01_codes'] = list(old.NAV_CODES)
    for job in p['jobs']:
        job.update(config_version=2, version_bindings={'trial-runtime': 1})
        if job['key'] == 'fund-nav-refresh':
            job['config']['codes'] = list(old.NAV_CODES)
    p['backup'] = v.backup_contract(root, p['backup']['recipient'])
    p['admission'] = dict(policy=v.ADMISSION_POLICY,
        evidence_root=str(root / 'data/trial-qualification-v2' / ('a' * 40)),
        records_root=str(root / 'config/trial-v2' / ('a' * 40)))
    carry_raw = dict(kind='PAMTrialCarrySnapshotV2', base_scope_sha256=v.BASE_SCOPE,
        setting_key='trial-runtime', setting_version=1, setting_value={'scope_sha256': v.BASE_SCOPE},
        job_definitions=[dict(id='00000000-0000-4000-8000-00000000000' + str(index),
            job_key=j['key'], handler_key=j['handler'], enabled=True, config_version=2,
            config=j['config'], version_bindings=j['version_bindings'], start_at='2026-10-28T00:00:00+00:00',
            interval_seconds=j['interval_seconds'], next_slot=None, missed_policy='LATEST',
            misfire_grace_seconds=120, max_attempts=j['max_attempts'], last_success_at=None,
            last_success_data_date=None) for index, j in enumerate(p['jobs'], 1)])
    carry_hash = write_json(Path(p['admission']['records_root']) / 'carry.json', carry_raw)
    p['carry'] = dict(base_scope_sha256=v.BASE_SCOPE, setting_key='trial-runtime', setting_version=1,
        setting_value_sha256=v.hash_json(carry_raw['setting_value']),
        job_definitions_sha256=v.hash_json(carry_raw['job_definitions']),
        carry_snapshot=dict(path='carry.json', sha256=carry_hash,
            size=(Path(p['admission']['records_root']) / 'carry.json').stat().st_size))
    def seal_profile():
        scope = v.scope_sha256(p)
        authority = v.expected_authority(scope)
        authority_hash = write_json(root / 'config/trial-authority.json', authority)
        p['authority'] = dict(authority, authority_file_sha256=authority_hash)
        write_json(root / 'config/trial-profile.json', p)
    seal_profile()
    return root, p, seal_profile


def test_v2_profile_phase_is_not_contract_drift(v2_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_v2 import contract_sha256
    root, p, _ = v2_layout
    loaded = load_trial_profile(root / 'config', root)
    assert loaded.schema_version == 2
    assert loaded.backup['max_personal_points'] == 32
    before = contract_sha256(p)
    p['phase'] = 'observation'
    assert contract_sha256(p) == before
    p['profile_id'] = 'other'
    assert contract_sha256(p) != before


@pytest.mark.parametrize('fault', ['governance', 'extra'])
def test_v2_rejects_wrong_governance_and_extra_fields(v2_layout, fault):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_v2 import POLICY
    root, p, seal = v2_layout
    if fault == 'governance':
        (root / 'config/governance-v2' / POLICY['entries'][0]['path']).write_bytes(b'wrong')
    else:
        p['backup']['extra'] = True
        seal()
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)


def test_minimum_missing_receipt_refuses_start(v2_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_lifecycle import commit_trial_start
    root, _, _ = v2_layout
    profile = load_trial_profile(root / 'config', root)
    with pytest.raises(ValueError):
        commit_trial_start(profile, {}, clock=lambda: datetime.now(timezone.utc))
    assert not (root / 'config/trial-start.json').exists()


@pytest.fixture
def runtime_profile(history_env, tmp_path, monkeypatch, request):
    from pam.backup import trial_v2 as b
    from pam.config import trial_profile
    from pam.config.trial_v2 import backup_contract
    e = history_env
    # Synthetic private files belong to the test runner on POSIX.
    if os.name == 'posix':
        monkeypatch.setattr(trial_profile, 'APPROVED_UID', os.geteuid())
    if getattr(request, 'param', True):
        nav(e, '000307', date(2026, 10, 28))
    data = tmp_path / 'data'
    data.mkdir()
    # Real disk fixture and BodyStore binding; only external authorization is stubbed.
    data = e['store'].root.parent
    p = SimpleNamespace(schema_version=2, test_root=tmp_path, data_root=data, db_path=e['db'],
        config_root=tmp_path / 'config', synthetic_owner_id=e['owner'].pk,
        profile_sha256='1'*64, scope_sha256='2'*64, rc_manifest_sha256='3'*64,
        contract_sha256='4'*64, limits={'minimum_free_bytes': min(10 * 1024**3, shutil.disk_usage(tmp_path).free // 2), 'private_bytes': 2 * 1024**3},
        monitor={'report_root': str(tmp_path / 'reports')},
        backup=backup_contract(tmp_path, 'age1qypqxpq9qcrsszg2pvxq6rs0zqg3yyc5z5tpwxqergd3c8g7rusqmwn7f2'))
    # Fixture BodyStore uses its own exact private root.
    monkeypatch.setattr(b, '_body_store', lambda profile, store: e['store'])
    monkeypatch.setattr(b, 'assert_trial_operation_allowed', lambda *a, **k: None)
    monkeypatch.setattr(b, '_age_executable', lambda: 'fake-age')
    for name in (p.backup['package_root'], p.backup['restore_root'], p.monitor['report_root']):
        Path(name).mkdir(parents=True, mode=0o700)
    return p


def test_daily_split_second_day_retires_only_market_and_keeps_history(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord
    p = runtime_profile
    first = b.run_trial_backup_v2(p)
    assert first['current']['encrypted_check'] is None
    assert first['restore_status'] == 'DUE_IDENTITY_REQUIRED'
    initial = BackupRecord.objects.count()
    again = b.run_trial_backup_v2(p)
    assert again['status'] == 'ALREADY_BACKED_UP_LOCAL_DAY'
    assert BackupRecord.objects.count() == initial
    old_target = Path(first['current']['target'])
    monkeypatch.setattr(b.timezone, 'now', lambda: datetime(2099, 1, 2, tzinfo=timezone.utc))
    second = b.run_trial_backup_v2(p)
    assert BackupRecord.objects.get(pk=first['current']['personal_backup_id']).status == 'READY'
    assert BackupRecord.objects.get(pk=first['current']['backup_id']).status == 'RETIRED'
    assert not old_target.exists()
    assert second['current']['previous_revision_sha256'] == first['current']['revision_sha256']
    monkeypatch.setattr(b.timezone, 'now', lambda: datetime(2099, 1, 3, tzinfo=timezone.utc))
    third = b.run_trial_backup_v2(p)
    assert third['personal_points'] == 3
    assert third['current']['previous_revision_sha256'] == second['current']['revision_sha256']
    assert BackupRecord.objects.filter(status='READY').count() == 4  # three PERSONAL plus one MARKET


def test_daily_resumes_the_same_encrypted_point_after_publication_failure(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord
    profile = runtime_profile
    publish = b.publish_verified_market_current
    monkeypatch.setattr(b, 'publish_verified_market_current', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('injected')))
    with pytest.raises(b.TrialBackupError):
        b.run_trial_backup_v2(profile)
    allocated = set(BackupRecord.objects.filter(status='READY').values_list('pk', flat=True))
    assert len(allocated) == 2
    assert (Path(profile.monitor['report_root']) / 'trial-backup-v2-daily-failure.json').exists()

    monkeypatch.setattr(b, 'publish_verified_market_current', publish)
    recovered = b.run_trial_backup_v2(profile)
    assert recovered['status'] == 'BACKUP_ENCRYPTED_LOCAL_ONLY'
    assert recovered['personal_points'] == 1
    assert recovered['current']['backup_id'] in {str(value) for value in allocated}
    assert set(BackupRecord.objects.values_list('pk', flat=True)) == allocated


@pytest.mark.parametrize('interrupted', ['PERSONAL', 'MARKET_LATEST'])
def test_daily_resumes_same_ready_pair_after_encryption_interruption(runtime_profile, fake_age, monkeypatch, interrupted):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord
    # These fixture snapshots cross the Beijing day boundary at 16:00 UTC.
    cutoff = datetime(2099, 11, 20, 16, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(b.timezone, 'now', lambda: cutoff)
    encrypt = b.encrypt_split_package
    completed = []
    def stop_at_component(record, *args, **kwargs):
        component = 'MARKET_LATEST' if kwargs.get('personal_record') else 'PERSONAL'
        if component == interrupted:
            raise RuntimeError('synthetic encryption interruption')
        result = encrypt(record, *args, **kwargs)
        completed.append(record.pk)
        return result
    monkeypatch.setattr(b, 'encrypt_split_package', stop_at_component)
    with pytest.raises(b.TrialBackupError):
        b.run_trial_backup_v2(runtime_profile)
    claims = dict(BackupRecord.objects.filter(status='READY').values_list('pk', 'encrypted_sha256'))
    assert len(claims) == 2
    assert all(b._business_day(stamp) == '2099-11-21' for stamp in
               BackupRecord.objects.values_list('snapshot_at', flat=True))
    def checked_encrypt(record, *args, **kwargs):
        assert b._capacity_check.get() is not None
        assert record.pk not in completed
        return encrypt(record, *args, **kwargs)
    monkeypatch.setattr(b, 'encrypt_split_package', checked_encrypt)
    result = b.run_trial_backup_v2(runtime_profile)
    records = dict(BackupRecord.objects.values_list('pk', 'encrypted_sha256'))
    assert set(records) == set(claims) and all(records.values())
    assert all(records[key] == claims[key] for key in completed)
    assert result['personal_points'] == 1 and result['current']['backup_id'] in {str(key) for key in claims}
    assert result['local_day'] == '2099-11-21'


def test_daily_rejects_unreadable_ready_manifests_before_allocating(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as backup
    from pam.backup.models import BackupRecord

    def stop_before_encryption(*args, **kwargs):
        raise RuntimeError('synthetic interruption')

    with monkeypatch.context() as interrupted:
        interrupted.setattr(backup, 'encrypt_split_package', stop_before_encryption)
        with pytest.raises(backup.TrialBackupError):
            backup.run_trial_backup_v2(runtime_profile)
    claims = set(BackupRecord.objects.values_list('pk', flat=True))
    assert len(claims) == 2
    read_private = backup.private_bytes
    def deny_manifests(path, **kwargs):
        if path.name == 'manifest.json':
            raise ValueError('synthetic untrusted private file')
        return read_private(path, **kwargs)
    monkeypatch.setattr(backup, 'private_bytes', deny_manifests)
    with pytest.raises(backup.TrialBackupError, match='TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED'):
        backup.run_trial_backup_v2(runtime_profile)
    assert set(BackupRecord.objects.values_list('pk', flat=True)) == claims


def test_daily_receipt_follows_snapshot_when_creation_crosses_beijing_midnight(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as backup
    from pam.backup.models import BackupRecord

    instant = datetime(2099, 11, 20, 15, 59, tzinfo=timezone.utc)
    monkeypatch.setattr(backup.timezone, 'now', lambda: instant)
    assert backup.local_day() == '2099-11-20'
    create = backup.create_split_backup
    def after_midnight(*args, **kwargs):
        nonlocal instant
        instant += timedelta(minutes=2)
        return create(*args, **kwargs)
    monkeypatch.setattr(backup, 'create_split_backup', after_midnight)
    first = backup.run_trial_backup_v2(runtime_profile)
    assert first['local_day'] == '2099-11-21'
    assert backup.run_trial_backup_v2(runtime_profile)['status'] == 'ALREADY_BACKED_UP_LOCAL_DAY'
    assert BackupRecord.objects.count() == 2


@pytest.mark.parametrize('fault', ['unbound_cipher', 'changed_sealed_cipher'])
def test_daily_keeps_ambiguous_cipher_for_review_without_allocating_another_point(runtime_profile, fake_age, monkeypatch, fault):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord
    from pam.config.trial_v2 import backup_paths
    encrypt = b.encrypt_split_package
    primary = None
    def stop_after_publication(record, *args, **kwargs):
        nonlocal primary
        if not kwargs.get('personal_record'):
            primary = record
            if fault == 'changed_sealed_cipher':
                return encrypt(record, *args, **kwargs)
        raise RuntimeError('synthetic unfinished component')
    monkeypatch.setattr(b, 'encrypt_split_package', stop_after_publication)
    with pytest.raises(b.TrialBackupError):
        b.run_trial_backup_v2(runtime_profile)
    packages, _ = backup_paths(runtime_profile, postgresql=False)
    damaged = Path(packages) / (primary.pk.hex + '.age')
    with damaged.open('ab') as stream:
        stream.write(b'synthetic-unproven-bytes')
    before = damaged.read_bytes()
    ids = set(BackupRecord.objects.values_list('pk', flat=True))
    monkeypatch.setattr(b, 'encrypt_split_package', lambda *args, **kwargs: pytest.fail('unproven stage advanced'))
    with pytest.raises(b.TrialBackupError):
        b.run_trial_backup_v2(runtime_profile)
    assert damaged.read_bytes() == before
    assert set(BackupRecord.objects.values_list('pk', flat=True)) == ids


@pytest.mark.parametrize('boundary', [
    'publication_sealed', 'current_prepared', 'current_published', 'retirement_intent',
    'retiring', 'member_removed', 'retirement_complete_sealed', 'retired', 'report_pointer',
])
def test_daily_continues_verified_publication_and_retirement(runtime_profile, fake_age, monkeypatch, boundary):
    from pam.backup import retirement, trial_v2 as backup
    from pam.backup.models import BackupRecord, RestoreTestRecord

    profile = runtime_profile
    first = backup.run_trial_backup_v2(profile)
    tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
    monkeypatch.setattr(backup.timezone, 'now', lambda: tomorrow)
    snapshot_day = backup.local_day()
    packages = Path(profile.backup['package_root'])
    restores = Path(profile.backup['restore_root'])
    (restores / 'failed-target').mkdir()
    failure_evidence = restores / 'failed-target/incomplete'
    failure_evidence.write_bytes(b'previous failed restore evidence')
    report_pointer = Path(profile.monitor['report_root']) / 'trial-backup-v2.json'
    old_receipt = report_pointer.read_bytes()

    def interrupt(point):
        if point == boundary:
            raise OSError('injected interruption')

    write = backup.atomic_private_json

    def write_receipt(path, value):
        if path == report_pointer:
            interrupt('report_pointer')
        return write(path, value)

    legacy_target = 'daily-' + '8' * 32
    publish = backup.publish_verified_market_current

    def publish_legacy_target(result, packages, restores, *_args, **kwargs):
        return publish(result, packages, restores, legacy_target, **kwargs)

    with monkeypatch.context() as failure:
        failure.setattr(retirement, '_checkpoint', interrupt)
        failure.setattr(backup, 'atomic_private_json', write_receipt)
        if boundary == 'publication_sealed':
            failure.setattr(backup, 'publish_verified_market_current', publish_legacy_target)
        with pytest.raises(backup.TrialBackupError):
            backup.run_trial_backup_v2(profile)
    assert report_pointer.read_bytes() == old_receipt
    seal, = [entry for entry in (packages / '.market-current').glob('[0-9a-f]*.json')
        if len(entry.stem) == 64 and entry.stem != first['current']['revision_sha256']]
    archived = json.loads(seal.read_bytes())
    original_target = Path(archived['target'])
    assert original_target.is_dir()
    if boundary == 'publication_sealed':
        assert original_target.name == legacy_target
    allocated = set(BackupRecord.objects.values_list('pk', flat=True))
    restore_receipts = set(RestoreTestRecord.objects.values_list('pk', flat=True))
    if boundary == 'current_published':
        with pytest.raises(backup.TrialBackupError, match='TRIAL_EXISTING_PAIR_REQUIRED'):
            backup.run_trial_backup_v2(profile, verify_existing=True)
        assert report_pointer.read_bytes() == old_receipt
        monkeypatch.setattr(backup.timezone, 'now', lambda: tomorrow + timedelta(days=1))

    recovered = backup.run_trial_backup_v2(profile)

    assert recovered['local_day'] == snapshot_day
    assert recovered['current']['revision_sha256'] == seal.stem
    assert recovered['current']['target'] == str(original_target)
    assert recovered['current']['restore_receipt_id'] == archived['restore_receipt_id']
    assert json.loads(report_pointer.read_bytes()) == recovered
    assert (report_pointer.parent / ('trial-backup-v2-' + first['operation_id'] + '.json')).read_bytes() == old_receipt
    assert set(BackupRecord.objects.values_list('pk', flat=True)) == allocated
    assert set(RestoreTestRecord.objects.values_list('pk', flat=True)) == restore_receipts
    assert BackupRecord.objects.get(pk=first['current']['backup_id']).status == 'RETIRED'
    assert BackupRecord.objects.get(pk=first['current']['personal_backup_id']).status == 'READY'
    assert not Path(first['current']['target']).exists()
    assert original_target.is_dir()
    assert failure_evidence.read_bytes() == b'previous failed restore evidence'


def test_daily_resume_rejects_ambiguous_publication_seals(runtime_profile, fake_age, monkeypatch):
    from pam.backup import retirement, trial_v2 as backup
    from pam.backup.models import BackupRecord

    profile = runtime_profile

    def interrupt(point):
        if point == 'publication_sealed':
            raise OSError('injected interruption')

    with monkeypatch.context() as failure:
        failure.setattr(retirement, '_checkpoint', interrupt)
        with pytest.raises(backup.TrialBackupError):
            backup.run_trial_backup_v2(profile)
    journal = Path(profile.backup['package_root']) / '.market-current'
    seal, = journal.glob('*.json')
    duplicate = json.loads(seal.read_bytes())
    duplicate['published_at'] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    raw = retirement.personal.canonical(duplicate)
    extra = journal / (hashlib.sha256(raw).hexdigest() + '.json')
    extra.write_bytes(raw)
    extra.chmod(0o600)
    allocated = set(BackupRecord.objects.values_list('pk', flat=True))

    with pytest.raises(backup.TrialBackupError):
        backup.run_trial_backup_v2(profile)

    assert not (journal / 'current.json').exists()
    assert extra.read_bytes() == raw
    assert set(BackupRecord.objects.values_list('pk', flat=True)) == allocated


def test_first_daily_in_a_separate_backend_root_preserves_foreign_receipt(runtime_profile, fake_age):
    from uuid import uuid4

    from pam.backup import trial_v2 as backup

    profile = runtime_profile
    first = backup.run_trial_backup_v2(profile)
    reports = Path(profile.monitor['report_root'])
    # Exercise the shared receipt directory with evidence from the other backend.
    foreign = dict(first, database_backend='postgresql', operation_id=str(uuid4()), local_day='2026-10-29')
    foreign_path = reports / ('trial-backup-v2-' + foreign['operation_id'] + '.json')
    write_json(foreign_path, foreign)
    write_json(reports / 'trial-backup-v2.json', foreign)
    for key in ('package_root', 'restore_root'):
        isolated = profile.test_root / ('active-' + key)
        isolated.mkdir(mode=0o700)
        profile.backup[key] = str(isolated)

    fresh = backup.run_trial_backup_v2(profile)

    assert fresh['current']['previous_revision_sha256'] is None
    assert fresh['current']['backup_id'] != first['current']['backup_id']
    assert json.loads(foreign_path.read_bytes()) == foreign
    assert Path(first['current']['target']).is_dir()


@pytest.mark.parametrize('runtime_profile', [False], indirect=True)
def test_daily_waiting_for_first_nav_can_replace_empty_market(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as b
    first = b.run_trial_backup_v2(runtime_profile)
    monkeypatch.setattr(b.timezone, 'now', lambda: datetime(2099, 1, 2, tzinfo=timezone.utc))
    second = b.run_trial_backup_v2(runtime_profile)
    assert second['personal_points'] == 2
    assert second['current']['previous_revision_sha256'] == first['current']['revision_sha256']
    assert not Path(first['current']['target']).exists()


def test_weekly_existing_pair_does_not_add_personal_and_retains_receipt(runtime_profile, fake_age, monkeypatch, tmp_path):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord
    p = runtime_profile
    b.run_trial_backup_v2(p)
    count = BackupRecord.objects.count()
    identity = p.test_root / 'data/trial-exercise/keys/wu042-test-identity.txt'
    identity.parent.mkdir(parents=True, mode=0o700)
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    # Exercise the real V2 validator against its sole approved temporary copy.
    class NoNewBackupBodyBudget:
        def filter(self, **kwargs):
            raise AssertionError('Existing-pair restore must not budget every live RawBody.')
    from pam.backup import split_restore,split_market
    original_limit=split_restore.limit_restore_database;caps=[]
    def measured_limit(db):
        original_limit(db)
        caps.append((db.execute('PRAGMA page_size').fetchone()[0]*db.execute('PRAGMA max_page_count').fetchone()[0],
            db.execute('PRAGMA journal_mode').fetchone()[0],db.execute('PRAGMA temp_store').fetchone()[0]))
    with monkeypatch.context() as only_restore:
        only_restore.setattr(b, 'RawBody', type('OnlyExistingPair', (), {'objects':NoNewBackupBodyBudget()}))
        only_restore.setattr(split_restore,'limit_restore_database',measured_limit)
        only_restore.setattr(split_market,'limit_restore_database',measured_limit)
        checked = b.run_trial_backup_v2(p, verify_existing=True, identity_path=identity)
    assert len(caps)==5
    assert caps==[(checked['current']['target_files']['database.sqlite3']['size'],'delete',2)]*5
    from pam.config.trial_backup_bridge import worker_argv
    assert Path(worker_argv('weekly')[-1]).as_posix().endswith('/data/trial-exercise/keys/wu042-test-identity.txt')
    assert BackupRecord.objects.count() == count
    assert checked['last_encrypted_check']['personal_restore_id']
    tomorrow = datetime.fromisoformat(checked['completed_at']) + timedelta(days=1)
    monkeypatch.setattr(b.timezone, 'now', lambda: tomorrow)
    daily = b.run_trial_backup_v2(p)
    assert daily['current']['encrypted_check'] is None
    assert daily['last_encrypted_check'] == checked['last_encrypted_check']
    assert not Path(checked['last_encrypted_check']['combined_target']).exists()
    assert identity.read_bytes() == b'OFFLINE-TEST-IDENTITY'
    from pam.config.trial_backup_status import read_backup_status
    monitor = read_backup_status(p, now=tomorrow)
    assert monitor['daily_status'] == 'CURRENT'
    assert monitor['restore_status'] == 'VERIFIED'
    later = read_backup_status(p, now=tomorrow + timedelta(days=8))
    assert later['restore_status'] == 'OVERDUE_IDENTITY_REQUIRED'


def test_verify_existing_missing_identity_is_honest(runtime_profile, fake_age):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord
    b.run_trial_backup_v2(runtime_profile)
    count = BackupRecord.objects.count()
    result = b.run_trial_backup_v2(runtime_profile, verify_existing=True)
    assert result['restore_status'] == 'DUE_IDENTITY_REQUIRED'
    assert result['last_encrypted_check'] is None
    assert BackupRecord.objects.count() == count


@pytest.mark.parametrize('capacity_failure',['actual','free'])
@pytest.mark.parametrize('identity_supplied',[True,False])
def test_existing_restore_peak_refuses_before_any_decrypt(runtime_profile,fake_age,monkeypatch,capacity_failure,identity_supplied):
    from pam.backup import trial_v2 as b
    from pam.backup.models import BackupRecord,RestoreTestRecord
    from pam.backup.reservation import reserved_capacity
    from types import SimpleNamespace
    p=runtime_profile;daily=b.run_trial_backup_v2(p)
    packages=Path(p.backup['package_root']);restores=Path(p.backup['restore_root'])
    _,reserve=b._existing_restore_budget(daily['current'],packages)
    if not identity_supplied:reserve=64*1024**2
    used=b._capacity(p,packages,restores,reserve=0)
    identity=p.test_root/'data/trial-exercise/keys/wu042-test-identity.txt'
    identity.parent.mkdir(parents=True,mode=0o700);identity.write_bytes(b'OFFLINE-TEST-IDENTITY');identity.chmod(0o600)
    native=b._capacity
    monkeypatch.setattr(b,'_capacity',lambda *a,**kw:reserved_capacity(native,*a,**kw))
    monkeypatch.setattr(b,'_check_existing',lambda *a,**kw:(_ for _ in ()).throw(AssertionError('Must refuse before decrypt.')))
    before=(BackupRecord.objects.count(),RestoreTestRecord.objects.count())
    report=Path(p.monitor['report_root'])/'trial-backup-v2.json';before_report=report.read_bytes()
    if capacity_failure=='actual':
        monkeypatch.setattr(b,'actual_private_limit',lambda profile:used+reserve-1)
        category='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'
    else:
        monkeypatch.setattr(b.shutil,'disk_usage',lambda path:SimpleNamespace(free=b.minimum_free_bytes(p)+reserve-1))
        category='TRIAL_MINIMUM_FREE_CAPACITY'
    with pytest.raises(b.TrialBackupError,match=category):
        b.run_trial_backup_v2(p,verify_existing=True,identity_path=identity if identity_supplied else None)
    assert (BackupRecord.objects.count(),RestoreTestRecord.objects.count())==before
    assert report.read_bytes()==before_report


def test_personal_bound_counts_components_and_never_deletes(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as b
    from pam.backup.trial import TrialBackupError
    from pam.backup.models import BackupRecord
    p = runtime_profile
    good = b.run_trial_backup_v2(p)
    monkeypatch.setattr(b, '_personal_count', lambda *a: 32)
    monkeypatch.setattr(b.timezone, 'now', lambda: datetime(2099, 1, 2, tzinfo=timezone.utc))
    with pytest.raises(TrialBackupError, match='PERSONAL'):
        b.run_trial_backup_v2(p)
    assert BackupRecord.objects.get(pk=good['current']['personal_backup_id']).status == 'READY'


def test_daily_backup_command_keeps_failure_stage_and_safe_cause(runtime_profile, fake_age, monkeypatch, capsys):
    from io import StringIO
    import sqlite3

    from django.core.management import CommandError, call_command

    from pam.backup import trial_v2 as backup
    from pam.backup.models import BackupRecord
    from pam.config.trial_backup_outcome import application_failure
    from pam.jobs.management.commands import trial_backup_check as command

    profile = runtime_profile
    monkeypatch.setattr(command, 'load_trial_profile', lambda *args: profile)
    stderr = StringIO()

    def fail_capacity(*args, **kwargs):
        cause = sqlite3.OperationalError('private SQL and input values')
        cause.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise ValueError('private backup location') from cause

    monkeypatch.setattr(backup, '_capacity', fail_capacity)
    with pytest.raises(CommandError, match='TRIAL_BACKUP_CHECK_FAILED'):
        call_command('trial_backup_check', trial_profile=str(profile.config_root / 'trial-profile.json'), stderr=stderr)

    output = capsys.readouterr().err + stderr.getvalue()
    lines = output.splitlines()
    prefix = 'PAM_BACKUP_DIAGNOSTIC '
    detail = json.loads(next(line.removeprefix(prefix) for line in lines if line.startswith(prefix)))
    assert detail['outcome'] == 'FAILED'
    assert detail['phase'] == 'CAPACITY_PREFLIGHT'
    assert detail['elapsed_ms'] >= 0
    assert detail['errors'][-1]['type'] == 'OperationalError'
    assert detail['errors'][-1]['sqlite_errorcode'] == sqlite3.SQLITE_BUSY
    assert 'private' not in output
    assert not BackupRecord.objects.exists()
    assert application_failure(output.encode(), profile, operation='test', finished=datetime.now(timezone.utc)) is None
    failure = Path(profile.monitor['report_root']) / 'trial-backup-v2-daily-failure.json'
    receipt = json.loads(failure.read_bytes())
    assert receipt['mode'] == 'daily'
    assert receipt['category'] == 'TRIAL_SPLIT_BACKUP_FAILED'
    assert receipt['phase'] == 'CAPACITY_PREFLIGHT'


@pytest.mark.parametrize(('category', 'expected', 'phase', 'expected_phase'), [
    ('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY', 'TRIAL_PRIVATE_WRITE_PEAK_CAPACITY',
        'CREATE_SPLIT_BACKUP', 'CREATE_SPLIT_BACKUP'),
    ('untrusted error may contain private data', 'TRIAL_SPLIT_BACKUP_FAILED', 'arbitrary text', None),
])
def test_monitor_surfaces_bound_backup_failure_category(runtime_profile, category, expected, phase, expected_phase):
    from pam.config.trial_backup_status import read_backup_status
    from pam.config.trial_lifecycle import atomic_private_json

    profile = runtime_profile
    now = datetime.now(timezone.utc)
    report = Path(profile.monitor['report_root']) / 'trial-backup-v2-daily-failure.json'
    atomic_private_json(report, dict(kind='PAMTrialBackupFailureV2', scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, failed_at=now.isoformat(), category=category,
        phase=phase, mode='daily'))
    status = read_backup_status(profile, now=now)
    assert status['daily_status'] == 'FAILED' and status['error_category'] == expected
    assert status.get('phase') == expected_phase


@pytest.mark.parametrize(('phase', 'daily'), [('CREATE_SPLIT_BACKUP', 'FAILED'), ('CAPACITY_PREFLIGHT', 'UNKNOWN')])
def test_monitor_legacy_pointer_requires_a_daily_only_phase(runtime_profile, phase, daily):
    from pam.config.trial_backup_status import read_backup_status
    from pam.config.trial_lifecycle import atomic_private_json

    profile = runtime_profile
    now = datetime.now(timezone.utc)
    pointer = Path(profile.monitor['report_root']) / 'trial-backup-v2-failure.json'
    atomic_private_json(pointer, dict(kind='PAMTrialBackupFailureV2', scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, failed_at=now.isoformat(), phase=phase))
    before = pointer.read_bytes()

    status = read_backup_status(profile, now=now)

    assert (status['daily_status'], status['restore_status']) == (daily, 'UNKNOWN')
    assert pointer.read_bytes() == before


@pytest.mark.parametrize(('points', 'expected'), [(33, 'CURRENT'), (0, 'UNKNOWN'), (True, 'UNKNOWN')])
def test_postgresql_backup_monitor_reads_personal_point_count(runtime_profile, fake_age, monkeypatch, points, expected):
    from pam.backup import trial_v2 as backup
    from pam.config import postgresql_production, trial_backup_status as status
    from pam.config.trial_lifecycle import atomic_private_json

    profile = runtime_profile
    backup.run_trial_backup_v2(profile)
    path = Path(profile.monitor['report_root']) / 'trial-backup-v2.json'
    original = path.read_bytes()
    report = json.loads(original)
    packages, restores = status.backup_paths(profile, postgresql=False)
    with monkeypatch.context() as postgresql:
        postgresql.setattr(postgresql_production, 'production_postgresql_selected', lambda root: True)
        postgresql.setattr(status, 'backup_paths', lambda profile, *, postgresql: (packages, restores))
        original_reader = status._restore_reader
        postgresql.setattr(status, '_restore_reader',
                           lambda profile, *, postgresql: original_reader(profile, postgresql=False))
        atomic_private_json(path, dict(report, database_backend='postgresql', personal_points=points))
        observed = status.read_backup_status(profile, now=datetime.now(timezone.utc))
        assert observed['daily_status'] == expected
        assert observed['personal_points'] == (33 if expected == 'CURRENT' else None)

    atomic_private_json(path, dict(report, personal_points=33))
    assert status.read_backup_status(profile, now=datetime.now(timezone.utc))['daily_status'] == 'UNKNOWN'


def test_backup_monitor_keeps_daily_and_weekly_failures_independent(runtime_profile, fake_age, monkeypatch):
    from pam.backup import trial_v2 as backup
    from pam.config.trial_backup_status import read_backup_status

    profile = runtime_profile
    reports = Path(profile.monitor['report_root'])
    legacy = reports / 'trial-backup-v2-failure.json'
    legacy.write_bytes(b'prior failure evidence')
    backup.run_trial_backup_v2(profile)

    with pytest.raises(backup.TrialBackupError):
        backup.run_trial_backup_v2(profile, verify_existing=True, identity_path=profile.test_root / 'wrong-key')
    weekly = reports / 'trial-backup-v2-weekly-failure.json'
    weekly_failure = weekly.read_bytes()
    assert json.loads(weekly_failure)['mode'] == 'weekly'

    def observed():
        status = read_backup_status(profile, now=datetime.now(timezone.utc))
        return status['daily_status'], status['restore_status']

    assert observed() == ('CURRENT', 'FAILED')
    backup.run_trial_backup_v2(profile)
    assert observed() == ('CURRENT', 'FAILED')

    def fail_capacity(*args, **kwargs):
        raise backup.TrialBackupError('TRIAL_MINIMUM_FREE_CAPACITY')

    with monkeypatch.context() as failed_daily:
        failed_daily.setattr(backup, '_capacity', fail_capacity)
        with pytest.raises(backup.TrialBackupError, match='TRIAL_MINIMUM_FREE_CAPACITY'):
            backup.run_trial_backup_v2(profile)
    daily = reports / 'trial-backup-v2-daily-failure.json'
    daily_failure = daily.read_bytes()
    assert json.loads(daily_failure)['mode'] == 'daily'
    assert observed() == ('FAILED', 'FAILED')

    identity = profile.test_root / 'data/trial-exercise/keys/wu042-test-identity.txt'
    identity.parent.mkdir(parents=True, mode=0o700)
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    backup.run_trial_backup_v2(profile, verify_existing=True, identity_path=identity)
    assert observed() == ('FAILED', 'VERIFIED')
    backup.run_trial_backup_v2(profile)
    assert observed() == ('CURRENT', 'VERIFIED')
    backup.run_trial_backup_v2(profile, verify_existing=True)
    assert observed() == ('CURRENT', 'VERIFIED')
    assert (legacy.read_bytes(), daily.read_bytes(), weekly.read_bytes()) == (
        b'prior failure evidence', daily_failure, weekly_failure)


def test_successful_daily_backup_emits_phase_timings(runtime_profile, fake_age, capsys):
    from pam.backup import trial_v2 as backup

    report = backup.run_trial_backup_v2(runtime_profile)

    assert report['status'] == 'BACKUP_ENCRYPTED_LOCAL_ONLY'
    prefix = 'PAM_BACKUP_DIAGNOSTIC '
    detail, = [json.loads(line.removeprefix(prefix)) for line in capsys.readouterr().err.splitlines()
        if line.startswith(prefix)]
    assert detail['outcome'] == 'SUCCEEDED'
    assert detail['phase'] == 'WRITE_RECEIPTS'
    assert detail['errors'] == []
    assert all(item['duration_ms'] >= 0 for item in detail['phases'])
    phases = [item['phase'] for item in detail['phases']]
    assert phases.index('CREATE_SPLIT_BACKUP') < phases.index('ENCRYPT_PERSONAL') < phases.index('ENCRYPT_MARKET')
    assert phases.index('ENCRYPT_MARKET') < phases.index('VERIFY_AND_PUBLISH') < phases.index('WRITE_RECEIPTS')


def test_backup_failure_or_expiry_cannot_resume_scheduler(monkeypatch):
    from pam.config import trial_backup_finish as m
    calls = []
    monkeypatch.setattr(m.subprocess, 'run', lambda args, **kwargs: calls.append(args))
    assert m.finish_backup('exit-code', profile_loader=lambda: None) is False
    def expired():
        raise ValueError('expired')
    assert m.finish_backup('success', profile_loader=expired) is False
    assert calls == []


def test_v2_operator_register_is_rejected(v2_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_operator import _register
    root, _, _ = v2_layout
    profile = load_trial_profile(root / 'config', root)
    with pytest.raises(ValueError, match='V2'):
        _register(profile, True)


def admission_fixture(profile, monkeypatch):
    """Synthetic receipt parser fixture; never evidence of native execution."""
    from uuid import uuid4
    from pam.config import trial_v2 as v
    root = Path(profile.admission['evidence_root'])
    synthetic_bases = copy.deepcopy(v.BASE_ARTIFACTS)
    for mapping in synthetic_bases.values():
        for name in mapping:
            path = root / name
            write_json(path, {'fixture': 'synthetic parser original ' + name})
            mapping[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(v, 'BASE_ARTIFACTS', synthetic_bases)
    evidence = dict(schema_version=2, kind='TrialAdmissionEvidenceV2', scope_sha256=profile.scope_sha256,
        contract_sha256=profile.contract_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
        minimum={}, month_required=dict.fromkeys(v.MONTH_REQUIRED, 'PENDING'), progress='40/44',
        wu042_status='IN_TRIAL_ACCEPTANCE_PENDING', production_authorized=False,
        formal_gate5='BLOCKED_INDEPENDENT_COPY', formal_gate8='OWNER_ONLY_UNCLAIMED', formal_gate9='PRODUCTION_NOT_AUTHORIZED')
    def ref(path):
        raw = path.read_bytes()
        return dict(path=path.relative_to(root).as_posix(), sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
    for gate in v.MINIMUM:
        directory = root / 'minimum' / gate
        directory.mkdir(parents=True)
        for stream in ('stdout', 'stderr'):
            path = directory / (stream + '.log')
            path.write_bytes(b'SYNTHETIC PARSER FIXTURE - NOT NATIVE EVIDENCE' if stream == 'stdout' else b'')
            path.chmod(0o600)
        artifact = directory / 'artifacts/native-result.json'
        write_json(artifact, {'fixture': 'synthetic parser result'})
        r = dict(schema_version=2, kind='PAMTrialNativeOperationV2', minimum=gate,
            operation_id=str(uuid4()), scope_sha256=profile.scope_sha256, contract_sha256=profile.contract_sha256,
            rc_manifest_sha256=profile.rc_manifest_sha256, platform='linux',
            started_at='2026-10-29T00:00:00+00:00', finished_at='2026-10-29T00:00:01+00:00',
            argv=['/synthetic/python', 'synthetic-reviewed-command'], cwd=str(profile.release_root / 'backend'),
            exit_code=0, stdout=ref(directory / 'stdout.log'), stderr=ref(directory / 'stderr.log'),
            artifacts=[ref(artifact), *(ref(root / name) for name in synthetic_bases.get(gate, {}))],
            facts=v.FACTS[gate], operator_id='synthetic-operator', reviewer_id='synthetic-independent-reviewer')
        review = dict(kind='PAMTrialIndependentReviewV2', operation_sha256=v.hash_json(r),
            scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
            reviewer_id=r['reviewer_id'], verdict='PASS', p1_count=0, p2_count=0)
        write_json(directory / 'review.json', review)
        r['review'] = ref(directory / 'review.json')
        write_json(directory / 'operation.json', r)
        evidence['minimum'][gate] = ref(directory / 'operation.json')
    return evidence


def test_v2_minimum_receipt_closure_allows_pending_month_and_immutable_start(v2_layout, monkeypatch):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_lifecycle import commit_trial_start, validate_trial_lifetime
    from pam.config.lifetime import validate_lifetime
    root, p, seal = v2_layout
    start = datetime(2026, 10, 31, 2, tzinfo=timezone.utc)
    write_json(root / 'config/test-lifetime.json', dict(test_root=str(root),
        starts_at='2026-10-28T01:10:56+00:00', expires_at='2026-11-04T01:10:56+00:00'))
    profile = load_trial_profile(root / 'config', root)
    evidence = admission_fixture(profile, monkeypatch)
    window = commit_trial_start(profile, evidence, clock=lambda: start)
    assert window.expires_at == datetime(2026, 11, 30, 2, tzinfo=timezone.utc)
    assert evidence['month_required'] == dict.fromkeys(('G3', 'G4', 'G6', 'G7'), 'PENDING')
    assert evidence['progress'] == '40/44'
    record = json.loads((root / 'config/test-lifetime.json').read_bytes())
    assert record['schema_version'] == 3 and record['profile'] == 'TRIAL_MONTH_V2'
    p['phase'] = 'observation'
    seal()
    observed = load_trial_profile(root / 'config', root, now=start)
    validate_lifetime(root / 'config', root, now=start)
    assert commit_trial_start(observed, evidence, clock=lambda: start + timedelta(days=1)) == window
    validate_trial_lifetime(observed, record, now=start)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root, now=window.expires_at)
    inspected = load_trial_profile(root / 'config', root, now=window.expires_at, allow_expired=True)
    with pytest.raises(ValueError):
        commit_trial_start(inspected, evidence, clock=lambda: window.expires_at)


def test_v2_failed_actual_receipt_refuses_admission(v2_layout, monkeypatch):
    from pam.config import trial_v2 as v
    from pam.config.trial_profile import load_trial_profile
    root, _, _ = v2_layout
    profile = load_trial_profile(root / 'config', root)
    evidence = admission_fixture(profile, monkeypatch)
    path = Path(profile.admission['evidence_root']) / evidence['minimum'][v.MINIMUM[0]]['path']
    receipt = json.loads(path.read_bytes())
    receipt['exit_code'] = 1
    evidence['minimum'][v.MINIMUM[0]]['sha256'] = write_json(path, receipt)
    evidence['minimum'][v.MINIMUM[0]]['size'] = path.stat().st_size
    with pytest.raises(ValueError):
        v.validate_admission(profile, evidence, now=datetime(2026, 10, 31, tzinfo=timezone.utc))


def test_v2_timer_stop_and_budget_are_closed(monkeypatch, tmp_path):
    repo = Path(__file__).resolve().parents[3]
    from pam.config.trial_operator import _bound_units, _business_units, backup_service_template
    p = SimpleNamespace(schema_version=2, config_root=tmp_path)
    assert 'pam-trial-backup-check.timer' in _business_units(p)
    assert 'pam-trial-restore-check.service' in _bound_units(p)
    assert 'pam-test-expiry.timer' not in _bound_units(p)
    for name in ('pam-trial-backup-check', 'pam-trial-restore-check'):
        service = (repo / 'ops/server' / backup_service_template(p, name + '.service')).read_text()
        assert 'Type=exec' in service and 'MemoryMax=32M' in service and 'CPUQuota=2%' in service
        assert 'Conflicts=pam-scheduler.service' in service
        assert 'pam-trial-monitor.timer pam-trial-monitor.service' in service
        assert 'PrivateNetwork=' not in service and 'PrivateUsers=' not in service
        assert 'CapabilityBoundingSet=' not in service and 'EnvironmentFile=' not in service
        assert 'ExecStopPost=@VENV_ROOT@/bin/python -m pam.config.trial_backup_finish' in service
        assert name + '.service' in (repo / 'ops/server/trial-stop.sh').read_text()
    assert '03:10:00 Asia/Shanghai' in (repo / 'ops/server/pam-trial-backup-check.timer.in').read_text()
    assert backup_service_template(SimpleNamespace(schema_version=1), 'pam-trial-backup-check.service') == 'pam-trial-backup-check.service.in'
    from pam.config import trial_backup_finish as finish
    calls = []
    monkeypatch.setattr(finish, 'assert_trial_operation_allowed', lambda *a, **kw: None)
    monkeypatch.setattr(finish.subprocess, 'run', lambda argv, **kwargs: calls.append(argv))
    assert finish.finish_backup('success', profile_loader=lambda: p)
    assert calls == [['systemctl', '--user', '--no-block', 'start', 'pam-trial-monitor.timer', 'pam-scheduler.service']]


def test_v2_carry_reads_original_setting_and_anchor_without_freezing_cursor(v2_layout):
    import sqlite3
    from pam.config import trial_v2 as v
    from pam.config.trial_profile import load_trial_profile
    root, p, _ = v2_layout
    profile = load_trial_profile(root / 'config', root)
    carried = json.loads((Path(p['admission']['records_root']) / 'carry.json').read_bytes())
    profile.db_path.parent.mkdir(parents=True)
    fields = list(carried['job_definitions'][0])
    with sqlite3.connect(profile.db_path) as db:
        db.execute('CREATE TABLE jobs_systemsetting (key TEXT, version INTEGER, value TEXT)')
        db.execute('INSERT INTO jobs_systemsetting VALUES (?, ?, ?)', ('trial-runtime', 1, json.dumps(carried['setting_value'])))
        db.execute('CREATE TABLE jobs_jobdefinition (' + ','.join('"' + k + '" ' + ('INTEGER' if k in ('enabled','config_version','interval_seconds','misfire_grace_seconds','max_attempts') else 'TEXT') for k in fields) + ')')
        for item in carried['job_definitions']:
            values = [json.dumps(item[k]) if k in ('config','version_bindings') else item[k] for k in fields]
            db.execute('INSERT INTO jobs_jobdefinition VALUES (' + ','.join('?' for _ in fields) + ')', values)
    v.validate_carry_database(profile)
    with sqlite3.connect(profile.db_path) as db:
        db.execute("UPDATE jobs_jobdefinition SET next_slot='2026-11-01T00:00:00+00:00'")
    v.validate_carry_database(profile)
    with sqlite3.connect(profile.db_path) as db:
        db.execute("UPDATE jobs_jobdefinition SET start_at='2026-11-01T00:00:00+00:00'")
    with pytest.raises(ValueError):
        v.validate_carry_database(profile)


def test_normal_v2_runtime_records_exact_profile_identity_without_validation_growth(env):
    from tests.integration.test_market_refresh_jobs import api, execute
    from tests.collector.test_fund_nav import Client
    from pam.jobs.models import JobBatch
    identity = dict(profile_sha256='1'*64, contract_sha256='2'*64, scope_sha256='3'*64, rc_manifest_sha256='4'*64)
    operations = []
    jobs, definitions = api(env, nav_client=Client(), nav_validation_mode='NORMAL_V2',
        trial_profile_identity=identity, scope_checker=lambda context, operation: operations.append(operation))
    context, result = execute(jobs, definitions, 'fund-nav-refresh', config={'codes': ['000307']})
    assert result.complete
    checkpoint = JobBatch.objects.get(run_id=context.ref.run_id, batch_key='nav:000307').checkpoint
    assert checkpoint['trial_profile_identity'] == identity
    assert checkpoint['nav_validation_mode'] == 'NORMAL_V2'
    assert 'publication' in operations
    assert not env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').exists()
