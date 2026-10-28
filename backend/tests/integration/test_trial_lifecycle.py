"""Start is an immutable admitted event, with a calendar-month safety fence."""
from datetime import datetime, timedelta, timezone
import json
import pytest
from tests.integration.test_trial_profile import trial_layout, write_json, seal_profile


@pytest.mark.parametrize(('start', 'end'), [
    ('2023-01-31T04:30:00+00:00', '2023-02-28T04:30:00+00:00'),
    ('2024-01-31T04:30:00+00:00', '2024-02-29T04:30:00+00:00'),
    ('2026-03-31T04:30:00+00:00', '2026-04-30T04:30:00+00:00'),
    ('2026-12-31T20:30:00+00:00', '2027-01-31T20:30:00+00:00'),
])
def test_calendar_month_clamps_in_shanghai(start, end):
    from pam.config.trial_lifecycle import calendar_month_end
    assert calendar_month_end(datetime.fromisoformat(start)) == datetime.fromisoformat(end)
    with pytest.raises(ValueError):
        calendar_month_end(datetime(2026, 1, 1))


def acceptance(root, profile):
    from pam.config.trial_lifecycle import REQUIRED_GATES
    from hashlib import sha256
    evidence = root / 'config/trial-evidence'
    evidence.mkdir(exist_ok=True)
    results = {}
    for gate in REQUIRED_GATES:
        raw = json.dumps({'gate': gate, 'scope_sha256': profile.scope_sha256,
            'rc_manifest_sha256': profile.rc_manifest_sha256, 'result': 'PASS'}).encode()
        path = evidence / (gate + '.json')
        path.write_bytes(raw)
        path.chmod(0o600)
        results[gate] = dict(result='PASS', evidence_sha256=sha256(raw).hexdigest())
    return dict(schema_version=1, kind='TrialAcceptanceEvidenceV1', scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, owner_decision_sha256=profile.authority['owner_decision_sha256'],
        gates=results, formal_gate5='BLOCKED_INDEPENDENT_COPY', formal_gate6='NOT_FORMALLY_PASSED',
        formal_gate7='NOT_FORMALLY_PASSED', production_authorized=False)


def test_start_requires_real_evidence_and_never_renews(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_lifecycle import commit_trial_start, validate_trial_lifetime
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    start = datetime(2026, 10, 28, tzinfo=timezone.utc)
    evidence = acceptance(root, profile)
    bad = dict(evidence, gates={})
    with pytest.raises(ValueError):
        commit_trial_start(profile, bad, clock=lambda: start)
    assert not (root / 'config/trial-start.json').exists()
    receipt = commit_trial_start(profile, evidence, clock=lambda: start)
    assert receipt.starts_at == start
    assert receipt.expires_at == datetime(2026, 11, 28, tzinfo=timezone.utc)
    again = commit_trial_start(profile, evidence, clock=lambda: start + timedelta(days=2))
    assert again == receipt
    record = json.loads((root / 'config/test-lifetime.json').read_text())
    validate_trial_lifetime(profile, record, now=start)
    for now in (start - timedelta(seconds=1), receipt.expires_at):
        with pytest.raises(ValueError):
            validate_trial_lifetime(profile, record, now=now)


def test_stop_prevents_operations_even_on_database_failure(trial_layout, monkeypatch):
    from pam.config.trial_profile import load_trial_profile, assert_trial_operation_allowed
    from pam.config.trial_lifecycle import request_trial_stop
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    calls = []
    monkeypatch.setattr('pam.config.trial_lifecycle.subprocess.run', lambda args, **kwargs: calls.append(args))
    result = request_trial_stop(profile, reason='DB_UNAVAILABLE', observed_at=datetime.now(timezone.utc))
    assert result.marker_written
    assert calls == [['systemctl', '--user', '--no-block', 'start', 'pam-test-expiry.service']]
    for operation in ('tick', 'retry', 'wire', 'publication', 'start'):
        with pytest.raises(ValueError, match='STOP'):
            assert_trial_operation_allowed(profile, operation=operation)
    monkeypatch.setattr('pam.config.trial_lifecycle.atomic_private_json', lambda *a: (_ for _ in ()).throw(OSError('full')))
    result = request_trial_stop(profile, reason='STORAGE_FULL', observed_at=datetime.now(timezone.utc))
    assert not result.marker_written
    assert len(calls) == 2


def test_start_renders_the_exact_expiry_and_refuses_stale_profile(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_lifecycle import commit_trial_start
    root, raw = trial_layout
    profile = load_trial_profile(root / 'config', root)
    now = datetime(2026, 1, 31, 12, 34, 56, tzinfo=timezone.utc)
    commit_trial_start(profile, acceptance(root, profile), clock=lambda: now)
    timer = (root / 'config/pam-test-expiry.timer').read_text()
    assert 'OnCalendar=2026-02-28 12:34:56 UTC' in timer
    assert 'Persistent=yes' in timer
    raw['sources']['nav_max_runs_per_local_day'] = 1
    seal_profile(root, raw)
    with pytest.raises(ValueError):
        commit_trial_start(profile, acceptance(root, profile), clock=lambda: now)


def test_observation_requires_start_and_validation_cannot_bypass_it(trial_layout):
    from pam.config.trial_profile import load_trial_profile, assert_trial_operation_allowed
    from pam.config.trial_lifecycle import commit_trial_start
    root, raw = trial_layout
    raw['phase'] = 'observation'
    write_json(root / 'config/trial-profile.json', raw)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root, require_observation=True)
    raw['phase'] = 'validation'
    write_json(root / 'config/trial-profile.json', raw)
    profile = load_trial_profile(root / 'config', root)
    start = datetime(2026, 10, 28, tzinfo=timezone.utc)
    commit_trial_start(profile, acceptance(root, profile), clock=lambda: start)
    with pytest.raises(ValueError):
        assert_trial_operation_allowed(profile, operation='wire', now=datetime(2026, 11, 29, tzinfo=timezone.utc))


def test_expired_profile_is_readable_only_by_explicit_inspection(trial_layout):
    from pam.config.trial_profile import load_trial_profile, assert_trial_operation_allowed
    from pam.config.trial_lifecycle import commit_trial_start
    root, raw = trial_layout
    profile = load_trial_profile(root / 'config', root)
    start = datetime(2026, 10, 28, tzinfo=timezone.utc)
    receipt = commit_trial_start(profile, acceptance(root, profile), clock=lambda: start)
    raw['phase'] = 'observation'
    write_json(root / 'config/trial-profile.json', raw)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root, now=receipt.expires_at)
    inspect = load_trial_profile(root / 'config', root, now=receipt.expires_at, allow_expired=True)
    with pytest.raises(ValueError):
        assert_trial_operation_allowed(inspect, operation='wire', now=receipt.expires_at)
    with pytest.raises(ValueError):
        load_trial_profile(root / 'config', root, now=receipt.expires_at, allow_expired=True, require_observation=True)


def test_validation_phase_web_start_also_checks_exact_trial_code(trial_layout):
    from pam.config.lifetime import validate_lifetime
    root, raw = trial_layout
    now = datetime(2026, 10, 28, tzinfo=timezone.utc)
    write_json(root / 'config/test-lifetime.json', dict(test_root=str(root), starts_at=now.isoformat(),
        expires_at=(now + timedelta(days=7)).isoformat()))
    validate_lifetime(root / 'config', root, now=now)
    from pathlib import Path
    (Path(raw['binding']['release_root']) / 'backend/manage.py').write_bytes(b'changed web entry')
    with pytest.raises(ValueError):
        validate_lifetime(root / 'config', root, now=now)
