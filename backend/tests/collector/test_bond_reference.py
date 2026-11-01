"""Observed official reference facts; no network or inferred legal conventions."""
from datetime import datetime, timezone
from hashlib import sha256
from importlib.util import find_spec
import json
import pytest
from tests.collector.test_retention_foundation import env,market_template

NOW=datetime(2026,11,1,1,tzinfo=timezone.utc)

def feature():
    assert find_spec('pam.market.bond_reference'), 'Quote-driven official reference implementation missing'
    from pam.market import bond_reference
    return bond_reference

def raw(code='250220',**changes):
    row=dict(bondCode=code,bondName='国家开发银行2025年第二十期金融债券',issuer='国家开发银行',
        bondFeatureDesc='国开债',currencyDesc='人民币',bondAccruedDate='2025-09-05',
        bondMaturityDate='2035-09-05',couponIntrstRate='1.87',intrstPayPeriod='12',
        intrstAccrlMethDesc='固定利率',annualIntrstDayCode='ACT/ACT')
    row.update(changes)
    return json.dumps(dict(success=True,data=dict(list=[row])),ensure_ascii=False).encode()

def test_exact_code_specific_wire_and_no_arbitrary_url():
    m=feature();spec=m.reference_spec('250220')
    assert spec['host']=='www.chinabond.com.cn' and spec['method']=='POST'
    assert spec['path']=='/cbiw/GetBase/queryBondByCode' and spec['request_body']=='bondCode=250220'
    for code in ('250220&x=1','https://evil.example','',250220,'1'*17):
        with pytest.raises(ValueError):m.reference_spec(code)

def test_observed_reference_keeps_raw_fields_and_no_disclosure_date_or_calculation_claim():
    m=feature();body=raw();p=m.parse_reference('250220',body)
    assert p['code']=='250220' and p['body_sha256']==sha256(body).hexdigest()
    assert p['fields']['couponIntrstRate']=='1.87'
    assert p['fields']['intrstPayPeriod']=='12'
    assert p['disclosure_date'] is None and p['current_contract_effectivity']=='UNKNOWN'
    assert p['calculation_ready'] is False and 'complete_cashflow_schedule' in p['missing']
    assert p['fields']['bondMaturityDate']=='2035-09-05'

@pytest.mark.parametrize('body',[raw('250221'),b'{"success":true,"success":false}',
    b'{"success":true,"data":{"list":[]}}',raw(accountNumber='private-unexpected'),
    raw(couponIntrstRate='NaN'),b'<!DOCTYPE html><h1>Welcome to nginx</h1>'])
def test_wrong_identity_unknown_fields_and_nonresponses_are_rejected(body):
    with pytest.raises(ValueError):feature().parse_reference('250220',body)

def test_pending_first_fair_batch_is_bounded_and_retains_failed_codes():
    m=feature()
    codes=['250220','260016','999001','999002']
    checked={'250220':NOW,'260016':None,'999001':None,'999002':NOW}
    assert m.choose_batch(codes,checked,limit=2)==('260016','999001')
    assert len(m.choose_batch([str(100000+i)for i in range(147)],{},limit=7))==7
    with pytest.raises(ValueError):m.choose_batch(codes,checked,limit=8)

def test_source_spec_tampering_does_not_become_registered():
    from pam.market.registry import validate_market_source_spec
    m=feature();s=m.reference_spec('250220');validate_market_source_spec(s)
    for delta in (dict(host='evil.example'),dict(request_body='bondCode=250221'),dict(method='GET')):
        with pytest.raises(ValueError):validate_market_source_spec({**s,**delta})

def test_observed_reference_model_exists_and_is_in_market_backup_closure():
    from pam.market import models
    from pam.backup.split_all_sources_contract import TABLES
    assert hasattr(models,'BondReferenceSnapshot'), 'Observed reference must be saved as a typed DB record'
    assert models.BondReferenceSnapshot._meta.db_table in TABLES

