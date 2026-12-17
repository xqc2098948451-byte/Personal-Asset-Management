from datetime import datetime,timedelta,timezone
import sys,time
from pam.jobs.collection_dispatch import ProcessSupervisor
import pytest


def test_native_worker_uses_bounded_cgroup_and_stops_unit_at_deadline(monkeypatch):
    import json
    from pam.jobs import collection_dispatch as dispatch
    calls=[];stops=[]
    class Process:
        pid=999999;returncode=None
        def poll(self):return self.returncode
        def wait(self,timeout=None):self.returncode=0;return 0
        def kill(self):self.returncode=-9
    monkeypatch.setattr(dispatch.subprocess,'Popen',lambda command,**kwargs:(calls.append(command)or Process()))
    monkeypatch.setattr(dispatch.subprocess,'run',lambda command,**kwargs:(stops.append(command)or type('R',(),{'returncode':0})()))
    supervisor=ProcessSupervisor(systemd=True)
    until=datetime.now(timezone.utc)+timedelta(seconds=30)
    packet=json.dumps(dict(run_id='01234567-1234-1234-1234-123456789abc',owner='test',generation=2))
    assert supervisor.launch('abc-bond',['/approved/python','-I','-B','sealed.py'],until,env={'PAM_COLLECTION_RUN':packet})
    command=calls[0]
    assert 'Slice=pam-trial-collection.slice'in command and 'Requisite=pam-scheduler.service'in command
    assert 'PartOf=pam-scheduler.service'in command and not any(v.startswith('BindsTo=')for v in command)
    assert 'WorkingDirectory=/home/pamtest/pam-wu040/releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800/backend'in command
    assert 'KillMode=control-group'in command and 'KillSignal=SIGKILL'in command
    assert any(item.startswith('RuntimeMaxSec=')for item in command)
    supervisor.poll(at=until)
    assert any(cmd[:3]==['systemctl','--user','stop']for cmd in stops)


def test_blocked_lane_does_not_block_other_lane_or_overlap():
    supervisor=ProcessSupervisor()
    until=datetime.now(timezone.utc)+timedelta(seconds=8)
    try:
        assert supervisor.launch('fund-nav',[sys.executable,'-c','import time;time.sleep(5)'],until)
        assert not supervisor.launch('fund-nav',[sys.executable,'-c','raise SystemExit(99)'],until)
        assert supervisor.launch('fund-metadata',[sys.executable,'-c','pass'],until)
        end=time.monotonic()+4;done={}
        while time.monotonic()<end and 'fund-metadata'not in done:
            done.update(supervisor.poll());time.sleep(.02)
        assert done.get('fund-metadata')==0
        assert 'fund-nav'in supervisor.active
    finally:supervisor.close()
    assert not supervisor.active


def test_deadline_terminates_child_and_reaps_it():
    supervisor=ProcessSupervisor()
    try:
        supervisor.launch('abc-bond',[sys.executable,'-c','import time;time.sleep(30)'],datetime.now(timezone.utc)+timedelta(seconds=.25))
        end=time.monotonic()+4;done={}
        while time.monotonic()<end and not done:
            done.update(supervisor.poll());time.sleep(.02)
        assert done['abc-bond']!=0
        assert 'abc-bond'in supervisor.timed_out
        assert not supervisor.active
    finally:supervisor.close()


def test_early_worker_error_is_not_reported_as_timeout():
    with ProcessSupervisor()as supervisor:
        supervisor.launch('valuation',[sys.executable,'-c','raise SystemExit(1)'],datetime.now(timezone.utc)+timedelta(seconds=20))
        end=time.monotonic()+4;done={}
        while not done and time.monotonic()<end:done.update(supervisor.poll());time.sleep(.02)
        assert done=={'valuation':1}and not supervisor.timed_out


