"""Runtime storage limits stop services rather than deleting retained data."""

import pytest
from pathlib import Path
import configparser


def test_storage_measurement_counts_real_files_without_following_links(tmp_path):
    from pam.config.storage_guard import directory_bytes

    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence" / "body").write_bytes(b"synthetic" * 8)
    assert directory_bytes(tmp_path) == 72


def test_venv_link_does_not_traverse_external_tree(tmp_path):
    from pam.config.storage_guard import directory_bytes

    root = tmp_path / "runtime"
    root.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    (external / "large").write_bytes(b"x" * 10000)
    link = root / "lib64"
    try:
        link.symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    assert directory_bytes(root) == link.lstat().st_size


@pytest.mark.parametrize("code,private,free,allowed", [
    (0, 0, 11 * 1024**3, True),
    (4 * 1024**3, 0, 11 * 1024**3, False),
    (0, 2 * 1024**3, 11 * 1024**3, False),
    (0, 0, 10 * 1024**3 - 1, False),
])
def test_storage_budget_boundary_is_fail_closed(code, private, free, allowed):
    from pam.config.storage_guard import budget_allowed

    assert budget_allowed(code, private, free) is allowed


def test_trial_units_share_budget_and_emergency_stop_is_reserved():
    server = Path(__file__).resolve().parents[3] / 'ops/server'
    total_memory = total_cpu = 0
    for name in ('web', 'caddy', 'scheduler', 'storage-guard', 'trial-monitor', 'test-expiry'):
        config = configparser.ConfigParser(strict=False, interpolation=None)
        config.read(server / ('pam-' + name + '.service.in'))
        service = config['Service']
        total_memory += int(service['MemoryMax'].removesuffix('M'))
        total_cpu += int(service['CPUQuota'].removesuffix('%'))
        if name != 'test-expiry':
            assert service['Slice'] == 'pam-trial.slice'
        else:
            assert service.get('Slice') != 'pam-trial.slice'
    assert (total_memory, total_cpu) == (1008, 100)
    config.read(server / 'pam-trial.slice.in')
    assert config['Slice']['MemoryMax'] == '992M'
    assert config['Slice']['CPUQuota'] == '99%'


def test_storage_guard_invalid_lifetime_requests_full_stop(monkeypatch, tmp_path):
    from pam.config import storage_guard
    calls = []
    monkeypatch.setattr('sys.argv', ['guard', '--root', str(tmp_path)])
    monkeypatch.setattr(storage_guard.subprocess, 'run', lambda argv, **kw: calls.append(argv))
    assert storage_guard.main() == 1
    assert calls == [['systemctl', '--user', '--no-block', 'start', 'pam-test-expiry.service']]


def test_storage_guard_unavailable_scan_does_not_stop_site(monkeypatch, tmp_path, capsys):
    from pam.config import lifetime, storage_guard

    monkeypatch.setattr('sys.argv', ['guard', '--root', str(tmp_path)])
    monkeypatch.setattr(lifetime, 'validate_lifetime', lambda *args: None)
    monkeypatch.setattr(storage_guard, 'measure_capacity', lambda root: (_ for _ in ()).throw(PermissionError()))
    from types import SimpleNamespace
    monkeypatch.setattr(storage_guard.shutil, 'disk_usage', lambda root: SimpleNamespace(free=20 * 1024**3))
    calls = []
    monkeypatch.setattr(storage_guard.subprocess, 'run', lambda argv, **kw: calls.append(argv))
    assert storage_guard.main() == 1
    assert calls == []
    assert 'MEASUREMENT_UNAVAILABLE' in capsys.readouterr().out


@pytest.mark.parametrize('free_bytes,expected', [(20 * 1024**3, 'PAUSE_STORAGE_WRITERS'),
    (10 * 1024**3 - 1, 'STOP_SITE')])
def test_confirmed_storage_failure_acts_at_the_required_scope(monkeypatch, tmp_path, capsys, free_bytes, expected):
    from pam.config import lifetime, storage_guard

    (tmp_path / 'config').mkdir()
    monkeypatch.setattr('sys.argv', ['guard', '--root', str(tmp_path)])
    monkeypatch.setattr(lifetime, 'validate_lifetime', lambda *args: None)
    monkeypatch.setattr(storage_guard, 'measure_capacity', lambda root: dict(
        code_bytes=100, private_bytes=2 * 1024**3, free_bytes=free_bytes))
    calls = []
    monkeypatch.setattr(storage_guard.subprocess, 'run', lambda argv, **kw: calls.append(argv))
    assert storage_guard.main() == 1
    assert expected in capsys.readouterr().out
    assert len(calls) == 1
    if expected == 'STOP_SITE':
        assert calls[0][-2:] == ['start', 'pam-test-expiry.service']
    else:
        assert calls[0][3] == 'stop' and 'pam-web.service' not in calls[0]
        assert 'pam-scheduler.service' in calls[0] and 'pam-trial-backup-check.service' in calls[0]
        assert (tmp_path / 'config/TRIAL_STORAGE_HOLD').is_file()


def test_storage_guard_rechecks_one_disappearing_entry(monkeypatch, tmp_path):
    from pam.config import lifetime, storage_guard
    from unittest.mock import Mock

    monkeypatch.setattr('sys.argv', ['guard', '--root', str(tmp_path)])
    monkeypatch.setattr(lifetime, 'validate_lifetime', lambda *args: None)
    scan = Mock(side_effect=[FileNotFoundError(), 0])
    monkeypatch.setattr(storage_guard, 'approved_code_bytes', scan)
    monkeypatch.setattr(storage_guard, 'directory_bytes', lambda path: 0)
    monkeypatch.setattr(storage_guard, 'budget_allowed', lambda **kw: True)
    stop = Mock()
    monkeypatch.setattr(storage_guard.subprocess, 'run', stop)
    assert storage_guard.main() == 0
    assert scan.call_count == 2
    stop.assert_not_called()


def test_stop_actor_covers_every_service_and_timer_without_stopping_itself():
    import shlex
    server = Path(__file__).resolve().parents[3] / 'ops/server'
    command = next(line for line in (server/'trial-stop.sh').read_text().splitlines() if line.startswith('exec '))
    targets = set(shlex.split(command)[4:])
    assert targets == {'pam-web.service','pam-caddy.service','pam-scheduler.service','pam-trial-backup-check.service',
        'pam-storage-guard.service','pam-storage-guard.timer','pam-trial-monitor.service','pam-trial-monitor.timer',
        'pam-trial-backup-check.timer','pam-trial-restore-check.service','pam-test-expiry.timer'}
    assert 'pam-test-expiry.service' not in targets
    from pam.config.trial_operator import STOP_UNITS
    assert targets == set(STOP_UNITS) | {'pam-trial-backup-check.timer', 'pam-trial-restore-check.service'}
