"""Explicit resource opt-in changes actual checks, never historical profile bytes."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
from types import SimpleNamespace
import importlib.util
from uuid import UUID

import pytest

from tests.integration.test_trial_monitor import healthy_monitor
from tests.integration.test_trial_profile import trial_layout

GIB = 1024**3
MIB = 1024**2


@pytest.fixture
def policy(monkeypatch):
    from pam.config import trial_resource_policy as resource
    monkeypatch.setattr(resource, '_sealed', None)
    monkeypatch.setattr(resource, '_postgresql_storage', False)
    return resource


def bound_profile(policy, root=None):
    return SimpleNamespace(profile_sha256=policy.BASE_PROFILE, rc_manifest_sha256=policy.BASE_RC,
        test_root=root, backup=dict(max_backup_bytes=2*GIB,max_personal_points=32,market_replacement_limit=40),
        limits=dict(private_bytes=2*GIB,minimum_free_bytes=10*GIB),
        monitor=dict(report_root=str(root/'data/reports') if root else '/reports'))


def test_default_is_legacy_and_install_is_exact_immutable_and_profile_bound(policy):
    assert policy.business_limits() == dict(memory_mib=992,cpu_percent=99,tasks_max=160)
    assert policy.process_limits('backup_worker') == dict(memory_mib=256,cpu_percent=32,tasks_max=32)
    assert policy.storage_limits() == dict(code_bytes=4*GIB,private_bytes=2*GIB,minimum_free_bytes=10*GIB)
    assert policy.forecast_limit() == 4*GIB
    value=policy.expected_manifest()
    policy.install_policy(value)
    policy.install_policy(deepcopy(value))
    value['business']['memory_mib']=1
    assert policy.business_limits() == dict(memory_mib=2560,cpu_percent=160,tasks_max=160)
    assert policy.business_limits(SimpleNamespace(profile_sha256='unknown',rc_manifest_sha256=policy.BASE_RC))['memory_mib']==992
    assert policy.storage_limits(bound_profile(policy))['private_bytes']==6*GIB
    assert policy.forecast_limit()==8*GIB


@pytest.mark.parametrize('field', ['unknown','owner','hardware','cpu','type'])
def test_unreviewed_policy_cannot_enable_any_limit(policy,field):
    value=policy.expected_manifest()
    if field=='unknown':value['extra']=True
    elif field=='owner':value['owner_request_sha256']='0'*64
    elif field=='hardware':value['hardware_sha256']='0'*64
    elif field=='cpu':value['business']['cpu_percent']=161
    else:value['schema_version']=True
    with pytest.raises(ValueError):policy.install_policy(value)
    assert not policy.enabled()
    assert policy.forecast_limit()==4*GIB


def test_process_peak_respects_real_host_and_retains_stop_and_point_count(policy):
    policy.install_policy(policy.expected_manifest())
    expected={'web':(768,80,64),'scheduler':(768,80,96),'caddy':(128,10,32),
        'monitor':(128,10,8),'storage_guard':(64,5,8),'backup_supervisor':(64,5,8),
        'backup_worker':(1536,140,32),'stop':(16,1,8)}
    for role,(memory,cpu,tasks) in expected.items():
        assert policy.process_limits(role)==dict(memory_mib=memory,cpu_percent=cpu,tasks_max=tasks)
    assert sum(policy.process_limits(role)['memory_mib'] for role in
        ('web','caddy','storage_guard','backup_supervisor','backup_worker'))==2560
    with pytest.raises(ValueError):policy.process_limits('arbitrary-role')


@pytest.mark.parametrize('text,percent,want',[('990ms',99,True),('990000us',99,True),
    ('1.6s',160,True),('1600ms',160,True),('1600000us',160,True),('990ms',160,False),
    ('infinity',160,False),('1.61s',160,False)])
def test_systemd_quota_is_compared_to_actual_numeric_limit(policy,text,percent,want):
    assert policy.quota_matches(text,percent) is want


def test_storage_boundary_consumes_the_same_opt_in(policy):
    from pam.config.storage_guard import budget_allowed
    assert not budget_allowed(5*GIB,3*GIB,20*GIB)
    policy.install_policy(policy.expected_manifest())
    assert budget_allowed(8*GIB-1,6*GIB-1,10*GIB)
    for values in ((8*GIB,0,10*GIB),(0,6*GIB,10*GIB),(0,0,10*GIB-1)):
        assert not budget_allowed(*values)


def test_postgresql_restore_capacity_keeps_disk_floor_and_profile_binding(policy, monkeypatch, tmp_path):
    from pam.config import postgresql_production
    from pam.config.storage_guard import budget_allowed

    profile = bound_profile(policy, tmp_path)
    policy.install_policy(policy.expected_manifest())
    monkeypatch.setattr(postgresql_production, 'load_production_postgresql',
                        lambda root: SimpleNamespace(profile_sha256=policy.BASE_PROFILE))
    policy.install_postgresql_storage_policy(tmp_path)

    assert policy.actual_private_limit(profile) == 14 * GIB
    assert policy.forecast_limit(profile) == 14 * GIB
    assert policy.minimum_free_bytes(profile) == 10 * GIB
    assert budget_allowed(8 * GIB - 1, 14 * GIB - 1, 10 * GIB, profile=profile)
    assert not budget_allowed(8 * GIB - 1, 14 * GIB, 10 * GIB, profile=profile)
    assert not budget_allowed(8 * GIB - 1, 13 * GIB, 10 * GIB - 1, profile=profile)
    unknown = SimpleNamespace(profile_sha256='unknown', rc_manifest_sha256=policy.BASE_RC)
    assert policy.storage_limits(unknown)['private_bytes'] == 2 * GIB
    assert policy.forecast_limit(unknown) == 4 * GIB


def test_production_storage_accounts_for_backup_roots_on_the_disk_only(policy, monkeypatch, tmp_path):
    from pam.config import postgresql_production, storage_guard as guard

    profile = bound_profile(policy, tmp_path)
    policy.install_policy(policy.expected_manifest())
    monkeypatch.setattr(policy, 'APPROVED_ROOT', str(tmp_path), raising=False)
    monkeypatch.setattr(guard, 'APPROVED_ROOT', str(tmp_path))
    monkeypatch.setattr(postgresql_production, 'production_postgresql_selected', lambda root: True)
    monkeypatch.setattr(postgresql_production, 'load_production_postgresql',
                        lambda root: SimpleNamespace(profile_sha256=policy.BASE_PROFILE))
    monkeypatch.setattr(guard, '_postgresql_storage', lambda root: None)
    monkeypatch.setattr(guard, 'approved_code_bytes', lambda root: 5)
    monkeypatch.setattr(guard.shutil, 'disk_usage', lambda path: SimpleNamespace(free=12 * GIB))
    packages = tmp_path / 'data/trial-backups-postgresql'
    restores = tmp_path / 'data/trial-restores-postgresql'
    for path, size in ((packages, 7), (restores, 11), (tmp_path / 'data/trial-backups-v2', 13),
                       (tmp_path / 'data/postgresql-16.15', 17), (tmp_path / 'config', 19), (tmp_path / 'secrets', 23)):
        path.mkdir(parents=True)
        (path / 'sample').write_bytes(b'x' * size)

    policy.install_postgresql_storage_policy(tmp_path / 'config')
    assert guard.measure_capacity(tmp_path) == dict(code_bytes=5, private_bytes=72, free_bytes=12 * GIB)
    assert policy.postgresql_backup_uses_disk(packages / '.decrypt-controlled', restores, profile=profile)
    assert not policy.postgresql_backup_uses_disk(packages, tmp_path / 'data/trial-backups-v2', profile=profile)
    assert not policy.postgresql_backup_uses_disk(packages, profile=SimpleNamespace())
    assert not policy.postgresql_backup_uses_disk(packages / '..' / 'other', profile=profile)

    # The same basename as a file must never be excluded from business accounting.
    sample = restores / 'sample'
    sample.unlink()
    restores.rmdir()
    restores.write_bytes(b'x')
    with pytest.raises(ValueError, match='PostgreSQL backup storage must remain'):
        guard.measure_capacity(tmp_path)


def test_production_backup_reserve_uses_physical_headroom(policy, monkeypatch, tmp_path):
    from pam.backup import reservation, trial_v2 as backup
    from pam.config import postgresql_production

    profile = bound_profile(policy, tmp_path)
    policy.install_policy(policy.expected_manifest())
    monkeypatch.setattr(policy, 'APPROVED_ROOT', str(tmp_path), raising=False)
    monkeypatch.setattr(postgresql_production, 'load_production_postgresql',
                        lambda root: SimpleNamespace(profile_sha256=policy.BASE_PROFILE))
    policy.install_postgresql_storage_policy(tmp_path / 'config')
    monkeypatch.setattr(backup, 'connection', SimpleNamespace(vendor='postgresql'))
    business_bytes = 13 * GIB
    monkeypatch.setattr(backup, 'measure_capacity', lambda root: {'private_bytes': business_bytes})
    usage = SimpleNamespace(free=13 * GIB)
    monkeypatch.setattr(backup.shutil, 'disk_usage', lambda path: usage)
    packages = tmp_path / 'data/trial-backups-postgresql'
    restores = tmp_path / 'data/trial-restores-postgresql'
    assert backup._capacity(profile, packages, restores, reserve=2 * GIB) == business_bytes
    assert reservation.reserved_capacity(backup._capacity, profile, packages, restores, reserve=2 * GIB) == business_bytes
    usage.free = 11 * GIB
    for check in (backup._capacity, lambda *args, **kwargs: reservation.reserved_capacity(backup._capacity, *args, **kwargs)):
        with pytest.raises(backup.TrialBackupError, match='TRIAL_MINIMUM_FREE_CAPACITY'):
            check(profile, packages, restores, reserve=2 * GIB)
    with pytest.raises(backup.TrialBackupError, match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        backup._capacity(profile, packages, tmp_path / 'data/trial-restores-v2', reserve=2 * GIB)
    business_bytes = 14 * GIB
    with pytest.raises(backup.TrialBackupError, match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        backup._capacity(profile, packages, restores, reserve=2 * GIB)


@pytest.mark.parametrize(('personal', 'market', 'legacy_error'), [
    (32, 0, 'TRIAL_PERSONAL_POINT_CAPACITY'),
    (0, 2, 'TRIAL_MARKET_REPLACEMENT_CAPACITY'),
])
def test_backup_count_limits_only_apply_to_legacy_sqlite(policy, monkeypatch, tmp_path, personal, market, legacy_error):
    from pam.backup import trial_v2 as backup

    profile = bound_profile(policy, tmp_path)
    profile.backup['market_replacement_limit'] = 2
    packages = tmp_path / 'data/packages'
    restores = tmp_path / 'data/restores'
    monkeypatch.setattr(backup, '_personal_count', lambda root: personal)
    monkeypatch.setattr(backup, '_components', lambda root: [(None, 'MARKET_LATEST', None)] * market)
    monkeypatch.setattr(backup, 'measure_capacity', lambda root: {'private_bytes': 0})
    usage = SimpleNamespace(free=11 * GIB)
    monkeypatch.setattr(backup.shutil, 'disk_usage', lambda path: usage)

    monkeypatch.setattr(backup, 'connection', SimpleNamespace(vendor='sqlite'))
    with pytest.raises(backup.TrialBackupError, match=legacy_error):
        backup._capacity(profile, packages, restores, reserve=1, new_point=True)

    monkeypatch.setattr(backup, 'connection', SimpleNamespace(vendor='postgresql'))
    assert backup._capacity(profile, packages, restores, reserve=1, new_point=True) == 0
    with pytest.raises(backup.TrialBackupError, match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        backup._capacity(profile, packages, restores, reserve=3 * GIB, new_point=True)
    usage.free = 10 * GIB
    with pytest.raises(backup.TrialBackupError, match='TRIAL_MINIMUM_FREE_CAPACITY'):
        backup._capacity(profile, packages, restores, reserve=1, new_point=True)


def test_monitor_preserves_actual_memory_and_verifies_new_quota(policy,monkeypatch,healthy_monitor):
    from pam.config import trial_monitor as monitor
    profile,now,system,db=healthy_monitor
    original=profile
    class BoundProfile:
        profile_sha256=policy.BASE_PROFILE
        rc_manifest_sha256=policy.BASE_RC
        def __getattr__(self,name):return getattr(original,name)
    profile=BoundProfile()
    for path in Path(profile.monitor['report_root']).glob('trial-backup-*.json'):
        receipt=json.loads(path.read_bytes());receipt['rc_manifest_sha256']=policy.BASE_RC
        path.write_text(json.dumps(receipt),encoding='utf-8')
    result=SimpleNamespace(stdout='MemoryCurrent=800000000\nMemoryPeak=900000000\nCPUUsageNSec=123\nMemoryMax=2684354560\nCPUQuotaPerSecUSec=1.6s\n')
    def run(argv,**kwargs):
        if 'pam-trial.slice' in argv:return result
        return SimpleNamespace(stdout='LoadState=loaded\nActiveState=active\nResult=success\nNRestarts=0\n')
    monkeypatch.setattr(monitor.subprocess,'run',run)
    monkeypatch.setattr(monitor, 'measure_capacity',
                        lambda root: dict(code_bytes=5*GIB, private_bytes=2*GIB, free_bytes=20*GIB))
    monkeypatch.setattr(monitor,'_tls_alive',lambda *args:dict(alive=True,not_after=(now+timedelta(days=2)).isoformat()))
    assert monitor.read_system(profile,now=now)['resources']['quota_verified'] is False
    policy.install_policy(policy.expected_manifest())
    observed=monitor.read_system(profile,now=now)
    assert observed['resources']['MemoryMax']==2560*MIB
    assert observed['resources']['quota_verified'] is True
    # Classification uses the same configured limit; an old-kernel observation
    # may not become healthy just because the opt-in was installed.
    assert monitor.collect_trial_status(profile,now=now,system_reader=lambda *a,**k:observed,
        db_reader=lambda *a,**k:db)['status']=='HEALTHY'
    observed['resources'].update(MemoryMax=992*MIB,quota_verified=True)
    assert monitor.collect_trial_status(profile,now=now,system_reader=lambda *a,**k:observed,
        db_reader=lambda *a,**k:db)['status']!='HEALTHY'


def test_bridge_argv_keeps_base_redirect_shape_but_requests_real_worker_limit(policy):
    from pam.config import trial_backup_bridge as bridge
    from pam.config.trial_profile import RUNNING_RELEASE
    operation=UUID('00000000-0000-4000-8000-000000000001')
    assert bridge.RELEASE==RUNNING_RELEASE
    legacy=bridge.child_argv('daily',operation,4321)
    assert 'MemoryMax=256M' in legacy and 'CPUQuota=32%' in legacy
    policy.install_policy(policy.expected_manifest())
    current=bridge.child_argv('daily',operation,4321)
    assert 'MemoryMax=1536M' in current and 'CPUQuota=140%' in current and 'TasksMax=32' in current
    assert current.count(str(RUNNING_RELEASE/'backend/pam/config/trial_backup_bridge.py'))==1
    assert bridge.worker_argv('daily').count(str(RUNNING_RELEASE/'backend/manage.py'))==1


@pytest.mark.parametrize('active,memory,cpu,accept',[(False,256,32,True),(False,1536,140,False),
    (True,1536,140,True),(True,256,32,False)])
def test_worker_proof_validates_and_retains_observed_kernel_values(policy,monkeypatch,active,memory,cpu,accept):
    from pam.config import trial_backup_bridge as bridge
    if active:policy.install_policy(policy.expected_manifest())
    operation=UUID('00000000-0000-4000-8000-000000000001')
    actual_group='/test/pam-trial.slice/'+bridge.scope_name(operation)
    actual_limits=dict(memory_max_bytes=memory*MIB,cpu_quota_percent=cpu,tasks_max=32)
    class ProcPath:
        def __init__(self,*parts):self.value='/'.join(str(part).rstrip('/')for part in parts)
        def stat(self):return SimpleNamespace(st_uid=1006,st_ino=bridge.NETNS)
        def read_text(self):
            if self.value=='/proc/self/status':return 'NoNewPrivs:\t1\nCapEff:\t0\nUid:\t1006 1006 1006 1006\n'
            if self.value=='/proc/net/route':return 'Iface Destination Gateway Flags\n'
            if self.value=='/proc/net/ipv6_route':return ''
            raise AssertionError('Unexpected proc read '+self.value)
    class Prctl:
        def __call__(self,*args):return 0
    class ObserverLoader:
        def create_module(self,spec):return None
        def exec_module(self,module):module._observe_cgroup_limits=lambda:(actual_group,actual_limits)
    monkeypatch.setattr(bridge,'Path',ProcPath)
    monkeypatch.setattr(bridge.sys,'platform','linux')
    monkeypatch.setattr(bridge.os,'getuid',lambda:1006,raising=False)
    monkeypatch.setattr(bridge.os,'geteuid',lambda:1006,raising=False)
    monkeypatch.setattr(bridge.ctypes,'CDLL',lambda *args,**kwargs:SimpleNamespace(prctl=Prctl()))
    monkeypatch.setattr(bridge,'group',lambda:actual_group)
    monkeypatch.setattr(bridge,'show',lambda unit:dict(MainPID='4321',ActiveState='active'))
    monkeypatch.setenv('PAM_TEST_CGROUP_VIEW_PID','4321')
    monkeypatch.setattr(bridge.importlib.util,'spec_from_file_location',
        lambda name,path:importlib.util.spec_from_loader(name,ObserverLoader()))
    monkeypatch.setitem(bridge.sys.modules,'_pam_backup_kernel_observer',None)
    if accept:
        proof=bridge.worker_isolation('daily',operation,4321)
        assert proof['limits'] is actual_limits
        assert proof['limits']==dict(memory_max_bytes=memory*MIB,cpu_quota_percent=cpu,tasks_max=32)
    else:
        with pytest.raises(bridge.BridgeRejected,match='BACKUP_WORKER_KERNEL'):
            bridge.worker_isolation('daily',operation,4321)


def test_capacity_uses_six_gib_actual_without_mutating_original_profile(policy,tmp_path,monkeypatch):
    from pam.backup import trial_v2
    from pam.backup.trial import TrialBackupError
    for name in ('data','config','secrets'):(tmp_path/name).mkdir()
    profile=bound_profile(policy,tmp_path);packages=tmp_path/'data/packages';restores=tmp_path/'data/restores'
    for path in (packages,restores,tmp_path/'data/reports'):path.mkdir()
    monkeypatch.setattr(trial_v2,'directory_bytes',lambda path:5*GIB if path.name=='data' else 0)
    monkeypatch.setattr(trial_v2.shutil,'disk_usage',lambda path:SimpleNamespace(free=30*GIB))
    with pytest.raises(TrialBackupError):trial_v2._capacity(profile,packages,restores,reserve=0)
    policy.install_policy(policy.expected_manifest())
    assert trial_v2._capacity(profile,packages,restores,reserve=GIB)==5*GIB
    with pytest.raises(TrialBackupError):trial_v2._capacity(profile,packages,restores,reserve=GIB+1)
    monkeypatch.setattr(trial_v2,'_personal_count',lambda root:32)
    with pytest.raises(TrialBackupError,match='PERSONAL_POINT'):
        trial_v2._capacity(profile,packages,restores,reserve=0,new_point=True)
    assert profile.backup['max_backup_bytes']==2*GIB and profile.limits['private_bytes']==2*GIB


def test_reservation_eight_gib_forecast_keeps_original_actual_and_points_guard(policy,tmp_path,monkeypatch):
    from pam.backup.reservation import reserved_capacity
    from pam.backup.trial import TrialBackupError
    profile=bound_profile(policy,tmp_path)
    monkeypatch.setattr('pam.backup.reservation.shutil.disk_usage',lambda path:SimpleNamespace(free=30*GIB))
    def original(*args,**kwargs):
        assert kwargs==dict(reserve=0,new_point=False)
        return 5*GIB
    with pytest.raises(TrialBackupError):reserved_capacity(original,profile,tmp_path,tmp_path,reserve=GIB)
    policy.install_policy(policy.expected_manifest())
    assert reserved_capacity(original,profile,tmp_path,tmp_path,reserve=3*GIB)==5*GIB
    with pytest.raises(TrialBackupError):reserved_capacity(original,profile,tmp_path,tmp_path,reserve=3*GIB+1)
    def points(*args,**kwargs):raise TrialBackupError('TRIAL_PERSONAL_POINT_CAPACITY')
    with pytest.raises(TrialBackupError,match='PERSONAL_POINT'):
        reserved_capacity(points,profile,tmp_path,tmp_path,reserve=1,new_point=True)
