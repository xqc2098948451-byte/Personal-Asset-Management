"""Optional sealed forward calendar/schedule policy; imports perform no I/O.

New deadlines attach only to slots on/after the frozen effective-from instant.
Earlier attempts and disabled runtimes retain their original policy.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from pam.core.values import require_utc
from pam.market.fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH, _config_bytes
from .collection_scope import encoded
from .collection_schedule import ANNOUNCEMENT_LANES

KEY='calendar-bound-collection-v2'
TRIAL_END=datetime(2026,11,29,16,8,51,590327,tzinfo=timezone.utc)
DECISION_NOT_BEFORE=datetime(2026,11,7,9,39,43,tzinfo=timezone.utc)
HEAVY_LANES=frozenset(('fund-portfolio','fund-fees','dividend-fees','fund-returns','dividend-returns'))
REFERENCE_LANES=frozenset(('SP500','NASDAQ100','SGE_AU9999','XAU_CFD'))
KNOWN_LANES=HEAVY_LANES|REFERENCE_LANES|ANNOUNCEMENT_LANES|frozenset(('fund-nav','fund-metadata',
    'dividend-nav','abc-bond','yield-curve','valuation','calendar','fx-rate',
    'gold-nav','gold-fees','gold-returns','gold-metadata','dividend-metadata'))
_value=None
_binding=None
_LIVE_POLICY=object()
_validation_policy=ContextVar('calendar_collection_validation_policy',default=_LIVE_POLICY)


def _current_policy():
    value=_validation_policy.get()
    return _value if value is _LIVE_POLICY else value


@contextmanager
def validation_policy(value):
    """Use explicit archive evidence, including legacy None, without live mutation."""
    if value is not None:
        try:
            if encoded(value)!=encoded(expected_manifest(value['effective_from_utc'])):
                raise ValueError()
        except (TypeError,KeyError,ValueError):
            raise ValueError('UNREVIEWED_CALENDAR_COLLECTION_POLICY')from None
    token=_validation_policy.set(deepcopy(value))
    try:yield
    finally:_validation_policy.reset(token)


def _instant(value):
    if type(value)is not str:raise ValueError('COLLECTION_POLICY_EFFECTIVE_FROM')
    try:at=datetime.fromisoformat(value)
    except ValueError:raise ValueError('COLLECTION_POLICY_EFFECTIVE_FROM')from None
    require_utc(at)
    if not DECISION_NOT_BEFORE<=at<TRIAL_END:raise ValueError('COLLECTION_POLICY_EFFECTIVE_FROM')
    return at


def expected_manifest(effective_from_utc):
    at=_instant(effective_from_utc)
    return dict(kind='PAMCalendarBoundCollectionV2',schema_version=2,
        profile_sha256=BASE_PROFILE,rc_manifest_sha256=BASE_RC,month_sha256=MONTH,
        effective_from_utc=at.isoformat(),heavy_lanes=sorted(HEAVY_LANES - {'fund-portfolio'}),
        heavy_seconds=3000,ordinary_seconds=900,reference_seconds=180,valuation_seconds=120,
        host_interval_seconds=5.1,fee_regular_hour=18,fee_frequency='MONTHLY_SUCCESS_MISSING_ONLY',
        nontrading='MONITOR_CHANGED_ONLY',unknown_calendar='MONITOR_EXPLICIT_UNKNOWN',
        parent_memory_mib=2560,parent_cpu_percent=160,collection_memory_mib=1280,
        collection_cpu_percent=120,guard_cpu_percent=20,pdf_parallelism=1,
        legacy_records='ORIGINAL_SLOT_POLICY',original_jobs_budgets_costs_and_month_preserved=True)


def install_policy(value):
    global _value
    try:
        expected=expected_manifest(value['effective_from_utc'])
        if encoded(value)!=encoded(expected)or _value is not None and encoded(_value)!=encoded(value):
            raise ValueError()
    except (TypeError,KeyError,ValueError):raise ValueError('UNREVIEWED_CALENDAR_COLLECTION_POLICY')from None
    _value=deepcopy(value)


def enabled(profile=None):
    return _current_policy() is not None and (profile is None or
        (profile.profile_sha256,profile.rc_manifest_sha256)==(BASE_PROFILE,BASE_RC))


def active_at(at):
    require_utc(at)
    value=_current_policy()
    return value is not None and at>=_instant(value['effective_from_utc'])


def applies_on(day):
    if type(day)is not date:raise ValueError('COLLECTION_POLICY_LOCAL_DATE')
    from zoneinfo import ZoneInfo
    value=_current_policy()
    return value is not None and day>=_instant(value['effective_from_utc']).astimezone(ZoneInfo('Asia/Shanghai')).date()


def window_seconds(lane,slot):
    require_utc(slot)
    if lane not in KNOWN_LANES:raise ValueError('COLLECTION_POLICY_LANE')
    if lane == 'fund-portfolio':return 1800
    if lane.startswith('gold-'):
        from pam.market import gold_scope
        return 3000 if lane in ('gold-fees','gold-returns') and gold_scope.active_at(slot) else 900
    if lane in REFERENCE_LANES:return 180
    if lane=='valuation':return 120
    return 3000 if lane in HEAVY_LANES and active_at(slot)else 900


def effective_deadline(lane,slot,end=None):
    require_utc(slot)
    if end is not None:require_utc(end)
    from .formal_collection_scope import formal_policy_active
    if _validation_policy.get() is _LIVE_POLICY and formal_policy_active():
        deadline = slot + timedelta(seconds=window_seconds(lane, slot))
        return min(deadline, end) if end is not None else deadline
    return min(slot+timedelta(seconds=window_seconds(lane,slot)),TRIAL_END,end or TRIAL_END)


def fund_fee_claim_deadline(slot):
    require_utc(slot)
    return slot + timedelta(minutes=15)


def domestic_state(day):
    if type(day)is not date:raise ValueError('COLLECTION_POLICY_LOCAL_DATE')
    from pam.market.trading_calendars import evaluate_calendar
    return evaluate_calendar('cn_fund_subscription',day).status


def full_collection_allowed(day,*,changed=False):
    if type(changed)is not bool:raise ValueError('COLLECTION_POLICY_CHANGED_SIGNAL')
    return changed or domestic_state(day)=='OPEN'


def require_live_setting():
    if not enabled():raise ValueError('COLLECTION_POLICY_DISABLED')
    from .models import SystemSetting
    row=SystemSetting.objects.filter(pk=KEY).values('version','value').first()
    if row is None or row['version']!=1 or encoded(row['value'])!=encoded(_value):
        raise ValueError('COLLECTION_POLICY_SETTING_MISMATCH')


def load_from_config(config_root):
    global _binding
    path=Path(config_root)/(KEY+'.json')
    if not path.exists()and not path.is_symlink():
        if _value is not None or _binding is not None:raise ValueError('COLLECTION_POLICY_REMOVED')
        return
    raw=_config_bytes(path);binding=(str(path.absolute()),sha256(raw).hexdigest())
    if _binding is not None and binding!=_binding:raise ValueError('COLLECTION_POLICY_CHANGED')
    from pam.config.trial_profile import strict_json
    install_policy(strict_json(raw));_binding=binding


def recheck_config():
    if _binding is not None:load_from_config(Path(_binding[0]).parent)


def require_setting(database):
    import json
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(KEY,)).fetchone()
    if not enabled()or row is None or row[0]!=1 or encoded(json.loads(row[1]))!=encoded(_value):
        raise ValueError('COLLECTION_POLICY_SETTING_MISMATCH')
