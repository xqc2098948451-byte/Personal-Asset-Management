"""Explicit forward daily scope; historical trial manifests remain immutable."""
import json
import os
import stat
from datetime import datetime, time, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from .daily_reference_scope import encoded
from .fund_live_scope import BASE_PROFILE, BASE_RC, MONTH
from .fund_fee_contracts import fee_codes
HOST='eid.csrc.gov.cn'
SHANGHAI=ZoneInfo('Asia/Shanghai')

SETTING_KEY='fund-product-summaries-v1'
JOB_KEY='fund-product-summary-refresh'
_sealed=None
_config_binding=None


def _config_bytes(path):
    from pam.config.trial_profile import APPROVED_UID
    if any(part.is_symlink() for part in (path,*path.parents)):
        raise ValueError('PRODUCT_SUMMARY_CONFIG_SYMLINK')
    try:
        descriptor=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
        with os.fdopen(descriptor,'rb') as stream:
            before=os.fstat(stream.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_size>16384 or
                    os.name=='posix' and (before.st_uid!=APPROVED_UID or stat.S_IMODE(before.st_mode)!=0o600)):
                raise ValueError('PRODUCT_SUMMARY_CONFIG_PRIVATE_REGULAR_BOUND')
            raw=stream.read(16385)
            after=os.fstat(stream.fileno());target=path.lstat()
    except OSError as exc:raise ValueError('PRODUCT_SUMMARY_CONFIG_UNAVAILABLE') from exc
    if (len(raw)>16384 or len(raw)!=before.st_size or not stat.S_ISREG(target.st_mode)
            or (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)
            or (after.st_dev,after.st_ino)!=(target.st_dev,target.st_ino)
            or any(part.is_symlink() for part in (path,*path.parents))):
        raise ValueError('PRODUCT_SUMMARY_CONFIG_CHANGED_DURING_READ')
    return raw


def load_from_config(config_root,*,profile=None):
    """Read the one independent private file after the profile root is verified."""
    global _config_binding
    from pam.config.trial_profile import strict_json
    path=Path(config_root)/(SETTING_KEY+'.json')
    if not path.exists() and not path.is_symlink():
        if _sealed is not None or _config_binding is not None:
            raise ValueError('PRODUCT_SUMMARY_CONFIG_REMOVED')
        return
    if profile is not None and (profile.profile_sha256,profile.rc_manifest_sha256)!=(BASE_PROFILE,BASE_RC):
        raise ValueError('PRODUCT_SUMMARY_CONFIG_PROFILE_BINDING')
    raw=_config_bytes(path)
    binding=(str(path.absolute()),sha256(raw).hexdigest())
    if _config_binding is not None and _config_binding!=binding:
        raise ValueError('PRODUCT_SUMMARY_CONFIG_CHANGED')
    install_scope(strict_json(raw))
    _config_binding=binding


def recheck_config():
    # Only the file loader establishes this binding. Manual isolated test
    # scopes retain their existing interface and never imply a disk config.
    if _config_binding is not None:load_from_config(Path(_config_binding[0]).parent)


def expected_manifest():
    return dict(kind='PAMFundProductSummariesV1',schema_version=1,profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,codes=list(fee_codes()),host=HOST,
        report_type='FA010080',max_attempts_per_code_day=1,host_interval_seconds=5.1,
        max_catalog_pages_per_code=20,max_documents_per_code=16,timeout_seconds=30,
        job=JOB_KEY,interval_seconds=86400,local_hour=10,timezone='Asia/Shanghai',
        max_callback_seconds=7200,document_cache='IMMUTABLE_EID_INSTANCE_ID',
        original_profile_unchanged=True)


def install_scope(value):
    global _sealed
    body=encoded(value)
    if body != encoded(expected_manifest()) or _sealed is not None and _sealed != body:
        raise ValueError('UNREVIEWED_PRODUCT_SUMMARY_SCOPE')
    _sealed=body


def enabled(profile=None):
    return _sealed is not None and (profile is None or
        (getattr(profile,'profile_sha256',None),getattr(profile,'rc_manifest_sha256',None))==(BASE_PROFILE,BASE_RC))


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row=SystemSetting.objects.filter(pk=SETTING_KEY).values('version','value').first()
    if _sealed is None or row is None or row['version'] != 1 or encoded(row['value']) != _sealed:
        raise ValueError('PRODUCT_SUMMARY_SETTING_MISMATCH')


def require_setting(database):
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(SETTING_KEY,)).fetchone()
    if _sealed is None or row is None or row[0] != 1 or encoded(json.loads(row[1])) != _sealed:
        raise ValueError('PRODUCT_SUMMARY_SETTING_MISMATCH')


def job_fields():
    return dict(handler_key=JOB_KEY,enabled=True,config_version=1,
        config={'codes':list(fee_codes())},version_bindings={SETTING_KEY:1},
        interval_seconds=86400,missed_policy='LATEST',misfire_grace_seconds=7200,max_attempts=1)


def next_start(at):
    require_utc(at)
    local=at.astimezone(SHANGHAI)
    start=datetime.combine(local.date(),time(10),tzinfo=SHANGHAI)
    if start < local: start += timedelta(days=1)
    return start.astimezone(timezone.utc)


def effective_jobs(profile):
    jobs=list(profile.jobs)
    if enabled(profile):
        fields=job_fields()
        jobs.append(dict(key=JOB_KEY,handler=JOB_KEY,required_for_trial=False,
            **{key:fields[key] for key in ('config_version','config','version_bindings','interval_seconds','max_attempts')}))
    return jobs


def validate_job(row):
    if row is None:raise ValueError('PRODUCT_SUMMARY_JOB_MISMATCH')
    validate_job_values({**{key:getattr(row,key) for key in job_fields()},'start_at':row.start_at})
    require_live_setting()


def validate_job_values(value):
    """Pure standard-library equivalent for sealed-profile preflight."""
    start=value['start_at']
    if type(start) is str:start=datetime.fromisoformat(start)
    require_utc(start)
    if any(value.get(key) != expected for key,expected in job_fields().items()) or start.astimezone(SHANGHAI).time() != time(10):
        raise ValueError('PRODUCT_SUMMARY_JOB_MISMATCH')
