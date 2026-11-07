from datetime import datetime,timedelta,timezone


def setup_runtime(strategy_disk,monkeypatch):
    from pam.jobs import collection_scope,collection_worker
    from pam.jobs.models import JobDefinition,SystemSetting
    from pam.jobs.lease import acquire
    from tests.unit.test_collection_scope import baseline
    at=datetime(2026,11,9,1,tzinfo=timezone.utc)
    monkeypatch.setattr(collection_scope,'_value',None)
    collection_scope.install_scope(collection_scope.expected_manifest(baseline()))
    for key in('trial-runtime',collection_scope.KEY):SystemSetting.objects.create(key=key,version=1,value={})
    for row in collection_scope.expected_rows():
        JobDefinition.objects.create(**{**row,'start_at':datetime.fromisoformat(row['start_at']),
            'next_slot':at+timedelta(days=3)})
    runtime=collection_worker.IndependentSchedulerRuntime(object(),handlers={})
    runtime.guard=lambda:None;runtime.token=acquire('calendar-dispatch-test')
    job=JobDefinition.objects.get(job_key='bond-quote-refresh')
    runtime.due={job.job_key:job.next_slot}
    from pam.market import calendar_runtime,calendar_scope
    monkeypatch.setattr(calendar_scope,'enabled',lambda *a:True)
    monkeypatch.setattr(calendar_runtime,'epoch',lambda:'new-reopened-calendar')
    monkeypatch.setattr(collection_worker,'next_slot',lambda lane,after:at+timedelta(minutes=30))
    return runtime,job,at


def test_reopening_refreshes_existing_scheduler_memory_and_future_db_only(strategy_disk,monkeypatch):
    runtime,job,at=setup_runtime(strategy_disk,monkeypatch)
    from pam.jobs.models import JobRun
    fields=(job.config_version,job.start_at,job.version_bindings,job.config)
    old=JobRun.objects.create(definition=job,scheduled_slot=at-timedelta(days=1),status='FAILED',
        config_version=job.config_version,version_bindings=job.version_bindings,error_category='SOURCE_FAILED')
    try:
        runtime._refresh_calendar_due(at)
        job.refresh_from_db();old.refresh_from_db()
        assert runtime.due[job.job_key]==job.next_slot==at+timedelta(minutes=30)
        assert (job.config_version,job.start_at,job.version_bindings,job.config)==fields
        assert old.status=='FAILED'and JobRun.objects.count()==1
    finally:runtime.close()


def test_due_slot_is_not_rewritten_as_if_never_attempted(strategy_disk,monkeypatch):
    runtime,job,at=setup_runtime(strategy_disk,monkeypatch)
    job.next_slot=at-timedelta(minutes=1);job.save(update_fields=('next_slot',))
    runtime.due[job.job_key]=job.next_slot
    try:
        runtime._refresh_calendar_due(at)
        job.refresh_from_db()
        assert runtime.due[job.job_key]==job.next_slot==at-timedelta(minutes=1)
    finally:runtime.close()
