"""Optional forward activation for the dated, exact OTC dividend NAV scope."""
from datetime import datetime

from .fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH
from .dividend_live_nav import catalog, new_codes

from .source_seal import SourceSeal, installed, profile_enabled, recheck_seal, collector_job

KEY = 'dividend-otc-nav-v1'
JOB_KEY = 'dividend-nav-refresh'
_seal = SourceSeal(KEY, 'DIVIDEND_NAV')
_value = None
_binding = None


def job_row():
    return collector_job(KEY, JOB_KEY, '2026-11-08T10:00:00+00:00', {'parents': sorted(catalog()['parents'])})


def expected_manifest():
    return dict(kind='PAMDividendOTCNavV1', schema_version=1,
                profile_sha256=BASE_PROFILE, rc_manifest_sha256=BASE_RC,
                month_sha256=MONTH, scope_sha256=catalog()['scope_sha256'],
                share_codes=list(new_codes()), job=job_row(), timezone='Asia/Shanghai',
                local_hours=[18, 19, 20, 21, 22],
                parent_shards=1, max_parents_per_slot=67,
                metadata='SAME_DETAIL_RESPONSE_NO_EXTRA_WIRE',
                retry='NEXT_PLANNED_HOURLY_SLOT', original_jobs_unchanged=True)


def install_scope(value):
    global _value
    _value = installed(value, _value, expected_manifest(), 'DIVIDEND_NAV_UNREVIEWED_SCOPE')


def enabled(profile=None):
    return profile_enabled(_value, profile)


def require_live_setting():
    _seal.require_live(_value, enabled())


def load_from_config(config_root):
    global _binding
    _binding = _seal.load(config_root, _value, _binding, install_scope)


def recheck_config():
    recheck_seal(_binding, load_from_config)


def require_setting(database):
    _seal.require_sql(database, _value, enabled())


def slot_parents(slot, *, lane='dividend-nav'):
    from zoneinfo import ZoneInfo
    from pam.jobs.collection_schedule import staggered_lane_slot

    if not isinstance(slot, datetime) or slot.tzinfo is None:
        raise ValueError('DIVIDEND_NAV_SLOT')
    local = slot.astimezone(ZoneInfo('Asia/Shanghai'))
    if (not staggered_lane_slot(lane, slot) and
            (local.hour not in (18, 19, 20, 21, 22) or any((local.minute, local.second, local.microsecond)))):
        raise ValueError('DIVIDEND_NAV_SLOT')
    parents = sorted(catalog()['parents'])
    return tuple(parents)
