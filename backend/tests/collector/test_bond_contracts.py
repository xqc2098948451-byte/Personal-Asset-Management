from datetime import date,datetime,timezone
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from uuid import uuid4
import json
import httpx
import pytest
from django.db import connection,IntegrityError
from pam.core.errors import ImmutableRecord
from tests.collector.test_retention_foundation import market_template,env
from pam.market.bond_conventions import DOCUMENTS,parse_listing,select_facts,calculation_readiness
from pam.market.adapters.bond_contracts import BondContractAdapter

NOW=datetime(2026,10,14,tzinfo=timezone.utc)

def body(contract,*,day='2026-10-13',coupon='2.50',issuer=None,code=None):
    cells={'证券名称':contract.legal_name,'证券简称':'测试简称','证券代码':code or contract.code,
      '面值（元）':'100','发行人':issuer or contract.issuer,'发行价格（元/百元）':'100',
      '票面利率/浮动债首次票面利率(%)':coupon,'计息方式':'固定利率','付息频率':'按年付息',
      '计息基准':'实际/实际','发行日':'2026-01-01','上市流通日':'2026-01-02','起息日':'2026-01-02',
      '交易流通终止日':'2029-01-01','兑付日':'2029-01-02'}
    return ('中国外汇交易中心<span>'+day+' 12:30</span><table>'+''.join('<tr><td>'+k+'</td><td>'+v+'</td></tr>' for k,v in cells.items())+'</table>').encode()

@pytest.mark.parametrize('contract',DOCUMENTS.values())
def test_five_categories_and_literal_provenance(contract):
    raw=body(contract);parsed=parse_listing(contract,raw,observed_on=NOW.date())
    assert parsed['code']==contract.code and parsed['category']==contract.category
    assert parsed['effectivity']=='DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN'
    for field in parsed['fields'].values():
        assert field['body_sha256']==sha256(raw).hexdigest() and field['source_url']==contract.url
        assert field['role']=='VENUE_REPORTED_DATED_LISTING_FACT' and field['locator']
    assert 'currency' not in parsed['fields']

@pytest.mark.parametrize('mutation',[dict(code='999999'),dict(issuer='陌生主体'),dict(day='2027-01-01'),dict(coupon='NaN')])
def test_identity_future_invalid_rejected(mutation):
    contract=next(iter(DOCUMENTS.values()))
    with pytest.raises(ValueError):parse_listing(contract,body(contract,**mutation),observed_on=NOW.date())

def test_no_arbitrary_contract_or_executable_pdf():
    contract=next(iter(DOCUMENTS.values()))
    with pytest.raises(ValueError):parse_listing(replace(contract,url='https://evil.example/x'),body(contract),observed_on=NOW.date())
    with pytest.raises(ValueError):parse_listing(contract,b'%PDF-1.7 arbitrary account PDF',observed_on=NOW.date())

def test_selection_future_conflict_old_revision_and_unknown_category():
    c=next(iter(DOCUMENTS.values()));a=parse_listing(c,body(c,day='2026-10-12'),observed_on=NOW.date())
    b=parse_listing(c,body(c,day='2026-10-13',coupon='2.60'),observed_on=NOW.date())
    assert select_facts([a,b],date(2026,10,12))['selected']==[a['revision_id']]
    conflict=parse_listing(c,body(c,day='2026-10-13',coupon='2.70'),observed_on=NOW.date())
    assert select_facts([a,b,conflict],NOW.date())['status']=='CONFLICT'
    unknown=dict(a,category='UNRESOLVED')
    assert select_facts([unknown],NOW.date())['reason']=='UNRESOLVED_INSTRUMENT_CATEGORY'
    credit=dict(a,category='CORPORATE_CREDIT')
    assert select_facts([credit],NOW.date())['status']=='EXCLUDED'

def test_calculation_precise_gaps_no_defaults_or_ql():
    c=next(iter(DOCUMENTS.values()));facts=parse_listing(c,body(c),observed_on=NOW.date())
    result=calculation_readiness([facts],NOW.date())
    assert result['input'] is None and result['status']=='NOT_EVALUATED'
    assert 'currency' in result['missing'] and 'day_count_variant' in result['missing']
    assert 'complete_cashflow_schedule' in result['missing'] and 'current_contract_effectivity' in result['missing']
    assert result['quantlib_calls']==0

def publish(env,c=None,**kwargs):
    c=c or next(iter(DOCUMENTS.values()));adapter=BondContractAdapter(env['store'],env['owners'])
    return adapter,adapter.publish(c,body(c,**kwargs),fetched_at=NOW)

