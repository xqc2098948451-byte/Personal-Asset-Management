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
