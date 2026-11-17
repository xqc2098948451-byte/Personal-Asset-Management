"""A new capture policy must become visible on the next natural valuation slot."""
import json
from datetime import timedelta

import pytest

from tests.integration.test_trial_dispatcher import trial, publication_env, env, market_template, NOW  # noqa: F401


@pytest.mark.parametrize('independent', [False, True])
@pytest.mark.parametrize('prior_has_presentation', [False, True])
def test_financial_policy_publishes_once_without_business_input_change(trial, monkeypatch, independent, prior_has_presentation):
    from pam.jobs import trial_runtime,collection_scope
    from pam.market import calculation_closure_scope
    from pam.jobs.collection_inputs import token,remember,same,GENERATION_KEY
    from pam.jobs.models import SystemSetting
    from pam.jobs.scheduler import begin_run,finish_run
    from pam.jobs.lease import acquire
    from pam.core.transactions import run_short_write
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate,publish
    from pam.calculation.models import ValuationRun,CurrentAssessment
    from pam.calculation.bonds.presentation import POLICY
    from pam.calculation import liabilities
    e,profile,checks=trial
    definitions=trial_runtime.configure_trial_jobs(profile,start_at=NOW,activate=True)
    monkeypatch.setattr(calculation_closure_scope,'enabled',lambda profile:True)
    config=trial_runtime.accepted_input_config(profile,None,at=NOW)
    # Produce a valid immutable pre-presentation run, then retain the matching
    # runtime token, as a predecessor code version did with identical facts.
    legacy={**config, 'financial_state_enabled': prior_has_presentation}
    with monkeypatch.context() as previous_policy:
        previous_policy.setattr(liabilities, 'POLICY', None)
        captured=capture_inputs(owners=e['owners'],**legacy)
    previous=publish(calculate(captured),owners=e['owners'])
    old=ValuationRun.objects.get(pk=previous.run_id)
    original=(old.input_manifest,old.input_hash,old.context_hash)
    manifest = json.loads(old.input_manifest)
    assert ('bond_presentation_policy' in manifest) == prior_has_presentation
    assert manifest.get('liability_forecast_policy') is None
    SystemSetting.objects.get_or_create(key=GENERATION_KEY,defaults=dict(version=1,value={'generation':0}))
    monkeypatch.setattr(collection_scope,'enabled',lambda profile=None:independent)
    if independent:
        # Only the private deployment-file admission is stubbed. Native job
        # lease/fence, capture, calculation, publication and token writes run.
        monkeypatch.setattr(trial_runtime,'check_job_scope',lambda profile,context,operation:checks.append(operation))
    run_short_write(lambda:remember(e['owner'].pk,token(legacy)))
    assert trial_runtime._same_inputs(e['owner'].pk,legacy) == (not prior_has_presentation)
    run_short_write(lambda:remember(e['owner'].pk,token(config)))
    assert same(config)
    assert not trial_runtime._same_inputs(e['owner'].pk,config)
    actual=[NOW+timedelta(seconds=10)]
    handler=trial_runtime.trial_valuation_handler(profile,e['owners'],clock=lambda:actual[0])
    lease=acquire('presentation-policy-natural-slot',ttl_seconds=300)
    definition=definitions['valuation-risk-refresh']
    for offset in (0,300):
        actual[0]=NOW+timedelta(seconds=offset+10)
        context=begin_run(definition.pk,NOW+timedelta(seconds=offset),lease)
        outcome=handler(context)
        assert outcome.complete
        finish_run(context,succeeded=True,last_success_data_date=outcome.last_success_data_date)
        assert ValuationRun.objects.count()==2
    current=CurrentAssessment.objects.select_related('assessment__run').get(owner=e['owner']).assessment.run
    assert current.pk!=old.pk
    assert json.loads(current.input_manifest)['bond_presentation_policy']==POLICY
    assert json.loads(current.input_manifest)['liability_forecast_policy'] == liabilities.POLICY
    assert current.metrics.filter(metric_key__startswith='bond_portfolio.maturity.').count()==6
    old.refresh_from_db()
    assert (old.input_manifest,old.input_hash,old.context_hash)==original
    assert trial_runtime._same_inputs(e['owner'].pk,trial_runtime.accepted_input_config(profile,None,at=actual[0]))
