"""Monitor the approved WU040 storage budget; stop only, never remove data."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
from time import sleep
import shutil
import subprocess
import sys
from .trial_resource_policy import storage_limits

BROWSER_RUNTIME_ROOT = Path('/opt/pam-wu042/chromium-1248')


def directory_bytes(path):
    total = 0
    if Path(path).is_symlink():
        raise ValueError("Storage measurement rejects symlinks.")
    with os.scandir(path) as entries:
        for entry in entries:
            if entry.is_symlink():
                # venv contains interpreter/library links. Count the link itself;
                # never traverse into another tree or follow cycles.
                total += entry.stat(follow_symlinks=False).st_size
            elif entry.is_dir(follow_symlinks=False):
                total += directory_bytes(entry.path)
            elif entry.is_file(follow_symlinks=False):
                total += entry.stat(follow_symlinks=False).st_size
            else:
                raise ValueError("Unknown storage entry.")
    return total


def budget_allowed(code_bytes, private_bytes, free_bytes, *, profile=None):
    limits = storage_limits(profile)
    return (0 <= code_bytes < limits['code_bytes'] and 0 <= private_bytes < limits['private_bytes']
            and free_bytes >= limits['minimum_free_bytes'])


def approved_code_bytes(root):
    """Include the one root-owned browser under the installed storage policy."""
    root = Path(root)
    total = sum(directory_bytes(root / part) for part in ('releases', 'runtime'))
    browser = BROWSER_RUNTIME_ROOT
    if any(path.is_symlink() for path in (browser, *browser.parents)):
        raise ValueError('Browser storage measurement rejects symlinks.')
    if browser.exists():
        total += directory_bytes(browser)
    return total


def measure_capacity(root):
    for attempt in range(2):
        try:
            code = approved_code_bytes(root)
            private = sum(directory_bytes(root / part) for part in ('data', 'config', 'secrets'))
            return dict(code_bytes=code, private_bytes=private, free_bytes=shutil.disk_usage(root).free)
        except FileNotFoundError:
            if attempt:
                raise
            print('{"phase":"capacity","state":"RETRY","reason":"ENTRY_DISAPPEARED"}', flush=True)
            sleep(0.1)


@contextmanager
def guard_bootstrap(phase):
    """Report observer prechecks while preserving the original stop decision."""
    from pam.jobs.collection_diagnostics import error_code

    try:
        yield
    except Exception as exc:
        print(json.dumps(dict(allowed=False, reason="GUARD_BOOTSTRAP_FAILED", phase=phase,
                              error_code=error_code(exc)), separators=(",", ":")), flush=True)
        raise


def main():
    from pam.jobs.collection_diagnostics import error_code
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    phase = "lifetime"
    try:
        root = Path(args.root)
        if not root.is_absolute() or root.is_symlink():
            raise ValueError("Absolute real test root required.")
        from .lifetime import validate_lifetime
        validate_lifetime(root / 'config', root)
        phase = "capacity"
        capacity = measure_capacity(root)
        allowed = budget_allowed(**capacity)
        report = dict(**capacity, allowed=allowed, phase=phase)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        allowed = False
        report = dict(allowed=False, reason="MEASUREMENT_UNAVAILABLE", phase=phase, error_code=error_code(exc))
    except Exception as exc:
        print(json.dumps(dict(allowed=False, reason="GUARD_EXCEPTION", phase=phase,
                              error_code=error_code(exc)), separators=(",", ":")), flush=True)
        raise
    print(json.dumps(report, separators=(",", ":")), flush=True)
    if not allowed:
        if not args.check_only:
            # Nonblocking: the emergency actor stops this guard as part of the
            # complete closure; waiting on ourselves would deadlock systemd.
            subprocess.run(["systemctl", "--user", "--no-block", "start", "pam-test-expiry.service"], check=True, timeout=10)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
