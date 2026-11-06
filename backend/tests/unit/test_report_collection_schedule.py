from datetime import datetime, timezone
import pytest
from pam.jobs.report_collection_schedule import report_check_due, next_report_check


def at(day, clock='12:00:00'):
    return datetime.fromisoformat(day+'T'+clock+'+00:00')


@pytest.mark.parametrize('day,kind,expected', [
    ('2026-01-19','QUARTERLY',False), ('2026-01-20','QUARTERLY',True),
    ('2026-01-31','QUARTERLY',True), ('2026-02-02','QUARTERLY',False),
    ('2026-04-20','QUARTERLY',True), ('2026-04-30','QUARTERLY',True),
    ('2026-07-20','QUARTERLY',True), ('2026-07-31','QUARTERLY',True),
    ('2026-10-20','QUARTERLY',True), ('2026-10-31','QUARTERLY',True),
    ('2026-03-24','ANNUAL',False), ('2026-03-25','ANNUAL',True),
    ('2026-04-05','ANNUAL',True), ('2026-04-06','ANNUAL',False),
    ('2026-11-08','QUARTERLY',True), ('2026-11-08','ANNUAL',True),
])
def test_natural_day_windows_and_weekly_fallback(day,kind,expected):
    assert report_check_due(at(day),report_kind=kind,period_complete=False) is expected


def test_complete_period_downgrades_to_weekly_and_next_slot_is_inclusive():
    assert not report_check_due(at('2026-10-20'),report_kind='QUARTERLY',period_complete=True)
    sunday=at('2026-10-25')
    assert report_check_due(sunday,report_kind='QUARTERLY',period_complete=True)
    assert next_report_check(sunday,report_kind='QUARTERLY',period_complete=True)==sunday
    assert next_report_check(at('2026-10-25','12:00:01'),report_kind='QUARTERLY',period_complete=True)==at('2026-11-01')
    assert not report_check_due(at('2026-10-25','12:00:01'),report_kind='QUARTERLY',period_complete=False)


@pytest.mark.parametrize('stamp,kind,complete', [
    (datetime(2026,10,20,12),'QUARTERLY',False),
    (datetime.fromisoformat('2026-10-20T20:00:00+08:00'),'QUARTERLY',False),
    (at('2026-10-20'),'MONTHLY',False),(at('2026-10-20'),'QUARTERLY',1),
])
def test_invalid_schedule_inputs_are_rejected(stamp,kind,complete):
    with pytest.raises((ValueError,TypeError)):
        report_check_due(stamp,report_kind=kind,period_complete=complete)
