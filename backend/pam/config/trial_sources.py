"""One explicit confirmed-source amendment; the accepted trial clock is immutable."""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID
from .trial_profile import closed, digest, strict_json

POLICY = 'NON_PRODUCTION_ALL_CONFIRMED_V1'
SOURCE_DECISION_PATH = 'docs/decisions/UDR-014-activate-all-confirmed-sources.md'
SOURCE_DECISION_SHA256 = '775685a69d1609d14f978726f4158c2066b1e79273af9af274143688e87f34e1'
SOURCE_DECISION_SIZE = 4105
OWNER_INSTRUCTION_SHA256 = sha256('启用所有确认的数据源'.encode()).hexdigest()
CADENCE = dict(timezone='Asia/Shanghai', start_hour=8, end_hour=19,
               max_opportunities_per_day=12, grace_seconds=900)
BACKUP_CARRY_KEYS = ('report_sha256 scope_sha256 contract_sha256 rc_manifest_sha256 profile_sha256 '
                    'current_revision_sha256 personal_backup_id market_backup_id snapshot_id '
                    'source_snapshot_sha256 personal_hash market_hash')


def is_all_confirmed(profile):
    admission = profile.get('admission', {}) if isinstance(profile, dict) else getattr(profile, 'admission', {})
    return admission.get('policy') == POLICY


def source_amendment(profile):
    """Read a pinned approval/lineage, not a predicted successful source run."""
    from .trial_v2 import _reference
    from .trial_lifecycle import calendar_month_end
    if not is_all_confirmed(profile):
        raise ValueError('Confirmed-source amendment required.')
    admission = profile.admission
    from .trial_v2 import plain
    ref = plain(admission['source_activation'])
    if ref.get('path') != 'source-activation-manifest.json':
        raise ValueError('Fixed source activation manifest required.')
    manifest = strict_json(_reference(Path(admission['records_root']), ref))
    closed(manifest, 'schema_version kind owner_instruction_sha256 catalog_sha256 new_rc_manifest_sha256 base backup_carry cadence')
    if (type(manifest['schema_version']) is not int or manifest['schema_version'] != 1
            or manifest['kind'] != 'PAMTrialConfirmedSourcesAmendment'
            or manifest['owner_instruction_sha256'] != OWNER_INSTRUCTION_SHA256
            or manifest['new_rc_manifest_sha256'] != profile.rc_manifest_sha256
            or manifest['cadence'] != CADENCE):
        raise ValueError('Confirmed-source owner, code or cadence differs.')
    digest(manifest['catalog_sha256']);digest(manifest['new_rc_manifest_sha256'])
    if manifest['catalog_sha256'] != CATALOG_SHA256:raise ValueError('Confirmed catalog binding differs.')
    base = manifest['base']
    closed(base, 'scope_sha256 contract_sha256 rc_manifest_sha256 profile_sha256 profile start lifetime acceptance')
    for key in ('scope_sha256','contract_sha256','rc_manifest_sha256','profile_sha256'):
        digest(base[key])
    config = Path(profile.config_root)
    for key, name in (('start','trial-start.json'), ('lifetime','test-lifetime.json'),
                      ('acceptance','trial-acceptance.json')):
        if base[key].get('path') != name:
            raise ValueError('Original trial anchors must remain in place.')
    if not base['profile'].get('path','').startswith('trial-source-history/'):
        raise ValueError('Create-only predecessor profile archive required.')
    old_raw = _reference(config, dict(base['profile']))
    if sha256(old_raw).hexdigest() != base['profile_sha256']:
        raise ValueError('Predecessor profile differs.')
    old_profile = strict_json(old_raw)
    from .trial_v2 import scope_sha256,contract_sha256
    if (old_profile.get('schema_version')!=2 or old_profile.get('kind')!='PAMTrialProfileV2'
            or old_profile.get('admission',{}).get('policy')!='NON_PRODUCTION_STAGED_TRIAL_V2'
            or old_profile.get('authority',{}).get('scope_sha256')!=base['scope_sha256']
            or scope_sha256(old_profile)!=base['scope_sha256']
            or contract_sha256(old_profile)!=base['contract_sha256']
            or old_profile.get('binding',{}).get('rc_manifest_sha256') != base['rc_manifest_sha256']):
        raise ValueError('Predecessor code binding differs.')
    start_raw = _reference(config, dict(base['start']))
    lifetime_raw = _reference(config, dict(base['lifetime']))
    if start_raw != lifetime_raw:
        raise ValueError('Immutable trial anchor bytes differ.')
    event = strict_json(start_raw)
    if (event.get('schema_version') != 3 or event.get('profile') != 'TRIAL_MONTH_V2'
            or event.get('state') != 'RUNNING' or event.get('timezone') != 'Asia/Shanghai'
            or any(event.get(k) != base[k] for k in ('scope_sha256','contract_sha256','rc_manifest_sha256'))):
        raise ValueError('Original trial lifetime binding differs.')
    start, end = (datetime.fromisoformat(event[k]) for k in ('starts_at','expires_at'))
    from datetime import timezone
    if (start != datetime(2026,10,29,16,8,51,590327,tzinfo=timezone.utc)
            or end != datetime(2026,11,29,16,8,51,590327,tzinfo=timezone.utc)
            or end != calendar_month_end(start)):
        raise ValueError('Original exact calendar month required.')
    # Reading this exact file preserves its original acceptance, never re-signs it.
    _reference(config, dict(base['acceptance']))
    return manifest


