"""Explicit forward cadence amendment; original daily scope remains historical."""
import json
from dataclasses import asdict
from .fund_live_scope import BASE_PROFILE, BASE_RC, MONTH
from .intraday_reference_contracts import VERSION, feed_catalog, source_spec

SETTING_KEY = 'intraday-market-references-v1'
_sealed = None


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def expected_manifest():
    return dict(kind='PAMIntradayReferencesV1',version=VERSION,profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,feeds=feed_catalog(),
        sources=[asdict(source_spec(r['key'])) for r in feed_catalog()],display_only=True,
        interval_seconds=1800,per_feed_per_utc_bucket=1,host_interval_seconds=5,
        timeout_seconds=30,worker_seconds=180,catch_up=False,existing_daily_http='SUPERSEDED_NOT_RETRIED',
        unit='pam-intraday-reference.service',timer='pam-intraday-reference.timer',new_job_definitions=0)


def install_scope(value):
    global _sealed
    body=encoded(value)
    if body != encoded(expected_manifest()) or _sealed is not None and _sealed != body:
        raise ValueError('UNREVIEWED_INTRADAY_SCOPE')
    _sealed=body


def enabled():
    return _sealed is not None


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row=SystemSetting.objects.filter(pk=SETTING_KEY).values('version','value').first()
    if _sealed is None or row is None or row['version']!=1 or encoded(row['value'])!=_sealed:
        raise ValueError('INTRADAY_SCOPE_MISMATCH')


def require_setting(database):
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(SETTING_KEY,)).fetchone()
    if _sealed is None or row is None or row[0]!=1 or encoded(json.loads(row[1]))!=_sealed:
        raise ValueError('INTRADAY_SCOPE_MISMATCH')
