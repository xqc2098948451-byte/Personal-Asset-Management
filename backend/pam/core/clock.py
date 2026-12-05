"""Business dates derived from explicit, aware UTC instants."""

from zoneinfo import ZoneInfo

from .values import require_utc, utc_now

SHANGHAI = ZoneInfo('Asia/Shanghai')


def business_date(instant=None):
    return require_utc(utc_now() if instant is None else instant).astimezone(SHANGHAI).date()
