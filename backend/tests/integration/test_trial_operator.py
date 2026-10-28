"""Operator defaults cannot activate jobs or invent a trial start."""
import pytest
from tests.integration.test_trial_profile import trial_layout, write_json  # noqa: F401


def test_default_action_is_read_only_inspection(monkeypatch, tmp_path):
    from pam.config import trial_operator as module
    calls = []
    profile = object()
    monkeypatch.setattr(module, 'APPROVED_ROOT', str(tmp_path))
    monkeypatch.setattr(module, 'load_trial_profile', lambda *args, **kwargs: profile)
    monkeypatch.setattr(module, 'inspect_profile', lambda p: {'status':'INSPECTED'} if p is profile else None)
    monkeypatch.setattr(module.subprocess, 'run', lambda *args, **kwargs: calls.append(args))
    assert module.main(['--profile',str(tmp_path / 'config/trial-profile.json')]) == 0
    assert calls == []


def test_operator_rejects_unknown_action_before_loading(monkeypatch):
    from pam.config import trial_operator as module
    monkeypatch.setattr(module, 'load_trial_profile', lambda *a, **k: pytest.fail('must not load'))
    with pytest.raises(SystemExit):
        module.main(['--profile','/home/pamtest/pam-wu040/config/trial-profile.json','--action','run-code'])


@pytest.mark.parametrize('path',['/tmp/elsewhere.json','relative/trial-profile.json'])
def test_profile_path_is_fixed_before_loading(monkeypatch, path):
    from pam.config import trial_operator as module
    monkeypatch.setattr(module, 'load_trial_profile', lambda *a, **k: pytest.fail('must not load'))
    assert module.main(['--profile',path]) == 1


def test_missing_real_integration_blocks_start_before_clock_or_units(monkeypatch, tmp_path):
    from pam.config import trial_operator as module
    from types import SimpleNamespace
    p = SimpleNamespace(config_root=tmp_path)
    monkeypatch.setattr(module, 'commit_trial_start', lambda *a, **k: pytest.fail('must not create S'))
    monkeypatch.setattr(module.subprocess, 'run', lambda *a, **k: pytest.fail('must not control units'))
    with pytest.raises((OSError, ValueError)):
        module.start_trial(p)


@pytest.fixture
def accepted_operator(trial_layout, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from hashlib import sha256
    from pam.config import trial_operator as module
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.test_trial_lifecycle import acceptance
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    now = datetime.now(timezone.utc)
    write_json(root / 'config/test-lifetime.json', {'test_root':str(root),
        'starts_at':(now-timedelta(hours=1)).isoformat(),'expires_at':(now+timedelta(days=1)).isoformat()})
    units = root / 'private-user-units'
    units.mkdir()
    monkeypatch.setattr(module, 'UNIT_ROOT', units)
    for name in (*module.BOUND_UNITS,'pam-test-expiry.timer'):
        path = units / name
        path.write_text('fixture unit: ' + name)
        path.chmod(0o600)
    for name in module.BOUND_CONFIG:
        path = profile.config_root / name
        path.write_text('fixture configuration: ' + name)
        path.chmod(0o600)
    candidate = acceptance(root, profile)
    write_json(root / 'config/trial-acceptance-candidate.json', candidate)
    module.accept_trial(profile)
    seal = module.strict_json(module.private_bytes(profile.release_root / 'rc-manifest.json'))
    proof = dict(result='PASS',scope_sha256=profile.scope_sha256,rc_manifest_sha256=profile.rc_manifest_sha256,
        work_commit=seal['source_commit'],integrated_main_commit='9'*40,
        unit_files={n:sha256((units/n).read_bytes()).hexdigest() for n in module.BOUND_UNITS},
        config_files={n:sha256((profile.config_root/n).read_bytes()).hexdigest() for n in module.BOUND_CONFIG})
    proof_hash = write_json(profile.config_root / 'trial-evidence/integration-review.json', proof)
    write_json(profile.config_root / 'trial-integration.json', dict(proof,schema_version=1,
        kind='PAMTrialIntegration',review_evidence_sha256=proof_hash,production_authorized=False))
    return module, profile, root


def test_start_records_actual_month_switches_profile_and_checks_each_unit(accepted_operator, monkeypatch):
    module, p, root = accepted_operator
    calls = []
    monkeypatch.setattr(module, '_systemctl', lambda *args: calls.append(args))
    result = module.start_trial(p)
    assert result['status'] == 'TRIAL_UNITS_ACTIVE'
    assert result['starts_at'] != result['expires_at']
    assert module.strict_json((p.config_root/'trial-profile.json').read_bytes())['phase'] == 'observation'
    assert set(c[-1] for c in calls if c[:2] == ('is-active','--quiet')) == set(module.BUSINESS_UNITS)
    assert (module.UNIT_ROOT/'pam-test-expiry.timer').read_bytes() == (p.config_root/'pam-test-expiry.timer').read_bytes()


def test_unit_configuration_drift_refuses_before_start(accepted_operator, monkeypatch):
    module, p, root = accepted_operator
    (module.UNIT_ROOT/'pam-web.service').write_text('unreviewed configuration')
    monkeypatch.setattr(module, 'commit_trial_start', lambda *a, **k: pytest.fail('must not create S'))
    monkeypatch.setattr(module, '_systemctl', lambda *a: pytest.fail('must not control services'))
    with pytest.raises(ValueError, match='drifted'):
        module.start_trial(p)
    assert not (p.config_root/'trial-start.json').exists()


def test_failed_unit_activation_stops_and_preserves_first_start(accepted_operator, monkeypatch):
    module, p, root = accepted_operator
    stopped = []
    def control(*args):
        if args == ('is-active','--quiet','pam-caddy.service'):
            raise module.subprocess.CalledProcessError(3, 'fixture inactive unit')
    monkeypatch.setattr(module, '_systemctl', control)
    monkeypatch.setattr(module, 'request_trial_stop', lambda profile, **kwargs: stopped.append(kwargs['reason']))
    with pytest.raises(module.subprocess.CalledProcessError):
        module.start_trial(p)
    original = (p.config_root/'trial-start.json').read_bytes()
    assert stopped == ['GUARD_FAILED']
    assert module.strict_json(original)['starts_at']
    # A retry uses the already-started profile and must preserve the first S/E.
    monkeypatch.setattr(module, '_systemctl', lambda *args: None)
    current = module.load_trial_profile(p.config_root, p.test_root)
    module.start_trial(current)
    assert (p.config_root/'trial-start.json').read_bytes() == original
