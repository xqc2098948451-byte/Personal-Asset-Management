"""One bounded independent run; imports do not collect or start services."""
import json
import os


def run_worker(profile, *, verify):
    import fcntl
    from pam.core.values import utc_now
    from pam.jobs.trial_runtime import _metric_progress_scope, validate_trial_definitions
    from . import intraday_reference_scope as scope
    from .intraday_reference_runtime import run_intraday_references
    root=profile.data_root/'intraday-reference'
    if root.is_symlink():
        raise ValueError('INTRADAY_ROOT_SYMLINK')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if (root/'worker.lock').is_symlink():
        raise ValueError('INTRADAY_LOCK_SYMLINK')
    with (root/'worker.lock').open('a+b') as lock:
        try:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(status='SKIPPED',reason='INTRADAY_WORKER_BUSY',requests=0)
        verify()
        validate_trial_definitions(profile)
        def guard():
            _metric_progress_scope(profile,at=utc_now())
            scope.require_live_setting()
        result=run_intraday_references(at=utc_now(),guard=guard)
        result['checked_at']=utc_now().isoformat()
        temporary=root/('latest-'+str(os.getpid())+'.tmp')
        with temporary.open('x',encoding='utf-8') as stream:
            json.dump(result,stream,sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(root/'latest.json')
        return result
