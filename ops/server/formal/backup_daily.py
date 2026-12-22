"""Run the formal backup, native recovery, and independent receipt lifecycle."""

import argparse
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from ops.server.formal import backup_postgres
from ops.server.formal_native_backup import DATABASE, _private_directory, _read_private


OPERATIONS = Path('/home/pamtest/pam-formal/operations')
RELEASE = Path(__file__).resolve().parents[3]
JOURNAL = 'formal-backup-evidence.json'
ORIGIN = 'https://110.42.240.113'
BEIJING = ZoneInfo('Asia/Shanghai')
DEFAULT_RETAIN_COUNT = 7


def prune_backups(backups_dir=None, *, keep=DEFAULT_RETAIN_COUNT, preserve=()):
    """Keep the newest archives plus protected digests, without traversing receipts."""
    if type(keep) is not int or keep < 1:
        raise ValueError('FORMAL_BACKUP_INVALID_KEEP')
    root = backup_postgres.BACKUPS if backups_dir is None else Path(backups_dir)
    protected = set(preserve)
    archives = []
    for path in root.iterdir():
        if not re.fullmatch(r'[0-9a-f]{64}\.age', path.name):
            continue
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            archives.append((info.st_mtime_ns, path.name))
    archives.sort(reverse=True)
    removed = []
    for _, name in archives[keep:]:
        path = root / name
        if path.stem not in protected:
            path.unlink()
            removed.append(name)
    return sorted(removed)


def _prune_round(row, keep=DEFAULT_RETAIN_COUNT):
    protected = [row['initial'].get('ciphertext_sha256')]
    if 'daily' in row:
        daily = row['daily']
        digest = daily.get('ciphertext_sha256')
        if digest is not None or daily.get('status') != 'FAILED':
            protected.append(digest)
    if any(not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value) for value in protected):
        raise ValueError('FORMAL_BACKUP_JOURNAL_UNVERIFIED')
    return prune_backups(keep=keep, preserve=protected)


def scheduled_slot(at):
    local = at.astimezone(BEIJING)
    slot = datetime.combine(local.date(), time(6, 5), BEIJING)
    return slot if slot <= local else slot - timedelta(days=1)


def independent_result(daily, digest, size, at):
    if (type(digest) is not str or not re.fullmatch('[0-9a-f]{64}', digest) or type(size) is not int or size <= 0
            or daily.get('status') != 'VERIFIED' or daily.get('ciphertext_sha256') != digest
            or daily.get('ciphertext_bytes') != size):
        raise ValueError('FORMAL_BACKUP_COPY_MISMATCH')
    return dict(status='VERIFIED', finished_at=at.isoformat(), ciphertext_sha256=digest,
                retrieval_source='independent-operator-disk', ciphertext_verified_at_each_transfer=True)


