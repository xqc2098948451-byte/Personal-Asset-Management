from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from pam.api.collection_day_health import day_state


def utc(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def row(**changes):
    return dict(lane='fund-nav', status='PENDING', scheduled_slot=None,
                checked_at=None, reason=None, **changes)


@pytest.mark.parametrize('at,phase,status', [
    ('2026-11-10T17:59:59+08:00', 'BEFORE', 'WAITING'),
    ('2026-11-10T18:00:00+08:00', 'WITHIN', 'WAITING'),
    ('2026-11-10T18:14:59+08:00', 'WITHIN', 'WAITING'),
    ('2026-11-10T18:15:00+08:00', 'BETWEEN', 'OVERDUE'),
    ('2026-11-10T19:00:00+08:00', 'WITHIN', 'WAITING'),
    ('2026-11-10T22:15:00+08:00', 'AFTER', 'OVERDUE'),
])
def test_actual_slot_boundaries(at, phase, status):
    value = day_state(row(), at=utc(at))
    assert value['date'] == date(2026, 11, 10)
    assert (value['phase'], value['status']) == (phase, status)


def test_successful_unchanged_check_is_completed_not_stale_by_business_date():
    slot = utc('2026-11-10T18:00:00+08:00')
    value = day_state({**row(), 'status': 'UNCHANGED', 'scheduled_slot': slot,
        'checked_at': slot}, at=utc('2026-11-10T18:16:00+08:00'),
        run=SimpleNamespace(status='SUCCEEDED', scheduled_slot=slot, finished_at=slot))
    assert (value['phase'], value['status']) == ('BETWEEN', 'COMPLETED')


@pytest.mark.parametrize('business_date', [date(2026, 11, 10), '2026-11-10'])
@pytest.mark.parametrize('status', ['CHANGED', 'UNCHANGED'])
def test_completed_closing_curve_does_not_need_the_conditional_retry(business_date, status):
    initial = utc('2026-11-10T18:00:00+08:00')
    retry = utc('2026-11-10T18:30:00+08:00')
    at = utc('2026-11-10T20:00:00+08:00')
    evidence = {**row(), 'lane': 'yield-curve', 'status': status, 'scheduled_slot': initial,
                'checked_at': initial + timedelta(minutes=1), 'business_date': business_date}
    value = day_state(evidence, at=at)
    assert (value['window_start'], value['status'], value['reason']) == (retry, 'COMPLETED', None)
    assert day_state({**evidence, 'business_date': '2026-11-09'}, at=at)['status'] == 'OVERDUE'
    assert day_state(evidence, at=at, unresolved={'checked_at': initial})['status'] == 'OVERDUE'
    failed = SimpleNamespace(status='FAILED', scheduled_slot=retry, finished_at=retry)
    assert day_state(evidence, at=at, run=failed)['status'] == 'FAILED'


def test_old_success_is_not_todays_success_and_old_failure_is_continuing():
    old = utc('2026-11-09T22:00:00+08:00')
    at = utc('2026-11-10T17:00:00+08:00')
    success = day_state({**row(), 'status': 'UNCHANGED', 'scheduled_slot': old, 'checked_at': old}, at=at)
    failed = day_state({**row(), 'status': 'FAILED', 'scheduled_slot': old, 'checked_at': old}, at=at)
    assert success['status'] == 'WAITING'
    assert failed['continuing'] is True
    assert failed['status'] == 'FAILED'
    assert failed['evaluated_at'] == at


def test_running_after_deadline_is_overdue_not_still_collecting():
    slot = utc('2026-11-10T18:00:00+08:00')
    value = day_state(row(), at=utc('2026-11-10T18:15:00+08:00'),
        run=SimpleNamespace(status='RUNNING', scheduled_slot=slot, finished_at=None))
    assert value['status'] == 'OVERDUE'


def test_unstarted_slot_failed_is_still_an_actual_failure():
    slot = utc('2026-11-10T18:00:00+08:00')
    value = day_state(row(), at=utc('2026-11-10T18:01:00+08:00'),
        run=SimpleNamespace(status='FAILED', scheduled_slot=slot, finished_at=slot))
    assert value['status'] == 'FAILED'


def test_holiday_and_missing_calendar_are_distinct(monkeypatch):
    from pam.api import collection_day_health as health
    monkeypatch.setattr(health, 'evaluate_calendar', lambda *args: SimpleNamespace(status='CLOSED'))
    value = day_state({**row(), 'lane': 'abc-bond'}, at=utc('2026-11-08T12:00:00+08:00'))
    assert value['phase'] == 'NOT_DUE'
    monkeypatch.setattr(health, 'evaluate_calendar', lambda *args: SimpleNamespace(status='UNKNOWN'))
    value = day_state({**row(), 'lane': 'abc-bond'}, at=utc('2026-11-08T12:00:00+08:00'))
    assert (value['phase'], value['status']) == ('UNKNOWN', 'UNKNOWN')


def test_quarterly_reports_have_no_daily_new_publication_obligation():
    value = day_state({**row(), 'lane': 'fund-returns'}, at=utc('2026-11-10T20:01:00+08:00'))
    assert (value['phase'], value['status']) == ('NOT_DUE', 'NOT_DUE')


def test_disabled_or_expired_schedule_does_not_claim_overdue():
    assert day_state(row(), at=utc('2026-11-10T23:00:00+08:00'), enabled=False)['status'] == 'DISABLED'
    assert day_state(row(), at=utc('2026-12-01T23:00:00+08:00'))['status'] == 'DISABLED'


def test_weekend_fund_windows_do_not_need_a_trading_day_confirmation(monkeypatch):
    from pam.api import collection_day_health as health
    from pam.jobs import weekly_fund_policy as weekly

    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    calendar_unknown = lambda *_: SimpleNamespace(status='UNKNOWN')
    monkeypatch.setattr(health, 'evaluate_calendar', calendar_unknown)
    monkeypatch.setattr(health.schedule, 'evaluate_calendar', calendar_unknown)
    at = utc('2026-11-29T17:00:00+08:00')
    for lane, hour in [('dividend-fees', 18), ('dividend-metadata', 21)]:
        value = day_state({**row(), 'lane': lane}, at=at)
        assert value['status'] == 'WAITING'
        assert value['window_start'] == utc(f'2026-11-29T{hour}:00:00+08:00')


def test_beijing_day_and_no_premature_slot_before_definition_start():
    value = day_state(row(), at=utc('2026-11-09T16:01:00Z'),
        start_at=utc('2026-11-10T20:00:00+08:00'))
    assert value['date'] == date(2026, 11, 10)
    assert value['next_start'] == utc('2026-11-10T20:00:00+08:00')


def test_reference_schedule_uses_market_session_across_local_midnight():
    value = day_state({**row(), 'lane': 'SP500'}, at=utc('2026-11-10T00:00:00+08:00'))
    assert value['phase'] == 'WITHIN'
    assert value['window_start'] == utc('2026-11-10T00:00:00+08:00')


def test_previous_day_window_still_open_after_midnight():
    value = day_state({**row(), 'lane': 'valuation'}, at=utc('2026-11-10T00:00:10+08:00'))
    assert value['phase'] == 'WITHIN'
    assert value['window_start'] == utc('2026-11-09T23:58:25.531503+08:00')


def test_no_slot_has_an_end_past_authorized_trial_end():
    from pam.jobs.collection_scope import TRIAL_END
    value = day_state({**row(), 'lane': 'valuation'}, at=TRIAL_END - timedelta(seconds=5))
    assert value['window_end'] <= TRIAL_END


def test_completed_noop_slot_does_not_report_a_source_check():
    slot = utc('2026-11-10T18:00:00+08:00')
    value = day_state({**row(), 'status': 'UNCHANGED', 'scheduled_slot': slot, 'reason': 'NO_ACTIVE_NAV_TARGETS'},
        at=slot + timedelta(minutes=3),
        run=SimpleNamespace(status='SUCCEEDED', scheduled_slot=slot, finished_at=slot))
    assert (value['phase'], value['status'], value['reason']) == ('WITHIN', 'NOT_DUE', 'NO_ACTIVE_NAV_TARGETS')


def test_verified_monthly_coverage_survives_later_empty_windows_but_never_hides_a_failure():
    old = utc('2026-11-09T18:00:00+08:00')
    at = utc('2026-11-10T22:30:00+08:00')
    evidence = {**row(),'lane':'fund-fees','status':'UNCHANGED','scheduled_slot':old,
                'checked_at':old,'verified_fee_month':'2026-11'}
    assert day_state(evidence, at=at)['status'] == 'NOT_DUE'
    assert day_state({**evidence,'verified_fee_month':'2026-10'},at=at)['status'] == 'OVERDUE'
    failed = SimpleNamespace(status='FAILED',scheduled_slot=utc('2026-11-10T22:00:00+08:00'),finished_at=at)
    assert day_state(evidence,at=at,run=failed)['status']=='FAILED'
    failed.status='SKIPPED'
    assert day_state(evidence,at=at,run=failed)['status']=='NOT_DUE'


def test_weekly_consumed_open_day_and_whole_week_closure(monkeypatch):
    from pam.jobs import weekly_fund_policy as weekly,collection_schedule as schedule
    monkeypatch.setattr(weekly,'_value',weekly.expected_manifest('2026-11-20T00:00:00+00:00'))
    at=utc('2026-11-24T22:30:00+08:00')
    evidence={**row(),'lane':'gold-metadata'}
    monkeypatch.setattr(schedule,'evaluate_calendar',lambda _,value:SimpleNamespace(status='OPEN' if value==date(2026,11,23) else 'UNKNOWN'))
    assert day_state(evidence,at=at)['status']=='NOT_DUE'
    monkeypatch.setattr(schedule,'evaluate_calendar',lambda *_:SimpleNamespace(status='CLOSED'))
    assert day_state(evidence,at=at)['reason']=='WEEKLY_FUND_NO_OPEN_DAY'
    monkeypatch.setattr(schedule,'evaluate_calendar',lambda *_:SimpleNamespace(status='UNKNOWN'))
    assert day_state(evidence,at=at)['reason']=='TODAY_CALENDAR_UNAVAILABLE'
def test_fx_verified_primary_does_not_show_retry_as_due():
    from datetime import date, datetime, timezone
    from pam.api.collection_day_health import day_state

    day = date(2026, 11, 27)
    primary = datetime(2026, 11, 27, 1, 30, tzinfo=timezone.utc)
    collected = dict(lane='fx-rate', status='CHANGED', business_date=day, scheduled_slot=primary)
    after_primary = day_state(collected, at=primary.replace(minute=45), active_from=primary)
    assert after_primary['status'] == 'COMPLETED'
    assert after_primary['next_start'] is None
    retry = primary.replace(hour=2, minute=0)
    assert day_state(collected, at=retry, active_from=primary)['status'] == 'COMPLETED'
    failed = {**collected, 'status': 'FAILED', 'business_date': date(2026, 11, 26)}
    assert day_state(failed, at=primary.replace(minute=45), active_from=primary)['next_start'] == retry
