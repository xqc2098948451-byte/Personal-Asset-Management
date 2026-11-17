"""Closed staged V2 policy. Standard library only; V1 admission is unchanged."""
from collections.abc import Mapping
from datetime import datetime, timezone
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from uuid import UUID

from . import trial_profile as old
from .trial_profile import (closed, digest, integer, private_bytes, strict_json, valid_age_recipient,
    literal_targets_sha256, validate_code_seal, NAV_CODES, CONTRACT_CODES, JOB_KEYS, REQUIRED_JOBS)

GOVERNANCE_COMMIT = '4ee35272a35b59dae35cc70b92142b3bf3c98ea8'
ADMISSION_POLICY = 'NON_PRODUCTION_STAGED_TRIAL_V2'
BASE_SCOPE = '12ab0391871ffc628b57fc118b6399e12e45f4465485972b9d2b0f1bdee60922'
POLICY = strict_json((old.RUNNING_RELEASE / 'ops/server/trial-authority-v2-policy.json').read_bytes())
MINIMUM = ('BASE_FULL_AND_EXACT_DELTA', 'G2_COMPATIBILITY',
    'SPLIT_ENCRYPTED_BACKUP_PERSONAL_AND_COMBINED_RESTORE', 'DAILY_BACKUP_CAPACITY_READINESS',
    'TRUSTWORTHY_MONITOR', 'CORE_HTTPS_READ_WRITE_RESTART', 'BUDGET_SOLE_STOP_CALENDAR_MONTH',
    'INDEPENDENT_EXACT_INTEGRATION')
MONTH_REQUIRED = ('G3', 'G4', 'G6', 'G7')


def plain(value):
    if isinstance(value, Mapping):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    return value


