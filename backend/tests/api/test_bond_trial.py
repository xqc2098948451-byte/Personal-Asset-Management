from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from tests.account_fixtures import post
from tests.calculation.test_portfolio_trial import data,instrument,request


def test_trial_context_keeps_real_frozen_asset_context_immutable(monkeypatch):
    from pam.api import bond_trial
    from pam.api.common import CurrentAssetReadContext
    frozen=CurrentAssetReadContext(run_id='captured',strategy_version_id='strategy',data_generation=1,
        calculated_at='2026-11-08T00:00:00Z',valuation_date='2026-11-08',valuation_at=datetime(2026,11,8,tzinfo=timezone.utc),input_dates=[],
        manifest=dict(accounts=[],market=[],confirmations=[]),metrics={},assessment={},confirmations={})
    monkeypatch.setattr(CurrentAssetReadContext,'load',lambda owner:frozen)
    adapted=bond_trial._context(1)
    assert adapted.owner_id==1 and adapted.run_id==frozen.run_id and adapted.manifest is frozen.manifest
    assert not hasattr(frozen,'owner_id')


def test_trial_post_is_owner_csrf_read_only_and_binds_context(strategy_owner,strategy_browser,monkeypatch):
    from pam.api import bond_trial
    from pam.core.transactions import read_generation
    sample = data()
    sample['curve_date'] = sample['as_of'] - timedelta(days=1)
    monkeypatch.setattr(bond_trial,'_materialize',lambda ctx:sample)
    monkeypatch.setattr(bond_trial.CurrentAssetReadContext,'load',lambda owner:SimpleNamespace(run_id='synthetic',manifest={}))
    from contextlib import contextmanager
    @contextmanager
    def admitted(*args,**kwargs):yield
    monkeypatch.setattr(bond_trial,'trial_admission',admitted)
    before=read_generation()
    body=dict(context_hash=bond_trial.fingerprint(sample,'synthetic'),trial=request('EMPTY'))
    result=post(strategy_browser,'/api/v1/bonds/trial/',body,'no-mutation')
    assert result.status_code==200,result.content
    assert result.json()['data']['purchase_total']=='100.5'
    assert read_generation()==before
    ride = post(strategy_browser, '/api/v1/bonds/trial/', dict(body, trial=request('RIDE', buys=[])), 'intraday')
    assert ride.status_code == 200, ride.content
    scenario = ride.json()['data']['scenario']
    assert scenario['state'] == 'READY'
    assert scenario['curve_basis'] == 'PREVIOUS_CLOSE_SHAPE'
    assert scenario['curve_date'] == sample['curve_date'].isoformat()
    assert read_generation()==before
    body['trial']['buys'][0]['code']='UNKNOWN'
    rejected=post(strategy_browser,'/api/v1/bonds/trial/',body,'unknown-quote')
    assert rejected.status_code==400 and rejected.json()['code']=='QUOTE_OR_TERMS_MISSING'
    assert read_generation()==before
    body['context_hash']='wrong'
    assert post(strategy_browser,'/api/v1/bonds/trial/',body,'unused').status_code==409
    strategy_browser.logout()
    assert strategy_browser.get('/api/v1/bonds/trial/context/').status_code==403


def test_materialization_reads_accepted_sides_and_persisted_terms(all_sources):
    from tests.integration.test_bond_metric_snapshot import publish
    from pam.api.bond_trial import _materialize
    publish(all_sources)
    result=_materialize(SimpleNamespace(owner_id=all_sources['owner'].pk,run_id='synthetic',manifest=dict(market=[],accounts=[],confirmations=[])))
    assert len(result['instruments'])==1
    item=next(iter(result['instruments'].values()))
    assert item['buy']>0 and item['sell']>0 and item['terms'].code==item['code']
    assert item['category'] == 'TREASURY'


