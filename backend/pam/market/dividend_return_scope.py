"""Optional forward report lane for official dividend fund benchmark returns."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from pam.jobs.collection_scope import encoded
from .fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH, _config_bytes
from .dividend_live_nav import catalog

KEY = 'dividend-report-deviation-v1'
JOB_KEY = 'dividend-return-refresh'
_value = None
_binding = None


def job_row():
    return dict(id=str(uuid5(NAMESPACE_URL, KEY + BASE_PROFILE)), job_key=JOB_KEY,
                handler_key=JOB_KEY, enabled=True, config_version=1,
                config={'parents': sorted(catalog()['parents'])},
                version_bindings={KEY: 1, 'trial-runtime': 1},
                start_at='2026-11-08T10:00:00+00:00', interval_seconds=3600,
                missed_policy='LATEST', misfire_grace_seconds=900, max_attempts=1)


def expected_manifest():
    return dict(kind='PAMDividendReportDeviationV1', schema_version=1,
                profile_sha256=BASE_PROFILE, rc_manifest_sha256=BASE_RC,
                month_sha256=MONTH, scope_sha256=catalog()['scope_sha256'],
                job=job_row(), timezone='Asia/Shanghai', local_hours=[18,19,20,21,22],
                report_check_dates='SAME_AS_FUND_RETURN', quarterly_window=[20, 31],
                annual_window=['03-25', '04-05'], weekly_day=6,
                parents_count=67, max_requests_per_slot=237,
                benchmark='DUAL_DOMESTIC_CNY_TOTAL_RETURN',
                benchmark_host='www.csindex.com.cn', host_interval_seconds=5.1,
                deviation='OFFICIAL_NAV_RETURN_MINUS_SAME_PERIOD_CNY_TR_PP',
                retry='NEXT_DUE_SLOT', original_jobs_unchanged=True)


def install_scope(value):
    global _value
    if encoded(value) != encoded(expected_manifest()) or _value is not None and encoded(_value) != encoded(value):
        raise ValueError('DIVIDEND_RETURN_UNREVIEWED_SCOPE')
    _value = deepcopy(value)


def enabled(profile=None):
    return _value is not None and (profile is None or
        (profile.profile_sha256, profile.rc_manifest_sha256) == (BASE_PROFILE, BASE_RC))


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row = SystemSetting.objects.filter(pk=KEY).values('version', 'value').first()
    if not enabled() or row is None or row['version'] != 1 or encoded(row['value']) != encoded(_value):
        raise ValueError('DIVIDEND_RETURN_SETTING_MISMATCH')


def load_from_config(config_root):
    global _binding
    path = Path(config_root) / (KEY + '.json')
    if not path.exists() and not path.is_symlink():
        if _value is not None or _binding is not None:
            raise ValueError('DIVIDEND_RETURN_CONFIG_REMOVED')
        return
    raw = _config_bytes(path)
    binding = (str(path.absolute()), sha256(raw).hexdigest())
    if _binding is not None and binding != _binding:
        raise ValueError('DIVIDEND_RETURN_CONFIG_CHANGED')
    from pam.config.trial_profile import strict_json
    install_scope(strict_json(raw))
    _binding = binding


def recheck_config():
    if _binding is not None:
        load_from_config(Path(_binding[0]).parent)


def require_setting(database):
    import json
    row = database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?', (KEY,)).fetchone()
    if not enabled() or row is None or row[0] != 1 or encoded(json.loads(row[1])) != encoded(_value):
        raise ValueError('DIVIDEND_RETURN_SETTING_MISMATCH')
