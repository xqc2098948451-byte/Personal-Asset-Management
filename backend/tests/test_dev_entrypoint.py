"""Exercise the Windows development entrypoint with real runtime paths."""

from pathlib import Path
import shutil
import socket
import subprocess
import sys

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell entrypoint")
@pytest.mark.parametrize("path_kind", ["default", "absolute", "relative"])
def test_backend_entrypoint_reaches_waitress_with_each_path_kind(path_kind):
    root = Path(__file__).resolve().parents[2]
    powershell = shutil.which("pwsh") or shutil.which("powershell")
    assert powershell is not None
    command = [
        powershell, "-NoProfile", "-NonInteractive", "-File",
        str(root / "ops/local/dev.ps1"), "-Target", "backend",
    ]
    if path_kind != "default":
        python = Path(sys.executable).resolve()
        value = str(python) if path_kind == "absolute" else "./" + python.relative_to(root).as_posix()
        command.extend(["-PythonPath", value])

    # Reserve a loopback port so the real Waitress startup fails promptly at bind.
    # Reaching bind proves the runtime survived the script's directory change;
    # no background server or subprocess tree is left running by this test.
    with socket.socket() as occupied:
        occupied.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        command.extend(["-Port", str(occupied.getsockname()[1])])
        result = subprocess.run(command, cwd=root, capture_output=True, timeout=30)
    output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    assert result.returncode != 0, output
    assert "waitress" in output and ".bind(" in output, output
    assert "[WinError 10013]" in output or "[WinError 10048]" in output, output
    print(f"PowerShell backend {path_kind} path: real Waitress bind reached; "
          f"reserved-port child exit={result.returncode}")