def test_scheduler_retains_completed_worker_while_result_write_is_locked(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import uuid4
    from pam.core.errors import PersistenceBusy
    from pam.jobs import collection_worker as worker

    runtime = worker.IndependentSchedulerRuntime(object(), handlers={})
    lane = 'valuation'
    context = SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=1))
    runtime.running[lane] = context
    runtime.running_slots[lane] = datetime.now(timezone.utc)
    runtime.supervisor.poll = Mock(side_effect=[{lane: 1}, {}])
    monkeypatch.setattr(worker.JobRun.objects, 'filter', lambda **kwargs: SimpleNamespace(exists=lambda: True))
    finish = Mock(side_effect=[PersistenceBusy(), None])
    monkeypatch.setattr(worker, 'finish_run', finish)

    runtime._poll()
    assert runtime.running[lane] is context
    runtime._poll()
    assert lane not in runtime.running
    assert finish.call_count == 2
    assert all(call.kwargs['error_category'] == 'WORKER_EXIT' for call in finish.call_args_list)


def test_heartbeat_retries_lock_inside_existing_lease(monkeypatch):
    from unittest.mock import Mock
    from pam.core.errors import PersistenceBusy
    from pam.jobs import scheduler

    runtime = scheduler.SchedulerRuntime()
    runtime.token = object()
    runtime._stop = Mock()
    runtime._stop.wait.side_effect = [False, False, True]
    beat = Mock(side_effect=[PersistenceBusy(), None])
    monkeypatch.setattr(scheduler, 'heartbeat', beat)
    runtime._heartbeat()
    assert beat.call_count == 2
    runtime._stop.set.assert_not_called()
    assert beat.call_args.kwargs['status'] == 'HEALTHY'
    assert runtime.storage.category == 'HEALTHY'


def test_terminal_heartbeat_failure_exits_independent_scheduler_after_cleanup(monkeypatch):
    import pytest
    from pam.core.errors import PersistenceBusy
    from pam.jobs import collection_worker, scheduler

    monkeypatch.delenv('PAM_COLLECTION_RUN', raising=False)
    runtime = collection_worker.IndependentSchedulerRuntime(object(), handlers={})
    runtime.ttl_seconds = 0
    runtime.heartbeat_seconds = 0
    monkeypatch.setattr(runtime, 'prepare', lambda: None)
    monkeypatch.setattr(runtime, 'dispatch_due', lambda now: None)

    def fail_heartbeat(*args, **kwargs):
        raise PersistenceBusy()

    monkeypatch.setattr(scheduler, 'heartbeat', fail_heartbeat)
    closed = []
    real_close = runtime.close

    def close():
        real_close()
        closed.append(True)

    monkeypatch.setattr(runtime, 'close', close)
    with pytest.raises(RuntimeError, match='SCHEDULER_HEARTBEAT_DB_LOCKED'):
        runtime.run()
    assert closed == [True]


