"""Resolve market source identities and calendar coverage."""
from datetime import time, timedelta

from pam.core.clock import SHANGHAI
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK, QUOTE_SOURCE_VERSION


def quote_source(entity):
    profile = BANK_PROFILES[entity.get('bank_code', DEFAULT_BOND_BANK)]
    return profile.source_id, QUOTE_SOURCE_VERSION


def expense_fx_source():
    from pam.market.fx_rates import KEY, PAIR, SOURCE
    return SOURCE.identifier, SOURCE.version, KEY, PAIR


def closing_reference_current(business_date, valuation_at):
    from pam.market.trading_calendars import evaluate_calendar,get_calendar
    from pam.core.values import require_utc
    require_utc(valuation_at)
    local = valuation_at.astimezone(SHANGHAI)
    calendar = get_calendar('cn_interbank_bond')
    if business_date is None or calendar is None or not calendar.coverage_start <= business_date <= local.date() <= calendar.coverage_end:
        return False
    if any(evaluate_calendar(calendar,business_date+timedelta(days=offset)).status=='UNKNOWN'
            for offset in range((local.date()-business_date).days+1)):
        return False
    expected = max((day for day in calendar.trading_dates if day < local.date()
        or day == local.date() and local.time() >= time(17,15)), default=None)
    return business_date == expected
