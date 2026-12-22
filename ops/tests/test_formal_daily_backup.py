from datetime import datetime, timezone
from contextlib import nullcontext, redirect_stdout
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ops.server.formal import backup_daily as backup


class RetentionTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.files = [self.root / f'{i:064x}.age' for i in range(12)]
        for i, path in enumerate(self.files):
            path.touch()
            os.utime(path, (100 + i, 100 + i))
        self.row = dict(initial=dict(cutover_at='2025-01-01T00:00:00+00:00',
                                     ciphertext_sha256=self.files[0].stem),
                        binding={}, kind='test', schema_version=1)
        self.enterContext(patch.object(backup.backup_postgres, 'BACKUPS', self.root))
        self.enterContext(patch.object(backup, '_private_directory'))
        self.lock = self.enterContext(patch.object(backup, 'locked_journal', return_value=nullcontext(self.row)))
        self.stdout = self.enterContext(redirect_stdout(StringIO()))

    def test_rolling_order_and_unrelated_entries(self):
        receipts = self.root / 'receipts'
        receipts.mkdir()
        (self.root / ('f' * 64 + '.age')).mkdir()
        ignored = [receipts / self.files[0].name, self.root / 'bad.age', self.root / ('G' * 64 + '.age'),
                   self.root / ('A' * 64 + '.age'), self.root / ('a' * 64 + '.json')]
        for path in ignored:
            path.touch()
        os.utime(self.files[4], (105, 105))
        self.assertEqual(backup.prune_backups(self.root), [p.name for p in self.files[:5]])
        self.assertTrue(all(p.exists() for p in ignored + self.files[5:]))

    def test_symlink_is_not_counted_or_removed(self):
        link = self.root / ('a' * 64 + '.age')
        try:
            link.symlink_to(self.files[-1])
        except OSError:
            # Windows can deny symlink creation. Exercise the same lstat branch.
            import stat
            link.touch()
            original = Path.lstat
            self.enterContext(patch.object(Path, 'lstat', lambda p: os.stat_result((stat.S_IFLNK,) + (0,) * 9)
                                           if p == link else original(p)))
        self.assertEqual(backup.prune_backups(), [p.name for p in self.files[:5]])
        self.assertTrue(link.exists())

    def run_backup(self, publish):
        def success(release, sealed, *, on_stage):
            sealed(self.files[1].stem, 123)
            return 10, 2

        with (patch.object(backup.backup_postgres, 'backup_and_restore', success),
              patch.object(backup, 'publish', publish)):
            backup.run()

    def test_verified_round_without_independent_receipt(self):
        def published(row):
            self.assertNotIn('independent', row)
            self.assertEqual([row[k]['status'] for k in ('daily', 'restore')], ['VERIFIED'] * 2)
            self.assertTrue(all(p.exists() for p in self.files))

        self.run_backup(published)
        self.assertEqual(sorted(self.root.iterdir()), self.files[:2] + self.files[5:])

    def test_failed_publication_never_prunes(self):
        with (patch.object(backup, 'record_failure'), self.assertRaises(OSError)):
            self.run_backup(Mock(side_effect=OSError()))
        self.assertEqual(sorted(self.root.iterdir()), self.files)

    def test_cleanup_error_is_redacted_and_nonfatal(self):
        with patch.object(backup, 'prune_backups', side_effect=OSError('private path')):
            self.run_backup(lambda row: None)
        self.assertIn('FORMAL_BACKUP_PRUNE_FAILED', self.stdout.getvalue())
        self.assertNotIn('private path', self.stdout.getvalue())

    def test_locked_prune_command(self):
        self.row['daily'] = dict(status='VERIFIED', ciphertext_sha256=self.files[1].stem)
        with patch('sys.argv', ['backup_daily', 'prune', '--keep', '2']):
            self.assertEqual(backup.main(), 0)
        self.lock.assert_called_once_with()
        self.assertEqual(sorted(self.root.iterdir()), self.files[:2] + self.files[-2:])
        with patch('sys.argv', ['backup_daily', 'prune', '--keep', '0']):
            self.assertEqual(backup.main(), 1)
        self.assertIn('FORMAL_BACKUP_INVALID_KEEP', self.stdout.getvalue())

    def test_missing_cutover_digest_blocks_prune(self):
        del self.row['initial']['ciphertext_sha256']
        with patch('sys.argv', ['backup_daily', 'prune']):
            self.assertEqual(backup.main(), 1)
        self.assertIn('FORMAL_BACKUP_JOURNAL_UNVERIFIED', self.stdout.getvalue())
        self.assertEqual(sorted(self.root.iterdir()), self.files)


