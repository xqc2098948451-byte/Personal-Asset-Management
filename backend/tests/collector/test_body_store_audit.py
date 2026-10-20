import hashlib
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
