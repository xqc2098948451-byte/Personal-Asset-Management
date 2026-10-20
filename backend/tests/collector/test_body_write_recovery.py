import os
import pytest
from tests.collector.test_body_write_intents import api, prepared, BODY
from tests.collector.test_retention_foundation import env, market_template, add, NOW


def test_no_file_close_fences_delayed_writer(env):
    mod, _ = api(); intent = prepared(env)
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'CLOSED_NO_BODY'
    with pytest.raises(ValueError):mod.publish_intent(intent.pk,env['store'],BODY)
    assert list(env['store'].root.iterdir()) == []


@pytest.mark.parametrize('damage',['hash','size','symlink','hardlink','shard_symlink'])
def test_corrupt_unsafe_targets_hold_without_delete_overwrite_or_unblock(env,tmp_path,damage):
    mod, _ = api(); intent = prepared(env)
    target = env['store'].path(intent.response_sha256)
    target.parent.mkdir()
    if damage == 'symlink':
        other=tmp_path/'other';other.write_bytes(BODY);target.symlink_to(other)
    elif damage == 'hardlink':
        other=tmp_path/'other';other.write_bytes(BODY);os.link(other,target)
    elif damage == 'shard_symlink':
        target.parent.rmdir(); other=tmp_path/'other';other.mkdir();target.parent.symlink_to(other,target_is_directory=True)
    else:target.write_bytes(b'wrong' if damage=='hash' else BODY+b'x')
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'BLOCKED_INTEGRITY'
    assert os.path.lexists(target.parent)
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'BLOCKED_INTEGRITY'
    with pytest.raises(ValueError):mod.publish_intent(intent.pk,env['store'],BODY)
    assert env['m'].RawMarketEvidence.objects.count() == 0


def test_prepared_and_hold_invalidate_prune_decision(env):
    mod, _ = api()
    row = add(env, body=BODY)
    decision = env['service'].body_candidate(row.evidence.body_id,NOW)
    assert decision.eligible
    intent = prepared(env)
    assert not env['service'].body_candidate(row.evidence.body_id,NOW).eligible
    assert not env['service'].prune_body(decision)
    env['store'].path(intent.response_sha256).write_bytes(b'wrong')
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'BLOCKED_INTEGRITY'
    assert not env['service'].body_candidate(row.evidence.body_id,NOW).eligible


def test_missing_present_is_integrity_hold_not_no_body_close(env):
    mod,_=api(); row=add(env,body=BODY); intent=prepared(env)
    env['store'].path(row.evidence.body_id).unlink()
    assert mod.reconcile_intent(intent.pk,env['store']).state == 'BLOCKED_INTEGRITY'


def test_pruned_body_uses_guarded_rebuild_and_pruning_blocks_prepare(env,monkeypatch):
    mod,facade=api()
    from tests.collector.test_body_write_intents import wire,context,assert_zero
    row=add(env,body=BODY)
    decision=env['service'].body_candidate(row.evidence.body_id,NOW)
    assert decision.eligible
    assert env['service'].prune_body(decision)
    assert env['m'].RawBody.objects.get().availability=='PRUNED'
    intent=prepared(env)
    evidence=mod.publish_intent(intent.pk,env['store'],BODY)
    assert evidence.body.availability=='PRESENT' and env['m'].RawBody.objects.count()==1


def test_pruning_interruption_blocks_new_intent(env,monkeypatch):
    from tests.collector.test_body_write_intents import wire,context
    row=add(env,body=BODY)
    decision=env['service'].body_candidate(row.evidence.body_id,NOW)
    def interrupted(*args):raise RuntimeError('synthetic prune interruption')
    monkeypatch.setattr(env['store'],'_remove',interrupted)
    with pytest.raises(RuntimeError):env['service'].prune_body(decision)
    assert env['m'].RawBody.objects.get().availability=='PRUNING'
    with pytest.raises(ValueError):api()[1].prepare_source05(wire(),**context())
    assert env['m'].RawBodyWriteIntent.objects.count()==0
