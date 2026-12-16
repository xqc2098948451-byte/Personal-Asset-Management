from configparser import ConfigParser
from pathlib import Path, PurePosixPath
from shlex import split
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ops.server import formal_runtime_observer as observer
from ops.server.formal import verify_release


SERVER = Path(__file__).resolve().parents[1] / 'server'
FORMAL = SERVER / 'formal'
RELEASE = '/home/pamtest/pam-formal-current'
RUNTIME = PurePosixPath('/home/pamtest/pam-formal-runtime')
ROLES = ('web', 'scheduler', 'intraday-reference', 'observer', 'db', 'https', 'storage-guard', 'daily-backup')


def read_unit(path):
    unit = ConfigParser(interpolation=None)
    with path.open(encoding='utf-8') as source:
        unit.read_file(source)
    return unit


def formal_unit(role, kind='service'):
    return read_unit(FORMAL / f'pam-formal-{role}.{kind}')


class FormalUnitsTest(unittest.TestCase):
    def test_all_service_executables_use_the_independent_runtime(self):
        for role in ROLES:
            with self.subTest(role=role):
                unit = formal_unit(role)
                for section in unit.values():
                    for name, value in section.items():
                        self.assertNotIn('pam-wu040', value)
                        self.assertNotIn('pam-trial', value)
                        self.assertNotIn('pam-test-expiry', value)
                        if name.startswith('exec'):
                            self.assertTrue(PurePosixPath(split(value)[0]).is_relative_to(RUNTIME))
                self.assertIn('ExecStart', unit['Service'])

    def test_django_roles_share_current_backend_and_the_formal_settings_file(self):
        commands = {
            'web': ('-m', 'waitress'),
            'scheduler': ('manage.py', 'run_scheduler', '--managed-accounts'),
            'intraday-reference': ('manage.py', 'run_formal_references'),
        }
        for role, command in commands.items():
            with self.subTest(role=role):
                unit = formal_unit(role)
                service = unit['Service']
                self.assertEqual(service['WorkingDirectory'], f'{RELEASE}/backend')
                self.assertEqual(service['EnvironmentFile'], '/home/pamtest/pam-formal/config/web.env')
                self.assertIn('PAM_ENVIRONMENT=formal', split(service['Environment']))
                self.assertIn('DJANGO_SETTINGS_MODULE=pam.config.formal', split(service['Environment']))
                args = split(service['ExecStart'])
                self.assertEqual(PurePosixPath(args[0]), RUNTIME / 'venv/bin/python')
                self.assertEqual(args[1], '-B')
                self.assertEqual(tuple(args[2:2 + len(command)]), command)
                self.assertIn('pam-formal-db.service', unit['Unit']['After'].split())
                if role == 'scheduler':
                    self.assertIn('PAM_FORMAL_SCHEDULER_ENABLED=1', service['Environment'].split())
                else:
                    self.assertNotIn('PAM_FORMAL_SCHEDULER_ENABLED=1', service['Environment'].split())

    def test_capture_and_observer_timers_keep_existing_cadences(self):
        previous_units = {
            'intraday-reference': 'pam-formal-intraday-reference.timer',
            'observer': 'pam-formal-observer.timer.in',
        }
        for role, previous in previous_units.items():
            with self.subTest(role=role):
                timer = formal_unit(role, 'timer')
                self.assertEqual(dict(timer['Timer']), dict(read_unit(SERVER / previous)['Timer']))
                self.assertEqual(timer['Install']['WantedBy'], 'timers.target')
                self.assertEqual(formal_unit(role)['Service']['Type'], 'oneshot')

    def test_daily_backup_timer_starts_at_0605_beijing(self):
        trial = read_unit(SERVER / 'pam-trial-backup-check.timer.in')['Timer']
        formal = formal_unit('daily-backup', 'timer')
        self.assertEqual(formal['Timer']['OnCalendar'], '*-*-* 06:05:00 Asia/Shanghai')
        self.assertEqual(formal['Timer']['OnCalendar'], trial['OnCalendar'])
        self.assertEqual(trial['Unit'], 'pam-trial-backup-check.service')
        self.assertEqual(formal['Timer']['Unit'], 'pam-formal-daily-backup.service')
        self.assertTrue(formal['Timer'].getboolean('Persistent'))
        self.assertEqual(formal_unit('daily-backup')['Service']['Type'], 'oneshot')

    def test_formal_storage_guard_has_an_independent_recurring_timer(self):
        timer = formal_unit('storage-guard', 'timer')
        self.assertEqual(timer['Timer']['Unit'], 'pam-formal-storage-guard.service')
        self.assertEqual(timer['Timer']['OnUnitActiveSec'], '1min')
        self.assertEqual(timer['Install']['WantedBy'], 'timers.target')
        self.assertEqual(formal_unit('storage-guard')['Service']['Type'], 'oneshot')

    def test_storage_stop_is_sticky_and_uses_the_existing_floor(self):
        from ops.server.formal import storage_guard

        with TemporaryDirectory() as root:
            operations = Path(root)
            marker = operations / 'STOP_REQUESTED'
            with (patch.object(storage_guard, 'require_private_root'),
                  patch.object(storage_guard.shutil, 'disk_usage') as disk):
                disk.return_value.free = 10 * 1024**3
                storage_guard.enforce_floor(operations, operations)
                self.assertFalse(marker.exists())
                disk.return_value.free -= 1
                storage_guard.enforce_floor(operations, operations)
                self.assertTrue(marker.is_file())
                disk.return_value.free += 2
                storage_guard.enforce_floor(operations, operations)
                self.assertTrue(marker.is_file())

    def test_observer_distinguishes_running_protection_from_a_timer_without_a_pass(self):
        with (patch.object(observer, 'unit_state', return_value='active'),
              patch.object(observer, 'unit_properties') as properties):
            properties.return_value = {'Result': 'success', 'ExecMainExitTimestampMonotonic': '0'}
            self.assertIsNone(observer.storage_guard_state())
            properties.return_value = {'Result': 'exit-code', 'ExecMainExitTimestampMonotonic': '1'}
            self.assertEqual(observer.storage_guard_state(), 'failed')
            properties.return_value = {'Result': 'success', 'ExecMainExitTimestampMonotonic': '1'}
            self.assertEqual(observer.storage_guard_state(), 'active')

    def test_observer_reads_both_operator_stops_and_storage_stop(self):
        with TemporaryDirectory() as root:
            operations = Path(root)
            self.assertFalse(observer.stop_state(operations))
            for marker in ('STOP_REQUESTED', 'FORMAL_MARKET_COLLECTION_STOP', 'FORMAL_REFERENCE_STOP'):
                with self.subTest(marker=marker):
                    stop = operations / marker
                    stop.touch()
                    self.assertTrue(observer.stop_state(operations))
                    stop.unlink()

    def test_https_orders_after_web_without_coupling_their_lifecycle(self):
        https = formal_unit('https')['Unit']
        self.assertIn('pam-formal-web.service', https['After'].split())
        for directive in ('Requires', 'Requisite', 'BindsTo', 'PartOf'):
            self.assertNotIn('pam-formal-web.service', https.get(directive, '').split())


