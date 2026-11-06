from datetime import datetime,timezone
import pytest
from django.db import connection


@pytest.mark.parametrize('key,handler,collector_module,collector_name',[
    ('bond-contract-refresh','reference_handler','pam.market.yield_runtime','run_daily_yield_collection'),
    ('fund-universe-refresh','fee_handler','pam.market.fund_fee_runtime','run_fund_fees')])
def test_actual_fence_is_short_checked_and_network_boundary_is_outside_transaction(strategy_disk,monkeypatch,key,handler,collector_module,collector_name):
    from pam.jobs import trial_runtime,calculation_closure
    from pam.jobs.scheduler import begin_run,JobOutcome
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition
    from pam.core.transactions import run_short_write
    from pam.market import calculation_closure_scope,fund_fee_scope,daily_reference_scope
    at=datetime(2026,11,6,1,tzinfo=timezone.utc)
    monkeypatch.setattr('django.utils.timezone.now',lambda:at)
    job=JobDefinition.objects.create(job_key=key,handler_key=key,start_at=at,interval_seconds=3600)
    ctx=begin_run(job.pk,at,acquire('synthetic-fence-test',ttl_seconds=300))
    monkeypatch.setattr(calculation_closure_scope,'enabled',lambda p=None:True)
    monkeypatch.setattr(fund_fee_scope,'enabled',lambda p=None:True)
    monkeypatch.setattr(calculation_closure_scope,'require_live_setting',lambda:None)
    monkeypatch.setattr(fund_fee_scope,'require_live_setting',lambda:None)
    monkeypatch.setattr(daily_reference_scope,'enabled',lambda p=None:False)
    monkeypatch.setattr(trial_runtime,'_metric_progress_scope',lambda *a,**kw:None)
    monkeypatch.setattr(trial_runtime,'check_job_scope',lambda *a:None)
    calls=[]
    def extension(**kw):
        kw['guard']() # Real _check_context / assert_fence; no permissive mock.
        assert not connection.in_atomic_block
        run_short_write(kw['write_guard'])
        assert not connection.in_atomic_block
        calls.append('bounded-IO-boundary')
    monkeypatch.setattr(collector_module+'.'+collector_name,extension)
    outcome=getattr(calculation_closure,handler)(object(),lambda _:JobOutcome(True))(ctx)
    assert outcome.complete and calls==['bounded-IO-boundary']
