from pam.config import storage_guard


def test_fixed_browser_tree_is_in_the_same_code_budget(tmp_path, monkeypatch):
    root = tmp_path / 'app'
    browser = tmp_path / 'root-owned-browser'
    for path in (root / 'releases', root / 'runtime', browser):
        path.mkdir(parents=True)
    (root / 'releases' / 'app').write_bytes(b'a' * 31)
    (root / 'runtime' / 'python').write_bytes(b'b' * 17)
    (browser / 'chrome-headless-shell').write_bytes(b'c' * 53)
    monkeypatch.setattr(storage_guard, 'BROWSER_RUNTIME_ROOT', browser, raising=False)
    assert storage_guard.approved_code_bytes(root) == 101


def test_legacy_without_browser_keeps_original_measurement(tmp_path, monkeypatch):
    root = tmp_path / 'app'
    for path in (root / 'releases', root / 'runtime'):
        path.mkdir(parents=True)
    (root / 'runtime' / 'python').write_bytes(b'b' * 17)
    monkeypatch.setattr(storage_guard, 'BROWSER_RUNTIME_ROOT', tmp_path / 'not-installed', raising=False)
    assert storage_guard.approved_code_bytes(root) == 17
