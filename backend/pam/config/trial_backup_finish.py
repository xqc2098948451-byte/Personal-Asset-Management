"""Resume only completed backups or independently proven, closed refusals."""
import os
from pathlib import Path
import subprocess
import sys

from .trial_profile import APPROVED_ROOT, assert_trial_operation_allowed, load_trial_profile


def _profile():
    root = Path(APPROVED_ROOT)
    return load_trial_profile(root / 'config', root, require_observation=True)


def finish_backup(service_result, *, profile_loader=_profile, exit_status=None, invocation=None):
    if service_result != 'success':
        return False
    try:
        # Keep the safeguard even when an older launcher omits the new keyword
        # arguments. A unit's environment cannot silently turn exit 75 into 0.
        exit_status = os.environ.get('EXIT_STATUS') if exit_status is None else exit_status
        invocation = os.environ.get('INVOCATION_ID') if invocation is None else invocation
        profile = profile_loader()
        if profile is None or getattr(profile, 'schema_version', 1) != 2:
            return False
        assert_trial_operation_allowed(profile, operation='start')
        if exit_status == '75':
            from .trial_backup_outcome import read_terminal, assert_terminal_drained, assert_resume_safe
            terminal = read_terminal(profile, invocation)
            assert_terminal_drained(profile, terminal)
            assert_resume_safe(profile)
        elif exit_status not in (None,'0'):
            return False
        from pam.jobs.calendar_collection_policy import enabled
        borrowers=['pam-trial-monitor.timer','pam-scheduler.service']
        if enabled():borrowers.append('pam-intraday-reference.timer')
        subprocess.run(['systemctl', '--user', '--no-block', 'start', *borrowers],
            check=True, timeout=10, stdin=subprocess.DEVNULL)
        return True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


if __name__ == '__main__':
    sys.exit(0 if finish_backup(os.environ.get('SERVICE_RESULT'), exit_status=os.environ.get('EXIT_STATUS'),
        invocation=os.environ.get('INVOCATION_ID')) else 1)