def test_publish_C_immutable_body_pins_and_temporal_contract(env):
    from pam.market.models import BondInstrumentRevision,RetentionPin
    adapter,row=publish(env);assert row.retention_class=='C'
    assert BondInstrumentRevision.objects.count()==1
    with pytest.raises(ImmutableRecord):row.delete()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:cursor.execute('UPDATE market_bondinstrumentrevision SET code=%s WHERE id=%s',['999999',row.pk.hex])
    assert adapter.select(row.code,date(2028,1,1))['status']=='PARTIAL_DATED_FACT_REVISION'
    assert env['service'].body_candidate(row.evidence.body_id,datetime(2028,1,1,tzinfo=timezone.utc)).reason=='SOURCE_VALIDATION'
    assert RetentionPin.objects.filter(owner_id='bond-contract-current').exists()

def test_idempotence_failure_prior_preserved_and_unknown_auto_queue(env):
    from pam.market.models import BondInstrumentRevision,BondEnrichmentRequest
    adapter,row=publish(env);_,again=publish(env)
    assert row.pk==again.pk and BondInstrumentRevision.objects.count()==1
    with pytest.raises(ValueError):adapter.publish(next(iter(DOCUMENTS.values())),b'bad',fetched_at=NOW)
    assert adapter.select(row.code,NOW.date())['selected']==[row.payload['revision_id']]
    result=adapter.enrich_codes(['777777'],protected_codes=[row.code],origin='PROTECTED',reference='holding-1',as_of=NOW.date(),collect=False)
    assert result['777777']['status']=='MISSING' and result[row.code]['status']=='PARTIAL_DATED_FACT_REVISION'
    assert BondEnrichmentRequest.objects.filter(code='777777').exists()

def test_field_conflict_retains_both_and_quote_not_ttl_for_contract(env):
    from pam.market.models import BondInstrumentRevision
    adapter,row=publish(env);publish(env,coupon='2.60')
    assert BondInstrumentRevision.objects.count()==2
    assert adapter.select(row.code,NOW.date())['status']=='CONFLICT'
    assert adapter.select(row.code,date(2030,1,1))['status']=='CONFLICT'

def test_old_date_conflict_originals_stay_protected_after_new_date_and_validation_retirement(env):
    from pam.market.models import RetentionPin,PinRelease
    from pam.market.retention import release_pin_group
    adapter,old=publish(env,day='2026-10-12',coupon='2.50')
    _,other=publish(env,day='2026-10-12',coupon='2.60')
    publish(env,day='2026-10-13',coupon='2.70')
    assert adapter.select(old.code,date(2026,10,12))['status']=='CONFLICT'
    assert adapter.select(old.code,date(2026,10,13))['status']=='PARTIAL_DATED_FACT_REVISION'
    env['owners'].register('bond-contract-validation',lambda reference:False)
    for group in RetentionPin.objects.filter(owner_id='bond-contract-validation').values_list('group',flat=True):
        release_pin_group(group,'bond-contract-validation','Isolated validation window retired',env['owners'])
    for row in (old,other):
        decision=env['service'].body_candidate(row.evidence.body_id,datetime(2028,1,1,tzinfo=timezone.utc))
        assert not decision.eligible
        # The service reports the first active pin; a fallback pin may precede
        # the separate explicit conflict pin. Prove both protection and that pin.
        conflict_pins=RetentionPin.objects.filter(reference=str(row.pk),pin_class='UNRESOLVED_CONFLICT',
          target_kind='body',target_identity=row.evidence.body_id)
        assert conflict_pins.exists() and env['owners'].resolve('bond-contract-current',str(row.pk)) is True
        assert not PinRelease.objects.filter(group__in=conflict_pins.values_list('group',flat=True)).exists()
        assert not PinRelease.objects.filter(owner_id='bond-contract-current',
          group__in=RetentionPin.objects.filter(reference=str(row.pk)).values_list('group',flat=True)).exists()

def test_failed_atomic_pin_registration_does_not_publish_revision(env,monkeypatch):
    from pam.market.models import BondInstrumentRevision,BondSourceAdmission
    adapter=BondContractAdapter(env['store'],env['owners'])
    monkeypatch.setattr(adapter,'_protect',lambda *a: (_ for _ in ()).throw(RuntimeError('pin failure')))
    c=next(iter(DOCUMENTS.values()))
    with pytest.raises(RuntimeError):adapter.publish(c,body(c),fetched_at=NOW)
    assert not BondInstrumentRevision.objects.exists() and not BondSourceAdmission.objects.exists()

def test_fake_abc_quote_snapshot_not_admitted(env):
    adapter=BondContractAdapter(env['store'],env['owners'])
    with pytest.raises(ValueError):adapter.enrich_quote_snapshot([uuid4()],protected_codes=[],reference='fake',as_of=NOW.date())

