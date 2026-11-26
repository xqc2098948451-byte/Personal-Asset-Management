from configparser import ConfigParser
from pathlib import Path, PurePosixPath
from shlex import split
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ops.server.formal import verify_release


SERVER = Path(__file__).resolve().parents[1] / 'server'
FORMAL = SERVER / 'formal'
RELEASE = '/home/pamtest/pam-formal-current'
RUNTIME = PurePosixPath('/home/pamtest/pam-formal-runtime')
ROLES = ('web', 'scheduler', 'intraday-reference', 'observer', 'db', 'https')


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
        timer = read_unit(SERVER / 'pam-trial-backup-check.timer.in')['Timer']
        self.assertEqual(timer['OnCalendar'], '*-*-* 06:05:00 Asia/Shanghai')
        self.assertEqual(timer['Unit'], 'pam-trial-backup-check.service')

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


if __name__ == '__main__':
    unittest.main()
