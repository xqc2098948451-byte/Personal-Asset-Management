"""Optional sealed gold extension; legacy runtime stays disabled."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo
from uuid import NAMESPACE_URL, uuid5
from contextlib import contextmanager
from contextvars import ContextVar
from pam.core.values import require_utc

from pam.jobs.collection_scope import encoded
from .fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH, _config_bytes
from .gold_catalog import catalog
from .gold_nav import new_codes

KEY = 'gold-otc-v1'
JOB_KEYS = ('gold-nav-refresh', 'gold-fee-refresh', 'gold-return-refresh')
_value = None
_binding = None
_LIVE=object()
_archive=ContextVar('gold_archive_scope',default=_LIVE)


def _current():
    value=_archive.get()
    return _value if value is _LIVE else value


@contextmanager
def validation_scope(value):
    if value is not None and encoded(value)!=encoded(expected_manifest(value.get('effective_from_utc'))):
        raise ValueError('GOLD_ARCHIVE_SCOPE')
    token=_archive.set(deepcopy(value))
    try:yield
    finally:_archive.reset(token)


def job_rows(effective_from_utc=None):
    start = effective_from_utc or (_value or {}).get('effective_from_utc', '2026-11-07T00:00:00+00:00')
    from pam.jobs.calendar_collection_policy import TRIAL_END
    at = datetime.fromisoformat(start)
    require_utc(at)
    if not datetime.fromisoformat('2026-11-07T00:00:00+00:00') <= at < TRIAL_END:
        raise ValueError('GOLD_EFFECTIVE_FROM')
    return [dict(id=str(uuid5(NAMESPACE_URL, KEY + key + BASE_PROFILE)), job_key=key,
        handler_key=key, enabled=True, config_version=1, config={},
        version_bindings={KEY: 1, 'trial-runtime': 1}, start_at=at.isoformat(),
        interval_seconds=3600, missed_policy='LATEST', misfire_grace_seconds=900,
        max_attempts=1) for key in JOB_KEYS]


def active_at(at):
    require_utc(at)
    return enabled() and at >= datetime.fromisoformat(_current()['effective_from_utc'])


def expected_manifest(effective_from_utc='2026-11-07T00:00:00+00:00'):
    rows = job_rows(effective_from_utc)
    return dict(kind='PAMGoldOTCV1', schema_version=1, profile_sha256=BASE_PROFILE,
        effective_from_utc=rows[0]['start_at'], jobs=rows,
        rc_manifest_sha256=BASE_RC, month_sha256=MONTH, scope_sha256=catalog()['scope_sha256'],
        parent_codes=sorted(catalog()['parents']), share_codes=sorted(catalog()['shares']),
        new_nav_codes=list(new_codes()), overlap_nav_codes=['000307'],
        source_host='eid.csrc.gov.cn', paths=['/fund/disclose/fund_detail.do',
            '/fund/disclose/getPublicFundJZInfoMore.do', '/fund/disclose/advanced_search_report.do',
            '/fund/disclose/instance_show_pdf_id.do'],
        benchmark_host='www.sge.com.cn', benchmark_path='/sjzx/quotation_daily_new',
        timezone='Asia/Shanghai', local_hours=[18, 19, 20, 21, 22], report_hour=20,
        ordinary_seconds=900, heavy_seconds=3000, last_local_deadline='22:50',
        min_host_interval_seconds=5.1, http_timeout_seconds=30, max_concurrent_pdf=1,
        max_requests_per_slot=133, max_benchmark_requests_per_slot=4,
        max_endpoint_lookback_days=14, fee_daily_attempt_limit=1,
        original_jobs_unchanged=True)


def install_scope(value):
    global _value
    if encoded(value) != encoded(expected_manifest(value.get('effective_from_utc'))) or _value is not None and encoded(value) != encoded(_value):
        raise ValueError('GOLD_UNREVIEWED_SCOPE')
    _value = deepcopy(value)


def enabled(profile=None):
    return _current() is not None and (profile is None or
        (profile.profile_sha256, profile.rc_manifest_sha256) == (BASE_PROFILE, BASE_RC))


def load_from_config(config_root):
    global _binding
    path = Path(config_root) / (KEY + '.json')
    if not path.exists() and not path.is_symlink():
        if _value is not None or _binding is not None:
            raise ValueError('GOLD_CONFIG_REMOVED')
        return
    raw = _config_bytes(path)
    binding = (str(path.absolute()), sha256(raw).hexdigest())
    if _binding is not None and binding != _binding:
        raise ValueError('GOLD_CONFIG_CHANGED')
    from pam.config.trial_profile import strict_json
    install_scope(strict_json(raw))
    _binding = binding


def recheck_config():
    if _binding is not None:
        load_from_config(Path(_binding[0]).parent)


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row = SystemSetting.objects.filter(pk=KEY).values('version', 'value').first()
    if not enabled() or row is None or row['version'] != 1 or encoded(row['value']) != encoded(_value):
        raise ValueError('GOLD_SETTING_MISMATCH')


def require_setting(database):
    import json
    row = database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?', (KEY,)).fetchone()
    if not enabled() or row is None or row[0] != 1 or encoded(json.loads(row[1])) != encoded(_value):
        raise ValueError('GOLD_SETTING_MISMATCH')


def slot_parents(slot, *, lane='gold-nav'):
    from pam.jobs.collection_schedule import staggered_lane_slot

    if not isinstance(slot, datetime) or slot.tzinfo is None:
        raise ValueError('GOLD_SLOT')
    local = slot.astimezone(ZoneInfo('Asia/Shanghai'))
    if (not staggered_lane_slot(lane, slot) and
            (local.hour not in (18, 19, 20, 21, 22) or any((local.minute, local.second, local.microsecond)))):
        raise ValueError('GOLD_SLOT')
    return tuple(sorted(catalog()['parents']))
