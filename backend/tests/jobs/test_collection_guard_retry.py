"""Only read-only admission guards may retry transient SQLite contention."""
from types import SimpleNamespace
from datetime import datetime,timezone,timedelta
import sqlite3
import pytest
from django.db import OperationalError

def lock():
 cause=sqlite3.OperationalError('database is locked');cause.sqlite_errorcode=sqlite3.SQLITE_BUSY
 exc=OperationalError('database is locked');exc.__cause__=cause;return exc

def setup_guard(monkeypatch,failures,*,atomic=False):
 from pam.jobs import collection_worker as w,trial_runtime as t
 events=[];times=iter(datetime(2026,11,10,tzinfo=timezone.utc)+timedelta(seconds=i)for i in range(8))
 monkeypatch.setattr(w.timezone,'now',lambda:next(times))
 monkeypatch.setattr(w,'connection',SimpleNamespace(in_atomic_block=atomic,close=lambda:events.append('close')))
 monkeypatch.setattr(t,'_metric_progress_scope',lambda profile,at:events.append(('metric',at)))
 monkeypatch.setattr(w.scope,'recheck_config',lambda:events.append('config'))
 def setting():
  events.append('setting')
  if failures:raise failures.pop(0)
 monkeypatch.setattr(w.scope,'require_live_setting',setting)
 monkeypatch.setattr(t,'validate_trial_definitions',lambda profile:events.append('definitions'))
 if hasattr(w,'time'):monkeypatch.setattr(w.time,'sleep',lambda delay:events.append(('sleep',delay)))
 runtime=w.IndependentSchedulerRuntime.__new__(w.IndependentSchedulerRuntime);runtime.profile=object()
 return runtime,events

def test_guard_busy_rechecks_all_read_validators_with_fresh_time(monkeypatch):
 runtime,events=setup_guard(monkeypatch,[lock(),lock()]);runtime.guard()
 assert [x for x in events if isinstance(x,tuple)and x[0]=='metric']==[('metric',datetime(2026,11,10,tzinfo=timezone.utc)+timedelta(seconds=i))for i in range(3)]
 assert events.count('close')==2 and events.count('config')==3 and events.count('setting')==3 and events.count('definitions')==1

def test_guard_busy_is_bounded_and_never_admitted_on_exhaustion(monkeypatch):
 runtime,events=setup_guard(monkeypatch,[lock()for _ in range(4)])
 with pytest.raises(OperationalError):runtime.guard()
 assert events.count('setting')==3 and events.count('close')==2 and 'definitions'not in events

@pytest.mark.parametrize('exc',[OperationalError('no such table'),ValueError('SCOPE_CHANGED')])
def test_non_lock_or_policy_failure_is_never_retried(monkeypatch,exc):
 runtime,events=setup_guard(monkeypatch,[exc])
 with pytest.raises(type(exc)):runtime.guard()
 assert events.count('setting')==1 and 'close'not in events

def test_guard_never_retries_or_closes_an_existing_transaction(monkeypatch):
 runtime,events=setup_guard(monkeypatch,[lock()],atomic=True)
 with pytest.raises(OperationalError):runtime.guard()
 assert events.count('setting')==1 and 'close'not in events