def hash_json(value):
    return sha256(json.dumps(plain(value), sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def scope_sha256(p):
    return hash_json({k: p[k] for k in ('binding', 'data', 'jobs', 'sources', 'providers', 'backup', 'monitor', 'limits', 'admission', 'carry')})


def contract_sha256(p):
    return hash_json({k: v for k, v in p.items() if k != 'phase'})


def expected_authority(scope):
    return dict(schema_version=2, kind='PAMTrialAuthorityV2', policy=ADMISSION_POLICY,
        profile_policy_sha256=hash_json(POLICY), governance_commit=GOVERNANCE_COMMIT,
        governance_refs=POLICY['entries'], scope_sha256=scope, synthetic_only=True,
        trial_authorized=True, actual_start_preauthorized=True, production_authorized=False,
        owner_decision_sha256=next(e['sha256'] for e in POLICY['entries'] if '/UDR-013-' in e['path']),
        formal_gate5='BLOCKED_INDEPENDENT_COPY', formal_gate8='OWNER_ONLY_UNCLAIMED',
        formal_gate9='PRODUCTION_NOT_AUTHORIZED')


def backup_contract(root, recipient):
    root = Path(root)
    return dict(mode='SPLIT_LOCAL_ONLY_V2', test_key_only=True, recipient=recipient,
        recipient_fingerprint=sha256(recipient.encode()).hexdigest(),
        package_root=str(root / 'data/trial-backups-v2'), restore_root=str(root / 'data/trial-restores-v2'),
        max_personal_points=32, market_current_limit=1, market_replacement_limit=2,
        personal_auto_delete=False, daily_interval_seconds=86400, encrypted_restore_interval_seconds=604800,
        restore_after_change=True, max_backup_bytes=2147483648)


def backup_paths(profile, *, postgresql):
    if postgresql:
        data = Path(profile.data_root)
        return data / 'trial-backups-postgresql', data / 'trial-restores-postgresql'
    return Path(profile.backup['package_root']), Path(profile.backup['restore_root'])


def _reference(root, ref, *, maximum=1048576):
    closed(ref, 'path sha256 size')
    name = ref['path']
    if (type(name) is not str or not name or '\\' in name or ':' in name or name.startswith('/')
        or any(part in ('', '.', '..') for part in name.split('/'))):
        raise ValueError('V2 evidence-relative path rejected.')
    digest(ref['sha256'])
    integer(ref['size'], 0, maximum)
    raw = private_bytes(Path(root) / name, max_bytes=maximum)
    if len(raw) != ref['size'] or sha256(raw).hexdigest() != ref['sha256']:
        raise ValueError('V2 actual artifact hash/size differs.')
    return raw


def _codes(value, approved):
    return old._codes(value, approved)


def load_profile(raw, p, config, root, *, now=None, require_observation=False, allow_expired=False):
    closed(p, 'schema_version kind environment phase profile_id authority binding data jobs sources providers backup monitor limits admission carry')
    if p['kind'] != 'PAMTrialProfileV2' or p['environment'] != 'isolated_linux_test':
        raise ValueError('V2 identity rejected.')
    if p['phase'] not in ('validation', 'observation') or (require_observation and p['phase'] != 'observation'):
        raise ValueError('V2 observation phase required.')
    if type(p['profile_id']) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', p['profile_id']):
        raise ValueError('V2 profile id rejected.')
    from .trial_sources import is_all_confirmed
    all_confirmed = is_all_confirmed(p)
    authority_raw = private_bytes(config / 'trial-authority.json')
    if all_confirmed:
        from .trial_sources import expected_authority as confirmed_authority,validate_source_decision
        validate_source_decision(old.RUNNING_RELEASE)
        expected = confirmed_authority(scope_sha256(p))
    else:
        expected = expected_authority(scope_sha256(p))
    if (strict_json(authority_raw) != expected or
        p['authority'] != dict(expected, authority_file_sha256=sha256(authority_raw).hexdigest())
        or hash_json(strict_json(authority_raw)) != hash_json(expected)
        or hash_json(p['authority']) != hash_json(dict(expected, authority_file_sha256=sha256(authority_raw).hexdigest()))):
        raise ValueError('V2 published authority differs.')
    for entry in POLICY['entries']:
        data = private_bytes(config / 'governance-v2' / entry['path'], max_bytes=1048576)
        blob = sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        if len(data) != entry['size'] or sha256(data).hexdigest() != entry['sha256'] or blob != entry['blob_sha']:
            raise ValueError('V2 fixed published governance hash differs.')
    b = p['binding']
    closed(b, 'test_root release_root config_root data_root db_path rc_manifest_sha256 https_origin exercise_root')
    expected = dict(test_root=str(root), config_root=str(config), data_root=str(root / 'data'),
        db_path=str(root / 'data/sqlite/pam-test.sqlite3'), exercise_root=str(root / 'data/trial-exercise'), https_origin=old.APPROVED_ORIGIN)
    if any(b[k] != v for k, v in expected.items()) or Path(b['release_root']) != old.RUNNING_RELEASE or not old.RUNNING_RELEASE.is_relative_to(root / 'releases'):
        raise ValueError('Trial release/root binding rejected.')
    digest(b['rc_manifest_sha256'])
    rc_raw = private_bytes(old.RUNNING_RELEASE / 'rc-manifest.json', max_bytes=512 * 1024)
    if sha256(rc_raw).hexdigest() != b['rc_manifest_sha256']:
        raise ValueError('Exact RC hash mismatch.')
    validate_code_seal(old.RUNNING_RELEASE, rc_raw, version=2)
    d = p['data']
    closed(d, 'classification synthetic_owner_id dataset_manifest_sha256')
    integer(d['synthetic_owner_id'], 1, 2**63 - 1)
    if d['classification'] != 'SYNTHETIC_ONLY':
        raise ValueError('Synthetic-only trial required.')
    dataset_raw = private_bytes(config / 'trial-dataset.json')
    dataset = strict_json(dataset_raw)
    closed(dataset, 'schema_version kind classification synthetic_owner_id dataset_id asset_ids test_root db_path seed_receipt_sha256')
    if (sha256(dataset_raw).hexdigest() != d['dataset_manifest_sha256'] or dataset['schema_version'] != 1
        or dataset['kind'] != 'PAMTrialSyntheticDataset' or dataset['classification'] != 'SYNTHETIC_ONLY'
        or dataset['synthetic_owner_id'] != d['synthetic_owner_id'] or type(dataset['dataset_id']) is not str
        or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', dataset['dataset_id']) or type(dataset['asset_ids']) is not list
        or dataset['test_root'] != str(root) or dataset['db_path'] != b['db_path']):
        raise ValueError('Synthetic dataset seal mismatch.')
    digest(dataset['seed_receipt_sha256'])
    if sha256(private_bytes(config / 'trial-seed-receipt.json')).hexdigest() != dataset['seed_receipt_sha256']:
        raise ValueError('Synthetic seed receipt mismatch.')
    for asset_id in dataset['asset_ids']:
        if type(asset_id) is not str or str(UUID(asset_id)) != asset_id:
            raise ValueError('Canonical synthetic asset UUID required.')
    if len(dataset['asset_ids']) != len(set(dataset['asset_ids'])):
        raise ValueError('Duplicate synthetic asset.')
    if all_confirmed:
        from .trial_sources import validate_source_scope
        validate_source_scope(p)
    else:
        s = p['sources']
        closed(s, 'source01_codes source06_codes source05_profile literal_targets_sha256 nav_max_runs_per_local_day contract_max_runs_per_local_day quote_max_opportunities_per_local_day')
        _codes(s['source01_codes'], NAV_CODES)
        _codes(s['source06_codes'], CONTRACT_CODES)
        if not s['source01_codes'] or s['source05_profile'] not in (None, 'CHINABOND_ABC_0002/v1/strict-v2') or s['literal_targets_sha256'] != literal_targets_sha256():
            raise ValueError('Source target seal rejected.')
        integer(s['nav_max_runs_per_local_day'], 1, 2)
        integer(s['contract_max_runs_per_local_day'], 1, 1)
        integer(s['quote_max_opportunities_per_local_day'], 1, 2)
        v = p['providers']
        closed(v, 'valuation quote_date quote_receipt_root timezone source_calendar')
        if v['valuation'] != 'TRIAL_ACCEPTED_INPUTS_V1' or v['timezone'] != 'Asia/Shanghai' or v['source_calendar'] != 'NONE':
            raise ValueError('Trial provider rejected.')
        if (v['quote_date'], v['quote_receipt_root']) not in ((None, None), ('MATCHED_TYPED_RECEIPT_V1', str(config / 'quote-date-receipts'))):
            raise ValueError('Quote receipt provider rejected.')
        jobs = p['jobs']
        if type(jobs) is not list or not 2 <= len(jobs) <= 12:
            raise ValueError('Bounded trial jobs required.')
        keys = set()
        for job in jobs:
            closed(job, 'key handler interval_seconds max_attempts config_version required_for_trial version_bindings config')
            key = job['key']
            if key not in JOB_KEYS or key in keys or job['handler'] != key or type(job['required_for_trial']) is not bool:
                raise ValueError('Exact trial handler rejected.')
            keys.add(key)
            integer(job['interval_seconds'], 60, 604800)
            integer(job['max_attempts'], 1, 3)
            integer(job['config_version'], 1, 2**31 - 1)
            versions = job['version_bindings']
            if type(versions) is not dict or not 1 <= len(versions) <= 16:
                raise ValueError('Trial version bindings required.')
            for setting, version in versions.items():
                if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', setting):
                    raise ValueError('Setting identity rejected.')
                integer(version, 1, 2**31 - 1)
            c = job['config']
            if key in ('fund-nav-refresh', 'bond-contract-refresh'):
                closed(c, 'codes')
                if c['codes'] != s['source01_codes' if key == 'fund-nav-refresh' else 'source06_codes'] or not c['codes']:
                    raise ValueError('Job source scope differs.')
            elif key == 'bond-quote-refresh':
                closed(c, 'request_day_mode receipt_mode')
                if c != dict(request_day_mode='ACTUAL_LOCAL_SLOT_DAY', receipt_mode='MATCHED_TYPED_RECEIPT_V1') or v['quote_date'] is None or s['source05_profile'] is None:
                    raise ValueError('Quote job lacks admitted receipt provider.')
            else:
                field, expected_mode = ('trigger_mode', 'ON_INPUT_GENERATION_CHANGE') if key == 'valuation-risk-refresh' else ('period_mode', 'PREVIOUS_MONTH_DAY6')
                closed(c, 'synthetic_owner_id ' + field)
                if c['synthetic_owner_id'] != d['synthetic_owner_id'] or c[field] != expected_mode:
                    raise ValueError('Job owner/trigger differs.')
            if (key in REQUIRED_JOBS) != job['required_for_trial']:
                raise ValueError('Required trial capabilities cannot be changed.')
        if not REQUIRED_JOBS <= keys:
            raise ValueError('Required trial jobs missing.')
        if (set(s['source01_codes']) != set(NAV_CODES) or s['source06_codes'] != []
            or s['source05_profile'] is not None or keys != REQUIRED_JOBS
            or v['quote_date'] is not None or any(j['config_version'] != 2 or j['version_bindings'] != {'trial-runtime': 1} for j in jobs)):
            raise ValueError('V2 exact existing two-job/six-NAV scope required.')
    backup = p['backup']
    if (not isinstance(backup, dict) or not valid_age_recipient(backup.get('recipient'))
        or hash_json(backup) != hash_json(backup_contract(root, backup['recipient']))):
        raise ValueError('V2 closed split backup policy rejected.')
    monitor = p['monitor']
    if monitor != dict(interval_seconds=300, daily_timezone='Asia/Shanghai', log_max_bytes=1048576,
        log_backups=3, report_root=str(root / 'data/trial-reports'), external_notification='NONE', channel_reference=None):
        raise ValueError('V2 monitor policy rejected.')
    if hash_json(p['limits']) != hash_json(dict(memory_total_mib=1008, cpu_total_percent=100, code_bytes=4294967296,
        private_bytes=2147483648, minimum_free_bytes=10737418240,
        end_policy='ONE_CALENDAR_MONTH_FROM_ACTUAL_ACCEPTANCE', maximum_elapsed_seconds=2678400)):
        raise ValueError('V2 exact common budget rejected.')
    seal = strict_json(rc_raw)
    commit = seal['source_commit']
    if old.RUNNING_RELEASE != root / 'releases' / ('wu042-v2-' + commit):
        raise ValueError('V2 versioned release binding rejected.')
    expected_admission=dict(policy=ADMISSION_POLICY, evidence_root=str(root / 'data/trial-qualification-v2' / commit),
        records_root=str(config / 'trial-v2' / commit))
    if all_confirmed:
        from .trial_sources import POLICY as source_policy
        expected_admission.update(policy=source_policy,source_activation=p['admission'].get('source_activation'))
        if expected_admission['source_activation'] is None:raise ValueError('Source activation reference required.')
    if p['admission'] != expected_admission:
        raise ValueError('V2 derived admission roots rejected.')
    carry = p['carry']
    closed(carry, 'base_scope_sha256 setting_key setting_version setting_value_sha256 job_definitions_sha256 carry_snapshot')
    if carry['base_scope_sha256'] != BASE_SCOPE or carry['setting_key'] != 'trial-runtime' or type(carry['setting_version']) is not int or carry['setting_version'] != 1:
        raise ValueError('V2 existing runtime carry rejected.')
    carried = strict_json(_reference(p['admission']['records_root'], carry['carry_snapshot']))
    closed(carried, 'kind base_scope_sha256 setting_key setting_version setting_value job_definitions')
    if (carried['kind'] != 'PAMTrialCarrySnapshotV2' or any(carried[k] != carry[k] for k in ('base_scope_sha256', 'setting_key', 'setting_version'))
        or hash_json(carried['setting_value']) != carry['setting_value_sha256']
        or hash_json(carried['job_definitions']) != carry['job_definitions_sha256']):
        raise ValueError('V2 native carry preimage differs.')
    if hash_json(carried['setting_value']) != hash_json({'scope_sha256': BASE_SCOPE}):
        raise ValueError('V2 original setting value required.')
    if type(carried['job_definitions']) is not list or len(carried['job_definitions']) != 2:
        raise ValueError('V2 two carried native job definitions required.')
    found = set()
    for job in carried['job_definitions']:
        closed(job, 'id job_key handler_key enabled config_version config version_bindings start_at interval_seconds next_slot missed_policy misfire_grace_seconds max_attempts last_success_at last_success_data_date')
        if (str(UUID(job['id'])) != job['id'] or job['job_key'] not in REQUIRED_JOBS or job['job_key'] in found
            or job['enabled'] is not True or type(job['config_version']) is not int or job['config_version'] != 2
            or datetime.fromisoformat(job['start_at']).utcoffset() is None):
            raise ValueError('V2 carried job identity rejected.')
        found.add(job['job_key'])
    result = old.TrialProfile(sha256(raw).hexdigest(), old._freeze(p))
    if all_confirmed:
        from .trial_sources import source_amendment
        source_amendment(result)
    if p['phase'] == 'observation' or (config / 'trial-start.json').exists():
        from .trial_lifecycle import validate_trial_lifetime
        validate_trial_lifetime(result, strict_json(private_bytes(config / 'test-lifetime.json')),
            now=now or datetime.now(timezone.utc), allow_expired=allow_expired)
    return result


def validate_carry_database(profile, *, predecessor=False):
    """Read static original identities; ordinary cursor/ledger advancement is legal."""
    from .trial_sources import is_all_confirmed,validate_source_database
    if is_all_confirmed(profile) and not predecessor:return validate_source_database(profile)
    import sqlite3
    from contextlib import closing
    from urllib.parse import quote
    carried = strict_json(_reference(profile.admission['records_root'], plain(profile.carry['carry_snapshot'])))
    uri = 'file:' + quote(profile.db_path.as_posix(), safe='/:') + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.execute('PRAGMA query_only=ON')
        setting = db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?', ('trial-runtime',)).fetchone()
        if not setting or setting[0] != 1 or hash_json(strict_json(setting[1].encode())) != profile.carry['setting_value_sha256']:
            raise ValueError('V2 live original setting changed.')
        fields = 'id job_key handler_key enabled config_version config version_bindings start_at interval_seconds missed_policy misfire_grace_seconds max_attempts'.split()
        rows = db.execute('SELECT ' + ','.join(fields) + ' FROM jobs_jobdefinition WHERE enabled=1 ORDER BY job_key').fetchall()
        expected = {job['job_key']: job for job in carried['job_definitions']}
        if len(rows) != 2:
            raise ValueError('V2 live job set changed.')
        for row in rows:
            value = dict(zip(fields, row, strict=True))
            value['id'] = str(UUID(value['id']))
            value['enabled'] = bool(value['enabled'])
            for field in ('config', 'version_bindings'):
                value[field] = strict_json(value[field].encode())
            start = datetime.fromisoformat(value['start_at'])
            if start.utcoffset() is None:
                start = start.replace(tzinfo=timezone.utc)  # Django's UTC SQLite representation
            value['start_at'] = start.isoformat()
            if value['job_key'] not in expected or hash_json(value) != hash_json({k: expected[value['job_key']][k] for k in fields}):
                raise ValueError('V2 live carried job identity/config/anchor changed.')


def lifetime_window(profile, record):
    from .trial_sources import is_all_confirmed,amended_lifetime_window
    if is_all_confirmed(profile):return amended_lifetime_window(profile,record)
    from datetime import timedelta
    from .trial_lifecycle import LifetimeWindow, calendar_month_end
    closed(record, 'schema_version profile test_root profile_sha256 scope_sha256 rc_manifest_sha256 acceptance_evidence_sha256 owner_decision_sha256 starts_at expires_at timezone state contract_sha256')
    for key in ('profile_sha256', 'scope_sha256', 'rc_manifest_sha256', 'acceptance_evidence_sha256', 'owner_decision_sha256', 'contract_sha256'):
        digest(record[key])
    if (type(record['schema_version']) is not int or record['schema_version'] != 3 or record['profile'] != 'TRIAL_MONTH_V2'
        or record['test_root'] != str(profile.test_root) or record['scope_sha256'] != profile.scope_sha256
        or record['contract_sha256'] != profile.contract_sha256 or record['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or record['owner_decision_sha256'] != profile.authority['owner_decision_sha256']
        or record['timezone'] != 'Asia/Shanghai' or record['state'] != 'RUNNING'):
        raise ValueError('V2 lifetime contract differs.')
    start, end = (datetime.fromisoformat(record[k]) for k in ('starts_at', 'expires_at'))
    if (start.utcoffset() != timedelta(0) or end.utcoffset() != timedelta(0)
        or end != calendar_month_end(start) or not timedelta(0) < end - start <= timedelta(days=31)):
        raise ValueError('V2 exact calendar month required.')
    return LifetimeWindow(start, end)


# These facts describe exact operations; their native stdout/stderr and independent
# review are required too. No generic full-suite parser or gate expansion.
FACTS = {
    MINIMUM[0]: dict(claim='BASE_FULL_PLUS_REVIEWED_DELTA', full_rerun=False,
        base_commit='feeccbd05abd3bd9e07c94e6c157a025b12b6048',
        base_tree='855de0b773215a822f6dfc4985e5137e272b6591',
        base_execution_id='cf0ecafd-3cda-4e92-8cf0-0310c54c16d0',
        base_g1_sha256='fee64c40f136ddc455bab02f58d0641101fe4624f4a80ffb3f0a455c948ca951',
        base_seal_sha256='661b0a304378c7aa73143df3bd7f979c4822e7f7a51a76da2be3f645ed6d73c4'),
    MINIMUM[1]: dict(base_g2_sha256='5a89a8ecbffd6ab6acb1dedb161b80d7e40ab68ddef0ab2213c3c52a7796df9e',
        base_review_sha256='b2946dcbcd643d4893d7c26428b8ebd516133919ab72dc0ef387aeda9a45c830',
        carry_unchanged=True, normal_v2_revalidated=True),
    MINIMUM[2]: dict(personal_encrypted_restore=True, combined_encrypted_restore=True, same_snapshot=True, actual_age=True,
        uid=1006, cap_eff=0, no_new_privs=1, external_route=False),
    MINIMUM[3]: dict(daily_timer=True, private_peak_qualified=True, existing_pair_weekly=True, temporary_identity_withdrawn=True),
    MINIMUM[4]: dict(clock=True, snapshot=True, strict_15_seconds=True, missing_is_unknown=True),
    MINIMUM[5]: dict(tls=True, login=True, session=True, logout=True, csrf=True, nonempty_read_write=True, restart_persistence=True),
    MINIMUM[6]: dict(memory_mib=1008, cpu_percent=100, sole_stop=True, calendar_month=True, stop_closure=True),
    MINIMUM[7]: dict(exact_integration=True, independent_review=True, p1_count=0, p2_count=0),
}

BASE_ARTIFACTS = {
    MINIMUM[0]: {'base/g1-receipt.json': 'fee64c40f136ddc455bab02f58d0641101fe4624f4a80ffb3f0a455c948ca951',
        'base/code-seal.json': '661b0a304378c7aa73143df3bd7f979c4822e7f7a51a76da2be3f645ed6d73c4',
        'base/full-report.json': 'b68ee7e4f35f6c18ec3d6fc748c05f4d9539d1d38aea221569f030167c92aa60'},
    MINIMUM[1]: {'base/g2-receipt.json': '5a89a8ecbffd6ab6acb1dedb161b80d7e40ab68ddef0ab2213c3c52a7796df9e',
        'base/g2-review.json': 'b2946dcbcd643d4893d7c26428b8ebd516133919ab72dc0ef387aeda9a45c830'},
}


def validate_admission(profile, evidence, *, now):
    from .trial_sources import is_all_confirmed
    if is_all_confirmed(profile):raise ValueError('Source amendment cannot replay original trial admission.')
    closed(evidence, 'schema_version kind scope_sha256 contract_sha256 rc_manifest_sha256 minimum month_required progress wu042_status production_authorized formal_gate5 formal_gate8 formal_gate9')
    if (type(evidence['schema_version']) is not int or evidence['schema_version'] != 2
        or evidence['kind'] != 'TrialAdmissionEvidenceV2' or evidence['scope_sha256'] != profile.scope_sha256
        or evidence['contract_sha256'] != profile.contract_sha256 or evidence['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or evidence['month_required'] != dict.fromkeys(MONTH_REQUIRED, 'PENDING')
        or evidence['progress'] != '40/44' or evidence['wu042_status'] != 'IN_TRIAL_ACCEPTANCE_PENDING'
        or evidence['production_authorized'] is not False or evidence['formal_gate5'] != 'BLOCKED_INDEPENDENT_COPY'
        or evidence['formal_gate8'] != 'OWNER_ONLY_UNCLAIMED' or evidence['formal_gate9'] != 'PRODUCTION_NOT_AUTHORIZED'
        or type(evidence['minimum']) is not dict or set(evidence['minimum']) != set(MINIMUM)):
        raise ValueError('V2 eight minimums or month-pending boundary incomplete.')
    root = Path(profile.admission['evidence_root'])
    operations = set()
    for gate in MINIMUM:
        ref = evidence['minimum'][gate]
        if ref['path'] != 'minimum/' + gate + '/operation.json':
            raise ValueError('V2 fixed minimum receipt path required.')
        r = strict_json(_reference(root, ref))
        closed(r, 'schema_version kind minimum operation_id scope_sha256 contract_sha256 rc_manifest_sha256 platform started_at finished_at argv cwd exit_code stdout stderr artifacts facts operator_id reviewer_id review')
        start, end = (datetime.fromisoformat(r[k]) for k in ('started_at', 'finished_at'))
        if (type(r['schema_version']) is not int or r['schema_version'] != 2 or r['kind'] != 'PAMTrialNativeOperationV2'
            or r['minimum'] != gate or r['platform'] != 'linux' or str(UUID(r['operation_id'])) != r['operation_id']
            or r['operation_id'] in operations or start.utcoffset() is None or end.utcoffset() is None
            or not start < end <= now or type(r['exit_code']) is not int or r['exit_code'] != 0
            or any(r[k] != getattr(profile, k) for k in ('scope_sha256', 'contract_sha256', 'rc_manifest_sha256'))
            or type(r['argv']) is not list or not r['argv'] or not all(type(a) is str and a for a in r['argv'])
            or r['cwd'] != str(profile.release_root / 'backend') or hash_json(r['facts']) != hash_json(FACTS[gate])
            or type(r['operator_id']) is not str or not r['operator_id'] or type(r['reviewer_id']) is not str
            or not r['reviewer_id'] or r['operator_id'] == r['reviewer_id']):
            raise ValueError('V2 missing/failed/unbound actual native operation.')
        operations.add(r['operation_id'])
        if type(r['artifacts']) is not list or not 1 <= len(r['artifacts']) <= 32:
            raise ValueError('V2 actual native result artifacts required.')
        names = set()
        for artifact in r['artifacts']:
            name = artifact['path']
            fixed = BASE_ARTIFACTS.get(gate, {})
            if name in names or not (name in fixed or name.startswith('minimum/' + gate + '/artifacts/')):
                raise ValueError('V2 native artifact path/duplicate rejected.')
            _reference(root, artifact, maximum=16*1024*1024)
            if name in fixed and artifact['sha256'] != fixed[name]:
                raise ValueError('V2 original immutable base evidence differs.')
            names.add(name)
        if not set(BASE_ARTIFACTS.get(gate, {})) <= names or not any(name.startswith('minimum/' + gate + '/artifacts/') for name in names):
            raise ValueError('V2 original base and actual candidate result required.')
        for stream in ('stdout', 'stderr'):
            if r[stream]['path'] != 'minimum/' + gate + '/' + stream + '.log':
                raise ValueError('V2 fixed raw log path required.')
            raw = _reference(root, r[stream], maximum=64*1024*1024)
            if stream == 'stdout' and not raw.strip():
                raise ValueError('V2 actual operation stdout required.')
        review = strict_json(_reference(root, r['review']))
        closed(review, 'kind operation_sha256 scope_sha256 rc_manifest_sha256 reviewer_id verdict p1_count p2_count')
        if (review != dict(kind='PAMTrialIndependentReviewV2', operation_sha256=hash_json({k:v for k,v in r.items() if k != 'review'}),
            scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
            reviewer_id=r['reviewer_id'], verdict='PASS', p1_count=0, p2_count=0)
            or type(review['p1_count']) is not int or type(review['p2_count']) is not int):
            raise ValueError('V2 exact independent operation review required.')
    return hash_json(evidence)