def test_code_specific_transport_posts_exact_form_without_auth_cookies_or_retry(env,monkeypatch):
    m=feature();seen=[]
    from pam.market import bond_reference_transport as wire
    from pam.market.source_policy import SourceCoordinator,ClockSample
    coordinator=SourceCoordinator(clock=lambda:ClockSample(NOW,1000.0))
    class TLS:
        closed=False
        def settimeout(self,value):assert 0<value<=10
        def sendall(self,data):seen.append(data)
        def recv(self,size):
            body=raw()
            return b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body
        def close(self):self.closed=True
    tls=TLS()
    monkeypatch.setattr(wire,'_resolve_public',lambda *args:'8.8.8.8')
    monkeypatch.setattr(wire,'_connect_tls',lambda *args:tls)
    client=m.ReferenceHTTP(guard=lambda:None,coordinator=coordinator)
    response=client.fetch('250220')
    assert m.parse_reference('250220',response.body)['code']=='250220'
    assert len(seen)==1 and seen[0].startswith(b'POST /cbiw/GetBase/queryBondByCode HTTP/1.1\r\n')
    assert seen[0].endswith(b'\r\n\r\nbondCode=250220') and tls.closed
    assert b'cookie:'not in seen[0].lower() and b'authorization:'not in seen[0].lower()

class MemoryBodies:
    """SQL integration seam only; no physical BodyStore qualification claim."""
    def __init__(self):self.values={}
    def write(self,body):self.values[sha256(body).hexdigest()]=body
    def read(self,key):return self.values[key]
    _read_bytes=read

def test_reference_publishes_real_migrated_rows_and_last_good_survives_bad_response(env):
    from pam.core.transactions import run_short_write
    from pam.market.http import PublicResponse
    from pam.market.models import BondReferenceSnapshot,RawMarketEvidence,RetentionPin
    from pam.core.errors import ImmutableRecord
    m=feature();store=MemoryBodies();service=m.ReferenceStore(store,env['owners'])
    response=PublicResponse(raw(),{'content-type':'application/json'},'https://'+m.HOST+m.PATH,NOW)
    row=service.publish('250220',response,commit=run_short_write,stage_guard=lambda:None)
    assert BondReferenceSnapshot.objects.count()==1 and row.evidence.as_of_date is None
    assert store.read(row.evidence.body_id)==raw()
    assert RetentionPin.objects.filter(owner_id='bond-reference-current',target_identity=row.evidence.body_id).exists()
    assert RawMarketEvidence.objects.get(pk=row.evidence_id).fetched_at==NOW
    with pytest.raises(ValueError):service.publish('250220',PublicResponse(raw('250221'),response.headers,response.url,NOW),commit=run_short_write,stage_guard=lambda:None)
    assert BondReferenceSnapshot.objects.count()==1
    with pytest.raises(ImmutableRecord):row.delete()