class DailyBackupTest(unittest.TestCase):
    def test_manual_run_uses_latest_due_beijing_slot(self):
        from ops.server.formal.backup_daily import scheduled_slot

        self.assertEqual(scheduled_slot(datetime(2026, 12, 1, 4, tzinfo=timezone.utc)).isoformat(),
                         '2026-12-01T06:05:00+08:00')
        self.assertEqual(scheduled_slot(datetime(2026, 11, 30, 22, tzinfo=timezone.utc)).isoformat(),
                         '2026-11-30T06:05:00+08:00')

    def test_acknowledgment_requires_current_digest_and_size(self):
        from ops.server.formal.backup_daily import independent_result

        daily = dict(status='VERIFIED', ciphertext_sha256='a' * 64, ciphertext_bytes=123)
        now = datetime(2026, 12, 1, 4, tzinfo=timezone.utc)
        for digest, size in [('b' * 64, 123), ('a' * 64, 124)]:
            with self.subTest(digest=digest, size=size), self.assertRaises(ValueError):
                independent_result(daily, digest, size, now)
        result = independent_result(daily, 'a' * 64, 123, now)
        self.assertEqual(result['status'], 'VERIFIED')
        self.assertEqual(result['retrieval_source'], 'independent-operator-disk')
        self.assertTrue(result['ciphertext_verified_at_each_transfer'])

    def test_schema_check_is_read_only_and_detects_catalog_drift(self):
        from unittest.mock import patch
        from ops.server.formal import backup_daily as daily
        pg = daily.backup_postgres
        with (patch.object(pg.policy, 'validate_environment'),
              patch.object(pg.policy, 'verify_source_identity') as verify,
              patch.object(daily, '_read_private', return_value='a'*64),
              patch.object(pg.policy, 'read_backup_password', return_value='fixture'),
              patch.object(pg, 'primary') as primary,
              patch.object(pg, 'schema_digest', side_effect=['a'*64, 'b'*64]),
              patch.object(pg, 'provision') as provision):
            daily.check_schema()
            primary.assert_called_once_with(pg.policy.BACKUP_ROLE, 'fixture')
            source = primary.return_value.__enter__.return_value
            self.assertIn('READ ONLY', source.execute.call_args_list[0].args[0])
            verify.assert_called_once()
            with self.assertRaisesRegex(ValueError, 'FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED'):
                daily.check_schema()
            provision.assert_not_called()

    def test_schema_refusal_has_structured_release_reason(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        from unittest.mock import patch
        from ops.server.formal import backup_daily as daily
        output = StringIO()
        reason = 'FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED'
        with (patch('sys.argv', ['backup_daily', 'check-schema']), redirect_stdout(output),
              patch.object(daily, 'check_schema', side_effect=ValueError(reason))):
            self.assertEqual(daily.main(), 1)
        self.assertEqual(json.loads(output.getvalue()), dict(status='PRECHECK_REFUSED', reason=reason))


def test_backup_failure_receipt_is_redacted_and_bound(tmp_path, monkeypatch, capsys):
    import json
    from contextlib import nullcontext
    from unittest.mock import Mock
    import pytest
    from ops.server.formal import backup_daily as daily

    prior = dict(initial={'cutover_at': '2025-01-01T00:00:00+00:00'}, binding={}, kind='test', schema_version=1)
    monkeypatch.setattr(daily, 'OPERATIONS', tmp_path)
    monkeypatch.setattr(daily, 'locked_journal', lambda: nullcontext(prior))
    monkeypatch.setattr(daily, '_private_directory', lambda path: None)
    publish = Mock()
    monkeypatch.setattr(daily, 'publish', publish)
    prune = Mock()
    monkeypatch.setattr(daily, '_prune_round', prune)
    for stage in ('export', 'encrypt', 'publish', 'restore', 'verify'):
        def fail(release, sealed, *, on_stage):
            if stage in ('restore', 'verify'):
                sealed('a' * 64, 100)
            on_stage(stage)
            raise RuntimeError('private stderr /path')

        monkeypatch.setattr(daily.backup_postgres, 'backup_and_restore', fail)
        with pytest.raises(RuntimeError):
            daily.run()
        prune.assert_not_called()
        journal = publish.call_args.args[0]
        lane = 'restore' if stage in ('restore', 'verify') else 'daily'
        assert journal[lane]['status'] == 'FAILED' and 'stage' not in journal[lane]
        assert json.loads((tmp_path / 'formal-backup-failure.json').read_text()) == {
            'stage': stage, 'started_at': journal['daily']['started_at']}
        assert json.loads(capsys.readouterr().out) == {'event': 'FORMAL_BACKUP_FAILED', 'stage': stage}


def test_native_backup_stage_order(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from ops.server.formal import backup_postgres as pg

    policy = MagicMock()
    policy._read_private.return_value = 'a' * 64
    monkeypatch.setattr(pg, 'policy', policy)
    schema = MagicMock()
    schema.lstat.return_value = SimpleNamespace(st_uid=5, st_mode=0o600)
    schema.is_symlink.return_value = False
    monkeypatch.setattr(pg, 'SCHEMA', schema)
    monkeypatch.setattr(pg, 'SCRATCH', tmp_path)
    monkeypatch.setattr(pg, 'BACKUPS', tmp_path)
    monkeypatch.setattr(pg.os, 'fsync', MagicMock())
    monkeypatch.setattr(pg.os, 'geteuid', lambda: 5, raising=False)
    monkeypatch.setattr(pg, 'isolated_cluster', lambda root: nullcontext((root, 1234)))
    monkeypatch.setattr(pg, 'schema_digest', lambda source: 'a' * 64)
    monkeypatch.setattr(pg, 'inventory', lambda source: ([], []))
    for name in ('isolated_key', 'target', 'primary', 'restore', 'clone_rows', 'check_disk',
                 'target_cli', 'assert_restored_rows', 'restricted_preflight'):
        monkeypatch.setattr(pg, name, MagicMock())
    stages = []

    def command(tool, *args):
        if tool == 'age':
            args[args.index('-o') + 1].write_bytes(b'synthetic')
            assert stages[-1] == ('restore' if '-d' in args else 'encrypt')
        else:
            assert tool == 'pg_dump' and stages[-1] == 'export'

    monkeypatch.setattr(pg, 'command', command)
    pg.backup_and_restore(tmp_path, lambda digest, size: stages.append('sealed'), on_stage=stages.append)
    assert stages == ['export', 'encrypt', 'publish', 'sealed', 'restore', 'verify']


def test_backup_cli_hides_untrusted_failure(monkeypatch, capsys):
    from unittest.mock import Mock
    from ops.server.formal import backup_daily as daily

    monkeypatch.setattr(daily, 'run', Mock(side_effect=ValueError('FORMAL_PRIVATE_TOKEN_123456')))
    monkeypatch.setattr('sys.argv', ['backup_daily', 'run'])
    assert daily.main() == 1
    output = capsys.readouterr()
    assert 'FORMAL_BACKUP_FAILED' in output.out and 'PRIVATE' not in output.out and not output.err
