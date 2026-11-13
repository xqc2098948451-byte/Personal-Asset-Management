"""Explicit sealed forward extension; the original trial clock/profile are not rewritten.

Only a verified native launcher installs this scope. Ordinary imports and the
historical runtime keep their literal 26-target configuration.
"""
from collections.abc import Mapping
from hashlib import sha256
import json
from pathlib import Path

BASE_PROFILE='a50ee89f5a461326778fa06522c69399171c22303d631e3b2f3c3c47150774d6'
BASE_RC='9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3'
MONTH='452499bcba447fce4c15df5e8af7583ed5bc6449d8df194174d678627ba19208'
CATALOG='31e628a7b8f4c2b5c71576736b2dae84db210757e9b8c9b51cdf5093c1159459'
RESOURCE='10782caff45e4da601e130fc0c82b11ff0e5b8b83e825530bd69746e6ededffd'
OWNER_REQUEST=sha256(('补齐其余 56 个份额的净值映射、变化后的基金资料解析，以及新申购公告正文到状态/限额入库的完整链路\n'
    '美元份额不列入查询范围，前端也不用展示美元份额的基金。').encode()).hexdigest()
_sealed=None


def plain(value):
    if isinstance(value,Mapping):return {k:plain(v)for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [plain(v)for v in value]
    return value


def encoded(value):
    return json.dumps(plain(value),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def expected_manifest():
    raw=(Path(__file__).parent/'data/fund-live-nav-cny-v3.json').read_bytes()
    data=json.loads(raw)
    if sha256(encoded(data).encode()).hexdigest()!=RESOURCE or data['catalog_sha256']!=CATALOG:
        raise ValueError('Exact CNY mapping resource seal differs.')
    # Every pool CNY code has a retained exact binding, including the sole
    # unlettered JSON route. The three outside-pool contracts remain unchanged.
    codes=sorted(set(data['bindings'])|set(data['query_bindings'])|{'000307','020602','021707'})
    if len(codes)!=58:raise ValueError('Exact58 CNY scope required.')
    return dict(schema_version=3,kind='PAMFundLiveCNYScopeV3',profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC,month_sha256=MONTH,owner_request_sha256=OWNER_REQUEST,
        catalog_sha256=CATALOG,nav_resource_sha256=RESOURCE,nav_codes=codes,excluded_usd_count=24,
        source_jobs=['fund-nav-refresh','fund-universe-refresh','purchase-constraint-refresh'],
        nav_config_version=4,version_binding={'fund-live-cny':1},max_new_documents_per_batch=20,
        original_opportunities_cursors_and_month_preserved=True)


def install_scope(value):
    global _sealed
    if value!=expected_manifest()or encoded(value)!=encoded(expected_manifest()):
        raise ValueError('Unreviewed fund source scope amendment.')
    sealed=encoded(value)
    if _sealed is not None and _sealed!=sealed:raise ValueError('Fund source scope cannot change in a process.')
    _sealed=sealed


def enabled(profile):
    return (_sealed is not None and getattr(profile,'profile_sha256',None)==BASE_PROFILE
        and getattr(profile,'rc_manifest_sha256',None)==BASE_RC)


def effective_nav_codes(profile):
    return tuple(json.loads(_sealed)['nav_codes'])if enabled(profile)else tuple(profile.sources['source01_codes'])


def effective_job(profile, job):
    value=plain(job)
    if not enabled(profile)or value.get('key',value.get('job_key'))!='fund-nav-refresh':return value
    if value['config_version']!=3:raise ValueError('Fund amendment must advance the exact previous job version.')
    value.update(config_version=4,config={'codes':list(effective_nav_codes(profile))},
        version_bindings={**value['version_bindings'],'fund-live-cny':1})
    return value


def require_setting(database):
    row=database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',('fund-live-cny',)).fetchone()
    if row is None or row[0]!=1 or encoded(json.loads(row[1]))!=_sealed:
        raise ValueError('Exact forward fund-scope version binding missing.')


def require_live_setting():
    from pam.jobs.models import SystemSetting

    row = SystemSetting.objects.filter(pk='fund-live-cny', version=1).first()
    if row is None or encoded(row.value) != _sealed:
        raise ValueError('Exact forward fund-scope version binding missing.')
