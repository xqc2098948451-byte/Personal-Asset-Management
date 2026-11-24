"""Monitor the approved WU040 storage budget; stop only, never remove data."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
from time import sleep
import shutil
import subprocess
import sys
from uuid import uuid4
from .trial_resource_policy import install_postgresql_storage_policy, storage_limits

from .trial_profile import APPROVED_ROOT
from .trial_resource_policy import POSTGRESQL_BACKUP_DIRECTORIES

BROWSER_RUNTIME_ROOT = Path('/opt/pam-wu042/chromium-1248')
POSTGRESQL_ROOT = Path('data/postgresql-16.15')
POSTGRESQL_SOCKET = POSTGRESQL_ROOT / 'socket/.s.PGSQL.55432'
STORAGE_HOLD = 'TRIAL_STORAGE_HOLD'
SCHEDULER_HOLD = 'TRIAL_SCHEDULER_HOLD'
SCHEDULER_UNITS = ('pam-scheduler.service', 'pam-intraday-reference.timer', 'pam-intraday-reference.service')
STORAGE_WRITERS = (*SCHEDULER_UNITS, 'pam-trial-backup-check.timer', 'pam-trial-backup-check.service',
    'pam-trial-restore-check.service', 'pam-display-account.service', 'pam-display-public.service', 'pam-display-system.service')


class StorageTopologyError(ValueError):
    """Confirmed database storage outside the approved private filesystem."""


def log_protection(record, *, journal=False):
    line = json.dumps(record, separators=(',', ':'))
    try:
        print(line, flush=True)
    except OSError:
        journal = True
    if journal and sys.platform == 'linux':
        import syslog

        try:
            syslog.syslog(syslog.LOG_WARNING, line)
        except OSError:
            pass


def apply_protection(root, action, *, reason, operation, observed_at, affected=()):
    from .trial_lifecycle import atomic_private_json

    marker = {'PAUSE_STORAGE_WRITERS': STORAGE_HOLD, 'PAUSE_SCHEDULER': SCHEDULER_HOLD,
              'STOP_SITE': 'STOP_REQUESTED'}[action]
    target = Path(root) / 'config' / marker
    payload = dict(reason=reason, operation_id=operation, observed_at=observed_at.isoformat(), action=action)
    if action != 'STOP_SITE':
        try:
            if not target.exists() and not target.is_symlink():
                atomic_private_json(target, payload)
            subprocess.run(['systemctl', '--user', '--no-block', 'stop', *affected], check=True, timeout=10)
            return
        except (OSError, ValueError, subprocess.SubprocessError):
            log_protection(dict(payload, action='STOP_SITE', reason='ISOLATION_FAILED'), journal=True)
            return apply_protection(root, 'STOP_SITE', reason='ISOLATION_FAILED', operation=operation, observed_at=observed_at)
    try:
        if not target.exists() and not target.is_symlink():
            atomic_private_json(target, payload)
    except (OSError, ValueError):
        log_protection(dict(payload, reason='STOP_RECEIPT_UNAVAILABLE'), journal=True)
    subprocess.run(['systemctl', '--user', '--no-block', 'start', 'pam-test-expiry.service'], check=True, timeout=10)


def storage_action(capacity, *, profile=None):
    limits = storage_limits(profile)
    if capacity.get('free_bytes') is not None and capacity['free_bytes'] < limits['minimum_free_bytes']:
        return 'STOP_SITE'
    if any(capacity.get(key) is not None and capacity[key] >= limits[key] for key in ('code_bytes', 'private_bytes')):
        return 'PAUSE_STORAGE_WRITERS'
    return 'OBSERVE'


def directory_bytes(path, *, allowed_socket=None, backup_device=None):
    total = 0
    if Path(path).is_symlink():
        raise ValueError("Storage measurement rejects symlinks.")
    with os.scandir(path) as entries:
        for entry in entries:
            if backup_device is not None and entry.name in POSTGRESQL_BACKUP_DIRECTORIES:
                # Only these two owned, same-filesystem directories are covered
                # by the physical disk reserve instead of the private quota.
                node = os.stat(entry.path, follow_symlinks=False)
                if (not stat.S_ISDIR(node.st_mode) or node.st_dev != backup_device
                        or (os.name == 'posix' and node.st_uid != os.getuid())):
                    raise ValueError('PostgreSQL backup storage must remain on the private data filesystem.')
            elif allowed_socket is not None and Path(entry.path) == allowed_socket:
                node = entry.stat(follow_symlinks=False)
                if os.name != 'posix' or not stat.S_ISSOCK(node.st_mode) or node.st_uid != os.getuid():
                    raise ValueError('PostgreSQL socket type or owner differs.')
                total += node.st_size
            elif entry.is_symlink():
                # venv contains interpreter/library links. Count the link itself;
                # never traverse into another tree or follow cycles.
                total += entry.stat(follow_symlinks=False).st_size
            elif entry.is_dir(follow_symlinks=False):
                total += directory_bytes(entry.path, allowed_socket=allowed_socket)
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


def _postgresql_storage(root):
    cluster = root / POSTGRESQL_ROOT / 'cluster'
    socket_root = root / POSTGRESQL_SOCKET.parent
    required = (root / 'data', cluster.parent, cluster, cluster / 'pg_wal', cluster / 'pg_tblspc', socket_root)
    root_device = root.stat().st_dev
    for path in required:
        node = path.lstat()
        if (not stat.S_ISDIR(node.st_mode) or node.st_dev != root_device
                or (os.name == 'posix' and node.st_uid != os.getuid())):
            raise StorageTopologyError('PostgreSQL storage must remain in the private data filesystem.')
    if any((cluster / 'pg_tblspc').iterdir()):
        raise StorageTopologyError('External PostgreSQL tablespaces are unsupported.')


def measure_capacity(root):
    from .postgresql_production import production_postgresql_selected

    root = Path(root)
    postgresql = production_postgresql_selected(root / 'config')
    for attempt in range(2):
        try:
            code = approved_code_bytes(root)
            if postgresql:
                _postgresql_storage(root)
            socket = root / POSTGRESQL_SOCKET
            # The exact owned socket has no file contents. Its lock file and
            # all regular database files remain in the same private budget.
            backup_device = root.stat().st_dev if postgresql and root == Path(APPROVED_ROOT) else None
            private = (directory_bytes(root / 'data', allowed_socket=socket, backup_device=backup_device)
                if postgresql or socket.exists() or socket.is_symlink() else directory_bytes(root / 'data'))
            private += sum(directory_bytes(root / part) for part in ('config', 'secrets'))
            return dict(code_bytes=code, private_bytes=private, free_bytes=shutil.disk_usage(root).free)
        except FileNotFoundError:
            if attempt:
                raise
            print('{"phase":"capacity","state":"RETRY","reason":"ENTRY_DISAPPEARED"}', flush=True)
            sleep(0.1)


@contextmanager
def guard_bootstrap(phase):
    """Report an observer bootstrap failure without exposing exception text."""
    from pam.jobs.collection_diagnostics import error_code

    try:
        yield
    except Exception as exc:
        print(json.dumps(dict(allowed=False, reason="GUARD_BOOTSTRAP_FAILED", phase=phase, action='LOG_ONLY',
                              invocation_id=os.environ.get('INVOCATION_ID'),
                              error_code=error_code(exc)), separators=(",", ":")), flush=True)
        raise


def main():
    from pam.jobs.collection_diagnostics import error_code
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument('--web-start', action='store_true')
    args = parser.parse_args()
    if args.web_start and not args.check_only:
        parser.error('--web-start requires --check-only')
    root = Path(args.root)
    operation = os.environ.get('INVOCATION_ID') or uuid4().hex
    phase = "lifetime"
    capacity = {}
    failure = None
    try:
        if not root.is_absolute() or root.is_symlink():
            raise ValueError("Absolute real test root required.")
        from .lifetime import validate_lifetime
        validate_lifetime(root / 'config', root)
        phase = "capacity"
        from .postgresql_production import production_postgresql_selected
        if production_postgresql_selected(root / 'config'):
            install_postgresql_storage_policy(root / 'config')
        capacity = measure_capacity(root)
        allowed = budget_allowed(**capacity)
        action = storage_action(capacity)
        reason = 'DISK_FREE_BELOW_FLOOR' if action == 'STOP_SITE' else 'BUDGET_EXCEEDED' if not allowed else 'WITHIN_BUDGET'
    except Exception as exc:
        failure = error_code(exc)
        allowed = False
        if phase == 'lifetime' and isinstance(exc, OSError):
            action, reason = 'OBSERVE', 'LIFETIME_READ_UNAVAILABLE'
        elif phase == 'lifetime':
            action, reason = 'STOP_SITE', 'LIFETIME_REJECTED'
        elif isinstance(exc, StorageTopologyError):
            action, reason = 'STOP_SITE', 'POSTGRESQL_STORAGE_TOPOLOGY_INVALID'
        else:
            # Confirm disk headroom independently even when the directory walk failed.
            try:
                capacity['free_bytes'] = shutil.disk_usage(root).free
            except OSError:
                pass
            action = storage_action(capacity)
            reason = 'DISK_FREE_BELOW_FLOOR' if action == 'STOP_SITE' else 'MEASUREMENT_UNAVAILABLE'
    if args.web_start:
        hold = root / 'config' / STORAGE_HOLD
        allowed = (allowed or (action == 'PAUSE_STORAGE_WRITERS' and not hold.is_symlink() and hold.is_file())
                   or (reason == 'MEASUREMENT_UNAVAILABLE' and capacity.get('free_bytes', 0) >= storage_limits()['minimum_free_bytes']))
    observed = datetime.now(timezone.utc)
    report = dict(**capacity, allowed=allowed, phase=phase, reason=reason, action=action,
                  operation_id=operation, observed_at=observed.isoformat(), limits=storage_limits(),
                  error_code=failure, check_only=args.check_only)
    log_protection(report)
    if not args.check_only and action != 'OBSERVE':
        apply_protection(root, action, reason=reason, operation=operation, observed_at=observed, affected=STORAGE_WRITERS)
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.exit(main())
