from datetime import date

import pytest


@pytest.mark.parametrize('module,code,bucket,submitted,expected', [
    ('equity', '017641', 'sp500', date(2026, 11, 2), '2026-11-04'),
    # With no dedicated calendar, the SP500 bucket requires both SSE and NYSE.
    ('equity', '999999', 'sp500', date(2026, 11, 2), '2026-11-04'),
    ('equity', '999999', 'sp500', date(2026, 11, 25), '2026-11-30'),
    ('equity', '019172', 'nasdaq100', date(2026, 11, 2), '2026-11-04'),
    ('equity', '021707', 'china_low_vol_dividend', date(2026, 11, 2), '2026-11-03'),
    ('gold', '000307', None, date(2026, 11, 2), '2026-11-03'),
    ('equity', '017641', 'sp500', date(2026, 11, 6), '2026-11-10'),
    ('gold', '000307', None, date(2026, 11, 6), '2026-11-09'),
    ('equity', '019172', 'nasdaq100', date(2026, 11, 25), '2026-11-30'),
])
def test_expected_confirmation_skips_closed_days(module, code, bucket, submitted, expected):
    from pam.accounts.dca_confirmation import expected_confirmation
    result = expected_confirmation(module, code, bucket, submitted)
    assert result['status'] == 'ESTIMATED'
    assert result['expected_confirmation_date'] == expected
    assert result['rule_status'] == 'USER_RULE_UNVERIFIED'
    assert result['calendar_id'] and result['calendar_version']


@pytest.mark.parametrize('code,bucket,submitted,reason', [
    ('017641', 'sp500', date(2026, 11, 7), 'APPLICATION_DAY_CLOSED'),
    ('017641', 'sp500', date(2027, 1, 4), 'CALENDAR_UNKNOWN'),
    ('999999', 'sp500', date(2027, 1, 4), 'CALENDAR_UNKNOWN'),
    ('999999', None, date(2026, 11, 2), 'CONFIRMATION_RULE_UNKNOWN'),
])
def test_unknown_or_invalid_application_does_not_invent_a_date(code, bucket, submitted, reason):
    from pam.accounts.dca_confirmation import expected_confirmation
    result = expected_confirmation('equity', code, bucket, submitted)
    assert result['status'] == 'NOT_EVALUATED'
    assert result['reason'] == reason
    assert result['expected_confirmation_date'] is None


def test_unknown_day_inside_the_waiting_window_prevents_partial_estimate():
    from pam.accounts.dca_confirmation import expected_confirmation
    result = expected_confirmation('equity', '017641', 'sp500', date(2026, 12, 31))
    assert result['expected_confirmation_date'] is None
    assert result['reason'] == 'CALENDAR_UNKNOWN'