def test_one_new_quote_side_preserves_latest_complete_pair(monkeypatch):
    from unittest.mock import Mock
    from pam.api import bond_trial

    older, newer = date(2026, 11, 5), date(2026, 11, 6)
    rows = [
        ('new', 'CLIENT_BUY', newer, '105'),
        ('old-sell', 'CLIENT_SELL', older, '99'),
        ('old-buy', 'CLIENT_BUY', older, '101'),
    ]
    quotes = [SimpleNamespace(pk=key, instrument_code='A', side=side, snapshot=SimpleNamespace(quote_date=day),
        price=price, bond_name='A', category='TREASURY') for key, side, day, price in rows]
    metrics = {q.pk: SimpleNamespace(pk=q.pk, payload={'status': 'READY', 'terms': 'contract'},
        payload_hash='hash', input_key=q.pk, reference=None) for q in quotes}
    query = Mock()
    query.filter.return_value.select_related.return_value.order_by.return_value = []
    monkeypatch.setattr(bond_trial, 'BondQuoteCurrent', SimpleNamespace(objects=query))
    monkeypatch.setattr(bond_trial, '_current_quote_rows', lambda *args, **kwargs: iter(quotes))
    monkeypatch.setattr(bond_trial, 'current_metrics', lambda identities: metrics)
    monkeypatch.setattr(bond_trial, 'metric_digest', lambda payload: 'hash')
    monkeypatch.setattr(bond_trial, 'input_key', lambda quote, reference: quote.pk)
    monkeypatch.setattr(bond_trial, 'from_payload', lambda payload: payload)
    monkeypatch.setattr(bond_trial, 'term_payload', lambda terms: terms)

    result = bond_trial._materialize(SimpleNamespace(manifest=dict(market=[], accounts=[])))
    assert result['as_of'] == older
    assert result['instruments']['A']['buy'] == Decimal('101')
    assert result['instruments']['A']['sell'] == Decimal('99')


def test_materialization_uses_real_weighted_bundle_provenance(all_sources):
    from tests.integration.test_bond_metric_snapshot import publish
    from tests.market.test_yield_store import actual_bundle
    from pam.market.yield_store import build_bundle_payload
    from pam.api.bond_trial import _materialize
    publish(all_sources)
    payload=build_bundle_payload(*actual_bundle())
    captured=dict(model='yield_benchmark_snapshot',identity='captured-yield',
        data=dict(payload=payload,business_date=payload['business_date']))
    ctx=SimpleNamespace(owner_id=all_sources['owner'].pk,run_id='synthetic',
        manifest=dict(accounts=[],confirmations=[],market=[captured]))
    result=_materialize(ctx)
    assert result['curve_identity']=='captured-yield'
    assert result['benchmark']==Decimal(payload['benchmark']['rate_fraction'])
    assert set(result['curves'])=={'CYCC000','CYCC021','CYCC023','CYCC024','CYCC84A'}
    assert all(len(points)==8 for points in result['curves'].values())
    assert result['curves']['CYCC000'][0]==(Decimal('.25'),Decimal('.011644'))


