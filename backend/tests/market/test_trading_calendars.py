"""Offline 2026 calendar decisions; no source admission or disclosure inference."""
from dataclasses import replace
from datetime import date, datetime, time, timezone
import importlib.util

import pytest


def api():
    assert importlib.util.find_spec('pam.market.trading_calendars') is not None, 'Trading calendars are missing'
    from pam.market import trading_calendars
    return trading_calendars


@pytest.mark.parametrize('day,interbank,counter,domestic', [
    ('2026-01-04', 'OPEN', 'OPEN', 'CLOSED'),
    ('2026-02-14', 'OPEN', 'CLOSED', 'CLOSED'),
    ('2026-02-28', 'OPEN', 'OPEN', 'CLOSED'),
    ('2026-05-09', 'OPEN', 'OPEN', 'CLOSED'),
    ('2026-09-20', 'OPEN', 'OPEN', 'CLOSED'),
    ('2026-10-10', 'OPEN', 'OPEN', 'CLOSED'),
    ('2026-04-03', 'OPEN', 'CLOSED', 'OPEN'),
    ('2026-04-30', 'OPEN', 'CLOSED', 'OPEN'),
    ('2026-06-18', 'OPEN', 'CLOSED', 'OPEN'),
    ('2026-09-24', 'OPEN', 'CLOSED', 'OPEN'),
    ('2026-09-30', 'OPEN', 'CLOSED', 'OPEN'),
    ('2026-11-03', 'OPEN', 'OPEN', 'OPEN'),
])
def test_interbank_weekend_openings_and_counter_exceptions_do_not_leak_to_funds(day, interbank, counter, domestic):
    module = api()
    day = date.fromisoformat(day)
    assert module.evaluate_calendar('cn_interbank_bond', day).status == interbank
    assert module.evaluate_calendar('abc_counter_bond', day).status == counter
    assert module.evaluate_calendar('cn_fund_subscription', day).status == domestic


@pytest.mark.parametrize('day', ['2026-01-01', '2026-01-02', '2026-02-16', '2026-02-23',
    '2026-04-06', '2026-05-04', '2026-05-05', '2026-06-19', '2026-09-25', '2026-10-01', '2026-10-07'])
def test_official_domestic_holidays_close_all_three_domestic_markets(day):
    module = api()
    for identifier in ('cn_interbank_bond', 'cn_sse', 'cn_sge'):
        assert module.evaluate_calendar(identifier, date.fromisoformat(day)).status == 'CLOSED'


def test_counter_specific_december_2025_closure_has_only_explicit_coverage():
    module = api()
    assert module.evaluate_calendar('abc_counter_bond', date(2025, 12, 31)).status == 'CLOSED'
    assert module.evaluate_calendar('cn_interbank_bond', date(2025, 12, 31)).status == 'UNKNOWN'
    assert module.evaluate_calendar('abc_counter_bond', date(2025, 12, 30)).status == 'UNKNOWN'


@pytest.mark.parametrize('identifier', ['cn_interbank_bond', 'abc_counter_bond', 'cn_fund_subscription',
    'cn_sse', 'cn_sge', 'us_nyse', 'us_nasdaq', 'fund_017641_subscription', 'fund_019172_subscription'])
def test_uncovered_year_never_assumes_weekdays_or_weekends(identifier):
    module = api()
    for day in (date(2027, 1, 4), date(2027, 1, 9)):
        result = module.evaluate_calendar(identifier, day)
        assert (result.status, result.reason) == ('UNKNOWN', 'OUTSIDE_CALENDAR_COVERAGE')


@pytest.mark.parametrize('day', ['2026-01-19', '2026-04-03', '2026-05-25', '2026-07-03',
    '2026-09-07', '2026-11-26', '2026-12-25'])
def test_morgan_funds_apply_their_own_extra_subscription_closures(day):
    module = api()
    day = date.fromisoformat(day)
    assert module.evaluate_calendar('cn_fund_subscription', day).status == 'OPEN'
    for code in ('017641', '019172'):
        result = module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION', fund_code=code)
        assert result.status == 'CLOSED'
        assert result.timezone == 'Asia/Shanghai'
        assert result.calendar_id == f'fund_{code}_subscription'


def test_us_market_dates_and_unknown_fund_subscription_are_separate_decisions():
    module = api()
    day = date(2026, 11, 3)
    market = module.evaluate_group('us_index_funds', day, purpose='MARKET', market='nasdaq', fund_code='016452')
    subscription = module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION', market='nasdaq', fund_code='016452')
    assert (market.status, market.calendar_id, market.timezone) == ('OPEN', 'us_nasdaq', 'America/New_York')
    assert (subscription.status, subscription.reason) == ('UNKNOWN', 'FUND_CALENDAR_UNKNOWN')


