"""Cache-first repair tests; synthetic metadata, never live source qualification."""
from types import SimpleNamespace
from uuid import uuid4
import pytest
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_bond_reference import NOW, raw, MemoryBodies


def collector_fixture(env, monkeypatch, codes):
    from pam.market import bond_reference_job as job
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    from pam.market.http import PublicResponse
    from pam.market import bond_reference as reference
    from pam.core.transactions import run_short_write
    monkeypatch.setattr(job, 'sync_scope', lambda *args, **kwargs: tuple(codes))
    monkeypatch.setattr(job, 'commit_batch', lambda context, key, checkpoint, mutation: run_short_write(mutation))
    events=[]
    class Client:
        requested=0
        def ready(self): events.append('ready')
        def eligible(self, code): return True
        def fetch(self, code):
            events.append(('fetch', code)); self.requested+=1
            return PublicResponse(raw(code), {'content-type':'application/json'}, 'https://'+reference.HOST+reference.PATH, NOW)
    collector=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
    collector.store=MemoryBodies(); collector.owners=env['owners']; collector.clock=lambda:NOW
    collector.reference_enrichment=True; collector.reference_missing_only=True; collector.reference_client=Client()
    collector._start=lambda context:None; collector._scope=lambda *args:None
    collector._done=lambda *args:False; collector._witness=lambda *args:None
    collector.batch_claimer=lambda context: pytest.fail('Obsolete once-daily budget must not be reused/reset')
    collector.reference_inventory_claimer=lambda context, inventory:events.append(('claim',tuple(inventory['missing'])))
    reports=[]; collector.reporter=lambda context, report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=1))
    return collector,context,events,reports


def test_all_missing_codes_are_processed_beyond_old_seven_limit(env, monkeypatch):
    from pam.market.models import BondReferenceSnapshot
    codes=[str(999000+i) for i in range(12)]
    c,context,events,reports=collector_fixture(env,monkeypatch,codes)
    assert c.contracts(context).complete
    assert c.reference_client.requested==12
    assert BondReferenceSnapshot.objects.count()==12
    assert reports[0]['counts']['published']==12


def test_complete_inventory_is_checked_before_wire_and_cached_codes_are_not_refetched(env, monkeypatch):
    from pam.market import bond_reference_job as job
    from pam.market import bond_reference as reference
    from pam.market.http import PublicResponse
    from pam.core.transactions import run_short_write
    from pam.market.models import BondReferenceSnapshot
    codes=('250220','260016','999000')
    c,context,events,reports=collector_fixture(env,monkeypatch,codes)
    reference.ReferenceStore(c.store,c.owners).publish('250220',PublicResponse(raw('250220'),{'content-type':'application/json'},'https://'+reference.HOST+reference.PATH,NOW),commit=run_short_write,stage_guard=lambda:None)
    original=job.reference_inventory
    def inventory(*args,**kwargs):
        value=original(*args,**kwargs); events.append(('inventory',tuple(value['codes']))); return value
    monkeypatch.setattr(job,'reference_inventory',inventory)
    c.contracts(context)
    assert events[0]==('inventory',tuple(sorted(codes)))
    assert ('fetch','250220') not in events
    assert c.reference_client.requested==2 and BondReferenceSnapshot.objects.count()==3
    before=len(events); c.contracts(context)
    assert not any(isinstance(e,tuple)and e[0]=='fetch' for e in events[before:])
    assert reports[-1]['reason']=='SOURCE06_REFERENCES_ALREADY_PRESENT'
    assert BondReferenceSnapshot.objects.count()==3


def test_incomplete_or_corrupted_saved_basic_reference_does_not_suppress_lookup(env):
    from pam.market.bond_reference_job import reference_inventory
    from pam.market import bond_reference as reference
    from pam.market.http import PublicResponse
    from pam.core.transactions import run_short_write
    store=MemoryBodies(); service=reference.ReferenceStore(store,env['owners'])
    for code,body in [('250220',raw('250220')),('260016',raw('260016',bondMaturityDate=''))]:
        service.publish(code,PublicResponse(body,{'content-type':'application/json'},'https://'+reference.HOST+reference.PATH,NOW),commit=run_short_write,stage_guard=lambda:None)
    result=reference_inventory(('260016','250220'),store)
    assert result['cached']==['250220'] and result['missing']==['260016']
    store.values[reference.parse_reference('250220',raw('250220'))['body_sha256']]=b'corrupted'
    assert reference_inventory(('250220',),store)['missing']==['250220']


