"""New strategy weights affect only captures that name that immutable version."""
from datetime import timedelta
from decimal import Decimal

from tests.calculation.test_publication import publication_env, capture, env, market_template


def test_capture_binds_duration_target_and_weight_configuration_without_rewriting_old_run(publication_env,monkeypatch):
    from django.conf import settings
    from pam.core.transactions import read_generation
    from pam.core.values import utc_now
    from pam.market.yield_store import publish_bundle
    from pam.market.weighted_yield import benchmark_for_strategy
    from pam.calculation.publication import calculate
    from pam.strategy.service import preview,create_version
    from tests.market.test_yield_store import actual_bundle,CAPTURED
    from tests.unit.test_strategy_schema import configured_candidate
    e=publication_env
    monkeypatch.setattr(settings,'PAM_AUTH_KEY_CONFIGURED',True)
    e['owner'].username='owner';e['owner'].save(update_fields=['username'])
    bundle=publish_bundle(*actual_bundle(),captured_at=CAPTURED)
    at=utc_now()+timedelta(seconds=1)
    old=capture(e,calculation_closure_enabled=True,yield_benchmark_id=bundle.pk,valuation_at=at,valuation_date=at.date())
    old_values=dict(calculate(old).metrics)
    value=configured_candidate()
    for key,number in {'target':'2.4','lower':'1','upper':'3'}.items():value['parameters']['bond.duration.'+key]['value']=number
    proposed=preview(candidate=value,base_version=str(e['strategy'].pk),base_generation=read_generation(),actor=e['owner'],session_key='capture-v3')
    version=create_version(**{key:proposed[key]for key in('candidate','base_version','base_generation','preview_id','content_hash','challenge')},actor=e['owner'],session_key='capture-v3',idempotency_key='capture-v3').version
    new=capture(e,strategy_version_id=version.pk,calculation_closure_enabled=True,yield_benchmark_id=bundle.pk,valuation_at=at,valuation_date=at.date())
    new_values=dict(calculate(new).metrics)
    assert new_values['bond_reference.duration_target'].value==Decimal('2.4')
    expected=Decimal(benchmark_for_strategy(bundle.payload,value['parameters'])['rate_fraction'])
    assert new_values['bond_reference.weighted_ytm'].value==expected
    assert expected!=old_values['bond_reference.weighted_ytm'].value
    assert dict(calculate(old).metrics)['bond_reference.weighted_ytm']==old_values['bond_reference.weighted_ytm']
    bundle.refresh_from_db()
    assert Decimal(bundle.payload['benchmark']['rate_fraction'])==old_values['bond_reference.weighted_ytm'].value
