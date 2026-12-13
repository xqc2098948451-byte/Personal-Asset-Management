from concurrent.futures import ThreadPoolExecutor
from threading import Event

from django.db import connections
from django.utils.timezone import now

from tests.collector.test_retention_foundation import env, market_template


def test_market_startup_cannot_starve_valuation_or_heartbeat(env, monkeypatch):
    from pam.jobs import scheduler
    from pam.jobs.models import JobDefinition

    started, release, fast, renewed = (Event() for _ in range(4))
    heartbeat = scheduler.heartbeat

    def observe(*args, **kwargs):
        result = heartbeat(*args, **kwargs)
        if started.is_set() and not release.is_set():
            renewed.set()
        return result

    def blocked(context):
        started.set()
        release.wait(15)
        return scheduler.JobOutcome(True)

    def valuation(context):
        if started.is_set() and not release.is_set():
            fast.set()
        return scheduler.JobOutcome(True)

    handlers = {'fund-nav-refresh': blocked, 'valuation-risk-refresh': valuation}
    for key in handlers:
        JobDefinition.objects.create(job_key=key, handler_key=key, start_at=now(),
                                     interval_seconds=1 if key == 'valuation-risk-refresh' else 60)
    monkeypatch.setattr(scheduler, 'heartbeat', observe)
    runtime = scheduler.SchedulerRuntime(handlers=handlers, heartbeat_seconds=1)

    def run():
        try:
            runtime.run()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(run)
        try:
            assert started.wait(5)
            assert fast.wait(5)
            assert renewed.wait(4)
        finally:
            release.set()
            runtime._stop.set()
            if runtime.scheduler.running:
                runtime.scheduler.shutdown(wait=True)
            worker.result(timeout=5)
