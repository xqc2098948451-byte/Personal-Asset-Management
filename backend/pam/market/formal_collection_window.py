"""Optionally admit just one already scheduled slot on a Beijing business day."""

from datetime import datetime
from zoneinfo import ZoneInfo

from pam.api.formal_evidence import read_formal_evidence
from pam.core.values import require_utc


FILENAME = 'formal-market-single-round.json'
PAUSED_REASON = 'FORMAL_SINGLE_ROUND_PAUSED'
SHANGHAI = ZoneInfo('Asia/Shanghai')


def slot_allowed(root, slot):
    require_utc(slot)
    if root is None:
        return True
    try:
        manifest = read_formal_evidence(root, FILENAME)
    except FileNotFoundError:
        return True

    try:
        target = require_utc(datetime.fromisoformat(manifest['slot']))
        if (set(manifest) != {'kind', 'slot'} or manifest['kind'] != 'PAMFormalMarketSingleRoundV1'
                or manifest['slot'] != target.isoformat() or target.minute not in (0, 30)
                or target.second or target.microsecond):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise ValueError('FORMAL_SINGLE_ROUND_INVALID') from None
    return slot == target or slot.astimezone(SHANGHAI).date() != target.astimezone(SHANGHAI).date()
