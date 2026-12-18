"""Retrieve verified formal backup ciphertext to the operator's Windows D drive."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile


_HOST = 'tencent-pam'
_SSH_OPTIONS = ('-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=10')
_SERVER_ROOT = '/home/pamtest/pam-formal-staging'
_SERVER_JOURNAL = '/home/pamtest/pam-formal/operations/formal-backup-evidence.json'
_ACKNOWLEDGE = ('cd /home/pamtest/pam-formal-current && /home/pamtest/pam-formal-runtime/venv/bin/python '
                '-B -m ops.server.formal.backup_daily acknowledge')
_INITIAL_ARCHIVE = '/home/pamtest/pam-formal-native-recovery-20261125-r3/formal-native.dump.age'
_DESTINATION = Path('D:/Asset Manage/pam-formal-independent-backups')
_BINDING = {'origin': 'https://110.42.240.113', 'database': 'pam_formal_published'}
_MAX_JOURNAL_BYTES = 8192


class NoVerifiedBackup(ValueError):
    """There is no completed routine ciphertext to retrieve."""


def _timestamp(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError('Backup receipt timestamps must include a timezone.')
    return parsed


def archive_identity(raw, *, initial_cutover, now):
    if len(raw) > _MAX_JOURNAL_BYTES:
        raise ValueError('Backup journal exceeds the expected size.')
    journal = json.loads(raw)
    if (journal['kind'] != 'PAMFormalBackupEvidenceV1' or journal['schema_version'] != 1
            or journal['binding'] != _BINDING):
        raise ValueError('Backup journal does not match the formal deployment.')
    initial = journal['initial']
    if initial_cutover:
        if (initial['ciphertext_verified_at_each_transfer'] is not True
                or initial['restricted_runtime_preflight_passed'] is not True
                or not _timestamp(initial['captured_at']) <= _timestamp(initial['native_pg_restore_verified_at'])
                <= _timestamp(initial['cutover_at']) <= now):
            raise ValueError('The initial recovery receipt is incomplete.')
        row = initial
    else:
        row = journal.get('daily')
        if row is None or row['status'] != 'VERIFIED':
            raise NoVerifiedBackup('No verified routine backup is available.')
        if (row['ciphertext_sha256'] == initial['ciphertext_sha256']
                or not _timestamp(initial['cutover_at']) <= _timestamp(row['scheduled_for'])
                <= _timestamp(row['started_at']) <= _timestamp(row['finished_at']) <= now):
            raise ValueError('No completed, independently identified formal backup is available.')
    digest = row['ciphertext_sha256']
    size = row['ciphertext_bytes']
    if re.fullmatch(r'[0-9a-f]{64}', digest) is None or digest == '0' * 64 or type(size) is not int or size <= 0:
        raise ValueError('The ciphertext identity is invalid.')
    return digest, size


def _reject_link(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('The backup destination contains a link or reparse point.')
    return info


def _verify_file(path, digest, size):
    info = _reject_link(path)
    if info is None or not stat.S_ISREG(info.st_mode) or info.st_size != size:
        raise ValueError('Ciphertext length does not match the receipt.')
    with path.open('rb') as stream:
        actual_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual_digest != digest:
        raise ValueError('Ciphertext SHA-256 does not match the receipt.')


def retrieve(root, digest, size, download):
    for entry in (*reversed(root.parents), root):
        _reject_link(entry)
    root.mkdir(exist_ok=True)
    final = root / f'{digest}.age'
    if _reject_link(final) is not None:
        _verify_file(final, digest, size)
        return 'ALREADY_VERIFIED'
    if shutil.disk_usage(root).free < size:
        raise ValueError('Insufficient space for the encrypted backup.')
    with tempfile.TemporaryDirectory(prefix='.retrieving-', dir=root) as folder:
        partial = Path(folder) / 'ciphertext.age'
        download(partial)
        _verify_file(partial, digest, size)
        with partial.open('r+b') as stream:
            os.fsync(stream.fileno())
        try:
            os.link(partial, final)
        except FileExistsError:
            _verify_file(final, digest, size)
            return 'ALREADY_VERIFIED'
    return 'TRANSFER_VERIFIED'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--initial-cutover', action='store_true', help='Retrieve the separate pre-cutover recovery point.')
    parser.add_argument('--require-current', action='store_true', help='Exit non-zero for an overdue daily backup.')
    arguments = parser.parse_args()
    if os.name != 'nt' or not _DESTINATION.parent.is_dir():
        parser.exit(1, 'The operator D drive backup parent is unavailable.\n')
    try:
        journal = subprocess.check_output([
            'ssh', *_SSH_OPTIONS, _HOST,
            f'head -c {_MAX_JOURNAL_BYTES + 1} {_SERVER_JOURNAL}',
        ], timeout=30)
        now = datetime.now(timezone.utc)
        digest, size = archive_identity(journal, initial_cutover=arguments.initial_cutover, now=now)
        scheduled = None if arguments.initial_cutover else json.loads(journal)['daily']['scheduled_for']
        overdue = scheduled is not None and now >= _timestamp(scheduled) + timedelta(days=1)
        source = _INITIAL_ARCHIVE if arguments.initial_cutover else f'{_SERVER_ROOT}/backups/{digest}.age'

        def download(partial):
            subprocess.run(['scp', '-q', *_SSH_OPTIONS, f'{_HOST}:{source}', str(partial)], check=True, timeout=3600)

        outcome = retrieve(_DESTINATION, digest, size, download)
    except NoVerifiedBackup as exc:
        parser.exit(1, f'{exc}\n')
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        parser.exit(1, 'No copy was published. Check the protected receipt, SSH connection and D drive.\n')
    if not arguments.initial_cutover:
        try:
            subprocess.run(['ssh', *_SSH_OPTIONS, _HOST, f'{_ACKNOWLEDGE} {digest} {size}'],
                           check=True, timeout=30, stdout=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            parser.exit(1, 'The D drive copy was verified. Server acknowledgment is pending.\n')
    if overdue:
        print('WARNING: pulled verified backup is OVERDUE relative to current daily slot', file=sys.stderr)
    print(json.dumps({'status': outcome, 'ciphertext_sha256': digest, 'ciphertext_bytes': size,
                      'backup_status': 'OVERDUE' if overdue else 'CURRENT', 'scheduled_for': scheduled}))
    if overdue and arguments.require_current:
        parser.exit(1)


if __name__ == '__main__':
    main()