def test_reference_backup_projection_has_source_raw_pin_and_roundtrips_sql(env,market_template,tmp_path):
    import sqlite3,shutil
    from django.db import connection
    from pam.core.transactions import run_short_write
    from pam.market.http import PublicResponse
    from pam.market.models import MarketState
    from pam.backup import split_all_sources_contract as contract,split_contract as personal
    m=feature();store=MemoryBodies()
    row=m.ReferenceStore(store,env['owners']).publish('250220',PublicResponse(raw(),{'content-type':'application/json'},'https://'+m.HOST+m.PATH,NOW),commit=run_short_write,stage_guard=lambda:None)
    MarketState.objects.filter(pk=1).update(integrity_ok=True,migration_complete=True,protection_complete=True)
    snapshot_at=datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(env['db'])as database:
        personal_tables=personal.projection(database)
        tables,_,_,_=contract.select_projection(database,snapshot_at,personal_tables)
    assert len(contract.records(tables,'market_bondreferencesnapshot'))==1
    assert row.evidence.body_id in {r['content_hash']for r in contract.records(tables,'market_rawbody')}
    assert any(r['owner_id']=='bond-reference-current'for r in contract.records(tables,'market_retentionpin'))
    contract.validate_body_provenance(tables,store.read,snapshot_at)
    target=tmp_path/'restored-reference.sqlite3';shutil.copyfile(market_template,target)
    with sqlite3.connect(target)as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(db,tables)
        assert db.execute('SELECT code FROM market_bondreferencesnapshot').fetchall()==[('250220',)]
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_bounded_reference_job_publishes_unknown_codes_and_next_batch_is_fair(env,monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from pam.market import bond_reference_job as job
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    from pam.market.http import PublicResponse
    from pam.market.models import BondReferenceSnapshot
    from pam.core.transactions import run_short_write
    m=feature();codes=tuple(str(999000+i)for i in range(9))
    monkeypatch.setattr(job,'sync_scope',lambda *args,**kwargs:codes)
    def batch(context,key,checkpoint,mutation):return run_short_write(mutation)
    monkeypatch.setattr(job,'commit_batch',batch)
    class Client:
        requested=0
        def ready(self):pass
        def eligible(self,code):return True
        def fetch(self,code):
            self.requested+=1
            return PublicResponse(raw(code),{'content-type':'application/json'},'https://'+m.HOST+m.PATH,NOW)
    collector=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
    collector.store=MemoryBodies();collector.owners=env['owners'];collector.clock=lambda:NOW
    collector.reference_enrichment=True;collector.reference_client=Client()
    collector._start=lambda context:None;collector._scope=lambda *args:None
    collector._done=lambda *args:False;collector._witness=lambda *args:None
    collector.batch_claimer=lambda context:None
    reports=[];collector.reporter=lambda context,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1))
    result=collector.contracts(context)
    assert result.complete and result.last_success_data_date is None
    assert BondReferenceSnapshot.objects.count()==7 and collector.reference_client.requested==7
    assert reports[0]['business_dates']==[] and all(r['business_date']is None for r in reports[0]['items'])
    collector.reference_client=Client()
    collector.contracts(context)
    assert BondReferenceSnapshot.objects.filter(code='999007').exists()
    assert BondReferenceSnapshot.objects.filter(code='999008').exists()

def test_current_quote_scope_queues_unknown_codes_and_is_idempotent(env):
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    from pam.market.models import BondEnrichmentRequest
    from pam.market.bond_reference_job import sync_scope
    # Guarded SQLite metadata fixtures; no Linux physical durability claim.
    for code in ('999000','999001','999002'):quote_metadata_fixture(env,code=code)
    for attempt in range(2):
        assert sync_scope(env['store'],env['owners'],as_of=NOW.date())==('999000','999001','999002')
    assert set(BondEnrichmentRequest.objects.values_list('code',flat=True))=={'999000','999001','999002'}
    assert BondEnrichmentRequest.objects.count()==3


def test_publication_guard_precedes_source_and_raw_staging(env):
    from pam.core.transactions import run_short_write
    from pam.market.http import PublicResponse
    from pam.market.models import MarketSource,RawMarketEvidence
    m=feature();bodies=MemoryBodies();service=m.ReferenceStore(bodies,env['owners'])
    before=(MarketSource.objects.count(),RawMarketEvidence.objects.count())
    def expired():raise ValueError('SCOPE_EXPIRED')
    with pytest.raises(ValueError,match='SCOPE_EXPIRED'):
        service.publish('250220',PublicResponse(raw(),{'content-type':'application/json'},'https://'+m.HOST+m.PATH,NOW),commit=run_short_write,stage_guard=expired)
    assert not bodies.values and before==(MarketSource.objects.count(),RawMarketEvidence.objects.count())
    assert env['owners'].resolve('bond-reference-current','__protection_scope__') is True


