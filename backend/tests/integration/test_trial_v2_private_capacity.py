"""Historical evidence links count as links; live package roots remain strict."""
from pathlib import Path
import os
from types import SimpleNamespace

import pytest


def test_private_capacity_counts_historical_symlink_without_following_and_rejects_package_link(tmp_path):
    from pam.backup.trial_v2 import _capacity
    from pam.backup.package import BackupInvalid, _safe_root
    root = tmp_path / 'trial'
    data = root / 'data'
    for name in ('data', 'config', 'secrets'):
        (root / name).mkdir(parents=True)
    packages, restores, reports = (data / name for name in ('trial-backups-v2', 'trial-restores-v2', 'trial-reports'))
    for path in (packages, restores, reports):
        path.mkdir()
    historical = data / 'original-full-evidence'
    historical.mkdir()
    (historical / 'retained.log').write_bytes(b'old native evidence')
    outside = tmp_path / 'outside-retained-target'
    outside.mkdir()
    payload = outside / 'payload.bin'
    payload.write_bytes(b'x' * 1024 * 1024)
    link = historical / 'pytest-directory-link'
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
            pytest.skip('Windows lacks symlink privilege; real symlink/package-root contract requires native Linux execution.')
        raise
    profile = SimpleNamespace(test_root=root, data_root=data,
        backup={'max_backup_bytes': 2 * 1024**3}, monitor={'report_root': str(reports)},
        limits={'private_bytes': 2 * 1024**3, 'minimum_free_bytes': 0})
    measured = _capacity(profile, packages, restores, reserve=0)
    assert measured == (historical / 'retained.log').stat().st_size + link.lstat().st_size
    assert measured < payload.stat().st_size
    assert link.is_symlink() and payload.stat().st_size == 1024 * 1024
    package_link = data / 'linked-live-packages'
    package_link.symlink_to(packages, target_is_directory=True)
    with pytest.raises((BackupInvalid, ValueError)):
        _safe_root(package_link)


def test_private_capacity_counts_existing_historical_hardlink_but_package_file_stays_strict(tmp_path):
    from pam.backup.trial_v2 import _capacity
    from pam.backup.restore import RestoreInvalid, _regular
    root = tmp_path / 'trial'
    for name in ('data', 'config', 'secrets'):
        (root / name).mkdir(parents=True)
    data = root / 'data'
    packages, restores, reports = (data / name for name in ('trial-backups-v2', 'trial-restores-v2', 'trial-reports'))
    for path in (packages, restores, reports):
        path.mkdir()
    payload = tmp_path / 'preserved-evidence-target.bin'
    payload.write_bytes(b'original historical test evidence')
    historical = data / 'retained-pytest-hardlink'
    historical.hardlink_to(payload)
    profile = SimpleNamespace(test_root=root, data_root=data,
        backup={'max_backup_bytes': 2 * 1024**3}, monitor={'report_root': str(reports)},
        limits={'private_bytes': 2 * 1024**3, 'minimum_free_bytes': 0})
    assert _capacity(profile, packages, restores, reserve=0) == historical.lstat().st_size
    assert payload.read_bytes() == b'original historical test evidence'
    package_file = packages / 'linked-live-input.bin'
    package_file.hardlink_to(payload)
    with pytest.raises((RestoreInvalid, ValueError)):
        _regular(package_file)