def test_bank_scoped_quote_dependencies_are_retained_while_reference_codes_are_shared():
    from pam.market.bond_reference_job import bank_code_inventory
    value=bank_code_inventory([('0002','250220'),('0002','250220'),('0003','250220'),('0003','260016')])
    assert value['bank_codes']==[['0002','250220'],['0003','250220'],['0003','260016']]
    assert value['reference_codes']==['250220','260016']


def test_reference_transport_can_bind_actual_missing_inventory_larger_than_seven():
    from pam.market.bond_reference import ReferenceHTTP
    assert ReferenceHTTP(guard=lambda:None,maximum_requests=147).maximum_requests==147
    for value in (0,1025,True):
        with pytest.raises(ValueError):ReferenceHTTP(guard=lambda:None,maximum_requests=value)


def test_inventory_claim_is_additive_and_cannot_reset_old_daily_budget(env):
    from pam.market.bond_reference_job import claim_reference_inventory
    from pam.jobs.models import SystemSetting
    from pam.market.collection_reports import BudgetUnavailable
    old={'day':'2026-11-01','used':True}
    SystemSetting.objects.create(key='source-collection-budget:SOURCE06',version=1,value=old)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4()))
    inventory={'codes':['250220'],'missing':['250220'],'cached':[],'incomplete':{}}
    claim_reference_inventory(context,inventory,clock=lambda:NOW)
    assert SystemSetting.objects.get(pk='source-collection-budget:SOURCE06').value==old
    with pytest.raises(BudgetUnavailable):claim_reference_inventory(context,inventory,clock=lambda:NOW)


def test_repeated_structural_failures_stop_instead_of_querying_entire_inventory(env,monkeypatch):
    from pam.jobs.market_refresh import MarketJobFailure
    codes=[str(999000+i) for i in range(12)]
    c,context,events,reports=collector_fixture(env,monkeypatch,codes)
    def fail(code):
        c.reference_client.requested+=1
        raise ValueError('BOND_REFERENCE_UNAVAILABLE')
    c.reference_client.fetch=fail
    with pytest.raises(MarketJobFailure):c.contracts(context)
    assert c.reference_client.requested==2
    assert reports[-1]['items'][0]['reason']=='BOND_REFERENCE_UNAVAILABLE'


def paginated_raw(**pagination):
    import json
    value=json.loads(raw('250003',couponIntrstRate=0.0143))
    value['code']='0'
    value['data'].update(pageNum=2,pageSize=1,pages=1,total=1)
    value['data'].update(pagination)
    value['data']['list'][0].update(acctNameAbbr='IGNORED',clientNameAbbrEn='',id='PUBLIC_SOURCE_ID',
        currencyCode='CNY',periodValDate=[1769299200000,1800835200000])
    return json.dumps(value).encode()


def test_actual_paginated_single_bond_shape_preserves_rate_units_and_discards_opaque_fields():
    from pam.market.bond_reference import parse_reference
    result=parse_reference('250003',paginated_raw())
    assert result['fields']['couponIntrstRate']=='0.0143'
    assert not {'acctNameAbbr','clientNameAbbrEn','id','periodValDate'}&set(result['fields'])
    assert not result['calculation_ready']


@pytest.mark.parametrize('pagination',[{'total':2},{'pages':2},{'pageNum':True},{'pageSize':0}])
def test_paginated_shape_cannot_admit_ambiguous_multi_record_or_invalid_metadata(pagination):
    from pam.market.bond_reference import parse_reference
    with pytest.raises(ValueError):parse_reference('250003',paginated_raw(**pagination))


