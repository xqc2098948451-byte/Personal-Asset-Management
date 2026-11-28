from datetime import date, datetime, timedelta, timezone

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from pam.jobs import formal_collection_scope
from pam.jobs.models import JobBatch, JobDefinition, JobRun

ACTIVE = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _root: None)
    return formal_collection_scope.FormalMarketProfile(ACTIVE, tmp_path)


def _calendar_definition():
    return JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                        enabled=True, start_at=ACTIVE, interval_seconds=3600)


def test_first_formal_round_provides_all_rows_without_historical_results(strategy_disk, profile):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    definition = _calendar_definition()
    JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE - timedelta(minutes=45), config_version=1,
                          status='FAILED', started_at=ACTIVE - timedelta(minutes=43),
                          finished_at=ACTIVE - timedelta(minutes=42), error_category='SOURCE_FAILED')
    with CaptureQueriesContext(connection) as queries:
        rows = {row['lane']: row for row in read_formal_collection_lanes(profile, at=ACTIVE)}

    assert len(rows) == 23
    assert 'SP500' not in rows and 'valuation' not in rows
    assert all(row['status'] == 'PENDING' and row['checked_at'] is None and row['business_date'] is None
               for row in rows.values())
    assert rows['calendar']['today']['status'] == 'WAITING'
    assert rows['calendar']['scheduled_slot'] is None
    assert rows['calendar']['today']['unresolved'] is None
    assert [component['lane'] for component in rows['gold-fees']['source_checks']] == ['gold-fees', 'fund-fees-GOLD']
    assert not any(query['sql'].startswith(('INSERT', 'UPDATE', 'DELETE')) for query in queries)


def test_formal_calendar_missing_slot_and_proven_noop_have_different_statuses(strategy_disk, profile):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    definition = _calendar_definition()
    slot = ACTIVE + timedelta(minutes=15)
    at = ACTIVE + timedelta(minutes=30)

    def calendar_row():
        return next(row for row in read_formal_collection_lanes(profile, at=at) if row['lane'] == 'calendar')

    missing = calendar_row()
    assert missing['today']['status'] == 'OVERDUE'
    assert missing['checked_at'] is None and missing['business_date'] is None
    run = JobRun.objects.create(definition=definition, scheduled_slot=slot, config_version=1, status='SUCCEEDED',
                                started_at=slot, finished_at=slot + timedelta(seconds=10))
    unverified = calendar_row()
    assert unverified['status'] == 'PENDING'
    assert unverified['today']['status'] == 'UNKNOWN'
    JobBatch.objects.create(run=run, batch_key='calendar-cadence', checkpoint={'reason': 'CALENDAR_NO_CHECK_DUE'},
                            result={}, committed_at=run.finished_at)
    noop = calendar_row()
    assert noop['status'] == 'UNCHANGED'
    assert noop['today']['status'] == 'NOT_DUE'
    assert noop['reason'] == 'CALENDAR_NO_CHECK_DUE'
    assert noop['checked_at'] is None and noop['business_date'] is None


@pytest.mark.parametrize('delay, status, business_date', [
    (0, 'CHANGED', date(2026, 11, 2)),
    (2, 'PENDING', None),
])
def test_formal_yield_business_date_requires_a_result_from_the_current_run(strategy_disk, profile, delay,
                                                                           status, business_date):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    from tests.api.test_yield_health import attempt, success

    definition = JobDefinition.objects.create(job_key='yield-curve-refresh', handler_key='yield-curve-refresh',
                                              enabled=True, start_at=ACTIVE, interval_seconds=86400)
    JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE, config_version=1, status='SUCCEEDED',
                          started_at=ACTIVE, finished_at=ACTIVE + timedelta(minutes=1))
    receipt = attempt(ACTIVE + timedelta(minutes=delay))
    success(receipt)

    at = ACTIVE + timedelta(minutes=3)
    row = next(row for row in read_formal_collection_lanes(profile, at=at) if row['lane'] == 'yield-curve')
    assert row['status'] == status and row['business_date'] == business_date
    assert row['checked_at'] == (ACTIVE + timedelta(seconds=32) if business_date else None)


def test_formal_yield_today_remains_completed_after_the_conditional_retry_window(strategy_disk, profile, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace
    from pam.api import collection_day_health as health
    from pam.api.formal_collection_health import read_formal_collection_lanes
    from tests.api.test_yield_health import attempt, success

    slot = datetime(2026, 11, 2, 10, tzinfo=timezone.utc)
    profile = replace(profile, active_from=slot)
    open_day = lambda *_: SimpleNamespace(status='OPEN')
    monkeypatch.setattr(health, 'evaluate_calendar', open_day)
    monkeypatch.setattr(health.schedule, 'evaluate_calendar', open_day)
    definition = JobDefinition.objects.create(job_key='yield-curve-refresh', handler_key='yield-curve-refresh',
                                              enabled=True, start_at=slot, interval_seconds=86400)
    JobRun.objects.create(definition=definition, scheduled_slot=slot, config_version=1, status='SUCCEEDED',
                          started_at=slot, finished_at=slot + timedelta(minutes=1))
    success(attempt(slot))

    rows = read_formal_collection_lanes(profile, at=slot + timedelta(hours=2))
    row = next(row for row in rows if row['lane'] == 'yield-curve')
    assert (row['status'], row['business_date']) == ('CHANGED', slot.date())
    assert row['today']['window_start'] == slot + timedelta(minutes=30)
    assert (row['today']['status'], row['today']['reason']) == ('COMPLETED', None)
