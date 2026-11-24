"""Explicit sealed resource opt-in for the observed two-vCPU nonproduction host.

Import is inert. A reviewed native launcher installs the exact manifest before
loading consumers. Historical TrialProfile records and qualification stay literal.
No environment switch, host probing, service mutation or storage write lives here.
"""
from decimal import Decimal
import json
from math import inf
from pathlib import Path
import re

from .trial_profile import APPROVED_ROOT

BASE_PROFILE = 'a50ee89f5a461326778fa06522c69399171c22303d631e3b2f3c3c47150774d6'
BASE_RC = '9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3'
MONTH = '452499bcba447fce4c15df5e8af7583ed5bc6449d8df194174d678627ba19208'
OWNER_REQUEST = '1058c795b74ea3da45193cbd67d4a6299b3d170cda2e2505adab75ad9b01a52f'
HARDWARE = '703e04af0be22c791846af11acbf32aeba66d2ee0e40d15a3bcbd47e5e2923b6'
GIB = 1024**3
POSTGRESQL_PRIVATE_BYTES = 14 * GIB
POSTGRESQL_BACKUP_DIRECTORIES = ('trial-backups-postgresql', 'trial-restores-postgresql')
_sealed = None
_postgresql_storage = False

_LEGACY = dict(web=(512,45,64), scheduler=(256,32,96), caddy=(160,15,32),
    monitor=(32,2,8), storage_guard=(32,5,8), backup_supervisor=(32,2,8),
    backup_worker=(256,32,32), stop=(16,1,8))
_CURRENT = dict(web=(768,80,64), scheduler=(768,80,96), caddy=(128,10,32),
    monitor=(128,10,8), storage_guard=(64,5,8), backup_supervisor=(64,5,8),
    backup_worker=(1536,140,32), stop=(16,1,8))


def _process(value):
    return dict(zip(('memory_mib','cpu_percent','tasks_max'),value))


def _encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def expected_manifest():
    """Return the sole reviewed policy; callers may safely serialize/mutate a copy."""
    return dict(schema_version=1,kind='PAMTrialHostResourcePolicyV1',
        profile_sha256=BASE_PROFILE,rc_manifest_sha256=BASE_RC,month_sha256=MONTH,
        owner_request_sha256=OWNER_REQUEST,hardware_sha256=HARDWARE,
        hardware=dict(host='tencent-pam',logical_cpus=2,memory_total_bytes=3904794624,
            swap_total_bytes=2084564992,disk_total_bytes=63290032128),
        business=_process((2560,160,160)),processes={role:_process(value)for role,value in _CURRENT.items()},
        storage=dict(code_bytes=8*GIB,private_bytes=6*GIB,minimum_free_bytes=10*GIB),
        forecast_bytes=8*GIB,backup_personal_points=32,
        backup_pauses=['pam-scheduler.service','pam-trial-monitor.timer','pam-trial-monitor.service'],
        source_budgets_schedules_month_costs_and_historical_records_preserved=True)


def install_policy(value):
    """Enable only the exact sealed policy; never rewrite profile or accept extras."""
    global _sealed
    try:
        encoded=_encoded(value)
        if type(value)is not dict or encoded!=_encoded(expected_manifest()):
            raise ValueError()
    except (TypeError,ValueError):
        raise ValueError('UNREVIEWED_TRIAL_RESOURCE_POLICY') from None
    if _sealed is not None and _sealed!=encoded:
        raise ValueError('TRIAL_RESOURCE_POLICY_ALREADY_INSTALLED')
    _sealed=encoded


