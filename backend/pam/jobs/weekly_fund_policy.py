"""Forward-only schedule and scope for the reviewed worktree candidate."""
from copy import deepcopy
from datetime import datetime, time, timezone
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from pam.core.values import require_utc
from pam.market.fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH, SHANGHAI, _config_bytes
from .collection_scope import TRIAL_END, encoded

KEY = 'fund-collection-weekly-v1'
HOURS = {'fund-metadata': 19, 'dividend-metadata': 21, 'gold-metadata': 22}
EXTRA = {'dividend-metadata-refresh': 'dividend-nav-refresh', 'gold-metadata-refresh': 'gold-nav-refresh'}
CALENDAR_SOURCES = ('chinamoney', 'sse', 'sge', 'nyse', 'nasdaq')
BOUND = {'purchase-constraint-refresh', 'fund-universe-refresh', 'fund-nav-refresh', 'dividend-nav-refresh', 'gold-nav-refresh', 'calendar-refresh'}
_value = None
_binding = None
_stop = None
STOP_KEY = 'fund-collection-weekly-stop-v1'
WEEKEND_EFFECTIVE_FROM = datetime(2026, 11, 27, 16, tzinfo=timezone.utc)
STAGGERED_EFFECTIVE_FROM = datetime(2026, 11, 26, 22, tzinfo=timezone.utc)
WEEKEND_MATERIAL_HOURS = {
    'fund-metadata': (19, 19),
    'dividend-metadata': (20, 21),
    'gold-metadata': (22, 22),
}
FEE_LANES = frozenset(('fund-fees', 'dividend-fees', 'gold-fees'))
WEEKEND_CHANGED_LANES = frozenset(WEEKEND_MATERIAL_HOURS) | FEE_LANES | {'dividend-returns'}
SATURDAY_MATERIAL_HOURS = {'fund-metadata': 9, 'dividend-metadata': 11, 'gold-metadata': 15}
STAGGERED_WEEKEND_FEE_HOURS = {
    'fund-fees': (18, 18),
    'dividend-fees': (14, 15),
    'gold-fees': (16, 15),
}


def expected_manifest(start):
    at = datetime.fromisoformat(start)
    require_utc(at)
    if not datetime(2026, 11, 18, 16, tzinfo=timezone.utc) <= at < TRIAL_END:
        raise ValueError('WEEKLY_FUND_EFFECTIVE_FROM')
    return dict(kind='PAMFundCollectionWeeklyV1', schema_version=1, profile_sha256=BASE_PROFILE,
                rc_manifest_sha256=BASE_RC, month_sha256=MONTH, effective_from_utc=at.isoformat(),
                hours=HOURS.copy(), calendar='cn_fund_subscription', calendar_sources=list(CALENDAR_SOURCES),
                week='MONDAY_ASIA_SHANGHAI', nav='AUTHORIZED_ACTIVE_EXACT_SHARE',
                announcements='DAILY_18_TO_22', fees='EXISTING_MONTHLY')


def enabled():
    return _value is not None


def active_at(slot):
    return enabled() and slot >= datetime.fromisoformat(_value['effective_from_utc'])


def weekend_active_at(slot):
    from .formal_collection_scope import formal_policy_active
    return WEEKEND_EFFECTIVE_FROM <= slot and (slot < TRIAL_END or formal_policy_active()) and active_at(slot)


def staggered_active_at(slot):
    from .formal_collection_scope import formal_policy_active
    return (slot >= STAGGERED_EFFECTIVE_FROM and (slot < TRIAL_END or formal_policy_active())
            and active_at(slot))


def staggered_fee_times(lane, day):
    if day.weekday() < 5 or lane not in STAGGERED_WEEKEND_FEE_HOURS:
        return ()
    return (time(STAGGERED_WEEKEND_FEE_HOURS[lane][day.weekday() - 5]),)


