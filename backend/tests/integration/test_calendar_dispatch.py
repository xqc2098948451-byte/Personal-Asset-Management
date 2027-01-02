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
    runtime=collection_worker.IndependentSchedulerRuntime(object(),handlers={
        'bond-quote-refresh': lambda context: None, 'fx-rate-refresh': lambda context: None})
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
    from pam.jobs.models import JobDefinition, JobRun
    fx = JobDefinition.objects.create(job_key='fx-rate-refresh', handler_key='fx-rate-refresh',
        enabled=True, start_at=at, next_slot=job.next_slot, interval_seconds=86400)
    runtime.due[fx.job_key] = fx.next_slot
    fields=(job.config_version,job.start_at,job.version_bindings,job.config)
    old=JobRun.objects.create(definition=job,scheduled_slot=at-timedelta(days=1),status='FAILED',
        config_version=job.config_version,version_bindings=job.version_bindings,error_category='SOURCE_FAILED')
    try:
        runtime._refresh_calendar_due(at)
        job.refresh_from_db();old.refresh_from_db()
        fx.refresh_from_db()
        assert runtime.due[fx.job_key] == fx.next_slot == at + timedelta(minutes=30)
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


def activate_weekend(monkeypatch):
    from pam.jobs import collection_schedule, collection_worker, weekly_fund_policy as weekly

    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    monkeypatch.setattr(collection_worker, 'next_slot', collection_schedule.next_slot)


def test_old_weekday_run_does_not_consume_weekend_slot(strategy_disk, monkeypatch):
    from pam.jobs import weekly_fund_policy as weekly
    from pam.jobs.models import JobDefinition, JobRun

    runtime, _, _ = setup_runtime(strategy_disk, monkeypatch)
    activate_weekend(monkeypatch)
    job = JobDefinition.objects.get(job_key='fund-universe-refresh')
    JobRun.objects.create(definition=job, scheduled_slot=datetime(2026,11,23,11,tzinfo=timezone.utc),
        status='SKIPPED', config_version=job.config_version, version_bindings={weekly.KEY: 1},
        error_category='MISSED_SLOT')
    try:
        assert runtime._next_calendar_slot('fund-metadata', datetime(2026,11,25,1,tzinfo=timezone.utc)) == (
            datetime(2026,11,28,11,tzinfo=timezone.utc))
        assert runtime._next_calendar_slot('fund-metadata', datetime(2026,11,28,12,tzinfo=timezone.utc)) == (
            datetime(2026,11,29,11,tzinfo=timezone.utc))
        assert runtime._next_calendar_slot('fund-fees', datetime(2026,11,29,15,tzinfo=timezone.utc)) is None
        assert JobRun.objects.get().error_category == 'MISSED_SLOT'
    finally:
        runtime.close()


def test_replaced_due_cursor_moves_to_next_window_without_new_failed_run(strategy_disk, monkeypatch):
    from pam.jobs.models import JobDefinition, JobRun

    runtime, _, _ = setup_runtime(strategy_disk, monkeypatch)
    activate_weekend(monkeypatch)
    sunday_20 = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
    job = JobDefinition.objects.get(job_key='fund-product-summary-refresh')
    runtime.handlers[job.job_key] = lambda _: None
    job.next_slot = sunday_20
    job.save(update_fields=('next_slot',))
    try:
        runtime._refresh_calendar_due(sunday_20 + timedelta(minutes=5))
        job.refresh_from_db()
        assert job.next_slot == runtime.due[job.job_key] == sunday_20 + timedelta(hours=1)
        assert not JobRun.objects.exists()
    finally:
        runtime.close()


def test_restart_can_pick_up_open_weekend_window_with_no_cursor(strategy_disk, monkeypatch):
    from pam.jobs.models import JobDefinition

    runtime, _, _ = setup_runtime(strategy_disk, monkeypatch)
    activate_weekend(monkeypatch)
    saturday_19 = datetime(2026, 11, 28, 11, tzinfo=timezone.utc)
    job = JobDefinition.objects.get(job_key='fund-universe-refresh')
    runtime.handlers[job.job_key] = lambda _: None
    job.next_slot = None
    job.save(update_fields=('next_slot',))
    try:
        runtime._refresh_calendar_due(saturday_19 + timedelta(minutes=4))
        job.refresh_from_db()
        assert job.next_slot == runtime.due[job.job_key] == saturday_19
    finally:
        runtime.close()


def test_open_window_waits_for_previous_worker_to_release_same_lane(strategy_disk, monkeypatch):
    from pam.jobs.models import JobDefinition, JobRun

    runtime, _, _ = setup_runtime(strategy_disk, monkeypatch)
    activate_weekend(monkeypatch)
    saturday_22 = datetime(2026, 11, 28, 14, tzinfo=timezone.utc)
    job = JobDefinition.objects.get(job_key='fund-product-summary-refresh')
    job.next_slot = saturday_22
    job.save(update_fields=('next_slot',))
    runtime.due = {job.job_key: saturday_22}
    runtime.running = {'fund-fees': object()}
    try:
        assert runtime.dispatch_due(saturday_22 + timedelta(seconds=10)) == ()
        job.refresh_from_db()
        assert job.next_slot == runtime.due[job.job_key] == saturday_22
        assert not JobRun.objects.exists()
    finally:
        runtime.running.clear()
        runtime.close()


def test_expired_weekday_cursor_keeps_receipt_and_joins_open_weekend(strategy_disk, monkeypatch):
    from pam.jobs.models import JobDefinition, JobRun

    runtime, _, _ = setup_runtime(strategy_disk, monkeypatch)
    activate_weekend(monkeypatch)
    friday = datetime(2026, 11, 27, 14, tzinfo=timezone.utc)
    saturday = datetime(2026, 11, 28, 10, tzinfo=timezone.utc)
    job = JobDefinition.objects.get(job_key='fund-product-summary-refresh')
    job.next_slot = friday
    job.save(update_fields=('next_slot',))
    runtime.due = {job.job_key: friday}
    try:
        assert runtime.dispatch_due(saturday + timedelta(minutes=4)) == ()
        job.refresh_from_db()
        assert job.next_slot == runtime.due[job.job_key] == saturday
        run = JobRun.objects.get(definition=job)
        assert (run.scheduled_slot, run.error_category) == (friday, 'MISSED_SLOT')
    finally:
        runtime.close()