def test_real_fenced_dispatch_starts_two_jobs_without_calling_collectors(strategy_disk,monkeypatch):
    from pam.jobs import collection_scope as scope,collection_worker as worker
    from pam.jobs.models import JobDefinition,SystemSetting,JobRun
    from pam.jobs.lease import acquire
    from tests.unit.test_collection_scope import baseline
    at=datetime(2026,11,6,10,tzinfo=timezone.utc)
    monkeypatch.setattr(scope,'_value',None);scope.install_scope(scope.expected_manifest(baseline()))
    monkeypatch.setattr(worker,'_entry',None);worker.configure_entry(('sealed-runtime.py','scheduler','a'*64))
    for key in ('trial-runtime',scope.KEY):SystemSetting.objects.create(key=key,version=1,value={})
    for values in scope.expected_rows():
        data={**values,'start_at':datetime.fromisoformat(values['start_at'])};JobDefinition.objects.create(**data)
    monkeypatch.setattr(worker.timezone,'now',lambda:at)
    runtime=worker.IndependentSchedulerRuntime(object(),handlers={})
    runtime.guard=lambda:None;runtime.token=acquire('isolated-dispatcher')
    runtime.due={'fund-nav-refresh':at,'fund-universe-refresh':at}
    calls=[]
    monkeypatch.setattr(runtime.supervisor,'launch',lambda lane,command,*a,**k:(calls.append((lane,command))or True))
    try:
        assert runtime.dispatch_due(at)==('fund-nav','fund-metadata')
        assert [c[0]for c in calls]==['fund-nav','fund-metadata']
        assert calls[0][1][-3:]==['sealed-runtime.py','scheduler','a'*64]
        assert JobRun.objects.filter(status='RUNNING').count()==2
        assert runtime.dispatch_due(at)==()
        monkeypatch.setattr(runtime.supervisor, 'poll', lambda: {'fund-nav': 17, 'fund-metadata': -9})
        runtime._poll()
        for run in JobRun.objects.filter(status='FAILED'):
            assert run.attempts.get().error_category == run.error_category
        assert {row.error_category: row.checkpoint['last_error_summary'] for row in
                JobRun.objects.filter(status='FAILED')} == {
            'WORKER_EXIT': 'Worker exited with status 17', 'WORKER_SIGNAL': 'Worker terminated by signal 9'}
    finally:runtime.close()


def test_prepare_closes_expired_legacy_queue_without_recreating_interval_slots(strategy_disk,monkeypatch):
    from pam.jobs import collection_scope as scope,collection_worker as worker
    from pam.jobs.models import JobDefinition,SystemSetting,JobRun
    from tests.unit.test_collection_scope import baseline
    at=datetime(2026,11,6,10,tzinfo=timezone.utc)
    monkeypatch.setattr(scope,'_value',None);scope.install_scope(scope.expected_manifest(baseline()))
    for key in('trial-runtime',scope.KEY):SystemSetting.objects.create(key=key,version=1,value={})
    for values in scope.expected_rows():
        data={**values,'start_at':datetime.fromisoformat(values['start_at']),'next_slot':at+timedelta(hours=1)}
        JobDefinition.objects.create(**data)
    job=JobDefinition.objects.get(job_key='valuation-risk-refresh')
    old=JobRun.objects.create(definition=job,scheduled_slot=at-timedelta(minutes=10),status='QUEUED',
        config_version=job.config_version,version_bindings=job.version_bindings)
    before=dict(JobDefinition.objects.values_list('pk','next_slot'))
    monkeypatch.setattr(worker.timezone,'now',lambda:at)
    runtime=worker.IndependentSchedulerRuntime(object(),handlers={r['job_key']:object()for r in scope.expected_rows()if r['enabled']})
    runtime.guard=lambda:None
    try:
        runtime.prepare();old.refresh_from_db()
        assert old.status=='SKIPPED'and old.error_category=='MISSED_SLOT'
        assert JobRun.objects.count()==1 and dict(JobDefinition.objects.values_list('pk','next_slot'))==before
    finally:runtime.close()


def test_capacity_wait_keeps_the_unspent_persisted_slot(strategy_disk,monkeypatch):
    from pam.jobs import collection_scope as scope,collection_worker as worker,calendar_collection_policy as policy
    from pam.jobs.models import JobDefinition,SystemSetting,JobRun
    from pam.jobs.lease import acquire
    from tests.unit.test_collection_scope import baseline
    at=datetime(2026,11,9,10,tzinfo=timezone.utc)
    monkeypatch.setattr(policy,'_value',None)
    policy.install_policy(policy.expected_manifest('2026-11-08T00:00:00+00:00'))
    monkeypatch.setattr(scope,'_value',None);scope.install_scope(scope.expected_manifest(baseline()))
    for key in ('trial-runtime',scope.KEY):SystemSetting.objects.create(key=key,version=1,value={})
    for values in scope.expected_rows():
        JobDefinition.objects.create(**{**values,'start_at':datetime.fromisoformat(values['start_at']),'next_slot':at})
    monkeypatch.setattr(worker.timezone,'now',lambda:at)
    runtime=worker.IndependentSchedulerRuntime(object(),handlers={})
    runtime.guard=lambda:None;runtime.token=acquire('isolated-capacity')
    runtime.due={'fund-universe-refresh':at}
    runtime.running_slots={'fund-fees':at,'dividend-fees':at,'fund-nav':at}
    try:
        assert runtime.dispatch_due(at)==()
        assert runtime.due=={'fund-universe-refresh':at}
        assert JobDefinition.objects.get(job_key='fund-universe-refresh').next_slot==at
        assert JobRun.objects.count()==0
    finally:runtime.close()