def install_postgresql_storage_policy(config_root, *, rehearsal=False):
    """Enable the explicit PostgreSQL storage bound for this trial only."""
    global _postgresql_storage
    if not enabled():
        raise ValueError('UNREVIEWED_POSTGRESQL_STORAGE_POLICY')
    if rehearsal:
        from pathlib import Path
        from .trial_profile import APPROVED_ROOT, private_bytes
        from hashlib import sha256
        config_root = Path(config_root)
        if (config_root != Path(APPROVED_ROOT) / 'config'
                or sha256(private_bytes(config_root / 'trial-profile.json')).hexdigest() != BASE_PROFILE):
            raise ValueError('UNREVIEWED_POSTGRESQL_STORAGE_POLICY')
    else:
        from .postgresql_production import load_production_postgresql

        if load_production_postgresql(config_root).profile_sha256 != BASE_PROFILE:
            raise ValueError('UNREVIEWED_POSTGRESQL_STORAGE_POLICY')
    _postgresql_storage = 'rehearsal' if rehearsal else 'production'


def enabled(profile=None):
    return (_sealed is not None and (profile is None or
        getattr(profile,'profile_sha256',None)==BASE_PROFILE and getattr(profile,'rc_manifest_sha256',None)==BASE_RC))


def postgresql_backup_uses_disk(*paths, profile=None):
    """Only the sealed production backup and recovery trees use the disk budget."""
    if not enabled(profile) or _postgresql_storage != 'production' or not paths:
        return False
    roots = tuple(Path(APPROVED_ROOT) / 'data' / name for name in POSTGRESQL_BACKUP_DIRECTORIES)
    return all('..' not in Path(path).parts and any(Path(path).is_relative_to(root) for root in roots) for path in paths)


def business_limits(profile=None):
    return _process((2560,160,160) if enabled(profile) else (992,99,160))


def process_limits(role,profile=None):
    if role=='storage_guard' and enabled(profile):
        from pam.jobs import calendar_collection_policy
        if calendar_collection_policy.enabled(profile):return _process((64,20,8))
    if role=='scheduler' and enabled(profile):
        from pam.jobs import collection_scope
        if collection_scope.enabled(profile):return dict(collection_scope._value['process_limits']['scheduler'])
    table=_CURRENT if enabled(profile) else _LEGACY
    if type(role)is not str or role not in table:
        raise ValueError('UNKNOWN_TRIAL_PROCESS_ROLE')
    return _process(table[role])


def storage_limits(profile=None):
    sealed = enabled(profile)
    private = (POSTGRESQL_PRIVATE_BYTES if sealed and _postgresql_storage
               else (6 if sealed else 2) * GIB)
    return dict(code_bytes=(8 if enabled(profile) else 4)*GIB,
        private_bytes=private, minimum_free_bytes=10*GIB)


def actual_private_limit(profile):
    return (storage_limits(profile)['private_bytes'] if enabled(profile)
            else min(profile.backup['max_backup_bytes'], profile.limits['private_bytes']))


def private_capacity_limit(legacy_limit,profile=None,*,backup_paths=()):
    """Fixed quota for legacy roots. The sealed PostgreSQL roots use disk free space."""
    if type(legacy_limit)is not int or legacy_limit<=0:
        raise ValueError('INVALID_LEGACY_PRIVATE_LIMIT')
    if postgresql_backup_uses_disk(*backup_paths, profile=profile):
        return inf
    return storage_limits(profile)['private_bytes'] if enabled(profile) else legacy_limit


def minimum_free_bytes(profile):
    return 10*GIB if enabled(profile) else profile.limits['minimum_free_bytes']


def forecast_limit(profile=None):
    if enabled(profile) and _postgresql_storage:
        return POSTGRESQL_PRIVATE_BYTES
    return (8 if enabled(profile) else 4)*GIB


def quota_matches(text,percent):
    """Compare systemd's real per-second duration, including quotas above 100%."""
    match=re.fullmatch(r'(0|[1-9][0-9]*)(\.[0-9]+)?(us|ms|s)',text) if type(text)is str else None
    if match is None or type(percent)is not int or percent<=0:
        return False
    units={'us':1,'ms':1000,'s':1000000}
    return Decimal(match[1]+(match[2]or''))*units[match[3]]==percent*10000
