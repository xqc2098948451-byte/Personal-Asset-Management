"""Prune inactive operational logs in explicitly selected directories."""

import argparse
from contextlib import ExitStack, contextmanager
import errno
import json
import os
from pathlib import Path
import re
import signal
import stat
import sys
import time

if sys.platform == 'linux':
    import fcntl


DEFAULT_DAYS = 30
DAY_NS = 86_400 * 10**9
PROTECTED_NAME_PARTS = frozenset({
    'bak', 'backup', 'backups', 'db', 'dump', 'enc', 'evidence', 'json',
    'receipt', 'receipts', 'sha256', 'sqlite', 'sqlite3', 'sql', 'wal',
})


def retention_days(name, days):
    name = name.lower()
    if PROTECTED_NAME_PARTS.intersection(re.split(r'[._-]+', name)):
        return None
    if name.endswith('.jsonl'):
        return max(DEFAULT_DAYS, days)
    if name.endswith('.log') or '.log.' in name:
        return days
    return None


@contextmanager
def open_log_directory(path):
    if '..' in path.parts:
        raise ValueError(f'parent traversal in log directory: {path}')

    if sys.platform != 'linux':
        # Non-Linux hosts can preview a directory without changing files.
        for component in (*reversed(path.parents), path):
            info = component.lstat()
            if (not stat.S_ISDIR(info.st_mode)
                    or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError(f'log directory contains a link or non-directory: {component}')
        yield path
        return

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(path.anchor, flags)
    try:
        for component in path.parts[1:]:
            child = os.open(component, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        yield directory
    finally:
        os.close(directory)


def prune_entry(directory, entry, original, cutoff, dry_run):
    if not isinstance(directory, int):
        if dry_run:
            return True
        raise ValueError('deletion requires Linux directory descriptors and file leases')

    try:
        fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except OSError as error:
        if error.errno in (errno.ENOENT, errno.ELOOP, errno.EAGAIN):
            return False
        raise

    try:
        current = os.fstat(fd)
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(original, current):
            return False

        # A write lease fails while another process has the inode open.
        # SIGURG is ignored by default. Check for a pending break before unlinking.
        fcntl.fcntl(fd, fcntl.F_SETSIG, signal.SIGURG)
        try:
            fcntl.fcntl(fd, fcntl.F_SETLEASE, fcntl.F_WRLCK)
        except OSError as error:
            if error.errno == errno.EAGAIN:
                return False
            raise

        try:
            current = os.stat(entry.name, dir_fd=directory, follow_symlinks=False)
            if (not stat.S_ISREG(current.st_mode) or not os.path.samestat(original, current)
                    or current.st_nlink != 1
                    or current.st_mtime_ns >= cutoff or current.st_size != original.st_size
                    or fcntl.fcntl(fd, fcntl.F_GETLEASE) != fcntl.F_WRLCK):
                return False
            if not dry_run:
                os.unlink(entry.name, dir_fd=directory)
            return True
        except FileNotFoundError:
            return False
    finally:
        os.close(fd)


def prune_logs(log_dirs, days, dry_run):
    summary = dict(scanned=0, pruned=0, freed_bytes=0, days=days, dry_run=dry_run)
    now = time.time_ns()
    paths = dict.fromkeys(path.absolute() for path in log_dirs)
    with ExitStack() as stack:
        directories = [stack.enter_context(open_log_directory(path)) for path in paths]
        for directory in directories:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        if isinstance(directory, int):
                            info = entry.stat(follow_symlinks=False)
                        else:
                            # On Windows, DirEntry.stat does not report link counts.
                            info = os.stat(entry.path, follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    if (not stat.S_ISREG(info.st_mode)
                            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                        continue
                    summary['scanned'] += 1
                    keep_days = retention_days(entry.name, days)
                    if keep_days is None or info.st_nlink != 1:
                        continue
                    cutoff = now - keep_days * DAY_NS
                    if info.st_mtime_ns < cutoff and prune_entry(directory, entry, info, cutoff, dry_run):
                        summary['pruned'] += 1
                        summary['freed_bytes'] += info.st_size
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log-dir', action='append', type=Path, required=True)
    parser.add_argument('--days', type=int, default=DEFAULT_DAYS)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--json', action='store_true', help='emit the JSON summary (default)')
    args = parser.parse_args(argv)
    if args.days < 1:
        parser.error('--days must be at least 1')
    if sys.platform != 'linux' and not args.dry_run:
        parser.error('deletion requires Linux. Use --dry-run to preview on this host')

    try:
        summary = prune_logs(args.log_dir, args.days, args.dry_run)
    except (OSError, ValueError) as error:
        parser.exit(1, f'log retention: {error}\n')
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
