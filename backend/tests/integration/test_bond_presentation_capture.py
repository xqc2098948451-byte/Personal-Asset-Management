"""Presentation is captured once; API reads never substitute current market facts."""
from datetime import date, datetime,timezone
from decimal import Decimal
import json
import pytest
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext

from tests.integration.test_bond_cost_xirr import seed
from tests.integration.test_bond_metric_snapshot import publish
from tests.integration.test_all_source_market_backup import all_sources,env,market_template,history_env,roots
from tests.calculation.test_publication import publication_env,calculate_publish


@pytest.mark.parametrize('same_day', [True, False])
def test_mixed_bond_yield_basis_publishes_consistent_portfolio_metrics(all_sources, publication_env, same_day):
    from pam.calculation.assessment import calculate
    from pam.calculation.context import arithmetic
    from pam.core.transactions import run_short_write
    from pam.market.bond_metric_store import refresh_metrics
    from pam.market.bond_reference import HOST, PATH, ReferenceStore
    from pam.market.http import PublicResponse
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    from tests.market.test_bond_calculation_terms import body

    compound = next(row for row in publish(all_sources) if row.quote.side == 'CLIENT_SELL')
    # The default fixture bond is already in its final coupon period on Oct 28.
    # Extend the maturity by a year so it has two remaining coupons.
    quotes_day = compound.quote.snapshot.quote_date
    discount_date = quotes_day if same_day else date(2026, 10, 29)
    discount = quote_metadata_fixture(all_sources, code='269990', day=discount_date,
                                      buy='99.31', sell='99.11').snapshot.sides.get(side='CLIENT_SELL')
    evidence_at = datetime(2026, 11, 1, 1, 15, tzinfo=timezone.utc)
    refs = ReferenceStore(all_sources['store'], all_sources['owners'])
    for code, changes in (
        (compound.quote.instrument_code, dict(bondMaturityDate='2028-01-25', periodValDate=[
            int(datetime(year, 1, 25, tzinfo=timezone.utc).timestamp() * 1000) for year in range(2026, 2029)])),
        (discount.instrument_code, dict(intrstAccrlMethDesc='贴现', couponIntrstRate=0, intrstPayPeriod=None,
            bondAccruedDate='2026-08-01', bondMaturityDate='2027-02-01', periodValDate=[
                int(datetime(2027, 2, 1, tzinfo=timezone.utc).timestamp() * 1000)])),
    ):
        refs.publish(code, PublicResponse(body(bondCode=code, **changes), {'content-type': 'application/json'},
            'https://' + HOST + PATH, evidence_at), commit=run_short_write, stage_guard=lambda: None)
    quote_ids = (compound.quote_id, discount.pk)
    rows = [row for row in refresh_metrics(all_sources['store'], at=evidence_at) if row.quote_id in quote_ids]
    assert {row.payload['metrics']['compounding'] for row in rows} == {'SIMPLE', 'COMPOUNDED'}
    holdings = [seed(publication_env, row.quote.instrument_code, None) for row in rows]
    stamp = datetime(2026, 11, 1, 2, tzinfo=timezone.utc)
    options = dict(bond_quote_ids=quote_ids, bond_metric_ids=tuple(row.pk for row in rows),
                   valuation_date=stamp.date(), valuation_at=stamp, financial_state_enabled=True,
                   bond_metrics_enabled=True)

    # A pre-policy run can contain the same snapshots and presentation without the new selector.
    legacy_options = {**options, 'bond_metrics_enabled': False}
    legacy_capture, legacy, _ = calculate_publish(publication_env, **legacy_options)
    assert dict(legacy.metrics)['bond_portfolio.ytm'].value is None

    captured, result, _ = calculate_publish(publication_env, **options)
    metrics = dict(result.metrics)
    portfolio = {key: metrics['bond_portfolio.' + key].value for key in ('duration', 'ytm', 'dv01')}
    if not same_day:
        assert portfolio == dict(duration=None, ytm=None, dv01=None)
        assert all(metrics[f'bond.{row.pk}.duration_contribution'].value is None for row in holdings)
        manifest = json.loads(metrics['bond_portfolio.ytm'].input_manifest)
        assert manifest['inputs']['reason'] == 'BOND_QUOTE_DATES_DIFFER'
        return

    simple = next(row for row in rows if row.quote_id == discount.pk)
    compound = next(row for row in rows if row.quote_id != discount.pk)
    with arithmetic():
        t = Decimal((date(2027, 2, 1) - discount_date).days) / 365
        simple_price, compound_price = Decimal(simple.quote.price), Decimal(compound.quote.price)
        effective = (100 / simple_price) ** (1 / t) - 1
        expected_yield = (simple_price * effective + compound_price * Decimal(compound.payload['metrics']['ytm'])) / (simple_price + compound_price)
        assert abs(portfolio['ytm'] - expected_yield) < Decimal('1e-23')
        expected_duration = (simple_price * t / (1 + effective) + compound_price *
            Decimal(compound.payload['metrics']['modified_duration'])) / (simple_price + compound_price)
        assert abs(portfolio['duration'] - expected_duration) < Decimal('1e-23')
        assert abs(sum(metrics[f'bond.{row.pk}.duration_contribution'].value for row in holdings) - portfolio['duration']) < Decimal('1e-23')
        assert sum(metrics[f'bond.{row.pk}.portfolio_dv01'].value for row in holdings) == portfolio['dv01']
        assert abs(sum(metrics[f'bond.{row.pk}.risk_share'].value for row in holdings) - 1) < Decimal('1e-23')
    assert calculate(captured) == result
    assert calculate(legacy_capture) == legacy


