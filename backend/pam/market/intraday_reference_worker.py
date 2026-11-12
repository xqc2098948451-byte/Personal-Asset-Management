"""One bounded independent run; imports do not collect or start services."""
import json
import os
import sys,time
from datetime import timedelta

_entry=None


def configure_entry(command):
    global _entry
    if type(command)is not tuple or len(command)!=2 or _entry is not None and _entry!=command:
        raise ValueError('INTRADAY_NATIVE_ENTRY')
    _entry=command


def _parallel(profile,verify,root):
    from pam.core.values import utc_now
    from pam.jobs.collection_dispatch import ProcessSupervisor
    from pam.jobs.collection_scope import TRIAL_END
    from .intraday_reference_contracts import feed_catalog,session,bucket
    if _entry is None:raise ValueError('INTRADAY_NATIVE_ENTRY_REQUIRED')
    at=utc_now();until=min(at+timedelta(seconds=175),TRIAL_END)
    outcomes=[]
    with ProcessSupervisor() as workers:
        for feed in feed_catalog():
            key=feed['key']
            if session(key,at)is None:continue
            workers.launch(key,[sys.executable,'-I','-B',*_entry],until,
                env={**os.environ,'PAM_REFERENCE_FEED':key})
        while workers.active:
            verify()
            outcomes.extend(dict(key=key,status='COMPLETED'if code==0 else'FAILED')for key,code in workers.poll().items())
            if workers.active:time.sleep(.25)
    return dict(status='COMPLETED',items=outcomes,checked_at=utc_now().isoformat())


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
    from pam.jobs import collection_scope
    feed=os.environ.get('PAM_REFERENCE_FEED')if collection_scope.enabled(profile)else None
    if feed is not None and feed not in ('SP500','NASDAQ100','SGE_AU9999','XAU_CFD'):
        raise ValueError('INTRADAY_SINGLE_FEED_SCOPE')
    lockname=(feed or 'worker')+'.lock'
    if (root/lockname).is_symlink():
        raise ValueError('INTRADAY_LOCK_SYMLINK')
    with (root/lockname).open('a+b') as lock:
        try:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(status='SKIPPED',reason='INTRADAY_WORKER_BUSY',requests=0)
        verify()
        validate_trial_definitions(profile)
        def guard():
            _metric_progress_scope(profile,at=utc_now())
            scope.require_live_setting()
        if collection_scope.enabled(profile) and feed is None:
            return _parallel(profile,verify,root)
        if feed:
            from pam.jobs.collection_context import worker_context
            from pam.jobs.collection_diagnostics import collection_trace, stage
            from .intraday_reference_contracts import bucket
            at=utc_now()
            slot=bucket(at)
            with worker_context(feed,slot,min(at+timedelta(seconds=165),collection_scope.TRIAL_END),guard), \
                    collection_trace(profile.data_root,feed,slot,origin='service'), stage('handler'):
                result=run_intraday_references(at=at,guard=guard,feed_keys=(feed,))
        else:result=run_intraday_references(at=utc_now(),guard=guard)
        result['checked_at']=utc_now().isoformat()
        temporary=root/('latest-'+str(os.getpid())+'.tmp')
        with temporary.open('x',encoding='utf-8') as stream:
            json.dump(result,stream,sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(root/(feed+'-latest.json'if feed else'latest.json'))
        return result