def test_reference_and_quote_transport_share_pending_and_retry_after(env):
    from datetime import timedelta
    from pam.market import source_policy as p
    from pam.market.official_profiles import reference_profile
    from pam.market.collection_reports import BudgetUnavailable
    from pam.market.models import SourceRefreshState
    m=feature();p.configure_policy('bond_refresh',expected_version=1,enabled=True)
    sample=p.ClockSample(NOW,1000.0)
    quote=p.SourceCoordinator(clock=lambda:sample)
    pending=quote.acquire_one_shot('CHINABOND_ABC_0002')
    client=m.ReferenceHTTP(guard=lambda:None,coordinator=p.SourceCoordinator(clock=lambda:sample))
    with pytest.raises(BudgetUnavailable,match='PENDING'):client.ready()
    claim=quote._claim_send(pending)
    quote._authorize(claim,sample)
    quote._complete(pending,outcome='NETWORK',feedback=('120',),wire=sample)
    with pytest.raises(BudgetUnavailable,match='DEBT'):client.ready()
    m.register_reference_policy('250220')
    sample=p.ClockSample(NOW+timedelta(seconds=121),1121.0)
    # A new process also owes the persisted full monotonic debt; no host reset.
    coordinator=p.SourceCoordinator(clock=lambda:sample)
    with pytest.raises(p.PolicyRejected,match='DEBT'):
        coordinator.acquire_one_shot(reference_profile('250220').profile_id)
    sample=p.ClockSample(NOW+timedelta(seconds=242),1242.0)
    ref=coordinator.acquire_one_shot(reference_profile('250220').profile_id)
    assert SourceRefreshState.objects.get(pk='host:'+m.HOST+':443').pending_id==ref.opportunity_id
    with pytest.raises(p.PolicyRejected,match='PENDING'):
        p.SourceCoordinator(clock=lambda:sample).acquire_one_shot('CHINABOND_ABC_0002')


def test_same_coordinator_refreshes_next_day_and_restart_debt_does_not_starve_new_codes(env):
    from datetime import timedelta
    from pam.market import source_policy as p
    m=feature();sample=p.ClockSample(NOW,1000.0)
    def sleep(seconds):
        nonlocal sample
        sample=p.ClockSample(sample.utc+timedelta(seconds=seconds),sample.mono+seconds)
    def exchange(code,guard,mark_sent):
        guard();mark_sent();return 200,raw(code),'application/json',(),sample.utc
    client=m.ReferenceHTTP(guard=lambda:None,coordinator=p.SourceCoordinator(clock=lambda:sample),sleep=sleep,exchange=exchange,monotonic=lambda:sample.mono)
    client.fetch('250220')
    sleep(86400)
    client.ready()
    assert client.eligible('250220')  # Same long-lived coordinator can refresh.
    restarted=m.ReferenceHTTP(guard=lambda:None,coordinator=p.SourceCoordinator(clock=lambda:sample),sleep=sleep)
    restarted.ready()
    assert not restarted.eligible('250220')  # Conservative restart floor.
    assert restarted.eligible('250221')  # Existing debt cannot starve unseen code.
    sleep(3600)
    assert restarted.eligible('250220')  # An hour later, same cached anchors mature.


def test_dns_failure_before_send_does_not_block_quote_host(env,monkeypatch):
    from pam.market import source_policy as p,bond_reference_transport as wire
    from pam.market.models import SourceRefreshState
    from pam.market.official_network import TransportRejected
    m=feature()
    def dns(*args):raise TransportRejected('DNS')
    monkeypatch.setattr(wire,'_resolve_public',dns)
    client=m.ReferenceHTTP(guard=lambda:None,coordinator=p.SourceCoordinator(clock=lambda:p.ClockSample(NOW,1000.0)))
    with pytest.raises(TransportRejected,match='DNS'):client.fetch('250220')
    assert SourceRefreshState.objects.get(pk='host:'+m.HOST+':443').status=='READY'
