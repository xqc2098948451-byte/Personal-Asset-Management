from datetime import date, datetime, timedelta, timezone
import pytest

from pam.jobs.collection_schedule import slots, deadline, eligible, next_slot


def utc(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


@pytest.mark.parametrize('lane', ['fund-nav','fund-metadata','fund-announcements','fund-fees'])
def test_evening_five_slots(lane):
    assert slots(lane,date(2026,11,6)) == tuple(utc(f'2026-11-06T{h}:00:00+08:00') for h in range(18,23))


def test_bond_half_hour_nine_slots_and_calendar():
    assert slots('abc-bond',date(2026,11,6)) == tuple(utc(f'2026-11-06T{h:02d}:30:00+08:00') for h in range(9,18))
    assert slots('abc-bond',date(2026,11,7)) == ()
    assert slots('abc-bond',date(2026,10,1)) == ()


def test_exact_last_start_and_hard_end():
    E=utc('2026-11-29T16:08:51Z')
    for lane,slot,end in [('abc-bond','2026-11-06T17:30:00+08:00','2026-11-06T17:45:00+08:00'),
                          ('fund-nav','2026-11-06T22:00:00+08:00','2026-11-06T22:15:00+08:00')]:
        slot,end=utc(slot),utc(end)
        assert deadline(lane,slot,E)==end
        assert eligible(lane,slot,slot)
        assert eligible(lane,slot,end-timedelta(microseconds=1))
        assert not eligible(lane,slot,end)
        assert deadline(lane,slot,slot+timedelta(seconds=11))==slot+timedelta(seconds=11)
    assert not eligible('abc-bond',utc('2026-11-06T17:00:00+08:00'),utc('2026-11-06T17:00:00+08:00'))


def test_no_previous_slot_catch_up_and_no_jitter_hour_cooldown():
    now=utc('2026-11-06T10:30:08+08:00')
    assert eligible('abc-bond',utc('2026-11-06T10:30:00+08:00'),now)
    assert not eligible('abc-bond',utc('2026-11-06T09:30:00+08:00'),now)
    assert next_slot('fund-nav',utc('2026-11-06T22:00:01+08:00'))==utc('2026-11-07T18:00:00+08:00')
    assert next_slot('abc-bond',utc('2026-11-06T17:30:01+08:00'))==utc('2026-11-09T09:30:00+08:00')


def test_yield_does_not_extend_request_window():
    assert slots('yield-curve',date(2026,11,6))==(utc('2026-11-06T18:00:00+08:00'),)
    assert slots('yield-curve',date(2026,11,7))==()


def test_intraday_each_feed_original_sessions_and_short_deadline():
    E=utc('2026-11-29T16:08:51Z')
    assert utc('2026-11-06T22:30:00+08:00') in slots('SP500',date(2026,11,6))
    assert utc('2026-11-06T12:00:00+08:00') not in slots('SP500',date(2026,11,6))
    at=utc('2026-11-06T12:00:00+08:00')
    assert eligible('SGE_AU9999',at,at+timedelta(seconds=5))
    assert deadline('SGE_AU9999',at,E)==at+timedelta(seconds=180)
    assert not eligible('SGE_AU9999',at,at+timedelta(seconds=180))


def test_bad_lane_and_naive_times_rejected():
    with pytest.raises(ValueError):slots('unknown',date(2026,11,6))
    with pytest.raises(ValueError):eligible('fund-nav',datetime(2026,11,6,10),datetime(2026,11,6,10))


def test_weekly_materials_shift_to_first_confirmed_open_with_daily_announcements(monkeypatch):
    from pam.jobs import collection_schedule as schedule, weekly_fund_policy as weekly
    from types import SimpleNamespace
    effective = utc('2026-11-19T00:00:00+08:00')
    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest(effective.isoformat()))
    statuses = {date(2026,11,23): 'CLOSED', date(2026,11,24): 'UNKNOWN', date(2026,11,25): 'OPEN',
                date(2026,11,26): 'OPEN'}
    monkeypatch.setattr(schedule, 'evaluate_calendar', lambda calendar, day: SimpleNamespace(status=statuses.get(day, 'CLOSED')))
    for lane, hour in weekly.HOURS.items():
        assert schedule.slots(lane,date(2026,11,24)) == ()
        assert schedule.slots(lane,date(2026,11,25)) == (utc(f'2026-11-25T{hour}:00:00+08:00'),)
        assert schedule.slots(lane,date(2026,11,26)) == ()
    assert len(schedule.slots('fund-announcements', date(2026,11,24))) == 5


