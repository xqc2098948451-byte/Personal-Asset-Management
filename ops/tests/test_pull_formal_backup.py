from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from io import StringIO

from ops.local import pull_formal_backup as pull

from ops.local.pull_formal_backup import NoVerifiedBackup, archive_identity, retrieve


class PullFormalBackupTest(unittest.TestCase):
    def test_initial_backup_can_be_selected_only_in_cutover_mode(self):
        initial = {
            'ciphertext_verified_at_each_transfer': True,
            'restricted_runtime_preflight_passed': True,
            'captured_at': '2026-11-25T19:30:00+08:00',
            'native_pg_restore_verified_at': '2026-11-25T19:40:00+08:00',
            'cutover_at': '2026-11-25T19:50:00+08:00',
            'ciphertext_sha256': 'a' * 64,
            'ciphertext_bytes': 100,
        }
        journal = {
            'kind': 'PAMFormalBackupEvidenceV1',
            'schema_version': 1,
            'binding': {'origin': 'https://110.42.240.113', 'database': 'pam_formal_published'},
            'initial': initial,
        }
        now = datetime(2026, 11, 27, tzinfo=timezone.utc)
        self.assertEqual(archive_identity(json.dumps(journal), initial_cutover=True, now=now), ('a' * 64, 100))
        with self.assertRaises(NoVerifiedBackup):
            archive_identity(json.dumps(journal), initial_cutover=False, now=now)
        journal['daily'] = {
            'status': 'VERIFIED',
            'scheduled_for': '2026-11-26T03:00:00+08:00',
            'started_at': '2026-11-26T03:00:01+08:00',
            'finished_at': '2026-11-26T03:01:00+08:00',
            'ciphertext_sha256': 'a' * 64,
            'ciphertext_bytes': 100,
        }
        with self.assertRaises(ValueError):
            archive_identity(json.dumps(journal), initial_cutover=False, now=now)
        journal['daily']['ciphertext_sha256'] = 'b' * 64
        self.assertEqual(archive_identity(json.dumps(journal), initial_cutover=False, now=now), ('b' * 64, 100))

    def test_daily_slot_boundary(self):
        scheduled = '2026-11-26T03:00:00+08:00'
        for hour, strict, overdue in [(18, True, False), (19, False, True), (19, True, True)]:
            with (
                self.subTest(hour=hour, strict=strict),
                patch.object(pull, 'os') as system,
                patch.object(pull, '_DESTINATION'),
                patch.object(pull, 'datetime', wraps=datetime) as clock,
                patch.object(pull, 'subprocess') as remote,
                patch.object(pull, 'archive_identity', return_value=('b'*64, 100)),
                patch.object(pull, 'retrieve', return_value='ALREADY_VERIFIED'),
                patch('sys.argv', ['pull'] + (['--require-current'] if strict else [])),
                patch('sys.stdout', new_callable=StringIO) as out,
                patch('sys.stderr', new_callable=StringIO) as err,
            ):
                system.name = 'nt'
                clock.now.return_value = datetime(2026, 11, 26, hour, tzinfo=timezone.utc)
                remote.check_output.return_value = json.dumps({'daily': {'scheduled_for': scheduled}})
                if strict and overdue:
                    with self.assertRaises(SystemExit) as exit_info:
                        pull.main()
                    self.assertEqual(exit_info.exception.code, 1)
                else:
                    pull.main()
                result = json.loads(out.getvalue())
                self.assertEqual(result['scheduled_for'], scheduled)
                self.assertEqual(result['backup_status'], 'OVERDUE' if overdue else 'CURRENT')
                self.assertEqual('WARNING: pulled verified backup is OVERDUE' in err.getvalue(), overdue)

    def test_verified_download_is_atomic_and_idempotent(self):
        data = b'sealed synthetic bytes'
        digest = hashlib.sha256(data).hexdigest()
        with TemporaryDirectory() as folder:
            destination = Path(folder) / 'backup'
            final = destination / f'{digest}.age'
            with self.assertRaises(ValueError):
                retrieve(destination, digest, len(data), lambda target: target.write_bytes(b'x' * len(data)))
            self.assertFalse(final.exists())
            self.assertEqual(list(destination.iterdir()), [])
            self.assertEqual(retrieve(destination, digest, len(data), lambda target: target.write_bytes(data)),
                             'TRANSFER_VERIFIED')
            self.assertEqual(retrieve(destination, digest, len(data), lambda target: self.fail('Unexpected re-download')),
                             'ALREADY_VERIFIED')
            self.assertEqual(final.read_bytes(), data)
            final.write_bytes(b'x' * len(data))
            with self.assertRaises(ValueError):
                retrieve(destination, digest, len(data), lambda target: self.fail('Unexpected replacement'))
            self.assertEqual(final.read_bytes(), b'x' * len(data))
