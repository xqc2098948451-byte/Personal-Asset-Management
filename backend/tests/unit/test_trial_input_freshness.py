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


@pytest.mark.parametrize('scope,calendar,day,at,age,status,reason', [
    ('abc_quote', None, date(2026, 2, 13), datetime(2026, 2, 16, 4, tzinfo=timezone.utc), 0, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
    ('abc_quote', None, date(2026, 2, 27), datetime(2026, 2, 28, 4, tzinfo=timezone.utc), 0, 'STALE', 'TRADING_AGE_EXCEEDED'),
    ('abc_quote', 'abc_counter_bond', date(2026, 4, 2), datetime(2026, 4, 3, 4, tzinfo=timezone.utc), 0, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
    ('equity_market', 'cn_sse', date(2026, 4, 2), datetime(2026, 4, 3, 4, tzinfo=timezone.utc), 0, 'STALE', 'TRADING_AGE_EXCEEDED'),
    ('gold_market', 'cn_sge', date(2026, 10, 30), datetime(2026, 11, 3, 4, tzinfo=timezone.utc), 2, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
    ('equity_market', 'us_nasdaq', date(2026, 11, 25), datetime(2026, 11, 26, 20, tzinfo=timezone.utc), 0, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
    ('equity_market', 'us_nasdaq', date(2026, 11, 3), datetime(2026, 11, 4, 1, tzinfo=timezone.utc), 0, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
    ('equity_market', 'us_nasdaq', date(2026, 11, 4), datetime(2026, 11, 4, 1, tzinfo=timezone.utc), 0, 'MISSING', 'FUTURE_INPUT_DATE'),
])
def test_trading_day_freshness_uses_exact_counter_or_configured_market_calendar(scope, calendar, day, at, age, status, reason):
    from pam.jobs.trial_runtime import _configured_freshness
    parameters = {f'freshness.{scope}.basis': {'value': 'TRADING_DAYS'},
        f'freshness.{scope}.max_age': {'value': age}, f'freshness.{scope}.calendar': {'value': calendar}}
    result = _configured_freshness(day, at, parameters, scope)
    assert (result.status, result.reason, result.as_of_date) == (status, reason, day)


@pytest.mark.parametrize('scope,calendar', [('equity_market', None), ('gold_market', None),
    ('equity_market', 'unreviewed'), ('gold_market', 'us_nyse'), ('abc_quote', 'cn_interbank_bond')])
def test_unknown_or_mismatched_market_calendar_does_not_default_to_another_market(scope, calendar):
    from pam.jobs.trial_runtime import _configured_freshness
    parameters = {f'freshness.{scope}.basis': {'value': 'TRADING_DAYS'},
        f'freshness.{scope}.max_age': {'value': 0}, f'freshness.{scope}.calendar': {'value': calendar}}
    result = _configured_freshness(date(2026, 11, 2), datetime(2026, 11, 3, 4, tzinfo=timezone.utc), parameters, scope)
    assert (result.status, result.reason) == ('STALE', 'CALENDAR_UNKNOWN')


@pytest.mark.parametrize('age', [None, -1, True, '2'])
def test_known_calendar_cannot_substitute_for_an_unset_or_invalid_freshness_threshold(age):
    from pam.jobs.trial_runtime import _configured_freshness
    parameters = {'freshness.abc_quote.basis': {'value': 'TRADING_DAYS'},
        'freshness.abc_quote.max_age': {'value': age}}
    result = _configured_freshness(date(2026, 11, 2), datetime(2026, 11, 3, 4, tzinfo=timezone.utc), parameters, 'abc_quote')
    assert (result.status, result.reason) == ('MISSING', 'FRESHNESS_POLICY_MISSING')


def test_known_market_calendar_never_becomes_an_invented_nav_disclosure_schedule():
    from pam.jobs.trial_runtime import _configured_freshness
    parameters = {'freshness.qdii_nav.basis': {'value': 'DISCLOSURE_CADENCE'},
        'freshness.qdii_nav.calendar': {'value': 'fund_019172_subscription'},
        'freshness.qdii_nav.max_age': {'value': 2}}
    result = _configured_freshness(date(2026, 11, 2), datetime(2026, 11, 3, 4, tzinfo=timezone.utc), parameters, 'qdii_nav')
    assert (result.status, result.reason) == ('STALE', 'CALENDAR_UNKNOWN')


def test_known_calendar_does_not_extrapolate_trading_age_into_next_year():
    from pam.jobs.trial_runtime import _configured_freshness
    parameters = {'freshness.abc_quote.basis': {'value': 'TRADING_DAYS'},
        'freshness.abc_quote.max_age': {'value': 10}}
    result = _configured_freshness(date(2026, 12, 31), datetime(2027, 1, 4, 4, tzinfo=timezone.utc), parameters, 'abc_quote')
    assert (result.status, result.reason) == ('STALE', 'CALENDAR_UNKNOWN')


@pytest.mark.parametrize('day,changes,status,reason', [
    (date(2026,11,2), {'uncertain_from':date(2026,11,3)}, 'STALE', 'CALENDAR_UNKNOWN'),
    (date(2026,11,4), {'uncertain_from':date(2026,11,4)}, 'STALE', 'CALENDAR_UNKNOWN'),
    (date(2026,11,2), {'coverage_periods':((date(2026,1,1),date(2026,11,2)),
        (date(2026,11,4),date(2026,12,31)))}, 'STALE', 'CALENDAR_UNKNOWN'),
    (date(2026,11,2), {'uncertain_from':date(2026,11,5)}, 'FRESH', 'WITHIN_CONFIGURED_AGE'),
])
def test_trading_freshness_rejects_any_unknown_date_in_the_accepted_interval(monkeypatch,day,changes,status,reason):
    from dataclasses import replace
    from pam.jobs.trial_runtime import _configured_freshness
    from pam.market import trading_calendars
    calendar=replace(trading_calendars.get_calendar('cn_sse'),**changes)
    monkeypatch.setattr(trading_calendars,'get_calendar',lambda *args,**kwargs:calendar)
    parameters={'freshness.equity_market.basis':{'value':'TRADING_DAYS'},
        'freshness.equity_market.max_age':{'value':10},
        'freshness.equity_market.calendar':{'value':'cn_sse'}}
    result=_configured_freshness(day,datetime(2026,11,4,4,tzinfo=timezone.utc),parameters,'equity_market')
    assert (result.status,result.reason)==(status,reason)
