"""Successful-only backup completion; the sole expiry actor owns failures."""
import os
from pathlib import Path
import subprocess

from .trial_profile import APPROVED_ROOT, assert_trial_operation_allowed, load_trial_profile


def _profile():
    root = Path(APPROVED_ROOT)
    return load_trial_profile(root / 'config', root, require_observation=True)


def finish_backup(service_result, *, profile_loader=_profile):
    if service_result != 'success':
        return False
    try:
        profile = profile_loader()
        if profile is None or getattr(profile, 'schema_version', 1) != 2:
            return False
        assert_trial_operation_allowed(profile, operation='start')
        subprocess.run(['systemctl', '--user', '--no-block', 'start', 'pam-trial-monitor.timer', 'pam-scheduler.service'],
            check=True, timeout=10, stdin=subprocess.DEVNULL)
        return True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


if __name__ == '__main__':
    finish_backup(os.environ.get('SERVICE_RESULT'))