@pytest.mark.parametrize('code',['2604106x','../../x',123456,'','1'])
def test_code_queue_is_bounded_and_not_an_url(env,code):
    adapter=BondContractAdapter(env['store'],env['owners'])
    with pytest.raises(ValueError):adapter.enrich_codes([code],protected_codes=[],origin='PROTECTED',reference='test',as_of=NOW.date())

def test_exact_public_get_outside_write_transaction_auto_enrichment(env):
    from pam.market.http import PublicHTTP
    from pam.market.registry import SourceRegistry
    c=next(iter(DOCUMENTS.values()));calls=[]
    def reply(request):
        assert not connection.in_atomic_block
        calls.append(str(request.url));assert str(request.url)==c.url and request.method=='GET'
        return httpx.Response(200,headers={'content-type':'text/html'},content=body(c))
    client=PublicHTTP(SourceRegistry([c.spec]),transport=httpx.MockTransport(reply),resolve_host=lambda host:['8.8.8.8'],max_attempts=1)
    adapter=BondContractAdapter(env['store'],env['owners'],client=client)
    result=adapter.enrich_codes([c.code],protected_codes=['777777'],origin='VALIDATION',reference='review',as_of=NOW.date())
    assert calls==[c.url] and result[c.code]['status']=='PARTIAL_DATED_FACT_REVISION'
    assert result['777777']['status']=='MISSING' and result['777777']['enqueued']

def test_timeout_preserves_dated_contract_and_attempt_health(env):
    from pam.market.models import BondCollectionFailure
    adapter,row=publish(env)
    class Client:
        def get(self,*args):raise httpx.ConnectTimeout('synthetic timeout')
    adapter.client=Client();result=adapter.collect_code(row.code,as_of=NOW.date())
    assert result['status']=='PARTIAL_DATED_FACT_REVISION' and result['refresh_result']=='REFRESH_FAILED'
    assert result['revisions'][0]['document_date']=='2026-10-13'
    assert BondCollectionFailure.objects.get().reason=='REFRESH_FAILED'

def test_dns_failure_preserves_prior_revision_and_continues_bounded_batch(env):
    import socket
    from pam.market.http import PublicHTTP
    from pam.market.registry import SourceRegistry
    from pam.market.models import BondCollectionFailure,SourceValidationRecord
    contracts=sorted(DOCUMENTS.values(),key=lambda c:c.code)[:2]
    adapter,old=publish(env,c=contracts[0]);resolved=[];requests=[]
    def resolve(host):
        resolved.append(host)
        if len(resolved)==1:raise socket.gaierror(-2,'synthetic DNS resolution failure')
        return ['8.8.8.8']
    def reply(request):
        requests.append(str(request.url))
        contract=next(c for c in contracts if c.url==str(request.url))
        return httpx.Response(200,headers={'content-type':'text/html'},content=body(contract))
    adapter.client=PublicHTTP(SourceRegistry([c.spec for c in contracts]),
      transport=httpx.MockTransport(reply),resolve_host=resolve,max_attempts=1)
    result=adapter.enrich_codes([c.code for c in contracts],protected_codes=[],origin='PROTECTED',
      reference='dns-batch-regression',as_of=NOW.date())
    assert result[old.code]['selected']==[old.payload['revision_id']]
    assert result[old.code]['refresh_result']=='REFRESH_FAILED'
    assert result[contracts[1].code]['status']=='PARTIAL_DATED_FACT_REVISION'
    assert len(resolved)==2 and requests==[contracts[1].url]
    assert BondCollectionFailure.objects.get(code=old.code).reason=='REFRESH_FAILED'
    assert SourceValidationRecord.objects.filter(source=old.source,access_success=False,parse_success=False).exists()

def test_future_success_cannot_clear_historical_identity_conflict(env):
    from pam.market import evidence
    from pam.market.bond_conventions import PARSER_VERSION
    from pam.market.models import BondCollectionFailure,SourceValidationRecord
    adapter,row=publish(env);contract=next(c for c in DOCUMENTS.values() if c.code==row.code)
    failed_at=datetime(2026,10,15,4,tzinfo=timezone.utc)
    recovered_at=datetime(2026,10,16,4,tzinfo=timezone.utc)
    ev=evidence.archive(row.source,env['store'],body(contract,code='999999'),fetched_at=failed_at,
      mime_type='text/html',request_path=contract.spec.paths[0],parser_version=PARSER_VERSION)
    BondCollectionFailure.objects.create(source=row.source,evidence=ev,code=row.code,
      reason='SOURCE_IDENTITY_CONFLICT',recorded_at=failed_at)
    SourceValidationRecord.objects.create(source=row.source,evidence=row.evidence,access_success=True,
      parse_success=True,new_data_date=row.document_date,recorded_at=recovered_at)
    assert adapter.select(row.code,date(2026,10,15))['status']=='CONFLICT'
    assert adapter.select(row.code,date(2026,10,16))['status']=='PARTIAL_DATED_FACT_REVISION'