def validated_backup_carry(profile):
    """Authorize reading one exact predecessor report; never repaint its origin."""
    if not is_all_confirmed(profile):
        return None
    manifest = source_amendment(profile)
    carry = manifest['backup_carry']
    if carry is None:
        return None
    closed(carry, BACKUP_CARRY_KEYS)
    for key,value in carry.items():
        if key in ('personal_backup_id','market_backup_id','snapshot_id'):
            if type(value) is not str or str(UUID(value)) != value:
                raise ValueError('Exact canonical carried backup identity required.')
        else:
            digest(value)
    if any(carry[k] != manifest['base'][k] for k in
           ('scope_sha256','contract_sha256','rc_manifest_sha256','profile_sha256')):
        raise ValueError('Carried backup predecessor binding differs.')
    return dict(carry)


def amended_lifetime_window(profile, record):
    from .trial_lifecycle import LifetimeWindow
    from .trial_v2 import _reference
    manifest = source_amendment(profile)
    event = strict_json(_reference(Path(profile.config_root), dict(manifest['base']['start'])))
    if record != event:
        raise ValueError('Source amendment cannot change the original trial start or end.')
    return LifetimeWindow(*(datetime.fromisoformat(event[k]) for k in ('starts_at','expires_at')))

SOURCE_JOB_KEYS = frozenset(('fund-nav-refresh','fund-universe-refresh','purchase-constraint-refresh','bond-quote-refresh','bond-contract-refresh'))
SOURCE_KEYS = SOURCE_JOB_KEYS | {'valuation-risk-refresh'}
CATALOG_SHA256 = '31e628a7b8f4c2b5c71576736b2dae84db210757e9b8c9b51cdf5093c1159459'


