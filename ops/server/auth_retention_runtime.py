"""Start the auth cleanup from a sealed PAM trial Web runtime."""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from hashlib import sha256


MEMBERS = ("auth_retention_runtime.py", "rate_limit.py", "cleanup_expired_auth.py")
PROTECTION = ("STOP_REQUESTED", "PG_COLLECTION_PAUSED", "TRIAL_STORAGE_HOLD", "TRIAL_SCHEDULER_HOLD")


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def checked(path, expected):
    require(path.resolve(strict=True) == path, "AUTH_RETENTION_FILE_PATH")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                and not info.st_mode & 0o022 and info.st_size <= 1024 * 1024,
                "AUTH_RETENTION_FILE_TYPE")
        data = stream.read()
    require(sha256(data).hexdigest() == expected, "AUTH_RETENTION_FILE_SEAL")
    return data


def load(name, path, data):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(data, str(path), "exec"), module.__dict__)
    return module


def web_binding(root):
    result = subprocess.check_output(
        ["systemctl", "--user", "show", "pam-web.service", "-p", "ExecStart", "--value"],
        text=True, timeout=5,
    )
    pattern = (rf"argv\[\]=({re.escape(str(root))}/runtime/venv(?:-quality-[0-9a-f]{{20}})?/bin/python)"
               rf" -I -B ({re.escape(str(root))}/releases/[a-z0-9_-]+/runtime.py) web ([0-9a-f]{{64}})\s*;")
    match = re.search(pattern, result)
    require(match, "AUTH_RETENTION_WEB_BINDING")
    python, runtime, seal = match.groups()
    require(Path(sys.executable) == Path(python), "AUTH_RETENTION_INTERPRETER_DRIFT")
    return Path(runtime), seal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    root = Path(os.environ["PAM_CONFIG_ROOT"]).parent
    here = Path(__file__).absolute().parent
    require(here.parent == root / "releases" and re.fullmatch(r"auth-retention-[0-9a-f]{16}", here.name)
            and re.fullmatch(r"[0-9a-f]{64}", args.manifest)
            and os.environ.get("PAM_DATABASE_BACKEND") == "postgresql", "AUTH_RETENTION_SCOPE")
    manifest = json.loads(checked(here / "manifest.json", args.manifest))
    require(set(manifest["files"]) == set(MEMBERS), "AUTH_RETENTION_MEMBER_SET")
    files = {name: checked(here / name, pin) for name, pin in manifest["files"].items()}
    runtime, seal = web_binding(root)
    live = json.loads(checked(runtime.with_name("manifest.json"), seal))
    require(Path(live["base_release"]) == Path(os.environ["PAM_RELEASE_ROOT"]) and
            Path.cwd() == Path(live["base_release"]) / "backend", "AUTH_RETENTION_BASE_DRIFT")
    graph = load("_pam_web_for_auth_retention", runtime, checked(runtime, live["files"]["runtime.py"]["sha256"]))
    graph.install(seal)
    require(web_binding(root) == (runtime, seal), "AUTH_RETENTION_ROLE_DRIFT")
    config = root / "config"
    lifetime = json.loads(checked(config / "test-lifetime.json", graph.MONTH))
    start, end = (datetime.fromisoformat(lifetime[key]) for key in ("starts_at", "expires_at"))
    require(start <= datetime.now(timezone.utc) < end, "AUTH_RETENTION_OUTSIDE_TRIAL")
    require(not args.apply or not any(os.path.lexists(config / name) for name in PROTECTION),
            "AUTH_RETENTION_PROTECTION_ACTIVE")

    from django.core.management import call_command
    from django.db import connection

    require(connection.vendor == "postgresql", "AUTH_RETENTION_DATABASE_BACKEND")
    load("pam.authentication.rate_limit", here / "rate_limit.py", files["rate_limit.py"])
    command = load("_pam_auth_retention_command", here / "cleanup_expired_auth.py", files["cleanup_expired_auth.py"])
    call_command(command.Command(), apply=args.apply)


if __name__ == "__main__":
    main()