def test_shared_host_readiness_does_not_restart_debt_for_unrelated_policy_versions(env):
    from pam.market import source_policy as policy
    from pam.market.bond_reference import ReferenceHTTP
    from datetime import timedelta
    sample=policy.ClockSample(NOW,1000.0)
    policy.configure_policy('bond_refresh',expected_version=1,enabled=True)  # version2, reference policies stay1.
    quote=policy.SourceCoordinator(clock=lambda:sample)
    opportunity=quote.acquire_one_shot('CHINABOND_ABC_0002');claim=quote._claim_send(opportunity)
    quote._authorize(claim,sample);quote._complete(opportunity,outcome='OK',feedback=(),wire=sample)
    sample=policy.ClockSample(NOW+timedelta(seconds=3601),4601.0)
    def sleep(seconds):
        nonlocal sample
        sample=policy.ClockSample(sample.utc+timedelta(seconds=seconds),sample.mono+seconds)
    client=ReferenceHTTP(guard=lambda:None,coordinator=policy.SourceCoordinator(clock=lambda:sample),sleep=sleep,monotonic=lambda:sample.mono)
    client.ready()
    assert client.eligible('180004')  # Must not skip the first five seconds' worth of inventory.


def test_same_process_reference_requests_wait_one_host_interval(env):
    from pam.market import source_policy as policy
    from pam.market.bond_reference import ReferenceHTTP
    from datetime import timedelta
    sample=policy.ClockSample(NOW,1000.0);sent=[]
    def sleep(seconds):
        nonlocal sample
        sample=policy.ClockSample(sample.utc+timedelta(seconds=seconds),sample.mono+seconds)
    def exchange(code,guard,mark_sent):
        guard();mark_sent();sent.append(sample.mono)
        return 200,raw(code),'application/json',(),sample.utc
    client=ReferenceHTTP(guard=lambda:None,coordinator=policy.SourceCoordinator(clock=lambda:sample),sleep=sleep,monotonic=lambda:sample.mono,exchange=exchange)
    client.fetch('250420');client.fetch('250430')
    assert sent==[1000.0,1005.0]


def test_observed_rated_bond_columns_are_bounded_but_not_promoted():
    import json
    from pam.market.bond_reference import parse_reference
    value=json.loads(paginated_raw())
    extra={'bondCredRateInstNo':'AGENCY','bondCredRateNo':'AAA','subjCredRateInstName':'PUBLIC_AGENCY','subjRateInstNo':'AGENCY'}
    value['data']['list'][0].update(extra)
    parsed=parse_reference('250003',json.dumps(value).encode())
    assert not set(extra)&set(parsed['fields'])


def test_observed_payment_fee_columns_do_not_become_investor_cost_or_cashflows():
    import json
    from pam.market.bond_reference import parse_reference
    value=json.loads(paginated_raw())
    value['data']['list'][0].update(intrstPayFeeRate=0.0005,prcplPayFeeRate=0.0001)
    result=parse_reference('250003',json.dumps(value).encode())
    assert not {'intrstPayFeeRate','prcplPayFeeRate'}&set(result['fields'])
    assert result['calculation_ready']is False


def test_explicit_discount_reference_reuses_cache_without_inventing_coupon_frequency(env):
    import json
    from pam.market import bond_reference as reference
    from pam.market.bond_reference_job import reference_inventory
    from pam.market.http import PublicResponse
    from pam.core.transactions import run_short_write
    value=json.loads(raw('269955',couponIntrstRate=0,intrstAccrlMethDesc='贴现',refYield=0.01222739))
    del value['data']['list'][0]['intrstPayPeriod']
    body=json.dumps(value).encode();store=MemoryBodies()
    row=reference.ReferenceStore(store,env['owners']).publish('269955',PublicResponse(body,{'content-type':'application/json'},'https://'+reference.HOST+reference.PATH,NOW),commit=run_short_write,stage_guard=lambda:None)
    assert reference_inventory(('269955',),store)['cached']==['269955']
    assert 'intrstPayPeriod'not in row.payload['fields']and 'refYield'not in row.payload['fields']
    assert row.payload['calculation_ready']is False


def test_zero_coupon_alone_cannot_excuse_missing_frequency():
    import json
    from pam.market.bond_reference_job import basic_missing_fields
    fields=json.loads(raw(couponIntrstRate=0))['data']['list'][0]
    del fields['intrstPayPeriod']
    assert basic_missing_fields(fields)==['intrstPayPeriod']
