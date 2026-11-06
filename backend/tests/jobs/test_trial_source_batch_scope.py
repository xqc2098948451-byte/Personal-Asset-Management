"""A source batch seals code twice, but checks current scope before every operation."""
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from uuid import uuid4
import pytest


@pytest.fixture
def scope(monkeypatch):
    from pam.jobs import trial_runtime as m
    clock=[datetime(2026,11,2,tzinfo=timezone.utc)];events=[]
    profile=SimpleNamespace(profile_sha256='a'*64,admission={'policy':'NON_PRODUCTION_ALL_CONFIRMED_V1'})
    ctx=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1),
        token=SimpleNamespace(owner='original-owner',generation=47),config_version=2,config={},version_bindings={})
    definition=SimpleNamespace(job_key='fund-universe-refresh',config_version=2,config={},version_bindings={})
    run=SimpleNamespace(definition=definition,scheduled_slot=clock[0],started_at=clock[0],status='RUNNING')
    monkeypatch.setattr(m,'assert_trial_operation_allowed',lambda *_a,**_k:events.append('seal'))
    monkeypatch.setattr(m,'_metric_progress_scope',lambda *_a,**_k:events.append('progress'))
    monkeypatch.setattr(m,'validate_trial_definitions',lambda *_:events.append('definitions'))
    monkeypatch.setattr(m,'_expected',lambda *_:{definition.job_key:{}})
    monkeypatch.setattr(m.JobRun.objects,'select_related',lambda *_:SimpleNamespace(get=lambda **_:run))
    monkeypatch.setattr(m,'run_short_write',lambda f:f())
    monkeypatch.setattr(m,'_check_context',lambda *_:events.append('fence'))
    monkeypatch.setattr(m.timezone,'now',lambda:clock[0])
    return m,profile,ctx,clock,events


def test_batch_retains_each_operation_definition_and_fence_checks(scope):
    m,p,c,clock,events=scope
    def collect(ctx):
        for op in('callback','wire','wire','publication'):m.check_job_scope(p,ctx,op)
        return 'done'
    wrapped=m.source_batch_handler(p,collect)
    assert wrapped(c)=='done'
    assert events.count('seal')==2
    assert events.count('progress')==4
    assert events.count('definitions')==events.count('fence')==6
    assert wrapped.__wrapped__ is collect
    # No permission cache survives this invocation.
    m.check_job_scope(p,c,'wire')
    assert events.count('seal')==3


def test_source_window_rejection_resets_batch_context(scope):
    m,p,c,clock,events=scope
    def collect(ctx):
        clock[0]+=timedelta(seconds=901)
        m.check_job_scope(p,ctx,'wire')
        pytest.fail('Expired wire must never execute')
    with pytest.raises(ValueError,match='hourly opportunity'):
        m.source_batch_handler(p,collect)(c)
    assert events.count('fence')==1
    clock[0]-=timedelta(seconds=901)
    m.check_job_scope(p,c,'wire')
    assert events.count('seal')==2