class FormalReleaseCheckTest(unittest.TestCase):
    def check_release(self, *, scheduler_revision, reference_pid, scheduler_entry='manage.py'):
        revision = 'a' * 40
        release_root = verify_release.RELEASES
        current = verify_release.CURRENT
        backend = current / 'backend'
        pids = {'web': 101, 'scheduler': 102, 'intraday-reference': reference_pid}
        process_releases = {
            '/proc/101/cwd': revision,
            '/proc/102/cwd': scheduler_revision,
            '/proc/103/cwd': revision,
        }
        interpreter = '/home/pamtest/pam-formal-runtime/venv/bin/python'
        commands = {
            'web': '-m waitress --listen=127.0.0.1:${PAM_FORMAL_WEB_PORT}',
            'scheduler': f'{scheduler_entry} run_scheduler --managed-accounts',
            'intraday-reference': 'manage.py run_formal_references',
        }

        def show_unit(command, **kwargs):
            role = command[-1].removeprefix('pam-formal-').removesuffix('.service')
            start = f'{{ path={interpreter} ; argv[]={interpreter} -B {commands[role]} ; ignore_errors=no }}'
            return SimpleNamespace(stdout=(f'LoadState=loaded\nWorkingDirectory={backend}\n'
                                           f'MainPID={pids[role]}\nExecStart={start}\n'))

        def process_directory(path):
            return SimpleNamespace(resolve=lambda *, strict: release_root / process_releases[path] / 'backend')

        with (patch.object(type(current), 'resolve', return_value=release_root / revision),
              patch.object(verify_release, 'Path', side_effect=process_directory),
              patch.object(verify_release.subprocess, 'run', side_effect=show_unit)):
            verify_release.verify_release(revision)

    def test_allows_reference_oneshot_between_runs(self):
        self.check_release(scheduler_revision='a' * 40, reference_pid=0)

    def test_rejects_scheduler_process_from_previous_release(self):
        with self.assertRaisesRegex(ValueError, 'pam-formal-scheduler.service is running from a different release'):
            self.check_release(scheduler_revision='b' * 40, reference_pid=103)

    def test_rejects_scheduler_unit_with_an_absolute_previous_release_entry(self):
        with self.assertRaisesRegex(ValueError, 'pam-formal-scheduler.service has an unexpected ExecStart'):
            self.check_release(scheduler_revision='a' * 40, reference_pid=0,
                               scheduler_entry='/previous/backend/manage.py')


