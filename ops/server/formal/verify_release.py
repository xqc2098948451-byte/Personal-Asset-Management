"""Check the release link and loaded Linux user units without changing service state."""

import argparse
from pathlib import Path
import re
import subprocess


CURRENT = Path('/home/pamtest/pam-formal-current')
RELEASES = Path('/home/pamtest/pam-formal-releases')
PYTHON = '/home/pamtest/pam-formal-runtime/venv/bin/python'
ROLE_COMMANDS = {
    'web': ['-m', 'waitress'],
    'scheduler': ['manage.py', 'run_scheduler', '--managed-accounts'],
    'intraday-reference': ['manage.py', 'run_formal_references'],
}


def verify_release(revision):
    expected = RELEASES / revision
    if CURRENT.resolve(strict=True) != expected:
        raise ValueError(f'{CURRENT} does not point to {expected}')

    for role, command in ROLE_COMMANDS.items():
        unit = f'pam-formal-{role}.service'
        result = subprocess.run(
            ['systemctl', '--user', 'show', '--property=LoadState,MainPID,WorkingDirectory,ExecStart', unit],
            check=True, capture_output=True, text=True, timeout=5,
        )
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        if fields.get('LoadState') != 'loaded' or fields.get('WorkingDirectory') != str(CURRENT / 'backend'):
            raise ValueError(f'{unit} must be loaded with {CURRENT}/backend as its working directory')
        expected_command = [PYTHON, '-B', *command]
        starts = re.findall(r'\{\s*path=(\S+)\s*;\s*argv\[\]=([^;]+);', fields.get('ExecStart', ''))
        if (len(starts) != 1 or starts[0][0] != PYTHON
                or starts[0][1].split()[:len(expected_command)] != expected_command):
            raise ValueError(f'{unit} has an unexpected ExecStart')

        pid = int(fields['MainPID'])
        if pid <= 0:
            if role != 'intraday-reference':
                raise ValueError(f'{unit} has no running main process')
            continue  # This oneshot runs only at its scheduled collection window.
        if Path(f'/proc/{pid}/cwd').resolve(strict=True) != expected / 'backend':
            raise ValueError(f'{unit} is running from a different release directory')

    if CURRENT.resolve(strict=True) != expected:
        raise ValueError('The current release changed during verification')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', help='Full Git commit ID used to name the release directory')
    args = parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}', args.revision):
        parser.error('revision must be a full lowercase commit ID')
    try:
        verify_release(args.revision)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Formal release check failed: {exc}\n')
    print(f'Formal release paths match {args.revision}')


if __name__ == '__main__':
    main()