def add_unquoted_exposure(e,face):
    from pam.accounts.models import BondInstrument,BondHolding,BondHoldingRevision,AccountConfirmation
    from pam.core.transactions import run_short_write,bump_generation
    def write():
        holding=BondHolding.objects.create(owner=e['owner'],instrument=BondInstrument.objects.create(bond_code='SYNTH-UNQUOTED'))
        c=AccountConfirmation.objects.get(owner=e['owner'],module='bond')
        revision=BondHoldingRevision.objects.create(holding=holding,confirmation=c,logical_entity_type='bond_holding',logical_entity_id=holding.pk,
            created_at=c.confirmed_at,as_of_date=c.as_of_date,source_timezone='Asia/Shanghai',face_amount_minor=face,
            quantity_basis='DIRECT_FACE_AMOUNT',total_cost_minor=face,operation='CREATE')
        bump_generation();return revision
    return run_short_write(write)


@pytest.mark.parametrize('unquoted_face',[None,0,100000])
def test_capture_to_presentation_api_uses_frozen_complete_metrics_and_preserves_legacy_hash(all_sources,publication_env,monkeypatch,unquoted_face):
    from pam.calculation.assessment import calculate
    from pam.api import bonds
    from pam.calculation.bonds import presentation,market_metrics
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    sell=next(row for row in publish(all_sources)if row.quote.side=='CLIENT_SELL')
    known=seed(publication_env,sell.quote.instrument_code,None)
    if unquoted_face is not None:add_unquoted_exposure(publication_env,unquoted_face)
    stamp=datetime(2026,11,1,2,tzinfo=timezone.utc)
    options=dict(bond_quote_ids=(sell.quote_id,),bond_metric_ids=(sell.pk,),valuation_date=stamp.date(),valuation_at=stamp)
    old,old_result,_=calculate_publish(publication_env,**options)
    old_hash=(old.input_hash,old.context_hash,old.manifest,old.context_manifest)
    assert not any(key.startswith('bond_portfolio.maturity.')for key,_ in old_result.metrics)
    captured,result,published=calculate_publish(publication_env,financial_state_enabled=True,**options)
    assert json.loads(captured.manifest)['bond_presentation_policy']==presentation.POLICY
    metrics=dict(result.metrics);key='bond.'+str(known.pk)
    bands=[metrics['bond_portfolio.maturity.'+band].value for band,_ in presentation.BANDS]
    if unquoted_face:
        assert bands==[None]*6
        assert metrics[key+'.duration_contribution'].value is None
        assert metrics[key+'.risk_share'].value is None
    else:
        assert sum(bands)==Decimal(1)
        assert sum(value==0 for value in bands)==5
        assert metrics[key+'.duration_contribution'].value==metrics[key+'.duration'].value
        assert metrics[key+'.risk_share'].value==Decimal(1)
        assert metrics['bond_portfolio.duration'].value==metrics[key+'.duration'].value
    old.refresh_from_db()
    assert(old.input_hash,old.context_hash,old.manifest,old.context_manifest)==old_hash
    assert calculate(old)==old_result
    # Advance independently retained quotes after publication, then prohibit GET computation.
    quote_metadata_fixture(all_sources,day=datetime(2026,10,29).date(),buy='110',sell='109')
    monkeypatch.setattr(presentation,'summarize',lambda*a,**kw:pytest.fail('GET recomputed presentation'))
    monkeypatch.setattr(market_metrics,'calculate_market_metrics',lambda*a,**kw:pytest.fail('GET recomputed bond metrics'))
    monkeypatch.setattr('pam.market.bond_metric_store.calculate_market_metrics',lambda*a,**kw:pytest.fail('GET recomputed cached bond metrics'))
    monkeypatch.setattr('pam.api.common.is_owner',lambda user:user.pk==publication_env['owner'].pk)
    request=RequestFactory().get('/api/v1/bonds/');request.user=publication_env['owner'];request.request_id='presentation-test'
    with CaptureQueriesContext(connection)as queries:response=bonds.bonds(request)
    assert response.status_code==200,response.content
    body=json.loads(response.content)
    assert body['run_id']==str(published.run_id)
    assert [row['proportion']['value'] for row in body['data']['presentation']['bands']]==[None if value is None else str(value)for value in bands]
    fact=next(row for row in body['data']['holdings']if row['revision_id']==str(known.pk))
    assert fact['bond_type']==sell.quote.category
    assert Decimal(fact['market_value']['value'])==metrics[key+'.market_value'].value
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE','REPLACE'))for q in queries.captured_queries)