def staggered_fee_slot(lane, slot):
    """Recognize the forward fee grid independently of live configuration for archives."""
    local = slot.astimezone(SHANGHAI)
    return slot >= STAGGERED_EFFECTIVE_FROM and local.time() in staggered_fee_times(lane, local.date())


def weekend_fee_hours(day):
    if day.weekday() == 5:
        return (18, 19, 20, 21, 22)
    if day.weekday() == 6:
        return (18, 19, 21, 22)
    return ()


def weekend_fee_slot(slot, lane='fund-fees'):
    if staggered_active_at(slot):
        return staggered_fee_slot(lane, slot)
    local = slot.astimezone(SHANGHAI)
    return local.hour in weekend_fee_hours(local.date()) and not any(
        (local.minute, local.second, local.microsecond))


def week_bounds(slot):
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    local = slot.astimezone(ZoneInfo('Asia/Shanghai'))
    start = (local-timedelta(days=local.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
    return start, start+timedelta(days=7)


def suspended():
    return _stop is not None


def stop_manifest(manifest):
    return dict(kind='PAMFundCollectionWeeklyStopV1', policy_sha256=sha256(encoded(manifest)).hexdigest(),
                disabled_jobs=sorted(BOUND | EXTRA.keys()))


def forward_rows(rows,manifest,*,suspended=False):
    result = deepcopy(rows)
    previous = {row['job_key']: row for row in rows}
    for row in result:
        if row['job_key'] in BOUND:
            row['config_version'] += 1
            row['version_bindings'][KEY] = 1
        if row['job_key'] == 'calendar-refresh':
            row['config']['sources'] = list(CALENDAR_SOURCES)
    for key, parent in EXTRA.items():
        if parent in previous:
            original = previous[parent]
            result.append(dict(original, id=str(uuid5(NAMESPACE_URL, KEY+key+BASE_PROFILE)),
                               job_key=key, handler_key=key, config_version=1,
                               version_bindings={**original['version_bindings'], KEY:1},
                               start_at=manifest['effective_from_utc']))
    if suspended:
        for row in result:
            if row['job_key'] in BOUND | EXTRA.keys():
                row['enabled'] = False
                row['config_version'] += 1
                row['version_bindings'][STOP_KEY] = 1
    return sorted(result,key=lambda row:row['job_key'])


def load_from_config(config_root):
    global _value, _binding, _stop
    path = Path(config_root) / (KEY+'.json')
    if not path.exists() and not path.is_symlink():
        if enabled():
            raise ValueError('WEEKLY_FUND_CONFIG_REMOVED')
        return
    from pam.config.trial_profile import strict_json
    raw = _config_bytes(path)
    value = strict_json(raw)
    binding = (str(path.absolute()), sha256(raw).hexdigest())
    if (encoded(value) != encoded(expected_manifest(value['effective_from_utc']))
            or _binding is not None and binding != _binding):
        raise ValueError('WEEKLY_FUND_CONFIG_MISMATCH')
    _value, _binding = value, binding
    marker = Path(config_root)/(STOP_KEY+'.json')
    if marker.exists() or marker.is_symlink():
        stop = strict_json(_config_bytes(marker))
        if stop != stop_manifest(value):
            raise ValueError('WEEKLY_FUND_STOP_MISMATCH')
        _stop = stop
    elif _stop is not None:
        raise ValueError('WEEKLY_FUND_STOP_REMOVED')


def require_setting(database=None):
    if not enabled():
        return
    expected = {KEY:_value}
    if suspended():
        expected[STOP_KEY] = _stop
    for key,value in expected.items():
        if database is None:
            from .models import SystemSetting
            row = SystemSetting.objects.filter(pk=key).values_list('version','value').first()
        else:
            import json
            row = database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(key,)).fetchone()
            if row:
                row = (row[0],json.loads(row[1]))
        if not row or row[0] != 1 or encoded(row[1]) != encoded(value):
            raise ValueError('WEEKLY_FUND_SETTING_MISMATCH')
