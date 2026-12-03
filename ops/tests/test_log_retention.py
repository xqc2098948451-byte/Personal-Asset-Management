from contextlib import redirect_stderr, redirect_stdout
from configparser import ConfigParser
import errno
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ops.server.formal import log_retention


DAY_NS = 86_400 * 10**9
NOW_NS = 1_800_000_000 * 10**9


class LogRetentionTest(unittest.TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.logs = Path(scratch).resolve() / 'logs'
        self.logs.mkdir()
        self.enterContext(patch.object(log_retention.time, 'time_ns', return_value=NOW_NS))

    def make_file(self, name, age_ns, directory=None):
        path = (directory or self.logs) / name
        path.write_bytes(b'line\n')
        os.utime(path, ns=(NOW_NS, NOW_NS - age_ns))
        return path

    def prune(self, *directories, days=30):
        if sys.platform == 'linux':
            return log_retention.prune_logs(directories or [self.logs], days, dry_run=False)

        # Exercise candidate selection with real files on the Windows dev host.
        # The production descriptor/lease path is exercised when run on Linux.
        def unlink_fixture(directory, entry, original, cutoff, dry_run):
            (directory / entry.name).unlink()
            return True

        with patch.object(log_retention, 'prune_entry', side_effect=unlink_fixture):
            return log_retention.prune_logs(directories or [self.logs], days, dry_run=False)

    def test_strict_cutoff_and_repeatable_directories(self):
        extra_logs = self.logs.parent / 'extra'
        extra_logs.mkdir()
        expired = [self.make_file('worker.log', 30 * DAY_NS + 10**9),
                   self.make_file('worker.log.1.gz', 40 * DAY_NS, extra_logs),
                   self.make_file('worker.jsonl', 35 * DAY_NS)]
        current = [self.make_file('boundary.log', 30 * DAY_NS),
                   self.make_file('recent.log', 30 * DAY_NS - 10**9)]

        self.assertEqual(self.prune(self.logs, extra_logs, self.logs),
                         dict(scanned=5, pruned=3, freed_bytes=15, days=30, dry_run=False))
        self.assertTrue(all(not path.exists() for path in expired))
        self.assertTrue(all(path.exists() for path in current))

    def test_protects_non_logs_and_files_with_protected_name_parts(self):
        names = ('runtime.json', 'backup.enc', 'snapshot.sha256', 'db.sqlite3',
                 'data.sqlite3-wal', 'receipt.json', 'formal-evidence.jsonl',
                 'worker.log.json', 'worker.log.sqlite3-wal', 'worker.log.enc.1',
                 'worker.log.sha256', 'backup.log.1', 'data.db.log', 'worker.out', 'worker.err')
        for name in names:
            self.make_file(name, 60 * DAY_NS)

        self.assertEqual(self.prune()['pruned'], 0)
        self.assertCountEqual((path.name for path in self.logs.iterdir()), names)

    def test_does_not_recurse_or_remove_hard_links(self):
        nested = self.logs / 'nested'
        nested.mkdir()
        nested_log = self.make_file('nested.log', 40 * DAY_NS, nested)
        outside_log = self.make_file('outside.log', 40 * DAY_NS, self.logs.parent)
        alias = self.logs / 'alias.log'
        os.link(outside_log, alias)

        self.assertEqual(self.prune()['pruned'], 0)
        self.assertTrue(all(path.exists() for path in (nested_log, outside_log, alias)))

    def test_linked_directories_are_not_followed(self):
        outside = self.logs.parent / 'outside'
        outside.mkdir()
        target = self.make_file('target.log', 40 * DAY_NS, outside)
        linked_dir = self.logs / 'linked-dir.log'
        try:
            linked_dir.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            if sys.platform != 'win32' or error.winerror != 1314:
                raise
            from _winapi import CreateJunction
            CreateJunction(str(outside), str(linked_dir))

        self.assertEqual(self.prune()['pruned'], 0)
        with self.assertRaises((OSError, ValueError)):
            self.prune(linked_dir)
        self.assertTrue(target.exists())

    def test_file_symlinks_are_never_removed(self):
        target = self.make_file('target.log', 40 * DAY_NS, self.logs.parent)
        alias = self.logs / 'alias.log'
        try:
            alias.symlink_to(target)
        except OSError as error:
            if sys.platform != 'win32' or error.winerror != 1314:
                raise
            self.skipTest('Windows host does not permit creating symbolic links')

        self.assertEqual(self.prune()['pruned'], 0)
        self.assertTrue(alias.is_symlink())
        self.assertTrue(target.exists())

    def test_busy_lease_skips_unlink(self):
        path = self.make_file('active.log', 40 * DAY_NS)
        info = path.stat()
        fcntl = SimpleNamespace(F_SETSIG=10, F_SETLEASE=11, F_WRLCK=12,
                                fcntl=Mock(side_effect=[0, BlockingIOError(errno.EAGAIN, 'busy')]))
        with (patch.object(log_retention, 'fcntl', fcntl, create=True),
              patch.object(log_retention.signal, 'SIGURG', 23, create=True),
              patch.object(os, 'O_NOFOLLOW', 0, create=True),
              patch.object(os, 'O_NONBLOCK', 0, create=True),
              patch.object(os, 'open', return_value=7),
              patch.object(os, 'fstat', return_value=info),
              patch.object(os, 'close') as close,
              patch.object(os, 'unlink') as unlink):
            entry = SimpleNamespace(name=path.name)
            self.assertFalse(log_retention.prune_entry(9, entry, info, NOW_NS - 30 * DAY_NS, False))
            close.assert_called_once_with(7)
            unlink.assert_not_called()

    @unittest.skipUnless(sys.platform == 'linux', 'requires real Linux file leases')
    def test_keeps_old_log_while_open(self):
        active = self.make_file('active.log', 40 * DAY_NS)
        with active.open('ab'):
            self.assertEqual(self.prune()['pruned'], 0)
            self.assertTrue(active.exists())
        self.assertEqual(self.prune()['pruned'], 1)
        self.assertFalse(active.exists())

    def test_dry_run_cli_reports_candidates_without_deleting(self):
        expired = self.make_file('worker.log', 31 * DAY_NS)
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(log_retention.main(['--log-dir', str(self.logs), '--dry-run', '--json']), 0)
        self.assertTrue(expired.exists())
        self.assertEqual(json.loads(output.getvalue()),
                         dict(scanned=1, pruned=1, freed_bytes=5, days=30, dry_run=True))

    def test_custom_days_and_jsonl_minimum(self):
        text_log = self.make_file('worker.log', 2 * DAY_NS)
        json_log = self.make_file('worker.jsonl', 2 * DAY_NS)
        self.assertEqual(self.prune(days=1)['pruned'], 1)
        self.assertFalse(text_log.exists())
        self.assertTrue(json_log.exists())

        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            log_retention.main(['--log-dir', str(self.logs), '--days', '0', '--dry-run'])
        self.assertEqual(error.exception.code, 2)

    def test_timer_targets_the_log_only_user_service(self):
        formal = Path(log_retention.__file__).parent
        unit = ConfigParser(interpolation=None)
        timer = formal / 'pam-formal-log-retention.timer'
        self.assertEqual(unit.read(timer, encoding='utf-8'), [str(timer)])
        self.assertEqual(unit['Timer']['OnCalendar'], '*-*-* 05:45:00 Asia/Shanghai')
        self.assertTrue(unit['Timer'].getboolean('Persistent'))
        self.assertEqual(unit['Install']['WantedBy'], 'timers.target')
        service = unit['Timer']['Unit']
        self.assertEqual(service, 'pam-formal-log-retention.service')
        unit.clear()
        self.assertEqual(unit.read(formal / service, encoding='utf-8'), [str(formal / service)])
        self.assertEqual(unit['Service']['Type'], 'oneshot')
        self.assertIn('--log-dir %h/pam-formal/logs --days 30 --json', unit['Service']['ExecStart'])