@pytest.mark.parametrize('day,status', [('2026-01-01', 'CLOSED'), ('2026-02-16', 'CLOSED'),
    ('2026-06-19', 'CLOSED'), ('2026-11-27', 'OPEN'), ('2026-12-24', 'OPEN')])
def test_us_calendar_distinguishes_full_closure_from_shortened_trading(day, status):
    module = api()
    for identifier in ('us_nyse', 'us_nasdaq'):
        assert module.evaluate_calendar(identifier, date.fromisoformat(day)).status == status


def test_fund_eligibility_intersects_domestic_and_us_open_days():
    module = api()
    # The US is open during China's National Day holiday.
    day = date(2026, 10, 1)
    assert module.evaluate_calendar('us_nyse', day).status == 'OPEN'
    assert module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION', fund_code='017641').status == 'CLOSED'
    assert module.evaluate_group('us_index_funds', date(2026, 11, 3), purpose='SUBSCRIPTION', fund_code='017641').status == 'OPEN'


@pytest.mark.parametrize('suspended,allowed,reason', [(True, None, 'FUND_SUSPENDED'),
    (False, False, 'FUND_SUBSCRIPTION_BLOCKED'), (True, True, 'FUND_SUSPENDED')])
def test_fund_suspension_and_subscription_limits_override_calendar(suspended, allowed, reason):
    result = api().evaluate_group('us_index_funds', date(2026, 11, 3), purpose='SUBSCRIPTION',
        fund_code='017641', suspended=suspended, subscription_allowed=allowed)
    assert (result.status, result.reason) == ('CLOSED', reason)


def test_no_calendar_or_market_is_inferred_from_group_alone():
    module = api()
    day = date(2026, 11, 3)
    for group in ('bond', 'us_index_funds', 'domestic_gold_low_vol'):
        assert module.evaluate_group(group, day, purpose='MARKET').status == 'UNKNOWN'
    assert module.evaluate_calendar('unsupported-market', day).status == 'UNKNOWN'


def test_domestic_gold_and_low_vol_preserve_the_selected_market():
    module = api()
    day = date(2026, 11, 3)
    gold = module.evaluate_group('domestic_gold_low_vol', day, purpose='MARKET', market='sge')
    low_vol = module.evaluate_group('domestic_gold_low_vol', day, purpose='MARKET', market='sse')
    assert (gold.market, gold.calendar_id) == ('sge', 'cn_sge')
    assert (low_vol.market, low_vol.calendar_id) == ('sse', 'cn_sse')
    assert gold.timezone == low_vol.timezone == 'Asia/Shanghai'


def test_explicit_fund_override_does_not_change_the_other_fund():
    module = api()
    day = date(2026, 11, 3)
    original = module.get_calendar('fund_017641_subscription')
    override = replace(original, version='fund-specific-suspension-v2',
        trading_dates=original.trading_dates - {day})
    result = module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION',
        fund_code='017641', fund_calendar=override)
    assert (result.status, result.calendar_version) == ('CLOSED', 'fund-specific-suspension-v2')
    assert module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION', fund_code='019172').status == 'OPEN'
    with pytest.raises(ValueError, match='fund'):
        module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION', fund_code='019172', fund_calendar=override)


@pytest.mark.parametrize('day', [date(2026, 10, 1), date(2026, 7, 3)])
def test_explicit_fund_override_cannot_reopen_domestic_or_underlying_market_holidays(day):
    module = api()
    original = module.get_calendar('fund_017641_subscription')
    permissive_override = replace(original, version='fund-extra-rules-v2',
        trading_dates=original.trading_dates | {day})
    result = module.evaluate_group('us_index_funds', day, purpose='SUBSCRIPTION',
        fund_code='017641', fund_calendar=permissive_override)
    assert result.status == 'CLOSED'


def test_another_manager_can_supply_an_exact_fund_rule_without_inheriting_morgan():
    module = api()
    # The exact supplied rule covers just these two labels and contains no
    # Morgan-specific holiday assumptions. Domestic/NYSE closures still apply.
    domestic = module.get_calendar('cn_fund_subscription')
    rule = replace(domestic, identifier='other-manager-016452-v1', group='us_index_funds',
        market='fund_016452', fund_code='016452', coverage_start=date(2026, 11, 3),
        coverage_end=date(2026, 11, 4), trading_dates=frozenset({date(2026, 11, 3), date(2026, 11, 4)}))
    assert module.evaluate_group('us_index_funds', date(2026, 11, 3), purpose='SUBSCRIPTION',
        fund_code='016452', market='nyse', fund_calendar=rule).status == 'OPEN'
    assert module.evaluate_group('us_index_funds', date(2026, 11, 3), purpose='SUBSCRIPTION',
        fund_code='016452', fund_calendar=rule).status == 'UNKNOWN'
    assert module.evaluate_group('us_index_funds', date(2026, 11, 5), purpose='SUBSCRIPTION',
        fund_code='016452', market='nyse', fund_calendar=rule).status == 'UNKNOWN'