@contextmanager
def locked_journal():
    import fcntl

    _private_directory(OPERATIONS)
    with os.fdopen(os.open(OPERATIONS / '.formal-backup.lock', os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600),
                   'wb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = json.loads(_read_private(OPERATIONS / JOURNAL, 8192))
        if (raw.get('schema_version') != 1 or raw.get('kind') != 'PAMFormalBackupEvidenceV1'
                or raw.get('binding') != {'origin': ORIGIN, 'database': DATABASE} or 'initial' not in raw):
            raise ValueError('FORMAL_BACKUP_JOURNAL_UNVERIFIED')
        yield raw


def publish_history(row):
    from ops.server.formal_runtime_observer import read_history, write_history, utc_stamp

    path = OPERATIONS / 'formal-backup-history.json'
    events = read_history(path)
    for kind in ('daily', 'restore', 'independent'):
        if kind in row:
            events.append({**row[kind], 'kind': kind, 'scheduled_for': row['daily']['scheduled_for']})
    today = datetime.now(timezone.utc).date()
    unique = {}
    for event in events:
        kind, status = event['kind'], event['status']
        if kind not in ('daily', 'restore', 'independent') or status not in ('VERIFIED', 'FAILED'):
            continue
        finish = utc_stamp(event['finished_at'])
        if not 0 <= (today - finish.date()).days < 8:
            continue
        slot = utc_stamp(event['scheduled_for'])
        start = utc_stamp(event['started_at']) if event.get('started_at') else None
        if slot <= (start or finish) <= finish:
            unique[finish, kind] = dict(kind=kind, status=status, scheduled_for=slot.isoformat(),
                                        started_at=start.isoformat() if start else None, finished_at=finish.isoformat())
    write_history(path, [unique[key] for key in sorted(unique)])


def publish(row):
    # Keep successful and failed receipt snapshots, including the first historical manual round.
    history = backup_postgres.BACKUPS / 'receipts'
    history.mkdir(mode=0o700, exist_ok=True)
    _private_directory(history)
    current = OPERATIONS / JOURNAL
    for content in (_read_private(current, 8192), json.dumps(row, sort_keys=True)):
        name = hashlib.sha256(content.encode()).hexdigest() + '.json'
        try:
            with os.fdopen(os.open(history / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
                           'w', encoding='ascii') as output:
                output.write(content + '\n')
                output.flush()
                os.fsync(output.fileno())
        except FileExistsError:
            pass
    with NamedTemporaryFile(dir=OPERATIONS, prefix='.backup-', mode='w', encoding='ascii', delete=False) as output:
        pending = Path(output.name)
        try:
            json.dump(row, output, sort_keys=True)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            os.replace(pending, current)
        finally:
            pending.unlink(missing_ok=True)
    try:
        publish_history(row)
    except Exception:
        # The locked primary publication above is authoritative.
        pass


def record_failure(stage, started):
    # Separate from the strictly verified V1 journal. Never mask its original error.
    if stage not in ('export', 'encrypt', 'publish', 'restore', 'verify'):
        return
    pending = None
    try:
        print(json.dumps(dict(event='FORMAL_BACKUP_FAILED', stage=stage)), flush=True)
    except OSError:
        pass
    try:
        with NamedTemporaryFile(dir=OPERATIONS, mode='w', delete=False) as stream:
            pending = Path(stream.name)
            json.dump(dict(started_at=started.isoformat(), stage=stage), stream)
        os.replace(pending, OPERATIONS / 'formal-backup-failure.json')
    except OSError:
        try:
            if pending is not None:
                pending.unlink(missing_ok=True)
            print('FORMAL_BACKUP_DIAGNOSTIC_UNAVAILABLE', flush=True)
        except OSError:
            pass


def run():
    with locked_journal() as prior:
        started = datetime.now(timezone.utc)
        slot = scheduled_slot(started)
        previous = prior.get('daily', {})
        if (previous.get('scheduled_for') == slot.isoformat() and previous.get('status') == 'VERIFIED'
                and prior.get('restore', {}).get('status') == 'VERIFIED'):
            print('The current daily backup and native restore are already verified.')
            return
        if slot < datetime.fromisoformat(prior['initial']['cutover_at']):
            raise ValueError('FORMAL_BACKUP_SLOT_PRECEDES_CUTOVER')
        _private_directory(backup_postgres.BACKUPS)
        daily = dict(scheduled_for=slot.isoformat(), started_at=started.isoformat(),
                     status='FAILED', ciphertext_sha256=None, ciphertext_bytes=None)
        output = {key: prior[key] for key in ('kind', 'schema_version', 'initial', 'binding')}

        stage = 'export'

        def mark(value):
            nonlocal stage
            stage = value

        def sealed(digest, size):
            mark('restore')
            daily.update(status='VERIFIED', ciphertext_sha256=digest, ciphertext_bytes=size,
                         finished_at=datetime.now(timezone.utc).isoformat())

        def recovered(status, **proof):
            output['restore'] = dict(status=status, ciphertext_sha256=daily['ciphertext_sha256'],
                                     finished_at=datetime.now(timezone.utc).isoformat(), **proof)

        try:
            tables, guards = backup_postgres.backup_and_restore(RELEASE, sealed, on_stage=mark)
            recovered('VERIFIED', restored_tables_exact=tables, database_guards=guards,
                      restricted_runtime_preflight_passed=True)
        except Exception:
            record_failure(stage, started)
            if daily['status'] == 'VERIFIED':
                recovered('FAILED')
            raise
        finally:
            daily.setdefault('finished_at', datetime.now(timezone.utc).isoformat())
            try:
                output['daily'] = daily
                publish(output)
            except Exception:
                record_failure('publish', started)
                raise
        if daily['status'] == output['restore']['status'] == 'VERIFIED':
            try:
                _prune_round(output)
            except Exception:
                # Retention failures must not invalidate the published recovery proof.
                try:
                    print('FORMAL_BACKUP_PRUNE_FAILED', flush=True)
                except OSError:
                    pass
        print(f'Formal daily backup and native restore verified: {tables} tables, {guards} guards.')


def acknowledge(digest, size):
    with locked_journal() as row:
        receipt = independent_result(row.get('daily', {}), digest, size, datetime.now(timezone.utc))
        _private_directory(backup_postgres.BACKUPS)
        archive = backup_postgres.BACKUPS / (digest + '.age')
        info = archive.lstat()
        if archive.is_symlink() or not archive.is_file() or info.st_size != size or info.st_mode & 0o077:
            raise ValueError('FORMAL_BACKUP_SOURCE_COPY_UNVERIFIED')
        with archive.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                raise ValueError('FORMAL_BACKUP_SOURCE_COPY_UNVERIFIED')
        if row.get('independent', {}).get('ciphertext_sha256') != digest:
            publish({**row, 'independent': receipt})
        print('Independent ciphertext receipt verified.')


def check_schema():
    """Compare the same catalog digest as native recovery, without bootstrap access."""
    pg = backup_postgres
    policy = pg.policy
    policy.validate_environment(os.environ, policy.FORMAL_ROOT)
    expected = _read_private(pg.CONFIG / 'native-backup.schema.sha256', 65)
    if not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError('FORMAL_BACKUP_SCHEMA_UNVERIFIED')
    with pg.primary(policy.BACKUP_ROLE, policy.read_backup_password(pg.SOURCE_SECRET)) as source:
        source.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        policy.verify_source_identity(source.execute(policy._SOURCE_IDENTITY).fetchone())
        if pg.schema_digest(source) != expected:
            raise ValueError('FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest='operation', required=True)
    operations.add_parser('provision')
    operations.add_parser('check-schema')
    operations.add_parser('refresh-schema')
    operations.add_parser('run')
    prune = operations.add_parser('prune')
    prune.add_argument('--keep', type=int, default=DEFAULT_RETAIN_COUNT)
    ack = operations.add_parser('acknowledge')
    ack.add_argument('digest')
    ack.add_argument('size', type=int)
    args = parser.parse_args()
    try:
        if args.operation == 'provision':
            backup_postgres.provision()
        elif args.operation == 'check-schema':
            check_schema()
        elif args.operation == 'refresh-schema':
            with locked_journal():
                backup_postgres.provision(refresh=True)
        elif args.operation == 'run':
            run()
        elif args.operation == 'prune':
            with locked_journal() as row:
                _private_directory(backup_postgres.BACKUPS)
                removed = _prune_round(row, args.keep)
                print(f'Formal backup archives removed: {len(removed)}.')
        else:
            acknowledge(args.digest, args.size)
    except Exception as exc:
        # Keep account data, subprocess arguments and credentials out of the journal.
        known = ('FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED', 'FORMAL_BACKUP_SCHEMA_UNVERIFIED',
                 'FORMAL_BACKUP_SOURCE_COPY_UNVERIFIED', 'FORMAL_BACKUP_JOURNAL_UNVERIFIED',
                 'FORMAL_BACKUP_COPY_MISMATCH', 'FORMAL_BACKUP_SLOT_PRECEDES_CUTOVER',
                 'FORMAL_BACKUP_INVALID_KEEP')
        reason = str(exc) if isinstance(exc, ValueError) and str(exc) in known else 'FORMAL_BACKUP_FAILED'
        if args.operation == 'check-schema':
            print(json.dumps({'status': 'PRECHECK_REFUSED', 'reason': reason}), flush=True)
        else:
            print(f'Formal backup {args.operation} failed: {reason}', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
