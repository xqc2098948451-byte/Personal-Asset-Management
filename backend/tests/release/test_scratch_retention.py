"""Characterize the release scratch contract through real pytest fixtures."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from xml.etree import ElementTree

import pytest


CHILD = r'''
import json
import os
from pathlib import Path
import stat
import pytest

FORMAL = Path(__file__).parent / "formal"
MODE = "__OUTCOME__"
DATA = b"synthetic scratch payload\x00\xff"

@pytest.fixture
def payload(tmp_path):
    artifact = tmp_path / "payload.bin"
    artifact.write_bytes(DATA)
    if os.name == "posix":
        artifact.chmod(0o700)
    (FORMAL / "location.json").write_text(json.dumps(str(artifact)), encoding="utf-8")
    try:
        yield artifact
    finally:
        assert artifact.read_bytes() == DATA
        if os.name == "posix":
            assert stat.S_IMODE(artifact.stat().st_mode) == 0o700
        (FORMAL / "fixture-finished.log").write_bytes(b"payload intact at fixture teardown")
        if MODE == "teardown_error":
            raise RuntimeError("intentional teardown diagnostic")
        if MODE in {"replaced", "moved_outside", "symlink"}:
            tmp_path.rename(FORMAL / "original")
            if MODE == "replaced":
                tmp_path.mkdir()
                (tmp_path / "unrelated.bin").write_bytes(b"replacement directory must survive")
            elif MODE == "symlink":
                target = FORMAL / "target"
                target.mkdir()
                (target / "unrelated.bin").write_bytes(b"symlink target must survive")
                tmp_path.symlink_to(target, target_is_directory=True)

@pytest.fixture
def ready(payload):
    if MODE == "setup_error":
        raise RuntimeError("intentional setup diagnostic")
    if MODE == "setup_skipped":
        pytest.skip("intentional setup skipped diagnostic")
    return payload

def test_payload(ready):
    assert ready.read_bytes() == DATA
    if MODE == "failed":
        pytest.fail("intentional failure diagnostic")
    if MODE == "skipped":
        pytest.skip("intentional skipped diagnostic")
    if MODE == "xfailed":
        pytest.xfail("intentional xfail diagnostic")
    if MODE == "interrupt":
        raise KeyboardInterrupt("intentional interrupt diagnostic")

if MODE == "xpassed":
    test_payload = pytest.mark.xfail(reason="intentional unexpected pass diagnostic")(test_payload)
'''


@pytest.mark.parametrize("outcome,exit_code", [
    ("passed", 0), ("failed", 1), ("skipped", 0), ("xfailed", 0),
    ("setup_error", 1), ("teardown_error", 1), ("interrupt", 2),
    ("setup_skipped", 0), ("xpassed", 0),
    ("replaced", 0), ("moved_outside", 0),
    pytest.param("symlink", 0, marks=pytest.mark.skipif(
        os.name != "posix", reason="Native POSIX symlink boundary; Windows privileges differ")),
])
def test_only_successful_scratch_is_removed_after_fixture_teardown(tmp_path, outcome, exit_code):
    """Changing retention to all/none must break the observable release contract."""
    formal = tmp_path / "formal"
    formal.mkdir()
    declared = {
        "inventory.json": b'{"nodes":["test_payload"]}\n',
        "rc02.scratch.sqlite3": b"synthetic separately declared fixture\x00",
        "browser.json": b'{"synthetic_browser_artifact":true}\n',
    }
    for name, content in declared.items():
        (formal / name).write_bytes(content)
    child = tmp_path / "test_child.py"
    child.write_text(CHILD.replace("__OUTCOME__", outcome), encoding="utf-8")
    config = Path(__file__).resolve().parents[2] / "pyproject.toml"
    command = [sys.executable, "-m", "pytest", "-c", str(config), "--noconftest",
               "-p", "tests.conftest",
               "--basetemp", str(tmp_path / "pytest"), "--junitxml", str(formal / "junit.xml"),
               "-q", str(child)]
    with (formal / "native.stdout.log").open("wb") as stdout, (formal / "native.stderr.log").open("wb") as stderr:
        result = subprocess.run(command, cwd=tmp_path, stdout=stdout, stderr=stderr, timeout=60, check=False)
    assert result.returncode == exit_code, ((formal / "native.stdout.log").read_bytes(),
                                          (formal / "native.stderr.log").read_bytes())
    assert (formal / "native.stdout.log").stat().st_size > 0
    assert (formal / "native.stderr.log").exists()
    assert (formal / "fixture-finished.log").read_bytes() == b"payload intact at fixture teardown"
    assert ElementTree.parse(formal / "junit.xml").getroot().tag == "testsuites"
    assert {name: (formal / name).read_bytes() for name in declared} == declared
    artifact = Path(json.loads((formal / "location.json").read_text(encoding="utf-8")))
    if outcome in {"replaced", "moved_outside", "symlink"}:
        assert (formal / "original/payload.bin").read_bytes() == b"synthetic scratch payload\x00\xff"
        if outcome == "replaced":
            assert (artifact.parent / "unrelated.bin").read_bytes() == b"replacement directory must survive"
        elif outcome == "symlink":
            assert artifact.parent.is_symlink()
            assert (formal / "target/unrelated.bin").read_bytes() == b"symlink target must survive"
    elif outcome == "passed":
        assert not artifact.parent.exists(), "successful tmp_path retained after fixture teardown"
    else:
        assert artifact.read_bytes() == b"synthetic scratch payload\x00\xff"
        if os.name == "posix":
            assert stat.S_IMODE(artifact.stat().st_mode) == 0o700