def test_wrong_identity_evidence_conflict_is_preserved_then_recovers(env,monkeypatch):
    from datetime import timedelta
    from pam.market.http import PublicResponse
    from pam.market.models import BondCollectionFailure,BondInstrumentRevision,SourceValidationRecord
    clock=[NOW]
    for model in (BondCollectionFailure,SourceValidationRecord):
        monkeypatch.setattr(model._meta.get_field('recorded_at'),'get_default',lambda:clock[0])
    adapter,row=publish(env);c=next(iter(DOCUMENTS.values()))
    initial=SourceValidationRecord.objects.get();assert initial.parse_success and initial.recorded_at==NOW
    class Client:
        def __init__(self):self.raw=body(c,code='999999')
        def get(self,*args):return PublicResponse(self.raw,{'content-type':'text/html'},c.url,NOW)
    client=Client();adapter.client=client
    clock[0]=NOW+timedelta(seconds=1)
    result=adapter.collect_code(c.code,as_of=NOW.date())
    assert result['status']=='CONFLICT' and result['reason']=='SOURCE_IDENTITY_CONFLICT' and not result['selected']
    assert BondInstrumentRevision.objects.count()==1
    failed=BondCollectionFailure.objects.get();assert env['store'].read(failed.evidence.body_id)==client.raw
    assert failed.recorded_at==clock[0] and SourceValidationRecord.objects.get(parse_success=False).recorded_at==failed.recorded_at
    assert adapter.readiness(c.code,NOW.date())['missing'][0]=='SOURCE_IDENTITY_CONFLICT'
    clock[0]=NOW+timedelta(seconds=2)
    client.raw=body(c);result=adapter.collect_code(c.code,as_of=NOW.date())
    assert result['status']=='PARTIAL_DATED_FACT_REVISION' and BondCollectionFailure.objects.count()==1
    recovered=SourceValidationRecord.objects.filter(parse_success=True).order_by('-recorded_at').first()
    assert recovered.recorded_at==clock[0] and initial.recorded_at<failed.recorded_at<recovered.recorded_at

def test_current_retirement_only_owns_current_pins_and_C_survives_body_pruning(env):
    from pam.market.models import RetentionPin,PinRelease
    from pam.market.retention import release_pin_group
    adapter,old=publish(env,day='2026-10-12');publish(env,day='2026-10-13',coupon='2.60')
    releases=list(PinRelease.objects.all());assert releases and all(r.owner_id=='bond-contract-current' for r in releases)
    assert not PinRelease.objects.filter(owner_id='bond-contract-validation').exists()
    # Explicitly retire the isolated validation fixture owner, not production.
    env['owners'].register('bond-contract-validation',lambda reference:False)
    for group in RetentionPin.objects.filter(owner_id='bond-contract-validation').values_list('group',flat=True):
        release_pin_group(group,'bond-contract-validation','Isolated test validation dependencies retired',env['owners'])
    decision=env['service'].body_candidate(old.evidence.body_id,datetime(2028,1,1,tzinfo=timezone.utc))
    assert decision.eligible and env['service'].prune_body(decision)
    assert adapter.read_revision(old.pk).payload==old.payload
    with pytest.raises(ValueError):adapter.read_revision(old.pk,require_body=True,history_reference='needs pruned original')

def test_history_required_original_remains_after_current_and_validation_retirement(env):
    from pam.market.models import RetentionPin
    from pam.market.retention import release_pin_group
    adapter,old=publish(env,day='2026-10-12');adapter.read_revision(old.pk,require_body=True,history_reference='immutable history-1')
    publish(env,day='2026-10-13')
    env['owners'].register('bond-contract-validation',lambda reference:False)
    for group in RetentionPin.objects.filter(owner_id='bond-contract-validation').values_list('group',flat=True):
        release_pin_group(group,'bond-contract-validation','Test window retired',env['owners'])
    assert env['service'].body_candidate(old.evidence.body_id,datetime(2028,1,1,tzinfo=timezone.utc)).reason=='EXPLICIT_HISTORICAL_EVIDENCE'

def test_discount_form_has_precise_unsupported_metric_and_never_QL(env):
    c=next(iter(DOCUMENTS.values()));raw=body(c).replace('固定利率'.encode(),'贴现'.encode()).replace(b'2.50',b'/')
    facts=parse_listing(c,raw,observed_on=NOW.date());result=calculation_readiness([facts],NOW.date())
    assert 'supported_coupon_type' in result['missing'] and result['input'] is None
