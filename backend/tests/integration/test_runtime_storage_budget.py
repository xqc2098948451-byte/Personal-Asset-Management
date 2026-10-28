"""Runtime storage limits stop services rather than deleting retained data."""

import pytest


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
