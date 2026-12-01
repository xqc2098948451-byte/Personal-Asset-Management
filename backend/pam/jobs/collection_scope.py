"""Explicit forward scope, immutable definition lineage and private-file binding."""
from copy import deepcopy
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
from uuid import NAMESPACE_URL,uuid5

from pam.market.fund_product_summary_scope import BASE_PROFILE,BASE_RC,MONTH,SHANGHAI,_config_bytes
from .collection_schedule import ANNOUNCEMENT_GROUP_JOBS, FX_JOB, JOB_LANES, ROLLING_ANNOUNCEMENT_JOBS

KEY='independent-collection-v1'
TRIAL_END=datetime(2026,11,29,16,8,51,590327,tzinfo=timezone.utc)
_value=None
_binding=None
FIELDS=('id job_key handler_key enabled config_version config version_bindings start_at interval_seconds '
    'missed_policy misfire_grace_seconds max_attempts').split()
FORMAL_ANNOUNCEMENT_JOBS = ANNOUNCEMENT_GROUP_JOBS.keys() | ROLLING_ANNOUNCEMENT_JOBS.keys()
BASE_KEYS=set(JOB_LANES)-{'dividend-metadata-refresh','gold-metadata-refresh','yield-curve-refresh','fund-return-refresh','dividend-nav-refresh','dividend-return-refresh','dividend-fee-refresh','calendar-refresh','gold-nav-refresh','gold-fee-refresh','gold-return-refresh',FX_JOB}-FORMAL_ANNOUNCEMENT_JOBS|{'bond-contract-refresh'}


def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def forward_definitions(before):
    if (type(before)is not list or {r.get('job_key')for r in before}!=BASE_KEYS or len(before)!=len(BASE_KEYS)
            or any(set(r)!=set(FIELDS)for r in before)):raise ValueError('COLLECTION_PREDECESSOR_DEFINITIONS')
    rows=deepcopy(before)
    for row in rows:
        if row['handler_key']!=row['job_key']or row['enabled']is not True or type(row['config_version'])is not int:
            raise ValueError('COLLECTION_PREDECESSOR_FIELDS')
        if row['job_key']=='valuation-risk-refresh':continue
        row.update(config_version=row['config_version']+1,interval_seconds=3600,max_attempts=1,misfire_grace_seconds=900,
            version_bindings={**row['version_bindings'],KEY:1},enabled=row['job_key']!='bond-contract-refresh')
    rows.append(dict(id=str(uuid5(NAMESPACE_URL,KEY+BASE_PROFILE)),job_key='yield-curve-refresh',
        handler_key='yield-curve-refresh',enabled=True,config_version=1,config={},version_bindings={KEY:1,'trial-runtime':1},
        start_at='2026-11-06T10:00:00+00:00',interval_seconds=86400,max_attempts=1,misfire_grace_seconds=900,missed_policy='LATEST'))
    return sorted(rows,key=lambda r:r['job_key'])


def expected_manifest(before):
    return dict(kind='PAMIndependentCollectionV1',schema_version=1,profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,definitions_before=deepcopy(before),
        definitions_after=forward_definitions(before),timezone='Asia/Shanghai',fund_hours=[18,19,20,21,22],
        abc_hours=list(range(9,18)),abc_minute=30,slot_end_minutes=15,host_interval_seconds=5.1,
        process_limits={'scheduler':dict(memory_mib=1280,cpu_percent=120,tasks_max=160),
            'reference':dict(memory_mib=512,cpu_percent=40,tasks_max=48)},
        fallback='NORMAL_RESPONSE_COMPARE_REUSE',retry='NEXT_SLOT_ONLY',old_attempts='RETAIN_AND_COUNT')


def install_scope(value):
    global _value
    if (type(value)is not dict or encoded(value)!=encoded(expected_manifest(value.get('definitions_before')))
            or _value is not None and encoded(value)!=encoded(_value)):raise ValueError('UNREVIEWED_COLLECTION_SCOPE')
    _value=json.loads(encoded(value))


def enabled(profile=None):
    return _value is not None and (profile is None or
        (getattr(profile,'profile_sha256',None),getattr(profile,'rc_manifest_sha256',None))==(BASE_PROFILE,BASE_RC))


def predecessor_rows():
    if not enabled():raise ValueError('COLLECTION_SCOPE_DISABLED')
    from pam.market import fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope
    rows=deepcopy(_value['definitions_after'])
    if fund_return_scope.enabled():rows.append(fund_return_scope.job_row())
    if dividend_live_scope.enabled():rows.append(dividend_live_scope.job_row())
    if dividend_return_scope.enabled():rows.append(dividend_return_scope.job_row())
    if dividend_fee_scope.enabled():rows.append(dividend_fee_scope.job_row())
    from pam.market import calendar_scope
    if calendar_scope.enabled():rows.append(calendar_scope.job_row())
    from pam.market import gold_scope
    if gold_scope.enabled():rows.extend(gold_scope.job_rows())
    return sorted(rows,key=lambda r:r['job_key'])


