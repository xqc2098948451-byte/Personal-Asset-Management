"""User-observed share-confirmation delays, distinct from real execution evidence."""
from datetime import date, timedelta

from pam.market.trading_calendars import evaluate_dca_subscription

RULE_VERSION = 'USER-DCA-CONFIRM-20261105-v1'


def waiting_open_days(module, fund_code, bucket):
    if module == 'gold' or module == 'equity' and (bucket == 'china_low_vol_dividend' or fund_code == '021707'):
        return 1
    elif module == 'equity' and (bucket in ('sp500', 'nasdaq100') or fund_code in ('017641', '019172')):
        return 2
    return None


def expected_confirmation(module, fund_code, bucket, application_date):
    if type(application_date) is not date:
        raise ValueError('An explicit accepted application business date is required.')
    waiting = waiting_open_days(module, fund_code, bucket)
    result = dict(status='NOT_EVALUATED', reason=None, application_date=application_date.isoformat(),
        expected_confirmation_date=None, waiting_open_days=waiting, rule_version=RULE_VERSION,
        rule_status='USER_RULE_UNVERIFIED', calendar_id=None, calendar_version=None)
    if waiting is None:
        return {**result, 'reason': 'CONFIRMATION_RULE_UNKNOWN'}
    decision = evaluate_dca_subscription(module, fund_code, bucket, application_date)
    result.update(calendar_id=decision.calendar_id, calendar_version=decision.calendar_version)
    if decision.status != 'OPEN':
        return {**result, 'reason': 'APPLICATION_DAY_CLOSED' if decision.status == 'CLOSED' else 'CALENDAR_UNKNOWN'}
    day, counted = application_date, 0
    # A bounded forecast may never bridge missing calendar coverage or rules.
    for _ in range(366):
        if day == date.max:
            return {**result, 'reason': 'DATE_RANGE_EXCEEDED'}
        day += timedelta(days=1)
        decision = evaluate_dca_subscription(module, fund_code, bucket, day)
        if (decision.status == 'UNKNOWN' or decision.calendar_id != result['calendar_id']
                or decision.calendar_version != result['calendar_version']):
            return {**result, 'reason': 'CALENDAR_UNKNOWN'}
        if decision.status == 'OPEN':
            counted += 1
        if counted == waiting:
            return {**result, 'status': 'ESTIMATED', 'expected_confirmation_date': day.isoformat()}
    return {**result, 'reason': 'FORECAST_WINDOW_EXCEEDED'}
