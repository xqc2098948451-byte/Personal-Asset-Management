from datetime import date, datetime, timezone
from pam.jobs.collection_schedule import slots,next_slot


def test_dividend_nav_and_fees_skip_weekend_and_official_holiday():
    for lane in ('dividend-nav','dividend-fees'):
        assert slots(lane,date(2026,11,8))==()
        assert slots(lane,date(2026,10,1))==()
        assert len(slots(lane,date(2026,11,9)))==5


def test_weekly_dividend_report_check_rolls_to_next_open_day():
    assert slots('dividend-returns',date(2026,11,8))==()
    assert len(slots('dividend-returns',date(2026,11,9)))==5
    assert slots('dividend-returns',date(2026,11,10))==()


def test_new_calendar_lane_runs_on_weekends_at_quarter_past():
    value=slots('calendar',date(2026,11,8))
    assert len(value)==24 and all(v.minute==15 for v in value)


def test_binding_calendar_moves_first_dividend_future_slot_to_monday():
    assert next_slot('dividend-nav',datetime(2026,11,8,10,tzinfo=timezone.utc))==datetime(2026,11,9,10,tzinfo=timezone.utc)


def test_original_non_dividend_fund_polling_policy_remains_daily():
    assert len(slots('fund-nav',date(2026,11,8)))==5