@pytest.mark.parametrize('code,timeout,expected,summary', [
    (0, False, 'WORKER_EXIT', 'Worker exited with status 0'),
    (-9, True, 'TIMEOUT', 'Request timed out'),
    (-15, False, 'WORKER_SIGNAL', 'Worker terminated by signal 15'),
])
def test_worker_unfinished_run(monkeypatch, tmp_path, code, timeout, expected, summary):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import uuid4
    from pam.jobs import collection_worker as worker, collection_diagnostics as diag

    runtime = worker.IndependentSchedulerRuntime(SimpleNamespace(data_root=tmp_path), handlers={})
    slot = datetime.now(timezone.utc)
    context = SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=1))
    runtime.running['calendar'] = context
    runtime.running_slots['calendar'] = slot
    runtime.supervisor.poll = lambda: {'calendar': code}
    if timeout:
        runtime.supervisor.timed_out.add('calendar')
    monkeypatch.setattr(worker.JobRun.objects, 'filter', lambda **kwargs: SimpleNamespace(exists=lambda: True))
    finish = Mock()
    monkeypatch.setattr(worker, 'finish_run', finish)
    runtime._poll()
    finish.assert_called_once_with(context, succeeded=False, error_category=expected, error=summary)
    rows = diag.read_events(tmp_path, slot.astimezone(diag.SHANGHAI).date())
    assert [r['code'] for r in rows if r['phase'] == 'process'] == [expected]


@pytest.mark.parametrize('raises', [False, True])
def test_launch_failure_persisted_without_stderr(tmp_path, monkeypatch, raises):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import uuid4
    from pam.jobs import collection_worker as worker, collection_diagnostics as diag

    at = datetime(2026, 11, 6, 10, tzinfo=timezone.utc)
    context = SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=1))
    runtime = worker.IndependentSchedulerRuntime(SimpleNamespace(data_root=tmp_path), handlers={})
    runtime.guard = lambda: None
    runtime.token = SimpleNamespace(owner='scheduler', generation=1)
    runtime.due = {'fund-nav-refresh': at}
    runtime._refresh_calendar_due = lambda now: None
    runtime._next_calendar_slot = lambda *args: None
    runtime._worker_command = lambda: ['test']
    runtime.supervisor.launch = Mock(side_effect=OSError('private stderr') if raises else None, return_value=False)
    monkeypatch.setattr(worker.JobDefinition.objects, 'get', lambda **kwargs: SimpleNamespace(pk=1))
    monkeypatch.setattr(worker.LeaseFenceExecutor, 'claim', lambda *args, **kwargs: context)
    monkeypatch.setattr(worker.JobRun.objects, 'filter', lambda **kwargs: SimpleNamespace(exists=lambda: True))
    finish = Mock()
    monkeypatch.setattr(worker, 'finish_run', finish)
    assert runtime.dispatch_due(at) == ()
    runtime._poll()
    finish.assert_called_once_with(context, succeeded=False, error_category='WORKER_LAUNCH',
                                   error='Worker launch failed')
    rows = diag.read_events(tmp_path, at.date(), run_id=context.ref.run_id)
    assert [r['code'] for r in rows if r['state'] == 'FAILED'] == ['WORKER_LAUNCH']
    assert 'private' not in str(rows)
