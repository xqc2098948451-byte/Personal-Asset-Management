from datetime import timedelta
import json

import pytest
from tests.calculation.test_publication import publication_env, capture
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_fund_disclosure_store import announcement, NOW


def test_capture_keeps_exact_notice_and_both_originals_for_replay(publication_env):
    e=publication_env; row=announcement(e)
    result=capture(e,valuation_date=NOW.date(),valuation_at=NOW,fund_disclosure_ids=(row.pk,))
    leaves=json.loads(result.manifest)['market']
    saved=next(l for l in leaves if l['model']=='fund_disclosure')
    assert saved['identity']==str(row.pk)and saved['data']['payload']==row.payload
    pins=e['m'].RetentionPin.objects.filter(owner_id='WU021_VALUATION_CURRENT',reference=str(result.pk))
    assert {row.evidence.body_id,row.catalog_evidence.body_id} <= set(pins.values_list('target_identity',flat=True))


def test_capture_cannot_use_a_notice_fetched_after_valuation_time(publication_env):
    row=announcement(publication_env)
    with pytest.raises(ValueError):
        capture(publication_env,valuation_date=NOW.date(),valuation_at=NOW-timedelta(seconds=1),fund_disclosure_ids=(row.pk,))


def test_assessment_uses_the_captured_limit_even_after_new_notice_is_published(publication_env):
    from tests.assessment_fixtures import fund
    from pam.calculation.publication import calculate
    e=publication_env;fund(e,code='019441');row=announcement(e,amount='80')
    saved=capture(e,valuation_date=NOW.date(),valuation_at=NOW,fund_disclosure_ids=(row.pk,))
    first=calculate(saved)
    announcement(e,amount='60',at=NOW+timedelta(minutes=1))
    again=calculate(saved)
    assert first.rebalance_manifest==again.rebalance_manifest
    value=json.loads(first.rebalance_manifest)['execution_constraints'][0]
    assert value['limit_text']=='80'and value['identity']==str(row.pk)
    assert value['constraint_scope']=='DAILY_SINGLE_ACCOUNT_AGGREGATE'
    assert value['threshold_inclusive'] is False and value['aggregation_codes']==['019441']


def test_unheld_active_plan_captures_exact_announcement_and_keeps_legacy_holdings_scope(publication_env, monkeypatch):
    from pam.accounts.models import AccountConfirmation, DCAPlan, DCAPlanRevision, FundInstrument
    from pam.calculation.publication import calculate
    from pam.calculation.purchase_scope import purchase_accounts, purchase_input_ids
    from pam.core.transactions import run_short_write

    e = publication_env
    def add_plan():
        fund = FundInstrument.objects.create(fund_code='019441')
        plan = DCAPlan.objects.create(owner=e['owner'], module='equity', fund=fund)
        confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='equity')
        return DCAPlanRevision.objects.create(plan=plan, confirmation=confirmation,
            logical_entity_type='dca_plan', logical_entity_id=plan.pk, as_of_date=confirmation.as_of_date,
            created_at=confirmation.confirmed_at, source_timezone='Asia/Shanghai', effective_date=confirmation.as_of_date,
            amount_minor=10000, active=True, frequency_kind='DAILY', frequency_schema_version=1)
    revision = run_short_write(add_plan)
    notice = announcement(e, amount='80')
    from pam.calculation import inputs
    selected = purchase_input_ids(inputs.account_inputs(e['owner'].pk), NOW)
    assert selected['fund_disclosure_ids'] == (notice.pk,)
    serialize = inputs.json_text
    def old_inputs(value):
        if isinstance(value, dict) and 'purchase_scope_policy' in value:
            value = {key: item for key, item in value.items() if key != 'purchase_scope_policy'}
        return serialize(value)

    with monkeypatch.context() as old_capture:
        # Recreate the old canonical input/profile shape before the policy existed.
        old_capture.setattr(inputs, 'json_text', old_inputs)
        previous = capture(e, valuation_date=NOW.date(), valuation_at=NOW, fund_disclosure_ids=(notice.pk,))
    assert 'purchase_scope_policy' not in json.loads(previous.manifest)
    from pam.calculation.publication import publish
    from pam.jobs.trial_runtime import _same_inputs
    prior_result = calculate(previous)
    assert json.loads(prior_result.rebalance_manifest)['execution_constraints'] == []
    publish(prior_result, owners=e['owners'])
    assert not _same_inputs(e['owner'].pk, {})
    saved = capture(e, valuation_date=NOW.date(), valuation_at=NOW, **selected)
    accounts = json.loads(saved.manifest)['accounts']
    day = NOW.date()
    assert list(purchase_accounts(accounts, day, include_plans=False)) == []
    assert list(purchase_accounts(accounts, revision.effective_date - timedelta(days=1), include_plans=True)) == []
    assert [row['reference']['id'] for _, row in purchase_accounts(accounts, day, include_plans=True)] == [str(revision.pk)]
    active = next(row for row in accounts if row['reference']['id'] == str(revision.pk))
    for fields in ({'active': False}, {'amount_minor': 0}, {'effective_date': (day + timedelta(days=1)).isoformat()}):
        candidate = {**active, 'data': {**active['data'], **fields}}
        assert list(purchase_accounts([candidate], day, include_plans=True)) == []
    first = calculate(saved)
    constraint, = json.loads(first.rebalance_manifest)['execution_constraints']
    assert (constraint['code'], constraint['identity'], constraint['limit_text']) == ('019441', str(notice.pk), '80')
    announcement(e, amount='60', at=NOW + timedelta(minutes=1))
    assert calculate(saved).rebalance_manifest == first.rebalance_manifest
    assert json.loads(calculate(previous).rebalance_manifest)['execution_constraints'] == []
