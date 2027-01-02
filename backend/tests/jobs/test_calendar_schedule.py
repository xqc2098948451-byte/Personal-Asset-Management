from datetime import date, datetime, timezone
from pam.jobs.collection_schedule import slots,next_slot


def test_staggered_us_check_hours_cover_est_and_edt():
    from zoneinfo import ZoneInfo
    from pam.market.calendar_collection import NOTICE_HOURS, SOURCE_ZONES

    for month in (1, 7):
        for source in ('nyse', 'nasdaq'):
            for hour in (8, 20):
                slot = datetime(2027, month, 5, hour, 15, tzinfo=ZoneInfo('Asia/Shanghai'))
                assert slot.astimezone(SOURCE_ZONES[source]).hour in NOTICE_HOURS[source]


def test_fx_holiday_and_unknown_do_not_schedule_or_claim_new_rates(monkeypatch):
    from datetime import timedelta
    import pytest
    from pam.jobs import collection_context, collection_entry
    from pam.market import fx_rates

    calls = []
    monkeypatch.setattr(fx_rates, 'retry_is_due', lambda slot: True)

    def collect(store, *, day, **kwargs):
        calls.append(day)
        return day - timedelta(days=1), False

    monkeypatch.setattr(fx_rates, 'collect_fx_rate', collect)
    for day in (date(2026, 10, 1), date(2027, 1, 1), date(2026, 11, 27)):
        slot = datetime(day.year, day.month, day.day, 1, 30, tzinfo=timezone.utc)
        monkeypatch.setattr(collection_context, 'current', lambda: (None, slot, None, None))
        run = collection_entry.fx_handler(None, None)
        if day.month == 11:
            with pytest.raises(collection_entry.MarketJobFailure) as exc:
                run(None)
            assert exc.value.category == 'FX_NOT_PUBLISHED_TODAY'
        else:
            assert slots('fx-rate', day) == ()
            result = run(None)
            assert result.complete and result.last_success_data_date is None
            assert (day in calls) == (day.year == 2027)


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
