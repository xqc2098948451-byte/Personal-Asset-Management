import hashlib
import os
import pytest
from tests.collector.test_body_write_intents import api, prepared, BODY
from tests.collector.test_retention_foundation import env, market_template


def test_read_only_root_audit_tracks_prepared_and_published(env):
    mod,_=api(); intent=prepared(env)
    env['store'].write(BODY)
    before={str(p):p.read_bytes() for p in env['store'].root.rglob('*') if p.is_file()}
    assert mod.audit_store(env['store'])['ok']
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'PUBLISHED'
    assert mod.audit_store(env['store'])['ok']
    assert before=={str(p):p.read_bytes() for p in env['store'].root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('artifact',['untracked','temp','malformed','corrupt','symlink'])
def test_root_audit_reports_unknown_without_delete_or_import(env,tmp_path,artifact):
    mod,_=api()
    identity=hashlib.sha256(BODY).hexdigest()
    path=env['store'].path(identity);path.parent.mkdir()
    if artifact=='temp':path=path.with_name(identity+'.'+'a'*32+'.tmp')
    if artifact=='malformed':path=path.with_name('unknown')
    if artifact=='symlink':
        other=tmp_path/'other';other.write_bytes(BODY);path.symlink_to(other)
    else:path.write_bytes(b'wrong' if artifact=='corrupt' else BODY)
    report=mod.audit_store(env['store'])
    assert not report['ok'] and report['issues']
    assert path.is_symlink() or path.exists()
    assert env['m'].RawBody.objects.count()==env['m'].RawMarketEvidence.objects.count()==0
    if artifact=='untracked':assert 'UNTRACKED_BODY_INTEGRITY_FAILURE' in str(report)
    if artifact=='temp':assert 'TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION' in str(report)


@pytest.mark.skipif(os.name!='posix',reason='Linux descriptor identity qualification')
@pytest.mark.parametrize('replacement',['root','shard'])
def test_audit_detects_directory_replaced_after_descriptor_open(env,tmp_path,monkeypatch,replacement):
    mod,_=api();store=env['store'];body=b'untracked directory replacement'
    identity=hashlib.sha256(body).hexdigest();target=store.path(identity);target.parent.mkdir()
    replaced=store.root if replacement=='root' else target.parent
    original_inode=replaced.stat().st_ino
    displaced=tmp_path/'displaced';original_listdir=os.listdir;fired=[]
    def listdir(path):
        if isinstance(path,int) and os.fstat(path).st_ino==original_inode and not fired:
            fired.append(True);replaced.rename(displaced);replaced.mkdir(mode=0o700)
            target.parent.mkdir(exist_ok=True);target.write_bytes(body)
        return original_listdir(path)
    monkeypatch.setattr(os,'listdir',listdir)
    report=mod.audit_store(store)
    assert fired and not report['ok']
    assert target.read_bytes()==body
    assert env['m'].RawBody.objects.count()==env['m'].RawMarketEvidence.objects.count()==0
