"""Return resources borrowed by maintenance after safe teardown."""
import os
from pathlib import Path
import re
import subprocess
import sys

from .trial_profile import APPROVED_ROOT, assert_trial_operation_allowed, load_trial_profile
from .storage_guard import SCHEDULER_HOLD, STORAGE_HOLD, log_protection


def _profile():
    root = Path(APPROVED_ROOT)
    return load_trial_profile(root / 'config', root, require_observation=True)


def finish_backup(service_result, *, profile_loader=_profile, exit_status=None, invocation=None):
    failed = service_result != 'success'
    phase = 'lifetime'
    invocation = os.environ.get('INVOCATION_ID') if invocation is None else invocation

    def log(action, error=None):
        from pam.jobs.collection_diagnostics import error_code

        reason = str(error) if isinstance(error, ValueError) else ''
        log_protection(dict(event='TRIAL_BACKUP_FINISH', invocation_id=invocation, phase=phase,
                            backup_outcome='FAILED' if failed else 'FINISHED', action=action,
                            error_code=(reason if re.fullmatch(r'BACKUP_[A-Z0-9_]{1,55}', reason)
                                        else error_code(error) if error else None)), journal=True)

    def start(*units):
        subprocess.run(['systemctl', '--user', '--no-block', 'start', *units], check=True,
                       timeout=10, stdin=subprocess.DEVNULL)

    try:
        # Keep the safeguard even when an older launcher omits the new keyword
        # arguments. A unit's environment cannot silently turn exit 75 into 0.
        exit_status = os.environ.get('EXIT_STATUS') if exit_status is None else exit_status
        profile = profile_loader()
        if profile is None or getattr(profile, 'schema_version', 1) != 2:
            return False
        assert_trial_operation_allowed(profile, operation='start')
        if failed:
            from .postgresql_production import production_postgresql_selected
            from .trial_backup_outcome import assert_failed_operation_drained, assert_resume_safe

            if not production_postgresql_selected(profile.config_root):
                return False
            phase = 'maintenance_drain'
            assert_failed_operation_drained(invocation)
            phase = 'resume_monitor'
            start('pam-trial-monitor.timer')
            phase = 'live_state'
            assert_resume_safe(profile)
        elif exit_status == '75':
            from .trial_backup_outcome import read_terminal, assert_terminal_drained, assert_resume_safe
            terminal = read_terminal(profile, invocation)
            assert_terminal_drained(profile, terminal)
            assert_resume_safe(profile)
        elif exit_status not in (None,'0'):
            return False
        from pam.jobs.calendar_collection_policy import enabled
        borrowers = [] if failed else ['pam-trial-monitor.timer']
        pauses = (profile.config_root / name for name in ('PG_COLLECTION_PAUSED', STORAGE_HOLD, SCHEDULER_HOLD))
        if not any(pause.exists() or pause.is_symlink() for pause in pauses):
            borrowers.append('pam-scheduler.service')
            if enabled():
                borrowers.append('pam-intraday-reference.timer')
        phase = 'resume_borrowers'
        if borrowers:
            start(*borrowers)
        if failed:
            log('RESUME_QUEUED' if borrowers else 'COLLECTION_HOLD_PRESENT')
        return True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        log('RESUME_REFUSED', exc)
        return False


if __name__ == '__main__':
    sys.exit(0 if finish_backup(os.environ.get('SERVICE_RESULT'), exit_status=os.environ.get('EXIT_STATUS'),
        invocation=os.environ.get('INVOCATION_ID')) else 1)
