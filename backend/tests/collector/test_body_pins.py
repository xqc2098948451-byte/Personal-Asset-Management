import pytest
from tests.collector.test_retention_foundation import env, market_template, add, NOW


def test_direct_body_pin_does_not_require_observation_and_invalidates_prune(env):
    from pam.market.retention import pin_body
    evidence=env['e'].archive(env['source'],env['store'],b'pin-only',fetched_at=NOW,
        mime_type='text/xml',request_path='/fixture',parser_version='test')
    group=pin_body('test-owner','explicit-validation',evidence.body_id,pin_class='SOURCE_VALIDATION',reason='test',durable=True)
    assert env['m'].Observation.objects.count()==0
    assert env['m'].RetentionPin.objects.get(group=group).target_kind=='body'
    assert not env['service'].body_candidate(evidence.body_id,NOW).eligible


@pytest.mark.parametrize('resolver',[True,None,'exception'])
def test_direct_pin_unknown_or_active_owner_cannot_release(env,resolver):
    from pam.market.retention import pin_body,release_pin_group
    row=add(env)
    group=pin_body('test-owner','validation',row.evidence.body_id,pin_class='SOURCE_VALIDATION',reason='test',durable=True)
    def resolve(reference):
        if resolver=='exception':raise RuntimeError('unknown')
        return resolver
    env['owners'].resolvers['test-owner']=resolve
    with pytest.raises(ValueError):release_pin_group(group,'test-owner','explicit retirement',env['owners'])
    env['owners'].resolvers['test-owner']=lambda reference:False
    assert release_pin_group(group,'test-owner','explicit retirement',env['owners']).group==group


def test_new_direct_pin_invalidates_preselected_gc_generation(env):
    from pam.market.retention import pin_body
    row=add(env)
    decision=env['service'].body_candidate(row.evidence.body_id,NOW)
    assert decision.eligible
    pin_body('test-owner','new-validation',row.evidence.body_id,pin_class='SOURCE_VALIDATION',reason='test',durable=True)
    assert not env['service'].prune_body(decision)
    assert env['store'].read(row.evidence.body_id)==b'official-fixture'


def test_source05_owner_supports_existing_scope_protocol_and_legacy_gc(env):
    from tests.collector.test_body_write_intents import api,wire,context
    mod,facade=api();legacy=add(env)
    facade.store_source05(wire(),store=env['store'],**context())
    assert not env['service'].body_candidate(legacy.evidence.body_id,NOW).eligible
    mod.register_source05_validation_owner(env['owners'])
    assert env['owners'].resolve(mod.OWNER,'__protection_scope__') is True
    assert env['owners'].resolve(mod.OWNER,'unknown-reference') is None
    assert env['service'].body_candidate(legacy.evidence.body_id,NOW).eligible
    pin=env['m'].RetentionPin.objects.get(owner_id=mod.OWNER)
    assert env['owners'].resolve(mod.OWNER,pin.reference) is True
