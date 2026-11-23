"""Real low-level capacity guards; never invoke age, backup or restore execution."""
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID
import os

import pytest

GIB=1024**3


@pytest.fixture
def resource(monkeypatch):
    from pam.config import trial_resource_policy as policy
    monkeypatch.setattr(policy,'_sealed',None)
    return policy


BOUNDARIES=[(False,2*GIB+1,False),(True,2*GIB+1,True),(True,6*GIB+1,False)]


@pytest.mark.parametrize('active,total,allowed',BOUNDARIES)
def test_root_enumeration_uses_effective_limit_without_weakening_identity(resource,tmp_path,monkeypatch,active,total,allowed):
    from pam.backup import split_market
    from pam.backup.package import BackupInvalid
    if active:resource.install_policy(resource.expected_manifest())
    item=tmp_path/'retained.bin';item.write_bytes(b'x')
    original=os.stat
    def measured(path,*args,**kwargs):
        info=original(path,*args,**kwargs)
        if Path(path)==item:
            return SimpleNamespace(st_mode=info.st_mode,st_nlink=info.st_nlink,st_size=total,
                st_file_attributes=getattr(info,'st_file_attributes',0))
        return info
    monkeypatch.setattr(split_market.os,'stat',measured)
    if allowed:assert split_market._root_size(tmp_path)==total
    else:
        with pytest.raises(BackupInvalid):split_market._root_size(tmp_path)


@pytest.mark.parametrize('module_name',['split_market','retirement'])
@pytest.mark.parametrize('active,total,allowed',BOUNDARIES)
def test_split_and_retirement_reservation_keep_same_real_limit(resource,tmp_path,monkeypatch,module_name,active,total,allowed):
    from pam.backup import split_market,retirement
    from pam.backup.package import BackupInvalid
    if active:resource.install_policy(resource.expected_manifest())
    monkeypatch.setattr(split_market.shutil,'disk_usage',lambda root:SimpleNamespace(free=100*GIB))
    module=split_market if module_name=='split_market' else retirement
    capacity=module._PrivateCapacity(tmp_path)
    if allowed:
        capacity.reserve(total)
        assert capacity.used==total
    else:
        with pytest.raises(BackupInvalid):capacity.reserve(total)
        assert capacity.used==0


class NextWriteBoundary(RuntimeError):
    """Capacity passed; stop before creating scratch or executing any transport."""


@pytest.mark.parametrize('active,total,allowed',BOUNDARIES)
def test_attachment_capacity_guard_stops_before_opening_restore_database(resource,tmp_path,monkeypatch,active,total,allowed):
    from pam.backup import split_market as module
    from pam.backup.restore import RestoreInvalid
    if active:resource.install_policy(resource.expected_manifest())
    packages,restores=tmp_path/'packages',tmp_path/'restores'
    packages.mkdir();restores.mkdir();target=restores/'target';target.mkdir()
    database=target/'database.sqlite3';database.write_bytes(b'x')
    marker=dict(scheduler=False,collectors=False,external_requests=False,backup_publication=False,market_state='MISSING')
    (target/'RESTORE_DISABLED.json').write_bytes(module.personal.canonical(marker))
    owner=SimpleNamespace(pk=1)
    primary=SimpleNamespace(pk=UUID('00000000-0000-4000-8000-000000000001'),status='READY',owner_id=1)
    market=SimpleNamespace(pk=UUID('00000000-0000-4000-8000-000000000002'),status='READY',owner_id=1)
    for row in (primary,market):row.package_name=row.pk.hex;(packages/row.package_name).mkdir()
    rows={primary.pk:primary,market.pk:market}
    monkeypatch.setattr(module,'BackupRecord',SimpleNamespace(objects=SimpleNamespace(get=lambda pk:rows[pk])))
    pm=dict(personal_hash='a'*64,snapshot_id=str(primary.pk),source_snapshot_sha256='b'*64,schema_hash='c'*64)
    proof=SimpleNamespace(integrity=dict(pm))
    attempt=SimpleNamespace(save=lambda **kwargs:None)
    manager=SimpleNamespace(create=lambda **kwargs:attempt,
        filter=lambda **kwargs:SimpleNamespace(order_by=lambda *args:[proof]))
    monkeypatch.setattr(module,'RestoreTestRecord',SimpleNamespace(objects=manager))
    monkeypatch.setattr(module,'load_personal',lambda *args:(pm,{}))
    monkeypatch.setattr(module,'_load_market',lambda *args:({'schema_version':1,'bodies':{}},{}))
    monkeypatch.setattr(module,'connection',SimpleNamespace(in_atomic_block=False))
    # Real one-byte target + manifest allowance = 1MiB+2 coexistence peak.
    monkeypatch.setattr(module,'_root_size',lambda root:total-1048578 if root==packages else 0)
    monkeypatch.setattr(module.shutil,'disk_usage',lambda root:SimpleNamespace(free=100*GIB))
    monkeypatch.setattr(module.sqlite3,'connect',lambda *args,**kwargs:(_ for _ in ()).throw(NextWriteBoundary()))
    expected=NextWriteBoundary if allowed else RestoreInvalid
    with pytest.raises(expected):module._attach_latest_market_locked(market,packages,restores,'target',personal_record=primary,owner=owner)
    assert database.read_bytes()==b'x' and {path.name for path in target.iterdir()}=={'database.sqlite3','RESTORE_DISABLED.json'}