def test_private_utc_shards_and_retention(tmp_path):
    import json
    import os
    from datetime import datetime, timedelta
    import pytest

    at = datetime.fromisoformat('2026-11-28T07:00:00+08:00')
    row = dict(origin='private', units={observer.FORMAL_UNITS[0]: 'private'}, storage_guard='private')
    for minute in [*range(55), 50]:
        row.update(sampled_at=(at + timedelta(minutes=minute)).isoformat())
        observer.write_history_shard(tmp_path, row)
    path = tmp_path / 'runtime-history' / '2026-11-27' / '23.json'
    raw = path.read_bytes()
    assert len(raw) <= 16384 and b'private' not in raw
    times = [item['sampled_at'] for item in json.loads(raw)]
    assert times == sorted(set(times)) and len(times) >= 12
    if os.name == 'posix':
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.parent.stat().st_mode & 0o777 == 0o700
    observer.prune_history_shards(tmp_path, at + timedelta(days=7))
    assert path.exists()
    other = path.with_name('keep.txt')
    other.touch()
    observer.prune_history_shards(tmp_path, at + timedelta(days=8))
    assert not path.exists() and other.exists()
    path.hardlink_to(other)
    with pytest.raises(ValueError):
        observer.write_history_shard(tmp_path, row)
    assert other.read_bytes() == b''


def test_reject_symlink_and_insecure_directory(tmp_path):
    import os
    import stat
    import pytest

    row = dict(sampled_at='2026-12-01T00:00:00Z')
    target = tmp_path / 'target'
    target.mkdir(mode=0o700)
    history = tmp_path / 'runtime-history'
    if os.name == 'posix':
        target.chmod(0o755)
        with pytest.raises(ValueError):
            observer.write_history_shard(target, row)
        target.chmod(0o700)
        history.symlink_to(target, target_is_directory=True)
        with pytest.raises(ValueError):
            observer.write_history_shard(tmp_path, row)
        assert not list(target.iterdir())
    # Exercise the file-type guard even on Windows without symlink privileges.
    link = SimpleNamespace(st_mode=stat.S_IFLNK | 0o600)
    with pytest.raises(ValueError):
        observer._private_file(link)


def test_alert_and_atomic_receipt_survive_projection_failure(tmp_path, capsys):
    import json
    from ops.server.formal import runtime_observer as service

    row = dict(sampled_at='2026-12-01T00:00:00Z', units=dict.fromkeys(observer.FORMAL_UNITS, 'active'),
               storage_guard='active', stop_requested=True, https_reachable=True, tls_not_after=None,
               memory_total_bytes=None, memory_available_bytes=None, disk_total_bytes=None, disk_free_bytes=None)
    args = ['observer', '--origin', 'https://example.test', '--data-root', str(tmp_path),
            '--receipt-root', str(tmp_path)]
    with (patch('sys.argv', args), patch.object(service, 'sample', return_value=row),
          patch.object(observer, 'write_history_shard', side_effect=RuntimeError) as write):
        service.main()
    write.assert_called_once_with(tmp_path, row)
    assert json.loads((tmp_path / 'runtime.json').read_bytes()) == row
    assert json.loads(capsys.readouterr().out)['reasons'] == ['collection_stop_requested']


def test_backup_projection_is_optional_and_redacted(tmp_path):
    from datetime import datetime, timezone
    import json
    from ops.server.formal import backup_daily as backup

    at = datetime.now(timezone.utc).isoformat()
    row = dict(daily=dict(scheduled_for=at, started_at=at, finished_at=at, status='VERIFIED',
                          ciphertext_sha256='private'), restore=dict(finished_at=at, status='FAILED'))
    path = tmp_path / 'formal-backup-history.json'
    with patch.object(backup, 'OPERATIONS', tmp_path), patch.object(backup.backup_postgres, 'BACKUPS', tmp_path):
        backup.publish_history(row)
        backup.publish_history(row)
        assert len(json.loads(path.read_bytes())) == 2 and b'private' not in path.read_bytes()
        assert path.stat().st_size <= 16384
        with (patch.object(backup, '_private_directory'), patch.object(backup, '_read_private', return_value='{}'),
              patch.object(backup, 'publish_history', side_effect=RuntimeError)):
            backup.publish(row)
        assert json.loads((tmp_path / backup.JOURNAL).read_bytes()) == row


if __name__ == '__main__':
    unittest.main()