def test_week_crosses_new_year_and_resets_at_beijing_midnight(monkeypatch):
    from pam.jobs import collection_schedule as schedule, weekly_fund_policy as weekly
    from types import SimpleNamespace
    monkeypatch.setattr(weekly,'_value',weekly.expected_manifest('2026-11-20T00:00:00+00:00'))
    available={date(2026,12,31),date(2027,1,1),date(2027,1,4)}
    monkeypatch.setattr(schedule,'evaluate_calendar',lambda _,day:SimpleNamespace(status='OPEN' if day in available else 'CLOSED'))
    assert slots('gold-metadata',date(2027,1,1))==()
    assert next_slot('gold-metadata',utc('2027-01-03T16:00:00+00:00')) == utc('2027-01-04T22:00:00+08:00')
    assert weekly.week_bounds(utc('2027-01-03T16:00:00+00:00'))[0]==utc('2027-01-04T00:00:00+08:00')


@pytest.fixture
def weekend_schedule(monkeypatch):
    from pam.jobs import calendar_collection_policy, weekly_fund_policy as weekly
    from pam.market import gold_scope
    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    # Exercise the original weekend candidate independently of the newer grid.
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    monkeypatch.setattr(calendar_collection_policy, 'active_at', lambda slot: True)
    monkeypatch.setattr(gold_scope, 'enabled', lambda: True)
    monkeypatch.setattr(gold_scope, 'active_at', lambda slot: True)


def test_weekend_materials_have_distinct_saturday_and_sunday_opportunities(weekend_schedule, monkeypatch):
    from types import SimpleNamespace
    from pam.jobs import collection_schedule as schedule

    monkeypatch.setattr(schedule, 'evaluate_calendar', lambda *_: SimpleNamespace(status='UNKNOWN'))
    for lane, first, retry in (
        ('fund-metadata', 19, 19), ('dividend-metadata', 20, 21), ('gold-metadata', 22, 22),
    ):
        assert slots(lane, date(2026, 11, 28)) == (utc(f'2026-11-28T{first}:00:00+08:00'),)
        assert slots(lane, date(2026, 11, 29)) == (utc(f'2026-11-29T{retry}:00:00+08:00'),)


@pytest.mark.parametrize('lane', ['fund-fees', 'dividend-fees', 'gold-fees'])
def test_fee_slots_keep_saturday_capacity_and_reserve_sunday_report_slot(weekend_schedule, lane):
    for day, hours in ((28, (18, 19, 20, 21, 22)), (29, (18, 19, 21, 22))):
        assert slots(lane, date(2026, 11, day)) == tuple(utc(f'2026-11-{day}T{h}:00:00+08:00') for h in hours)


def test_report_conflict_removed_only_after_effective_date(weekend_schedule):
    assert utc('2026-11-22T20:00:00+08:00') in slots('dividend-returns', date(2026, 11, 22))
    assert slots('dividend-returns', date(2026, 11, 29)) == tuple(
        utc(f'2026-11-29T{h}:00:00+08:00') for h in (18, 19, 21, 22))
    for lane in ('fund-returns', 'gold-returns'):
        assert slots(lane, date(2026, 11, 29)) == (utc('2026-11-29T20:00:00+08:00'),)


def test_short_user_fund_windows_precede_background_materials(weekend_schedule):
    from pam.jobs.collection_resources import ordered_due

    at = utc('2026-11-28T19:00:00+08:00')
    order = ordered_due((('fund-universe-refresh', at), ('fund-product-summary-refresh', at),
                        ('fund-nav-refresh', at), ('purchase-constraint-refresh', at)))
    assert [key for key, _ in order] == ['fund-nav-refresh', 'purchase-constraint-refresh',
                                       'fund-universe-refresh', 'fund-product-summary-refresh']


def test_fee_evidence_can_be_validated_for_a_slot_removed_from_live_schedule(weekend_schedule):
    from pam.jobs.collection_schedule import fund_fee_evidence_eligible

    old_slot = utc('2026-11-29T20:00:00+08:00')
    assert not eligible('fund-fees', old_slot, old_slot)
    assert fund_fee_evidence_eligible(old_slot, old_slot + timedelta(minutes=20))
    assert not fund_fee_evidence_eligible(old_slot, old_slot + timedelta(minutes=50))


def test_due_report_precedes_overlapping_fees(weekend_schedule):
    from pam.jobs.collection_resources import ordered_due

    at = utc('2026-11-29T18:00:00+08:00')
    order = ordered_due((('gold-fee-refresh', at), ('dividend-fee-refresh', at),
                         ('dividend-return-refresh', at), ('purchase-constraint-refresh', at)))
    assert [key for key, _ in order[:2]] == ['purchase-constraint-refresh', 'dividend-return-refresh']


def test_common_fee_admission_closes_before_processing_deadline(weekend_schedule):
    from pam.jobs.collection_schedule import dispatch_eligible

    at = utc('2026-11-28T18:00:00+08:00')
    assert dispatch_eligible('fund-fees', at, at + timedelta(minutes=14))
    assert not dispatch_eligible('fund-fees', at, at + timedelta(minutes=15))
    assert eligible('fund-fees', at, at + timedelta(minutes=16))
