"""Default-off Owner-authorized fee-reference extension of SOURCE02."""
from .daily_reference_scope import encoded
from .fund_live_scope import BASE_PROFILE, BASE_RC, MONTH
from .fund_fee_contracts import VERSION, HOST, fee_codes
import json

SETTING_KEY='fund-fee-references-v1'
_sealed=None


def expected_manifest():
    return dict(kind='PAMFundFeeReferencesV1',version=VERSION,profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,codes=list(fee_codes()),host=HOST,
        max_requests_per_code_day=2,retry_seconds=3600,host_interval_seconds=5,
        timeout_seconds=30,max_bytes=2097152,batch_limit=12,existing_job='fund-universe-refresh',
        window='08:00-19:00 Asia/Shanghai',display_only=True,initial='ONCE_PER_CODE_SAME_DAILY_CAP')


def install_scope(value):
    global _sealed
    body=encoded(value)
    if body != encoded(expected_manifest()) or _sealed is not None and body != _sealed:
        raise ValueError('UNREVIEWED_FUND_FEE_SCOPE')
    _sealed=body


def enabled(profile=None):
    return _sealed is not None and (profile is None or
        (getattr(profile,'profile_sha256',None),getattr(profile,'rc_manifest_sha256',None)) == (BASE_PROFILE,BASE_RC))


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row=SystemSetting.objects.filter(pk=SETTING_KEY).values('version','value').first()
    if _sealed is None or row is None or row['version'] != 1 or encoded(row['value']) != _sealed:
        raise ValueError('FUND_FEE_SETTING_MISMATCH')


def require_setting(database):
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(SETTING_KEY,)).fetchone()
    if _sealed is None or row is None or row[0]!=1 or encoded(json.loads(row[1]))!=_sealed:
        raise ValueError('FUND_FEE_SETTING_MISMATCH')
