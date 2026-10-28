"""Trial manifests fail closed before any ORM or source operation."""
import copy
import hashlib
import json
import os
from pathlib import Path

import pytest


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True), encoding='utf-8')
    path.chmod(0o600)
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def trial_layout(tmp_path, monkeypatch):
    from pam.config import trial_profile as module
    root = tmp_path
    config, release = root / 'config', root / 'releases' / 'rc'
    release.mkdir(parents=True)
    config.mkdir()
    monkeypatch.setattr(module, 'APPROVED_ROOT', str(root))
    monkeypatch.setattr(module, 'RUNNING_RELEASE', release)
    monkeypatch.setattr(module, 'APPROVED_ORIGIN', 'https://trial.example.test')
    monkeypatch.setattr(module, 'APPROVED_UID', os.getuid() if hasattr(os, 'getuid') else 0)
    authority = {'schema_version': 1, 'kind': 'PAMTrialAuthority',
        'governance_manifest_sha256': 'a' * 64, 'owner_decision_sha256': 'b' * 64,
        'decision_reference': 'UDR011', 'trial_authorized': True,
        'production_authorized': False, 'formal_gate5': 'BLOCKED_INDEPENDENT_COPY'}
    (config / 'governance-manifest.md').write_bytes(b'Synthetic published governance fixture')
    (config / 'owner-decision.md').write_bytes(b'Synthetic Owner preauthorization fixture')
    for key, name in [('governance_manifest_sha256', 'governance-manifest.md'), ('owner_decision_sha256', 'owner-decision.md')]:
        (config / name).chmod(0o600)
        authority[key] = hashlib.sha256((config / name).read_bytes()).hexdigest()
    write_json(config / 'trial-authority.json', authority)
    monkeypatch.setattr(module, 'APPROVED_AUTHORITY', authority)
    files = []
    for name in ('backend/pam/config/__init__.py', 'backend/manage.py', 'backend/requirements.lock', 'backend/requirements-test.lock', 'backend/pyproject.toml', 'frontend/dist/index.html'):
        target = release / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'# synthetic sealed file')
        files.append(dict(path=name, sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
    # The admission boundary reuses only this exact sealed stdlib policy module.
    for name in ('test_release.py', 'release-candidate.schema.json'):
        target = release / 'ops/server' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((Path(__file__).resolve().parents[3] / 'ops/server' / name).read_bytes())
        files.append(dict(path='ops/server/' + name, sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
    for name in ('requirements-test-map.json','retention-test-map.json','rc02-cases.json'):
        relative = 'docs/implementation/evidence/WU-041/' + name
        target = release / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((Path(__file__).resolve().parents[3] / relative).read_bytes())
        files.append(dict(path=relative, sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
    rc = write_json(release / 'rc-manifest.json', dict(schema_version=1, kind='PAMTrialCodeSeal',
        source_commit='a'*40, source_tree='b'*40, governance_commit='1caee7a1b9aa6d425953d7907eb2bc6d7886c3bd', files=files))
    seed = write_json(config / 'trial-seed-receipt.json', {'fixture': 'synthetic-only'})
    dataset = write_json(config / 'trial-dataset.json', {'schema_version': 1,
        'kind': 'PAMTrialSyntheticDataset', 'classification': 'SYNTHETIC_ONLY',
        'synthetic_owner_id': 1, 'dataset_id': 'trial-fixture', 'asset_ids': ['00000000-0000-4000-8000-000000000001'],
        'test_root': str(root), 'db_path': str(root / 'data/sqlite/pam-test.sqlite3'), 'seed_receipt_sha256': seed})
    recipient = 'age1qypqxpq9qcrsszg2pvxq6rs0zqg3yyc5z5tpwxqergd3c8g7rusqmwn7f2'
    profile = dict(schema_version=1, kind='PAMTrialProfile', environment='isolated_linux_test',
        phase='validation', profile_id='trial-v1', authority={k: v for k, v in authority.items() if k not in {'schema_version', 'kind'}},
        binding=dict(test_root=str(root), release_root=str(release), config_root=str(config),
            data_root=str(root / 'data'), db_path=str(root / 'data/sqlite/pam-test.sqlite3'),
            rc_manifest_sha256=rc, https_origin='https://trial.example.test', exercise_root=str(root / 'data/trial-exercise')),
        data=dict(classification='SYNTHETIC_ONLY', synthetic_owner_id=1, dataset_manifest_sha256=dataset),
        jobs=[dict(key='fund-nav-refresh', handler='fund-nav-refresh', interval_seconds=86400,
            max_attempts=1, config_version=1, required_for_trial=True, version_bindings={'source_policy': 1}, config={'codes': ['016452']}),
            dict(key='valuation-risk-refresh', handler='valuation-risk-refresh', interval_seconds=300,
            max_attempts=1, config_version=1, required_for_trial=True, version_bindings={'source_policy': 1},
            config={'synthetic_owner_id': 1, 'trigger_mode': 'ON_INPUT_GENERATION_CHANGE'})],
        sources=dict(source01_codes=['016452'], source06_codes=[], source05_profile=None,
            literal_targets_sha256=module.literal_targets_sha256(), nav_max_runs_per_local_day=2,
            contract_max_runs_per_local_day=1, quote_max_opportunities_per_local_day=2),
        providers=dict(valuation='TRIAL_ACCEPTED_INPUTS_V1', quote_date=None, quote_receipt_root=None,
            timezone='Asia/Shanghai', source_calendar='NONE'),
        backup=dict(mode='LOCAL_ONLY', test_key_only=True, recipient=recipient,
            recipient_fingerprint=hashlib.sha256(recipient.encode()).hexdigest(), package_root=str(root / 'data/trial-backups'),
            restore_root=str(root / 'data/trial-restores'), max_ready_packages=3, max_backup_bytes=1024, auto_delete=False),
        monitor=dict(interval_seconds=300, daily_timezone='Asia/Shanghai', log_max_bytes=1048576,
            log_backups=3, report_root=str(root / 'data/trial-reports'), external_notification='NONE', channel_reference=None),
        limits=dict(memory_total_mib=1008, cpu_total_percent=100, code_bytes=4294967296,
            private_bytes=2147483648, minimum_free_bytes=10737418240,
            end_policy='ONE_CALENDAR_MONTH_FROM_ACTUAL_ACCEPTANCE', maximum_elapsed_seconds=2678400))
    seal_profile(root, profile, authority)
    return root, profile


def seal_profile(root, profile, authority=None):
    if authority is None:
        from pam.config.trial_profile import APPROVED_AUTHORITY
        authority = APPROVED_AUTHORITY
    scope = hashlib.sha256(json.dumps({k: profile[k] for k in ('binding', 'data', 'jobs', 'sources', 'providers', 'backup', 'monitor', 'limits')}, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()
    sealed = dict(authority, scope_sha256=scope)
    authority_hash = write_json(root / 'config/trial-authority.json', sealed)
    profile['authority'] = {k: v for k, v in sealed.items() if k not in {'schema_version', 'kind'}}
    profile['authority']['authority_file_sha256'] = authority_hash
    write_json(root / 'config/trial-profile.json', profile)


def test_closed_profile_is_immutable_and_validation_is_not_observation(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    assert profile.synthetic_owner_id == 1
    assert profile.phase == 'validation'
    with pytest.raises(TypeError):
        profile.sources['source01_codes'] = ['UNAUTHORIZED']
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root, require_observation=True)


@pytest.mark.parametrize('change', [
    lambda p: p.update(extra=True),
    lambda p: p['sources'].update(source01_codes=['999999']),
    lambda p: p['sources'].update(literal_targets_sha256='0' * 64),
    lambda p: p['data'].update(synthetic_owner_id=2),
    lambda p: p['binding'].update(rc_manifest_sha256='0' * 64),
    lambda p: p['authority'].update(owner_decision_sha256='0' * 64),
    lambda p: p['jobs'][0].update(required_for_trial=False),
    lambda p: p['jobs'][0].update(handler='arbitrary-import'),
    lambda p: p['jobs'][1]['config'].update(synthetic_owner_id=2),
    lambda p: p['monitor'].update(external_notification='EMAIL'),
    lambda p: p['limits'].update(memory_total_mib=2048),
    lambda p: p.update(phase='production'),
    lambda p: p['jobs'][0].update(interval_seconds=True),
])
def test_profile_rejects_extra_scope_owner_source_and_rc_drift(trial_layout, change):
    from pam.config.trial_profile import load_trial_profile
    root, original = trial_layout
    candidate = copy.deepcopy(original)
    change(candidate)
    if candidate['authority'] == original['authority']:
        seal_profile(root, candidate)
    else:
        write_json(root / 'config/trial-profile.json', candidate)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)


def test_profile_rejects_duplicate_keys_and_missing_authority(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    root, original = trial_layout
    target = root / 'config/trial-profile.json'
    target.write_text('{"schema_version":1,"schema_version":1}', encoding='utf-8')
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)
    write_json(target, original)
    (root / 'config/trial-authority.json').unlink()
    with pytest.raises((ValueError, OSError)):
        load_trial_profile(root / 'config', root)


@pytest.mark.parametrize('target', ['backend/pam/config/__init__.py', 'frontend/dist/index.html', 'backend/requirements.lock'])
def test_profile_rejects_actual_code_drift(trial_layout, target):
    from pam.config.trial_profile import load_trial_profile
    root, profile = trial_layout
    (Path(profile['binding']['release_root']) / target).write_bytes(b'mutated code')
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)


def test_profile_rejects_unsealed_executable_and_governance_material(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    root, profile = trial_layout
    extra = Path(profile['binding']['release_root']) / 'backend/pam/injected.py'
    extra.write_text('import os', encoding='utf-8')
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)
    extra.unlink()
    (root / 'config/owner-decision.md').write_text('forged', encoding='utf-8')
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)


def test_recipient_checksum_and_authority_boolean_types_are_validated(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    root, profile = trial_layout
    valid = copy.deepcopy(profile)
    profile['backup']['recipient'] = 'age1' + 'q' * 58
    profile['backup']['recipient_fingerprint'] = hashlib.sha256(profile['backup']['recipient'].encode()).hexdigest()
    seal_profile(root, profile)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)
    seal_profile(root, valid)
    valid['authority']['trial_authorized'] = 1
    write_json(root / 'config/trial-profile.json', valid)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)


def test_code_seal_over_512_kib_rejected_even_with_matching_hash(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    root, profile = trial_layout
    path = Path(profile['binding']['release_root']) / 'rc-manifest.json'
    original = path.read_bytes()
    path.write_bytes(original + b' ' * (512 * 1024))
    profile['binding']['rc_manifest_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    seal_profile(root, profile)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root)
