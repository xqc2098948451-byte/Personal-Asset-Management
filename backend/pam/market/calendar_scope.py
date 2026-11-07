"""Optional exact forward scope for hourly official calendar monitoring."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL,uuid5
from pam.jobs.collection_scope import encoded
from .fund_product_summary_scope import BASE_PROFILE,BASE_RC,MONTH,_config_bytes

KEY='official-calendars-v1'
JOB_KEY='calendar-refresh'
_value=None
_binding=None


def job_row():
    return dict(id=str(uuid5(NAMESPACE_URL,KEY+BASE_PROFILE)),job_key=JOB_KEY,handler_key=JOB_KEY,
        enabled=True,config_version=1,config={'sources':['chinamoney','sse','sge','nyse','nasdaq','cifm']},
        version_bindings={KEY:1,'trial-runtime':1},start_at='2026-11-07T08:15:00+00:00',
        interval_seconds=3600,missed_policy='LATEST',misfire_grace_seconds=900,max_attempts=1)


def expected_manifest():
    return dict(kind='PAMOfficialCalendarsV1',schema_version=1,profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,job=job_row(),timezone='Asia/Shanghai',
        minute=15,max_requests=32,max_bytes=2*1024*1024,host_interval_seconds=5,
        years='CURRENT_AND_NEXT',cache_seconds=30,dividend_calendar='cn_sse_fund_subscription',
        failure='KEEP_LAST_VERIFIED_WITH_EXPLICIT_UNKNOWN',original_jobs_unchanged=True)


def install_scope(value):
    global _value
    if encoded(value)!=encoded(expected_manifest())or _value is not None and encoded(_value)!=encoded(value):
        raise ValueError('CALENDAR_SCOPE_MANIFEST')
    _value=deepcopy(value)


def enabled(profile=None):
    return _value is not None and(profile is None or
        (profile.profile_sha256,profile.rc_manifest_sha256)==(BASE_PROFILE,BASE_RC))


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row=SystemSetting.objects.filter(key=KEY).first()
    if not enabled()or row is None or row.version!=1 or encoded(row.value)!=encoded(_value):
        raise ValueError('CALENDAR_SCOPE_SETTING')


def require_setting(database):
    import json
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(KEY,)).fetchone()
    if not enabled()or row is None or row[0]!=1 or encoded(json.loads(row[1]))!=encoded(_value):
        raise ValueError('CALENDAR_SCOPE_SETTING')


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
