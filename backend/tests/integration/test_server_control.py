"""Exercise operator control against isolated service/HTTP process boundaries."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[3]
SHELL = shutil.which("bash") or ("C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else None)


@pytest.mark.parametrize("scenario,preexisting,success,retained", [
    ("healthy", False, True, True),
    ("skipped-web", False, False, False),
    ("bad-health", False, False, False),
    ("bad-health", True, False, True),
])
def test_start_reports_readiness_and_preserves_preexisting_services(tmp_path, scenario, preexisting, success, retained):
    if not SHELL or not Path(SHELL).exists():
        pytest.skip("POSIX shell unavailable")
    commands = tmp_path / "bin"
    state = tmp_path / "state"
    commands.mkdir()
    state.mkdir()
    systemctl = commands / "systemctl"
    systemctl.write_text('''#!/bin/sh
if command -v cygpath >/dev/null 2>&1; then STATE_DIR=$(cygpath -u "$STATE_DIR"); fi
case "$2" in
  start) if [ "$SCENARIO" != skipped-web ] || [ "$3" != pam-web.service ]; then touch "$STATE_DIR/$3"; fi ;;
  stop) rm -f "$STATE_DIR/$3" ;;
  is-active) if [ "$3" = --quiet ]; then unit=$4; else unit=$3; fi; test -f "$STATE_DIR/$unit" ;;
  is-failed) exit 1 ;;
  *) exit 2 ;;
esac
''', encoding="utf-8", newline="\n")
    (commands / "curl").write_text('''#!/bin/sh
[ "$SCENARIO" != bad-health ] || exit 22
printf '{"status":"alive"}'
''', encoding="utf-8", newline="\n")
    (commands / "sleep").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
    for command in commands.iterdir():
        command.chmod(0o755)
    if preexisting:
        for unit in ("pam-web.service", "pam-caddy.service"):
            (state / unit).touch()
    env = dict(os.environ, FAKE_BIN=str(commands), STATE_DIR=str(state), SCENARIO=scenario,
               CONTROL_SCRIPT=os.environ.get("WU040_CONTROL_SCRIPT", str(ROOT / "ops/server/control.sh")),
               PAM_HTTPS_URL="https://test.invalid")
    prefix = 'export PATH="$(cygpath -u "$FAKE_BIN"):$PATH";' if os.name == "nt" else 'export PATH="$FAKE_BIN:$PATH";'
    result = subprocess.run([SHELL, "--noprofile", "--norc", "-c",
                             prefix + ' exec /bin/sh "$CONTROL_SCRIPT" start'],
                            env=env, text=True, capture_output=True, timeout=30)
    assert (result.returncode == 0) is success, result.stderr
    if not success:
        assert 'readiness' in result.stderr
    assert (state / "pam-web.service").exists() is retained
    assert (state / "pam-caddy.service").exists() is retained