def confirmed_nav_codes():
    """Read the closed catalog without importing Django or any source adapter."""
    from .trial_profile import NAV_CODES
    raw=(Path(__file__).resolve().parents[1]/'market/data/all-confirmed-funds-v1.json').read_bytes()
    catalog=strict_json(raw)
    import json
    if sha256(json.dumps(catalog,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()!=CATALOG_SHA256:raise ValueError('Confirmed catalog seal differs.')
    codes=tuple(sorted(set(NAV_CODES)|set(catalog['required_cny_nav_codes'])))
    if len(codes)!=26:raise ValueError('Exact 26 NAV identities required.')
    return codes


def validate_source_scope(p):
    from .trial_profile import CONTRACT_CODES,literal_targets_sha256,REQUIRED_JOBS
    s=p['sources'];v=p['providers']
    expected=dict(source01_codes=list(confirmed_nav_codes()),source06_codes=list(CONTRACT_CODES),
        source05_profile='CHINABOND_ABC_0002/v1/strict-v2',literal_targets_sha256=literal_targets_sha256(),
        nav_max_runs_per_local_day=12,contract_max_runs_per_local_day=1,quote_max_opportunities_per_local_day=12)
    if s!=expected or any(type(s[k]) is not int for k in ('nav_max_runs_per_local_day','contract_max_runs_per_local_day','quote_max_opportunities_per_local_day')):
        raise ValueError('Exact confirmed source scope/budget required.')
    jobs=p['jobs']
    if type(jobs) is not list or len(jobs)!=6 or {j['key'] for j in jobs}!=SOURCE_KEYS:
        raise ValueError('Exact six confirmed trial handlers required.')
    for j in jobs:
        closed(j,'key handler interval_seconds max_attempts config_version required_for_trial version_bindings config')
        key=j['key'];source=key in SOURCE_JOB_KEYS
        config=({'codes':s['source01_codes']} if key=='fund-nav-refresh' else
            {'codes':s['source06_codes']} if key=='bond-contract-refresh' else
            dict(request_day_mode='ACTUAL_LOCAL_SLOT_DAY',receipt_mode='MATCHED_TYPED_RECEIPT_V1') if key=='bond-quote-refresh' else
            {'catalog_sha256':CATALOG_SHA256} if source else
            dict(synthetic_owner_id=p['data']['synthetic_owner_id'],trigger_mode='ON_INPUT_GENERATION_CHANGE'))
        if (j['handler']!=key or type(j['required_for_trial']) is not bool or j['required_for_trial']!=(key in REQUIRED_JOBS)
                or type(j['max_attempts']) is not int or j['max_attempts']!=1
                or type(j['interval_seconds']) is not int or j['interval_seconds']!=(3600 if source else 300)
                or type(j['config_version']) is not int or j['config_version']!=(3 if key=='fund-nav-refresh' else 2)
                or type(j['version_bindings']) is not dict or any(type(v) is not int for v in j['version_bindings'].values())
                or j['version_bindings']!=({'trial-runtime':1,'source-activation':1} if source else {'trial-runtime':1})
                or j['config']!=config):
            raise ValueError('Confirmed handler scope/cadence/version differs.')
    if v!=dict(valuation='TRIAL_ACCEPTED_INPUTS_V1',quote_date='MATCHED_TYPED_RECEIPT_V1',
        quote_receipt_root=str(Path(p['binding']['config_root'])/'quote-date-receipts'),timezone='Asia/Shanghai',source_calendar='NONE'):
        raise ValueError('Confirmed providers differ.')


def expected_authority(scope):
    from .trial_v2 import expected_authority as legacy
    value=legacy(scope)
    value.update(policy=POLICY,owner_instruction_sha256=OWNER_INSTRUCTION_SHA256,
        owner_decision_sha256=SOURCE_DECISION_SHA256,source_decision=dict(path=SOURCE_DECISION_PATH,sha256=SOURCE_DECISION_SHA256,size=SOURCE_DECISION_SIZE),
        decision_reference='UDR014',actual_start_preauthorized=False,
        original_acceptance='IMMUTABLE_PREDECESSOR_ONLY',source_amendment_authorized=True)
    return value


def verify_carried_backup_binding(report, carry):
    if any(report[k] != carry[k] for k in ('scope_sha256', 'contract_sha256', 'rc_manifest_sha256', 'profile_sha256')):
        raise ValueError('Carried daily report predecessor differs.')
    current = report['current']
    names = {'revision_sha256': 'current_revision_sha256', 'backup_id': 'market_backup_id',
        **{key: key for key in ('personal_backup_id', 'snapshot_id', 'source_snapshot_sha256', 'personal_hash', 'market_hash')}}
    if any(current[key] != carry[name] for key, name in names.items()):
        raise ValueError('Carried daily report package identity differs.')


def carried_backup_report(profile, raw, report):
    """Permit one byte-exact previous daily report, retaining its old RC identity."""
    carry = validated_backup_carry(profile)
    if carry is None or sha256(raw).hexdigest() != carry['report_sha256']:
        return False
    verify_carried_backup_binding(report, carry)
    return True


def validate_source_database(profile, *, postgresql_cursor=None):
    """Standard-library guard, including the DB-independent operator entry point."""
    from contextlib import closing, nullcontext
    import sqlite3
    from urllib.parse import quote
    from datetime import timezone
    from .trial_profile import private_bytes
    from .trial_v2 import hash_json
    from .postgresql_production import (local_socket_selected, production_postgresql_selected,
                                        read_production_postgresql, ScopeSettingsReader)
    source_amendment(profile)
    value=strict_json(private_bytes(Path(profile.admission['records_root'])/'source-activation-execution.json'))
    closed(value,'schema_version kind profile_sha256 scope_sha256 contract_sha256 rc_manifest_sha256 amendment_sha256 integrated_at sources_enabled_at job_preimage_sha256 job_definitions')
    if (type(value['schema_version']) is not int or value['schema_version']!=1
            or value['kind']!='PAMTrialConfirmedSourcesActivation'
            or any(value[k]!=getattr(profile,k) for k in ('profile_sha256','scope_sha256','contract_sha256','rc_manifest_sha256'))
            or value['amendment_sha256']!=profile.admission['source_activation']['sha256']
            or type(value['sources_enabled_at']) is not dict
            or set(value['sources_enabled_at'])!={'SOURCE01','SOURCE02','SOURCE04','SOURCE05','SOURCE06'}
            or any(v!=value['integrated_at'] for v in value['sources_enabled_at'].values())
            or datetime.fromisoformat(value['integrated_at']).utcoffset()!=timezone.utc.utcoffset(None)):
        raise ValueError('Confirmed-source execution binding differs.')
    digest(value['job_preimage_sha256'])
    fields='id job_key handler_key enabled config_version config version_bindings start_at interval_seconds missed_policy misfire_grace_seconds max_attempts'.split()
    uri='file:'+quote(profile.db_path.as_posix(),safe='/:')+'?mode=ro'
    postgres = production_postgresql_selected(profile.config_root)
    if postgresql_cursor is not None:
        if not postgres:
            raise ValueError('PostgreSQL source reader requires the PostgreSQL backend.')
        source = nullcontext(postgresql_cursor)
    else:
        source = (read_production_postgresql(profile.config_root, local_socket=local_socket_selected()) if postgres
                  else closing(sqlite3.connect(uri,uri=True,timeout=1)))
    with source as connection:
        db = ScopeSettingsReader(connection) if postgres else connection
        db.execute('PRAGMA query_only=ON')
        setting=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',('source-activation',)).fetchone()
        original=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',('trial-runtime',)).fetchone()
        if (not setting or setting[0]!=1 or hash_json(strict_json(setting[1].encode()))!=hash_json(value)
                or not original or original[0]!=1 or hash_json(strict_json(original[1].encode()))!=profile.carry['setting_value_sha256']):
            raise ValueError('Confirmed-source setting binding differs.')
        rows=[]
        table = 'public.jobs_jobdefinition' if postgres else 'jobs_jobdefinition'
        query = 'SELECT '+','.join(fields)+' FROM '+table+' ORDER BY job_key'
        if postgresql_cursor is not None:
            postgresql_cursor.execute(query)
            source_rows = postgresql_cursor.fetchall()
        else:
            source_rows = connection.execute(query)
        for row in source_rows:
            item=dict(zip(fields,row,strict=True));item['id']=str(UUID(str(item['id'])));item['enabled']=bool(item['enabled'])
            for key in ('config','version_bindings'):
                if isinstance(item[key], str):
                    item[key]=strict_json(item[key].encode())
            stamp=item['start_at'] if postgres else datetime.fromisoformat(item['start_at'])
            if stamp.utcoffset() is None:stamp=stamp.replace(tzinfo=timezone.utc)
            item['start_at']=stamp.isoformat();rows.append(item)
        from pam.market.fund_live_scope import enabled,effective_job,require_setting
        expected_rows=value['job_definitions']
        if enabled(profile):
            require_setting(db)
            expected_rows=[effective_job(profile,item)for item in expected_rows]
        from pam.market import fund_product_summary_scope as product_scope
        from pam.jobs import collection_scope
        if collection_scope.enabled(profile):
            collection_scope.require_setting(db)
            collection_scope.validate_original(expected_rows)
            if rows!=collection_scope.expected_rows():raise ValueError('Independent source definitions differ.')
            rows=expected_rows
        elif product_scope.enabled(profile):
            product_scope.require_setting(db)
            daily=[row for row in rows if row['job_key']==product_scope.JOB_KEY]
            if len(daily)!=1:raise ValueError('Exact official product summary daily job required.')
            product_scope.validate_job_values(daily[0])
            rows=[row for row in rows if row['job_key']!=product_scope.JOB_KEY]
        if hash_json(rows)!=hash_json(expected_rows):
            raise ValueError('Confirmed-source native static configuration differs.')
    return value


def validate_source_decision(release):
    path=Path(release)/SOURCE_DECISION_PATH
    if (any(p.is_symlink() for p in (path,*path.parents)) or not path.is_file()
            or path.stat().st_size!=SOURCE_DECISION_SIZE or sha256(path.read_bytes()).hexdigest()!=SOURCE_DECISION_SHA256):
        raise ValueError('Exact Owner confirmed-source decision differs.')
