import pytest
import os
from tests.collector.test_body_write_intents import api, prepared, wire, context, BODY
from tests.collector.test_retention_foundation import env, market_template


def test_source05_empty_raw_publication_is_atomic_and_idempotent_without_business_facts(env):
    mod, facade = api()
    from pam.market.models import RawBodyWriteIntent
    evidence = facade.store_source05(wire(),store=env['store'],**context())
    intent = RawBodyWriteIntent.objects.get(published_evidence=evidence)
    assert intent.state == 'PUBLISHED' and evidence.as_of_date is None
    assert evidence.source.validation_status == 'NOT_VALIDATED'
    assert env['store'].read(evidence.body_id) == BODY
    assert mod.publish_intent(intent.pk,env['store'],BODY).pk == evidence.pk
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'PUBLISHED'
    assert RawBodyWriteIntent.objects.count() == env['m'].RawBody.objects.count() == env['m'].RawMarketEvidence.objects.count() == 1
    pins = env['m'].RetentionPin.objects.all()
    assert pins.count() == 1 and pins[0].durable and pins[0].expires_at is None
    assert pins[0].owner_id == 'SOURCE05_SOURCE_VALIDATION' and pins[0].target_kind == 'body'
    assert pins[0].scope['intent'] == str(intent.pk) and pins[0].scope['evidence'] == str(evidence.pk)
    assert env['m'].Observation.objects.count() == env['m'].SourceAdmission.objects.count() == 0


@pytest.mark.parametrize('stage',['body','evidence','pin','linkage'])
def test_publication_rollback_leaves_prepared_file_and_reconciles_once(env,monkeypatch,stage):
    mod, _ = api()
    from pam.market.models import RawBodyWriteIntent
    intent = prepared(env)
    if stage == 'linkage':
        original = mod._mark_published
        def fail(*a,**k):
            original(*a,**k)
            raise RuntimeError('synthetic rollback')
        monkeypatch.setattr(mod,'_mark_published',fail)
    else:
        manager = {'body':env['m'].RawBody,'evidence':env['m'].RawMarketEvidence,'pin':env['m'].RetentionPin}[stage].objects
        original = manager.create
        def fail(*a,**k):
            original(*a,**k)
            raise RuntimeError('synthetic rollback')
        monkeypatch.setattr(manager,'create',fail)
    with pytest.raises(RuntimeError):
        mod.publish_intent(intent.pk,env['store'],BODY)
    intent.refresh_from_db()
    assert intent.state == 'PREPARED' and intent.published_evidence_id is None
    assert env['m'].RawBody.objects.count() == env['m'].RawMarketEvidence.objects.count() == env['m'].RetentionPin.objects.count() == 0
    assert env['store']._read_bytes(intent.response_sha256) == BODY
    monkeypatch.undo()
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'PUBLISHED'
    assert env['m'].RawMarketEvidence.objects.count() == env['m'].RetentionPin.objects.count() == 1


def test_same_hash_preserves_distinct_request_provenance_and_publications(env):
    mod, _ = api()
    intents = [prepared(env,'2026-10-12'),prepared(env,'2026-10-13')]
    a = mod.publish_intent(intents[0].pk,env['store'],BODY)
    b = mod.reconcile_intent(intents[1].pk,env['store']).published_evidence
    assert a.pk != b.pk and a.body_id == b.body_id
    assert env['m'].RawBody.objects.count() == 1
    assert env['m'].RawMarketEvidence.objects.count() == env['m'].RetentionPin.objects.count() == 2
    assert mod.publish_intent(intents[1].pk,env['store'],BODY).pk == b.pk


def test_full_synthetic_strict_row_is_raw_only(env):
    import json
    from tests.collector.test_source05_security import synthetic
    response=wire(json.dumps(synthetic()).encode())
    evidence=api()[1].store_source05(response,store=env['store'],**context())
    assert evidence.as_of_date is None and evidence.source.validation_status=='NOT_VALIDATED'
    assert env['store'].read(evidence.body_id)==response.body
    assert env['m'].Observation.objects.count()==env['m'].BondSourceAdmission.objects.count()==0


@pytest.mark.parametrize('damage',['missing','corrupt'])
@pytest.mark.parametrize('entrypoint',['publish','reconcile'])
def test_finalizer_rechecks_own_target_after_root_audit_and_persists_hold(env,monkeypatch,damage,entrypoint):
    mod,_=api();intent=prepared(env);store=env['store'];target=store.path(intent.response_sha256)
    if entrypoint=='reconcile':store.write(BODY)
    root_inode=store.root.stat().st_ino;original_listdir=os.listdir;fired=[]
    def listdir(path):
        if isinstance(path,int) and os.fstat(path).st_ino==root_inode and not fired:
            fired.append(True)
            if damage=='missing':target.unlink()
            else:target.write_bytes(b'corrupt after durable readback')
        return original_listdir(path)
    monkeypatch.setattr(os,'listdir',listdir)
    try:
        if entrypoint=='publish':mod.publish_intent(intent.pk,store,BODY)
        else:mod.reconcile_intent(intent.pk,store)
    except ValueError:pass
    intent.refresh_from_db()
    assert fired and intent.state=='BLOCKED_INTEGRITY'
    assert intent.published_evidence_id is None
    assert env['m'].RawBody.objects.count()==env['m'].RawMarketEvidence.objects.count()==env['m'].RetentionPin.objects.count()==0
    target.write_bytes(BODY)
    with pytest.raises(ValueError):mod.publish_intent(intent.pk,store,BODY)
