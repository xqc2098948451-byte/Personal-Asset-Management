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
BASE_KEYS=set(JOB_LANES)-{'fund-portfolio-refresh','dividend-metadata-refresh','gold-metadata-refresh','yield-curve-refresh','fund-return-refresh','dividend-nav-refresh','dividend-return-refresh','dividend-fee-refresh','calendar-refresh','gold-nav-refresh','gold-fee-refresh','gold-return-refresh',FX_JOB}-FORMAL_ANNOUNCEMENT_JOBS|{'bond-contract-refresh'}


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


def _optional_sources():
    from pam.market import (calendar_scope, dividend_fee_scope, dividend_live_scope,
                            dividend_return_scope, fund_return_scope, gold_scope)

    return (
        (fund_return_scope, (fund_return_scope.JOB_KEY,)),
        (dividend_live_scope, (dividend_live_scope.JOB_KEY,)),
        (dividend_return_scope, (dividend_return_scope.JOB_KEY,)),
        (dividend_fee_scope, (dividend_fee_scope.JOB_KEY,)),
        (calendar_scope, (calendar_scope.JOB_KEY,)),
        (gold_scope, gold_scope.JOB_KEYS),
    )


def optional_handlers(profile, *, scope_checker=None, owner_ids=None, formal=False):
    from functools import partial
    from . import weekly_fund_policy as weekly
    from .calendars import calendar_handler
    from .dividend_fees import dividend_fee_handler
    from .dividend_nav import dividend_nav_handler
    from .dividend_returns import dividend_return_handler
    from .fund_returns import return_handler
    from .gold import gold_handler
    from .job_registry import JobRegistry, JobSpec

    specs = []
    for (source, keys), factory in zip(_optional_sources(),
            (return_handler, dividend_nav_handler, dividend_return_handler, dividend_fee_handler,
             calendar_handler, gold_handler), strict=True):
        if not formal and not source.enabled(profile):
            continue
        if factory is gold_handler:
            if formal or weekly.enabled():
                keys = (*keys, 'gold-metadata-refresh')
            specs.extend(JobSpec(key, partial(factory, profile, key, scope_checker=scope_checker,
                                              owner_ids=owner_ids)) for key in keys)
        elif factory is dividend_nav_handler:
            specs.append(JobSpec(keys[0], partial(factory, profile, scope_checker=scope_checker, owner_ids=owner_ids)))
            if formal or weekly.enabled():
                specs.append(JobSpec('dividend-metadata-refresh',
                                     partial(factory, profile, scope_checker=scope_checker, metadata=True)))
        else:
            specs.append(JobSpec(keys[0], partial(factory, profile, scope_checker=scope_checker)))
    return JobRegistry(specs).bind()


def optional_source_keys(profile):
    return {key for source, keys in _optional_sources() if source.enabled(profile) for key in keys}


def predecessor_rows():
    if not enabled():raise ValueError('COLLECTION_SCOPE_DISABLED')
    rows=deepcopy(_value['definitions_after'])
    for source, keys in _optional_sources():
        if source.enabled():
            rows.extend((source.job_row(),) if len(keys) == 1 else source.job_rows())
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
    for source, _ in _optional_sources():
        if source.enabled():
            source.recheck_config()
            source.require_live_setting()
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
    for source, _ in _optional_sources():
        if source.enabled():
            source.require_setting(database)
    from . import calendar_collection_policy
    if calendar_collection_policy.enabled():calendar_collection_policy.require_setting(database)


def validate_original(original):
    # Original activation and original runtime setting remain immutable.
    before=[r for r in _value['definitions_before']if r['job_key']!='fund-product-summary-refresh']
    if before!=original:raise ValueError('COLLECTION_PREDECESSOR_LINEAGE_MISMATCH')


def active_lanes():
    from . import weekly_fund_policy as weekly

    disabled = FORMAL_ANNOUNCEMENT_JOBS | {FX_JOB, 'fund-portfolio-refresh'}
    disabled |= {key for source, keys in _optional_sources() if not source.enabled() for key in keys}
    disabled |= {key for key, parent in weekly.EXTRA.items() if not weekly.enabled() or parent in disabled}
    return {key: lane for key, lane in JOB_LANES.items() if key not in disabled}
