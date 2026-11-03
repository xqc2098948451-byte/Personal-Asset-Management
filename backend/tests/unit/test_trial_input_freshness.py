from datetime import date, datetime, timezone

import pytest


@pytest.mark.parametrize('day,basis,age,want_status,want_reason', [
    (date(2026, 11, 2), 'CALENDAR_DAYS', 2, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
    (date(2026, 10, 30), 'CALENDAR_DAYS', 2, 'STALE', 'CALENDAR_AGE_EXCEEDED'),
    (date(2026, 11, 4), 'CALENDAR_DAYS', 2, 'MISSING', 'FUTURE_INPUT_DATE'),
    (None, 'CALENDAR_DAYS', 2, 'MISSING', 'NO_ACCEPTED_OBSERVATION'),
    (date(2026, 11, 2), 'TRADING_DAYS', 2, 'STALE', 'CALENDAR_UNKNOWN'),
    (date(2026, 11, 2), 'DISCLOSURE_CADENCE', None, 'STALE', 'CALENDAR_UNKNOWN'),
    (date(2026, 11, 2), None, None, 'MISSING', 'FRESHNESS_POLICY_MISSING'),
])
def test_configured_freshness_uses_business_date_and_retains_missing_calendar(day, basis, age, want_status, want_reason):
    from pam.jobs.trial_runtime import _configured_freshness
    parameters = {'freshness.cash.basis': {'value': basis}, 'freshness.cash.max_age': {'value': age}}
    result = _configured_freshness(day, datetime(2026, 11, 3, 4, tzinfo=timezone.utc), parameters, 'cash')
    assert (result.status, result.reason, result.as_of_date) == (want_status, want_reason, day)
