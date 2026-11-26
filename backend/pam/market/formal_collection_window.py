"""Optionally admit just one already scheduled slot on a Beijing business day."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pam.api.formal_evidence import read_formal_evidence
from pam.core.values import require_utc


FILENAME = 'formal-market-single-round.json'
SUPPLEMENT_FILE = 'formal-market-supplement.json'
SUPPLEMENT_LANES = frozenset(('calendar', 'fund-metadata', 'dividend-metadata', 'gold-metadata',
                              'fund-returns', 'dividend-returns', 'gold-returns'))
PAUSED_REASON = 'FORMAL_SINGLE_ROUND_PAUSED'
SHANGHAI = ZoneInfo('Asia/Shanghai')


def _single_round_target(root):
    try:
        manifest = read_formal_evidence(root, FILENAME)
    except FileNotFoundError:
        return None
    try:
        target = require_utc(datetime.fromisoformat(manifest['slot']))
        if (set(manifest) != {'kind', 'slot'} or manifest['kind'] != 'PAMFormalMarketSingleRoundV1'
                or manifest['slot'] != target.isoformat() or target.minute not in (0, 30)
                or target.second or target.microsecond):
            raise ValueError()
        return target
    except (KeyError, TypeError, ValueError):
        raise ValueError('FORMAL_SINGLE_ROUND_INVALID') from None


def supplemental_slots(lane, day, *, root=None):
    if lane not in SUPPLEMENT_LANES:
        return ()
    if root is None:
        from django.conf import settings
        from pam.jobs.formal_collection_scope import formal_policy_active

        configured = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None)
        if not configured or not formal_policy_active():
            return ()
        root = Path(configured)
    try:
        manifest = read_formal_evidence(root, SUPPLEMENT_FILE)
    except FileNotFoundError:
        return ()

    try:
        planned_day = date.fromisoformat(manifest['date'])
        lanes = manifest['lanes']
        if (set(manifest) != {'kind', 'date', 'lanes'} or manifest['kind'] != 'PAMFormalMarketSupplementV1'
                or manifest['date'] != planned_day.isoformat() or type(lanes) is not dict
                or not lanes or not lanes.keys() <= SUPPLEMENT_LANES):
            raise ValueError()
        if day != planned_day:
            return ()
        target = _single_round_target(root)
        if target is None or planned_day != target.astimezone(SHANGHAI).date():
            return ()
        slots_by_lane = {}
        for key, times in lanes.items():
            if type(times) is not list or not 1 <= len(times) <= (3 if key == 'calendar' else 1):
                raise ValueError()
            slots = []
            for value in times:
                slot = require_utc(datetime.fromisoformat(value))
                local = slot.astimezone(SHANGHAI)
                if (value != slot.isoformat() or local.date() != planned_day or local.second or local.microsecond
                        or local.minute != (15 if key == 'calendar' else 0)
                        or key != 'calendar' and local.hour not in range(18, 23)
                        or key == 'fund-returns' and local.hour != 20):
                    raise ValueError()
                slots.append(slot)
            if slots != sorted(set(slots)):
                raise ValueError()
            slots_by_lane[key] = tuple(slots)
        return slots_by_lane.get(lane, ())
    except (KeyError, TypeError, ValueError):
        raise ValueError('FORMAL_SUPPLEMENT_INVALID') from None


def is_supplemental_slot(lane, slot):
    return slot in supplemental_slots(lane, require_utc(slot).astimezone(SHANGHAI).date())


def slot_allowed(root, slot, lane=None):
    require_utc(slot)
    if root is None:
        return True
    target = _single_round_target(root)
    if target is None:
        return True
    day = slot.astimezone(SHANGHAI).date()
    return (slot == target or day != target.astimezone(SHANGHAI).date()
            or slot in supplemental_slots(lane, day, root=root))