def test_domestic_fund_override_cannot_reopen_selected_underlying_market():
    module = api()
    day = date(2026, 10, 1)
    original = module.get_calendar('cn_sge_fund_subscription')
    rule = replace(original, fund_code='000307', trading_dates=original.trading_dates | {day})
    assert module.evaluate_group('domestic_gold_low_vol', day, purpose='SUBSCRIPTION',
        fund_code='000307', market='sge', fund_calendar=rule).status == 'CLOSED'


@pytest.mark.parametrize('group,market,base,code', [
    ('us_index_funds', 'nyse', 'fund_017641_subscription', '017641'),
    ('domestic_gold_low_vol', 'sge', 'cn_sge_fund_subscription', '000307'),
])
def test_future_fund_rule_cannot_imply_uncovered_underlying_market_dates(group, market, base, code):
    module = api()
    day = date(2027, 1, 4)
    rule = replace(module.get_calendar(base), fund_code=code, coverage_start=day,
        coverage_end=day, trading_dates=frozenset({day}))
    result = module.evaluate_group(group, day, purpose='SUBSCRIPTION', market=market,
        fund_code=code, fund_calendar=rule)
    assert (result.status, result.reason) == ('UNKNOWN', 'OUTSIDE_CALENDAR_COVERAGE')


def test_calendar_intersection_preserves_component_identity_timezone_and_narrowest_coverage():
    module = api()
    domestic = module.get_calendar('cn_fund_subscription')
    us = replace(module.get_calendar('us_nyse'), coverage_start=date(2026, 6, 1),
        trading_dates=frozenset(d for d in module.get_calendar('us_nyse').trading_dates if d >= date(2026, 6, 1)))
    composite = module.intersect_calendars('test-fund', 'test-v1', (domestic, us),
        group='us_index_funds', market='test-fund', timezone='Asia/Shanghai')
    assert composite.coverage_start == date(2026, 6, 1)
    assert module.evaluate_calendar(composite, date(2026, 5, 25)).status == 'UNKNOWN'
    assert [(part.identifier, part.timezone) for part in composite.components] == [
        ('cn_fund_subscription', 'Asia/Shanghai'), ('us_nyse', 'America/New_York')]
    assert module.evaluate_calendar(composite, date(2026, 7, 3)).status == 'CLOSED'


def test_freshness_adapter_requires_explicit_disclosure_time_and_preserves_identity():
    module = api()
    from pam.market.freshness import Calendar, evaluate
    with pytest.raises(TypeError):
        module.to_freshness_calendar('cn_interbank_bond')
    schedule = module.to_freshness_calendar('cn_interbank_bond', disclosure_time=time(17, 30))
    assert isinstance(schedule, Calendar)
    assert (schedule.identifier, schedule.timezone, schedule.disclosure_time) == (
        'cn_interbank_bond', 'Asia/Shanghai', time(17, 30))
    # The exceptional Sunday opening increases trading age before Monday's close.
    result = evaluate(date(2025, 12, 31), datetime(2026, 1, 5, 0, tzinfo=timezone.utc), schedule, 0)
    assert result.reason == 'CALENDAR_UNKNOWN'  # No coverage is invented for the previous year.
    result = evaluate(date(2026, 1, 3), datetime(2026, 1, 5, 0, tzinfo=timezone.utc), schedule, 0)
    assert result.reason == 'DISCLOSURE_OVERDUE'


def test_calendar_decision_exposes_dated_source_evidence():
    module = api()
    bond = module.get_calendar('cn_interbank_bond')
    fund = module.get_calendar('fund_017641_subscription')
    assert bond.coverage_start == date(2026, 1, 1)
    assert bond.coverage_end == date(2026, 12, 31)
    assert bond.version and fund.version
    assert 'https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254572.html' in bond.source_urls
    assert 'https://www.cifm.com/fund/017641/announce/202601/P020260108660207486120.pdf' in fund.source_urls


@pytest.mark.parametrize('bad_day', ['2026-11-03', datetime(2026, 11, 3), None])
def test_calendar_rejects_ambiguous_business_date_inputs(bad_day):
    with pytest.raises(ValueError, match='date'):
        api().evaluate_calendar('cn_sse', bad_day)


def test_purpose_and_disclosure_timezone_must_be_explicit():
    module = api()
    with pytest.raises(ValueError, match='purpose'):
        module.evaluate_group('bond', date(2026, 11, 3), purpose='NAV_DEADLINE', market='interbank')
    with pytest.raises(ValueError, match='disclosure'):
        module.to_freshness_calendar('cn_interbank_bond', disclosure_time=time(16, tzinfo=timezone.utc))