def prewrite_encryption_environment(module,tmp_path,monkeypatch,used):
    packages=tmp_path/'packages';restores=tmp_path/'restores'
    packages.mkdir();restores.mkdir()
    record=SimpleNamespace(pk=UUID('00000000-0000-4000-8000-000000000001'),owner_id=1,
        package_name='00000000000040008000000000000001',encrypted_sha256='',recipient_fingerprint='')
    monkeypatch.setattr(module,'_durable',lambda row:row)
    monkeypatch.setattr(module,'_root_size',lambda root:used if root==packages else 0)
    monkeypatch.setattr(module.shutil,'disk_usage',lambda root:SimpleNamespace(free=100*GIB))
    monkeypatch.setattr(module.tempfile,'TemporaryDirectory',lambda *args,**kwargs:(_ for _ in ()).throw(NextWriteBoundary()))
    monkeypatch.setattr(module,'_age',lambda *args,**kwargs:(_ for _ in ()).throw(AssertionError('CRYPTO_MUST_NOT_EXECUTE')))
    return record,packages,restores


@pytest.mark.parametrize('active,total,allowed',BOUNDARIES)
def test_encrypt_capacity_guard_reaches_only_next_boundary_under_new_limit(resource,tmp_path,monkeypatch,active,total,allowed):
    from pam.backup import split_encryption as module
    if active:resource.install_policy(resource.expected_manifest())
    # Empty validated file vector + 1MiB manifest allowance produces 18MiB
    # coexistence peak. No plaintext, tar or ciphertext is constructed here.
    record,packages,_=prewrite_encryption_environment(module,tmp_path,monkeypatch,total-18*1024**2)
    monkeypatch.setattr(module,'_validated',lambda *args:('PERSONAL',{'component':'PERSONAL','files':{}}))
    expected=NextWriteBoundary if allowed else module.EncryptionError
    with pytest.raises(expected):
        module.encrypt_split_package.__wrapped__(record,packages,'age1'+'q'*58)
    assert list(packages.iterdir())==[]


@pytest.mark.parametrize('active,total,allowed',BOUNDARIES)
def test_decrypt_capacity_guard_reaches_only_next_boundary_under_new_limit(resource,tmp_path,monkeypatch,active,total,allowed):
    from pam.backup import split_encryption as module
    if active:resource.install_policy(resource.expected_manifest())
    record,packages,restores=prewrite_encryption_environment(module,tmp_path,monkeypatch,total-2048)
    identity=tmp_path/'identity.txt';identity.write_bytes(b'CONTROLLED_TEST_IDENTITY_NEVER_READ_BY_TRANSPORT');identity.chmod(0o600)
    monkeypatch.setattr(module,'_cipher_receipt',lambda *args:(packages/'unread.age',{'cipher_size':1024}))
    attempt=SimpleNamespace(save=lambda **kwargs:None)
    monkeypatch.setattr(module,'RestoreTestRecord',SimpleNamespace(objects=SimpleNamespace(create=lambda **kwargs:attempt)))
    expected=NextWriteBoundary if allowed else module.EncryptionError
    with pytest.raises(expected):
        with module._decrypted_locked([record],packages,restores,identity,'AGE_FORBIDDEN'):
            raise AssertionError('No decrypt body may execute')
    assert list(packages.iterdir())==[] and list(restores.iterdir())==[]
