"""Rotate real open operational logs without touching durable application state."""

from pathlib import Path
import os
import shutil
import subprocess
import sys

import pytest


SERVER = Path(__file__).resolve().parents[3] / "ops" / "server"


def test_private_rotation_bounds_archives_and_preserves_open_writers(tmp_path):
    template = SERVER / "logrotate.conf.in"
    assert template.is_file(), "The limited runtime needs explicit bounded log rotation"
    binary = shutil.which("logrotate") or "/usr/sbin/logrotate"
    if sys.platform != "linux" or not Path(binary).is_file():
        pytest.skip("Actual host logrotate is a Linux acceptance check")
    data = tmp_path / "data"
    logs = data / "logs"
    logs.mkdir(parents=True, mode=0o700)
    private_db = data / "preserved.sqlite3"
    private_body = data / "preserved.body"
    private_db.write_bytes(b"synthetic database sentinel")
    private_body.write_bytes(b"synthetic body sentinel")
    before = (private_db.read_bytes(), private_body.read_bytes())
    config = tmp_path / "logrotate.conf"
    config.write_text(template.read_text().replace("@DATA_ROOT@", str(data)))
    state = tmp_path / "rotation.state"
    names = ("web.log", "caddy.log", "scheduler.log", "monitor.log", "backup.log")
    for name in names:
        (logs / name).touch(mode=0o600)
    streams = [(logs / name).open("ab", buffering=0) for name in names]
    try:
        for cycle in range(5):
            for stream in streams:
                stream.write((f"synthetic operation {cycle}\n" * 60000).encode())
            result = subprocess.run([binary, "--state", str(state), str(config)],
                                    text=True, capture_output=True)
            assert result.returncode == 0, result.stderr
            for name, stream in zip(names, streams):
                assert (logs / name).stat().st_ino == os.fstat(stream.fileno()).st_ino
                stream.write(b"writer survived rotation\n")
                assert (logs / name).read_bytes() == b"writer survived rotation\n"
                archives = list(logs.glob(name + ".*"))
                assert 1 <= len(archives) <= 3
                assert {p.name for p in archives} <= {name + suffix for suffix in (".1", ".2.gz", ".3.gz")}
                assert all(p.stat().st_mode & 0o077 == 0 for p in [logs / name, *archives])
    finally:
        for stream in streams:
            stream.close()
    assert before == (private_db.read_bytes(), private_body.read_bytes())
