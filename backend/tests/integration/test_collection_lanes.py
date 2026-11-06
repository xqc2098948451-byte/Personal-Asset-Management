from datetime import datetime,timedelta,timezone
import sys,time
from pam.jobs.collection_dispatch import ProcessSupervisor
import pytest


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
        assert not supervisor.active
    finally:supervisor.close()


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
    finally:runtime.close()