def test_empty_context_does_not_require_a_personal_valuation(strategy_owner,strategy_browser,monkeypatch):
    from pam.api import bond_trial
    from pam.api.common import AssetReadError
    def unavailable(owner):raise AssetReadError('CURRENT_ASSESSMENT_UNAVAILABLE',503)
    monkeypatch.setattr(bond_trial.CurrentAssetReadContext,'load',unavailable)
    sample=data();sample.update(missing=[],holdings=[])
    sample['instruments']['T']['name']='合成债券'
    sample['instruments']['SHORT'] = instrument(code='SHORT', maturity=sample['as_of'].replace(year=2027))
    sample['curve_date'] = sample['as_of'] - timedelta(days=1)
    sample['curves']['CYCC000'] = [(Decimal('.25'), Decimal('.02')), (Decimal(10), Decimal('.03'))]
    from pam.api import read_cache
    from pam.core.transactions import bump_generation, run_short_write

    calls = []
    clock = [0]
    def materialize(ctx):
        calls.append(ctx.owner_id)
        return {**sample, 'bank_code': ctx.bank_code}
    monkeypatch.setattr(read_cache, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(bond_trial, '_materialize', materialize)
    route = '/api/v1/bonds/trial/context/'
    result = strategy_browser.get(route)
    assert result.status_code==200,result.content
    payload = result.json()['data']
    assert payload == dict(
        context_hash=bond_trial.fingerprint(sample, None), run_id=None, as_of=sample['as_of'].isoformat(),
        bank_code='ABC', bank_name='农业银行',
        benchmark='0.0218', missing_holdings=[], holdings=[],
        instruments=[dict(code=code, name=sample['instruments'][code]['name'], buy='100.5', sell='99.5')
                     for code in ('SHORT', 'T')],
        basis='QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY', curve_date=sample['curve_date'].isoformat(),
        curve_basis='PREVIOUS_CLOSE_SHAPE', recommendations=payload['recommendations'],
    )
    recommendations = payload['recommendations']
    assert recommendations['curve_date'] == payload['curve_date']
    assert recommendations['curve_basis'] == payload['curve_basis']
    assert recommendations['riding_status'] == 'READY' and recommendations['riding_reason'] is None
    assert [row['code'] for row in recommendations['rolling']] == ['SHORT']
    assert recommendations['rolling'][0]['bond_type'] == 'TREASURY'
    assert recommendations['rolling'][0]['buy_price'] == '100.5'
    assert recommendations['rolling'][0]['maturity_date'] == '2027-01-01'
    assert recommendations['rolling'][0]['same_quarter_overlap'] is False
    assert [row['code'] for row in recommendations['riding']] == ['T']
    assert recommendations['steepest_segments'][0]['curve_id'] == 'CYCC000'
    assert strategy_browser.get(route).json()['data'] == payload
    assert len(calls) == 1
    clock[0] = 60
    assert strategy_browser.get(route).json()['data'] == payload
    assert len(calls) == 2
    run_short_write(bump_generation)
    assert strategy_browser.get(route).json()['data'] == payload
    assert len(calls) == 3
    another_bank = strategy_browser.get(route + '?bank_code=ICBC').json()['data']
    assert another_bank['bank_code'] == 'ICBC'
    assert another_bank['context_hash'] != payload['context_hash']
    assert strategy_browser.get(route + '?bank_code=ALL').status_code == 400


def test_trial_blocks_real_facts_forward_or_captured_contract_conflict():
    from pam.api.bond_trial import baseline_conflicts
    assert baseline_conflicts(['old'],['new'],{}, {})==['ACTUAL_HOLDINGS_AHEAD_OF_CAPTURE']
    assert baseline_conflicts(['same'],['same'],{'T':{'coupon':'2'}},{'T':{'coupon':'3'}})==['CONTRACT_CHANGED:T']


def test_materialization_detects_real_holding_revision_ahead_of_capture(all_sources,publication_env):
    from uuid import uuid4
    from pam.api.bond_trial import _materialize
    from pam.accounts.models import BondInstrument,BondHolding,BondHoldingRevision,AccountConfirmation
    from pam.core.transactions import run_short_write,bump_generation
    from tests.integration.test_bond_metric_snapshot import publish
    from pam.market.bond_calculation_terms import term_payload
    publish(all_sources)
    owner=publication_env['owner']
    def seed(previous=None):
        confirmation=AccountConfirmation.objects.get(owner=owner,module='bond') if previous is None else AccountConfirmation.objects.create(
            owner=owner,module='bond',period='2026-10',as_of_date=previous.as_of_date,confirmed_at=previous.created_at,
            source_kind='USER_MANUAL',content_hash='3'*64,preview_id=uuid4(),idempotency_key='ahead',request_hash='4'*64,
            published_generation=bump_generation(),purpose='MANUAL_CONFIRMATION_V1')
        holding=previous.holding if previous else BondHolding.objects.create(owner=owner,
            instrument=BondInstrument.objects.get_or_create(bond_code=all_sources['quote'].snapshot.sides.first().instrument_code)[0])
        return BondHoldingRevision.objects.create(holding=holding,confirmation=confirmation,previous_revision=previous,
            logical_entity_type='bond_holding',logical_entity_id=holding.pk,created_at=confirmation.confirmed_at,
            as_of_date=confirmation.as_of_date,source_timezone='Asia/Shanghai',face_amount_minor=10000,
            quantity_basis='DIRECT_FACE_AMOUNT',total_cost_minor=10000,operation='REVISE' if previous else 'CREATE')
    first=run_short_write(seed)
    ctx=SimpleNamespace(owner_id=owner.pk,run_id='synthetic',manifest=dict(market=[],accounts=[],confirmations=[]))
    sample=_materialize(ctx);item=next(iter(sample['instruments'].values()))
    ctx.manifest['accounts']=[dict(reference=dict(entity_type='bond_holding_revision',id=str(first.pk)),
        entity=dict(bond_code=first.holding.instrument.bond_code),data=dict(operation='CREATE',face_amount_minor=10000,total_cost_minor=10000))]
    ctx.manifest['market']=[dict(model='bond_metric_snapshot',data=dict(payload=dict(status='READY',terms=term_payload(item['terms']))))]
    assert _materialize(ctx)['conflicts']==[]
    second=run_short_write(lambda:seed(first))
    data=_materialize(ctx)
    assert data['actual_revisions']==[str(second.pk)]
    assert data['conflicts']==['ACTUAL_HOLDINGS_AHEAD_OF_CAPTURE']


from tests.integration.test_all_source_market_backup import all_sources,env,market_template,history_env
from tests.calculation.test_publication import publication_env
