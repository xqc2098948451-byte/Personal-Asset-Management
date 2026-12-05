"""Optional exact forward scope for hourly official calendar monitoring."""
from hashlib import sha256
from pathlib import Path
from .fund_product_summary_scope import BASE_PROFILE,BASE_RC,MONTH,_config_bytes
from .source_seal import SourceSeal, collector_job, installed, profile_enabled

KEY='official-calendars-v1'
JOB_KEY='calendar-refresh'
_seal = SourceSeal(KEY, 'CALENDAR')
_value=None
_binding=None


def job_row():
    return collector_job(KEY, JOB_KEY, '2026-11-07T08:15:00+00:00',
                         {'sources': ['chinamoney', 'sse', 'sge', 'nyse', 'nasdaq', 'cifm']})


def expected_manifest():
    return dict(kind='PAMOfficialCalendarsV1',schema_version=1,profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,job=job_row(),timezone='Asia/Shanghai',
        minute=15,max_requests=32,max_bytes=2*1024*1024,host_interval_seconds=5,
        years='CURRENT_AND_NEXT',cache_seconds=30,dividend_calendar='cn_sse_fund_subscription',
        failure='KEEP_LAST_VERIFIED_WITH_EXPLICIT_UNKNOWN',original_jobs_unchanged=True)


def install_scope(value):
    global _value
    _value = installed(value, _value, expected_manifest(), 'CALENDAR_SCOPE_MANIFEST')


def enabled(profile=None):
    return profile_enabled(_value, profile)


def require_live_setting():
    _seal.require_live(_value, enabled(), error='CALENDAR_SCOPE_SETTING')


def require_setting(database):
    _seal.require_sql(database, _value, enabled(), error='CALENDAR_SCOPE_SETTING')


def load_from_config(config_root):
    import json
    global _binding
    path=Path(config_root)/(KEY+'.json')
    if not path.exists()and not path.is_symlink():
        if _value is not None or _binding is not None:raise ValueError('CALENDAR_CONFIG_REMOVED')
        return
    raw=_config_bytes(path);install_scope(json.loads(raw));_binding=(path,sha256(raw).hexdigest())


def recheck_config():
    if _binding is None or sha256(_config_bytes(_binding[0])).hexdigest()!=_binding[1]:
        raise ValueError('CALENDAR_SCOPE_FILE_CHANGED')
