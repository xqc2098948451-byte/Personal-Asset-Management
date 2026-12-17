def test_guard_timer_and_service_receipts(monkeypatch):
    from ops.server import formal_runtime_observer as runtime

    for timer, details, expected in [
        (None, {}, (None, 'CHECK_PENDING')), ('failed', {}, ('failed', 'TIMER_INACTIVE')),
        ('active', {}, (None, 'CHECK_PENDING')), ('active', {'Result': 'private'}, ('failed', 'SERVICE_FAILED')),
        ('active', dict(Result='success', ExecMainExitTimestampMonotonic='0'), (None, 'CHECK_PENDING')),
        ('active', dict(Result='success', ExecMainExitTimestampMonotonic='42'), ('active', None))]:
        monkeypatch.setattr(runtime, 'unit_state', lambda name: timer)
        monkeypatch.setattr(runtime, 'unit_properties', lambda *args: details)
        assert runtime.storage_guard_check() == expected
        assert runtime.storage_guard_state() == expected[0]


def test_guard_stop_floor(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    from ops.server.formal import storage_guard as guard

    monkeypatch.setattr(guard, 'require_private_root', lambda root: None)
    for free in (guard.MINIMUM_FREE_BYTES, guard.MINIMUM_FREE_BYTES - 1):
        monkeypatch.setattr(guard.shutil, 'disk_usage', lambda path: SimpleNamespace(free=free))
        guard.enforce_floor(tmp_path, tmp_path)
        assert (tmp_path / guard.STOP_MARKER).exists() == (free < guard.MINIMUM_FREE_BYTES)
    guard.enforce_floor(tmp_path, tmp_path)
    assert capsys.readouterr().out.strip() == 'LOW_DISK_SPACE STOP_REQUESTED'


def test_sample_guard_precedence(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from ops.server import formal_runtime_observer as runtime

    monkeypatch.setattr(runtime, 'host_memory', lambda: (50, 100))
    monkeypatch.setattr(runtime, 'probe_loopback_https', lambda origin: (False, None))
    monkeypatch.setattr(runtime, 'unit_state', lambda name: 'failed')
    floor = 10 * 1024**3
    for free, stop, expected in [(floor, False, 'TIMER_INACTIVE'), (floor, True, 'STOP_REQUESTED'),
                                 (floor - 1, True, 'LOW_DISK_SPACE')]:
        monkeypatch.setattr(runtime, 'stop_state', lambda root: stop)
        monkeypatch.setattr(runtime.shutil, 'disk_usage', lambda root: SimpleNamespace(free=free, total=2 * floor))
        sample = runtime.sample('test', tmp_path, tmp_path)
        assert sample['storage_guard'] == 'failed' and sample['storage_guard_reason'] == expected