@pytest.mark.parametrize('days,band',[(365,'UP_TO_ONE'),(366,'ONE_TO_THREE'),(1095,'ONE_TO_THREE'),(1096,'THREE_TO_FIVE'),(1825,'THREE_TO_FIVE'),(1826,'FIVE_TO_SEVEN'),(2555,'FIVE_TO_SEVEN'),(2556,'SEVEN_TO_TEN'),(3650,'SEVEN_TO_TEN'),(3651,'OVER_TEN')])
def test_each_act365_boundary_is_upper_inclusive(days,band):
    from datetime import date,timedelta
    from pam.calculation.bonds.presentation import summarize
    day=date(2026,1,1)
    result=summarize([dict(key='one',value=Decimal(100),face=Decimal(100),duration=Decimal(2),dv01=Decimal('.02'),maturity=day+timedelta(days=days))],day)
    assert dict(result['bands'])[band]==Decimal(1)
    assert sum(value for _,value in result['bands'])==Decimal(1)


def test_zero_portfolio_dv01_has_no_risk_share_instead_of_dividing_by_zero():
    from datetime import date
    from pam.calculation.bonds.presentation import summarize
    result=summarize([dict(key='one',value=Decimal(100),face=Decimal(100),duration=Decimal(0),dv01=Decimal(0),maturity=date(2026,1,1))],date(2026,1,1))
    assert result['positions']['one']==dict(duration_contribution=Decimal(0),risk_share=None)
    assert dict(result['bands'])['UP_TO_ONE']==Decimal(1)