def expected_rows():
    from . import weekly_fund_policy as weekly
    rows = predecessor_rows()
    return weekly.forward_rows(rows,weekly._value, suspended=weekly.suspended()) if weekly.enabled() else rows


def expected_fields():
    return {r['job_key']:{k:(datetime.fromisoformat(v)if k=='start_at'else v)for k,v in r.items()if k not in('id','job_key')}
        for r in expected_rows()}


def require_live_setting(*, predecessor_only=False):
    from . import weekly_fund_policy
    if not predecessor_only:
        weekly_fund_policy.require_setting()
    from .models import SystemSetting
    row=SystemSetting.objects.filter(pk=KEY).values('value','version').first()
    if not enabled()or row is None or row['version']!=1 or encoded(row['value'])!=encoded(_value):
        raise ValueError('COLLECTION_SETTING_MISMATCH')
    from pam.market import fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope
    if fund_return_scope.enabled():fund_return_scope.recheck_config();fund_return_scope.require_live_setting()
    if dividend_live_scope.enabled():dividend_live_scope.recheck_config();dividend_live_scope.require_live_setting()
    if dividend_return_scope.enabled():dividend_return_scope.recheck_config();dividend_return_scope.require_live_setting()
    if dividend_fee_scope.enabled():dividend_fee_scope.recheck_config();dividend_fee_scope.require_live_setting()
    from pam.market import calendar_scope
    if calendar_scope.enabled():calendar_scope.recheck_config();calendar_scope.require_live_setting()
    from pam.market import gold_scope
    if gold_scope.enabled():gold_scope.recheck_config();gold_scope.require_live_setting()
    from . import calendar_collection_policy
    if calendar_collection_policy.enabled():
        calendar_collection_policy.recheck_config();calendar_collection_policy.require_live_setting()


def load_from_config(config_root,*,profile=None):
    global _binding
    path=Path(config_root)/(KEY+'.json')
    if not path.exists()and not path.is_symlink():
        if _value is not None or _binding is not None:raise ValueError('COLLECTION_CONFIG_REMOVED')
        return
    raw=_config_bytes(path);binding=(str(path.absolute()),sha256(raw).hexdigest())
    if _binding is not None and binding!=_binding:raise ValueError('COLLECTION_CONFIG_CHANGED')
    if profile is not None and (profile.profile_sha256,profile.rc_manifest_sha256)!=(BASE_PROFILE,BASE_RC):
        raise ValueError('COLLECTION_PROFILE_BINDING')
    from pam.config.trial_profile import strict_json
    install_scope(strict_json(raw));_binding=binding
    from . import calendar_collection_policy
    calendar_collection_policy.load_from_config(config_root)
    from . import weekly_fund_policy
    weekly_fund_policy.load_from_config(config_root)


def recheck_config():
    if _binding is not None:load_from_config(Path(_binding[0]).parent)


def validate_rows(rows):
    if rows!=expected_rows():raise ValueError('COLLECTION_DEFINITION_MISMATCH')
    require_live_setting()


def require_setting(database):
    from . import weekly_fund_policy
    weekly_fund_policy.require_setting(database)
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(KEY,)).fetchone()
    if not enabled()or row is None or row[0]!=1 or encoded(json.loads(row[1]))!=encoded(_value):
        raise ValueError('COLLECTION_SETTING_MISMATCH')
    from pam.market import fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope
    if fund_return_scope.enabled():fund_return_scope.require_setting(database)
    if dividend_live_scope.enabled():dividend_live_scope.require_setting(database)
    if dividend_return_scope.enabled():dividend_return_scope.require_setting(database)
    if dividend_fee_scope.enabled():dividend_fee_scope.require_setting(database)
    from pam.market import calendar_scope
    if calendar_scope.enabled():calendar_scope.require_setting(database)
    from pam.market import gold_scope
    if gold_scope.enabled():gold_scope.require_setting(database)
    from . import calendar_collection_policy
    if calendar_collection_policy.enabled():calendar_collection_policy.require_setting(database)


def validate_original(original):
    # Original activation and original runtime setting remain immutable.
    before=[r for r in _value['definitions_before']if r['job_key']!='fund-product-summary-refresh']
    if before!=original:raise ValueError('COLLECTION_PREDECESSOR_LINEAGE_MISMATCH')


def active_lanes():
    from pam.market import fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope,calendar_scope
    from pam.market import gold_scope
    from . import weekly_fund_policy as weekly
    return {k:v for k,v in JOB_LANES.items()
            if k != FX_JOB and k not in FORMAL_ANNOUNCEMENT_JOBS and (k not in weekly.EXTRA or weekly.enabled())
            and (k!='dividend-metadata-refresh' or dividend_live_scope.enabled())
            and (not k.startswith('gold-') or gold_scope.enabled())
            and (k!='fund-return-refresh' or fund_return_scope.enabled())
            and (k!='dividend-nav-refresh' or dividend_live_scope.enabled())
            and (k!='dividend-return-refresh' or dividend_return_scope.enabled())
            and (k!='dividend-fee-refresh' or dividend_fee_scope.enabled())
            and (k!='calendar-refresh' or calendar_scope.enabled())}
