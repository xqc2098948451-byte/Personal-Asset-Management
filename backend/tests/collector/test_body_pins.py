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
