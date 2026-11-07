"""Closed, read-only trial authorization contract. Standard library only."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from types import MappingProxyType
from uuid import UUID

APPROVED_ROOT = '/home/pamtest/pam-wu040'
APPROVED_UID = 1006
APPROVED_ORIGIN = 'https://110.42.240.113'
RUNNING_RELEASE = Path(__file__).resolve().parents[3]
APPROVED_AUTHORITY = dict(schema_version=1, kind='PAMTrialAuthority',
    governance_commit='1caee7a1b9aa6d425953d7907eb2bc6d7886c3bd',
    owner_request_sha256='1cebdc98f19831e4828da2320a263b7178be8ed09695371f233acc3da3b94017',
    actual_start_preauthorized=True, synthetic_only=True,
    governance_manifest_sha256='64c73d62451c0e5f21f1e9538e7fdf6ca3861739e7a66980955d7117f86f6a40',
    owner_decision_sha256='4c5e5d3df802eca9fd529942567b64dd85d8810623b5ca95982caf9d90e2d6e3',
    decision_reference='UDR011', trial_authorized=True, production_authorized=False,
    formal_gate5='BLOCKED_INDEPENDENT_COPY')
NAV_CODES = ('016452', '000307', '020602', '021707', '019172', '017641')
CONTRACT_CODES = ('269953', '260016', '250420', '250220', '2604103', '2605682', '2603001')
JOB_KEYS = ('fund-nav-refresh', 'bond-contract-refresh', 'bond-quote-refresh',
            'valuation-risk-refresh', 'monthly-snapshot')
REQUIRED_JOBS = frozenset(('fund-nav-refresh', 'valuation-risk-refresh'))
OPERATIONS = frozenset(('start', 'tick', 'callback', 'wire', 'publication', 'retry', 'backup', 'restore', 'exercise'))
GOVERNANCE_COMMIT = '1caee7a1b9aa6d425953d7907eb2bc6d7886c3bd'


def closed(value, keys):
    if type(value) is not dict or set(value) != set(keys.split()):
        raise ValueError('Closed trial object has missing or extra fields.')


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('Trial integer bound rejected.')


def digest(value):
    if type(value) is not str or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('Trial SHA256 rejected.')


def private_bytes(path, *, max_bytes=65536):
    path = Path(path)
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError('Trial symlink rejected.')
    try:
        info = path.stat()
    except OSError as exc:
        raise ValueError('Required private trial file unavailable.') from exc
    if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
        raise ValueError('Bounded regular trial file required.')
    if os.name == 'posix' and (info.st_uid != APPROVED_UID or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError('Trial file must be uid1006 mode0600.')
    return path.read_bytes()


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate trial key.')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Non-finite trial number.')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=invalid)


def literal_targets_sha256():
    directory = Path(__file__).resolve().parents[1] / 'market' / 'data'
    # Exact file bytes, stable filename ordering, no source adapter import.
    return sha256(b''.join(name.encode() + b'\0' + (directory / name).read_bytes()
        for name in ('source01-v1.json', 'source05-shape-v2.json', 'source06-v1.json'))).hexdigest()


def validate_code_seal(release, raw, *, version=1):
    seal = strict_json(raw)
    closed(seal, 'schema_version kind source_commit source_tree governance_commit files')
    governance = GOVERNANCE_COMMIT
    kind = 'PAMTrialCodeSeal'
    if version == 2:
        from .trial_v2 import GOVERNANCE_COMMIT as governance
        kind = 'PAMTrialCodeSealV2'
    if (type(seal['schema_version']) is not int or seal['schema_version'] != version or seal['kind'] != kind
        or seal['governance_commit'] != governance
        or any(type(seal[key]) is not str or not re.fullmatch('[0-9a-f]{40}', seal[key]) for key in ('source_commit', 'source_tree'))
        or type(seal['files']) is not list or not 1 <= len(seal['files']) <= 2000):
        raise ValueError('Immutable code seal identity rejected.')
    listed = set()
    for item in seal['files']:
        closed(item, 'path sha256')
        name = item['path']
        if (type(name) is not str or not name or '\\' in name or ':' in name
            or PurePosixPath(name).is_absolute() or any(part in ('', '.', '..') for part in name.split('/'))
            or name == 'rc-manifest.json' or name in listed):
            raise ValueError('Code seal path rejected.')
        listed.add(name)
        digest(item['sha256'])
        path = release / name
        if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
            raise ValueError('Code seal regular file required.')
        hasher = sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(65536), b''):
                hasher.update(block)
        if hasher.hexdigest() != item['sha256']:
            raise ValueError('Running code differs from immutable RC seal.')
    required = {'backend/manage.py', 'backend/requirements.lock', 'backend/requirements-test.lock', 'backend/pyproject.toml', 'frontend/dist/index.html'}
    required.update('docs/implementation/evidence/WU-041/' + name for name in
        ('requirements-test-map.json', 'retention-test-map.json', 'rc02-cases.json'))
    for directory in ('backend/pam', 'frontend/dist', 'ops/server'):
        for path in (release / directory).rglob('*'):
            if path.is_symlink():
                raise ValueError('Code tree symlink rejected.')
            if path.is_file() and '__pycache__' not in path.parts:
                required.add(path.relative_to(release).as_posix())
    if not required <= listed:
        raise ValueError('Executable or build file omitted from RC seal.')


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class TrialProfile:
    profile_sha256: str
    record: object

    def __getattr__(self, key):
        if key == 'contract_sha256' and self.record['schema_version'] == 2:
            from .trial_v2 import contract_sha256
            return contract_sha256(self.record)
        if key == 'scope_sha256':
            return self.record['authority']['scope_sha256']
        if key in self.record:
            return self.record[key]
        if key in self.record['binding']:
            value = self.record['binding'][key]
            return Path(value) if key.endswith('_root') or key == 'db_path' else value
        if key == 'synthetic_owner_id':
            return self.record['data'][key]
        raise AttributeError(key)


def _codes(value, approved):
    if type(value) is not list or any(type(code) is not str or code not in approved for code in value) or len(value) != len(set(value)):
        raise ValueError('Unauthorized or duplicate source code.')


def valid_age_recipient(value):
    """Check the age X25519 Bech32 payload length, padding and checksum."""
    if type(value) is not str or not re.fullmatch(r'age1[023456789acdefghjklmnpqrstuvwxyz]{58}', value):
        return False
    alphabet = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'
    data = [alphabet.index(char) for char in value[4:]]
    if data[51] & 15:  # 32 bytes use 256 of the 260 payload bits.
        return False
    values = [ord(char) >> 5 for char in 'age'] + [0] + [ord(char) & 31 for char in 'age'] + data
    checksum = 1
    for byte in values:
        top = checksum >> 25
        checksum = ((checksum & 0x1ffffff) << 5) ^ byte
        for index, generator in enumerate((0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3)):
            if (top >> index) & 1:
                checksum ^= generator
    return checksum == 1


def load_trial_profile(config_root, test_root, *, now=None, require_observation=False, allow_expired=False):
    if allow_expired and require_observation:
        raise ValueError('Expired inspection cannot authorize observation.')
    root, config = Path(test_root), Path(config_root)
    if str(root) != APPROVED_ROOT or config != root / 'config' or any(p.is_symlink() for p in (root, config, *root.parents)):
        raise ValueError('Trial root binding rejected.')
    raw = private_bytes(config / 'trial-profile.json')
    p = strict_json(raw)
    from pam.jobs.collection_scope import load_from_config as load_collection_scope
    load_collection_scope(config)
    from pam.market.fund_return_scope import load_from_config as load_return_scope
    load_return_scope(config)
    from pam.market.dividend_live_scope import load_from_config as load_dividend_scope
    load_dividend_scope(config)
    from pam.market.calendar_scope import load_from_config as load_calendar_scope
    load_calendar_scope(config)
    from pam.market.dividend_return_scope import load_from_config as load_dividend_returns
    load_dividend_returns(config)
    from pam.market.dividend_fee_scope import load_from_config as load_dividend_fees
    load_dividend_fees(config)
    if type(p) is dict and type(p.get('schema_version')) is int and p['schema_version'] == 2:
        from .trial_v2 import load_profile
        result=load_profile(raw, p, config, root, now=now, require_observation=require_observation, allow_expired=allow_expired)
        from pam.market.fund_product_summary_scope import load_from_config
        load_from_config(config,profile=result)
        return result
    closed(p, 'schema_version kind environment phase profile_id authority binding data jobs sources providers backup monitor limits')
    if p['schema_version'] != 1 or type(p['schema_version']) is not int or p['kind'] != 'PAMTrialProfile' or p['environment'] != 'isolated_linux_test':
        raise ValueError('Trial identity rejected.')
    if p['phase'] not in ('validation', 'observation') or (require_observation and p['phase'] != 'observation'):
        raise ValueError('Trial observation phase required.')
    if type(p['profile_id']) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', p['profile_id']):
        raise ValueError('Trial profile id rejected.')
    scope = sha256(json.dumps({k: p[k] for k in ('binding', 'data', 'jobs', 'sources', 'providers', 'backup', 'monitor', 'limits')}, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()
    authority_raw = private_bytes(config / 'trial-authority.json')
    expected_file = dict(APPROVED_AUTHORITY, scope_sha256=scope)
    expected_authority = {k: v for k, v in expected_file.items() if k not in ('schema_version', 'kind')}
    expected_authority['authority_file_sha256'] = sha256(authority_raw).hexdigest()
    if (json.dumps(p['authority'], sort_keys=True) != json.dumps(expected_authority, sort_keys=True)
        or json.dumps(strict_json(authority_raw), sort_keys=True) != json.dumps(expected_file, sort_keys=True)):
        raise ValueError('Published trial authority seal mismatch.')
    for key, name in (('governance_manifest_sha256', 'governance-manifest.md'), ('owner_decision_sha256', 'owner-decision.md')):
        if sha256(private_bytes(config / name, max_bytes=1048576)).hexdigest() != p['authority'][key]:
            raise ValueError('Published authority material hash mismatch.')
    b = p['binding']
    closed(b, 'test_root release_root config_root data_root db_path rc_manifest_sha256 https_origin exercise_root')
    expected = dict(test_root=str(root), config_root=str(config), data_root=str(root / 'data'),
        db_path=str(root / 'data/sqlite/pam-test.sqlite3'), exercise_root=str(root / 'data/trial-exercise'), https_origin=APPROVED_ORIGIN)
    if any(b[k] != v for k, v in expected.items()) or Path(b['release_root']) != RUNNING_RELEASE or not RUNNING_RELEASE.is_relative_to(root / 'releases'):
        raise ValueError('Trial release/root binding rejected.')
    digest(b['rc_manifest_sha256'])
    rc_raw = private_bytes(RUNNING_RELEASE / 'rc-manifest.json', max_bytes=512 * 1024)
    if sha256(rc_raw).hexdigest() != b['rc_manifest_sha256']:
        raise ValueError('Exact RC hash mismatch.')
    validate_code_seal(RUNNING_RELEASE, rc_raw)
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
    backup = p['backup']
    closed(backup, 'mode test_key_only recipient recipient_fingerprint package_root restore_root max_ready_packages max_backup_bytes auto_delete')
    if (backup['mode'] != 'LOCAL_ONLY' or backup['test_key_only'] is not True or backup['auto_delete'] is not False
        or not valid_age_recipient(backup['recipient'])
        or backup['recipient_fingerprint'] != sha256(backup['recipient'].encode()).hexdigest()
        or backup['package_root'] != str(root / 'data/trial-backups') or backup['restore_root'] != str(root / 'data/trial-restores')):
        raise ValueError('LOCAL_ONLY test backup scope rejected.')
    integer(backup['max_ready_packages'], 1, 3)
    integer(backup['max_backup_bytes'], 1, 2147483648)
    monitor = p['monitor']
    closed(monitor, 'interval_seconds daily_timezone log_max_bytes log_backups report_root external_notification channel_reference')
    if monitor != dict(interval_seconds=300, daily_timezone='Asia/Shanghai', log_max_bytes=1048576,
        log_backups=3, report_root=str(root / 'data/trial-reports'), external_notification='NONE', channel_reference=None):
        raise ValueError('Unapproved monitor/channel configuration.')
    if p['limits'] != dict(memory_total_mib=1008, cpu_total_percent=100, code_bytes=4294967296,
        private_bytes=2147483648, minimum_free_bytes=10737418240,
        end_policy='ONE_CALENDAR_MONTH_FROM_ACTUAL_ACCEPTANCE', maximum_elapsed_seconds=2678400):
        raise ValueError('Trial operation budget rejected.')
    result = TrialProfile(sha256(raw).hexdigest(), _freeze(p))
    if p['phase'] == 'observation':
        from datetime import datetime, timezone
        from .trial_lifecycle import validate_trial_lifetime
        record = strict_json(private_bytes(config / 'test-lifetime.json'))
        validate_trial_lifetime(result, record, now=now or datetime.now(timezone.utc), allow_expired=allow_expired)
    from pam.market.fund_product_summary_scope import load_from_config
    load_from_config(config,profile=result)
    return result


def assert_trial_operation_allowed(profile, *, operation, now=None):
    if operation not in OPERATIONS:
        raise ValueError('Unauthorized trial operation.')
    current = load_trial_profile(profile.config_root, profile.test_root, now=now)
    if current.profile_sha256 != profile.profile_sha256:
        raise ValueError('Trial profile changed during operation.')
    marker = profile.config_root / 'STOP_REQUESTED'
    if marker.exists() or marker.is_symlink():
        raise ValueError('Trial STOP requested.')
    from .lifetime import validate_lifetime
    validate_lifetime(profile.config_root, profile.test_root, now=now)
