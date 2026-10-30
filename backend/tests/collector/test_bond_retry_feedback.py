"""COLLECTORS-01/02 regressions; real policy parser/HTTP/SQLite, no live IO."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from pam.market.bond_conventions import DOCUMENTS
from pam.market.registry import SourceRegistry
from pam.market.http import PublicHTTP


class Clock:
    def __init__(self):
        self.now=datetime(2026,10,30,1,tzinfo=timezone.utc)
        self.mono=100.0
    def utc(self):return self.now
    def monotonic(self):return self.mono
    def advance(self,seconds):
        self.now+=timedelta(seconds=seconds);self.mono+=seconds


@pytest.mark.parametrize('status',[429,503])
def test_source06_retry_after_stops_same_batch_and_survives_instance_day_and_connection(strategy_disk,monkeypatch,status):
    from django.db import connections
    from pam.market import confirmed_bonds as mod
    from pam.market.collection_reports import BudgetUnavailable
    from pam.jobs.models import SystemSetting
    clock=Clock();requests=[]
    contracts=list(DOCUMENTS.values())[:2]
    def response(request):
        requests.append(str(request.url))
        if len(requests)==1:return httpx.Response(status,headers={'Retry-After':'172800'},content=b'limited')
        return httpx.Response(200,headers={'Content-Type':'text/html'},content=b'official')
    def factory(registry,**kwargs):
        return PublicHTTP(registry,transport=httpx.MockTransport(response),resolve_host=lambda _:['93.184.216.34'],
            sleep=clock.advance,clock=clock.monotonic,**kwargs)
    monkeypatch.setattr(mod,'PublicHTTP',factory)
    client=mod.ScopedContractClient([c.code for c in contracts],lambda **kwargs:None,
        backoff=mod.Source06HostBackoff(clock=clock.utc,monotonic=clock.monotonic))
    with pytest.raises(httpx.HTTPStatusError):client.get(contracts[0].spec.identifier,contracts[0].spec.paths[0])
    assert client.deferred and client.requested==1
    with pytest.raises(BudgetUnavailable):client.get(contracts[1].spec.identifier,contracts[1].spec.paths[0])
    assert len(requests)==1
    row=SystemSetting.objects.get(pk='source06-host-backoff:www.chinamoney.com.cn')
    assert row.value['until']=='2026-11-01T01:00:00+00:00'
    connections.close_all()
    clock.advance(86400)
    later=mod.ScopedContractClient([c.code for c in contracts],lambda **kwargs:None,
        backoff=mod.Source06HostBackoff(clock=clock.utc,monotonic=clock.monotonic))
    with pytest.raises(BudgetUnavailable):later.get(contracts[1].spec.identifier,contracts[1].spec.paths[0])
    assert len(requests)==1
    clock.advance(86400)
    assert later.get(contracts[1].spec.identifier,contracts[1].spec.paths[0]).body==b'official'
    assert len(requests)==2


def test_source06_ambiguous_feedback_persists_blocked(strategy_disk,monkeypatch):
    from pam.market import confirmed_bonds as mod
    from pam.jobs.models import SystemSetting
    from pam.market.collection_reports import BudgetUnavailable
    clock=Clock();contract=next(iter(DOCUMENTS.values()));requests=[]
    def response(request):
        requests.append(True)
        return httpx.Response(429,headers={'Retry-After':'60, 120'},content=b'limited')
    def factory(registry,**kwargs):
        return PublicHTTP(registry,transport=httpx.MockTransport(response),resolve_host=lambda _:['93.184.216.34'],
            sleep=clock.advance,clock=clock.monotonic,**kwargs)
    monkeypatch.setattr(mod,'PublicHTTP',factory)
    def client():return mod.ScopedContractClient([contract.code],lambda **kwargs:None,
        backoff=mod.Source06HostBackoff(clock=clock.utc,monotonic=clock.monotonic))
    with pytest.raises(httpx.HTTPStatusError):client().get(contract.spec.identifier,contract.spec.paths[0])
    assert SystemSetting.objects.get(pk='source06-host-backoff:www.chinamoney.com.cn').value['blocked'] is True
    clock.advance(3*86400)
    with pytest.raises(ValueError,match='SOURCE06_BACKOFF_BLOCKED') as blocked:
        client().get(contract.spec.identifier,contract.spec.paths[0])
    assert type(blocked.value) is ValueError
    assert requests==[True]


def test_source06_pending_host_debt_skips_batch_without_failure_provenance(strategy_disk):
    from pam.market import confirmed_bonds as mod
    from pam.market.models import BondCollectionFailure,MarketSource
    from pam.market.source_policy import ClockSample
    clock=Clock();debt=mod.Source06HostBackoff(clock=clock.utc,monotonic=clock.monotonic)
    debt.record(('172800',),wire=ClockSample(clock.utc(),clock.monotonic()))
    collector=mod.ConfirmedBondCollectors.__new__(mod.ConfirmedBondCollectors)
    collector.clock=clock.utc;collector.store=None;collector.owners=None;collector.contract_client=None
    collector._start=lambda _:None;collector._done=lambda *args:False;collector._scope=lambda *args:None
    collector.batch_claimer=lambda _:None
    reports=[];collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1),config={'codes':['269953','260016']})
    before=MarketSource.objects.count()
    outcome=collector.contracts(context)
    assert outcome.complete and outcome.last_success_data_date is None
    assert reports[0]['status']=='SKIPPED' and reports[0]['reason']=='SOURCE06_UPSTREAM_BACKOFF'
    assert reports[0]['counts']==dict(requested=0,received=0,published=0,failed=0)
    assert BondCollectionFailure.objects.count()==0 and MarketSource.objects.count()==before


def test_source06_first_http_backoff_marks_remaining_codes_unrequested(strategy_disk,monkeypatch):
    from pam.market import confirmed_bonds as mod
    from pam.jobs.market_refresh import MarketJobFailure
    clock=Clock();requests=[]
    class Query:
        def values_list(self,*args,**kwargs):return []
    class Revisions:
        def filter(self,**kwargs):return Query()
    monkeypatch.setattr(mod,'BondInstrumentRevision',SimpleNamespace(objects=Revisions()))
    class Adapter:
        def __init__(self,*args,client):self.client=client
        def collect_code(self,code,**kwargs):
            contract=next(c for c in DOCUMENTS.values() if c.code==code)
            self.client.get(contract.spec.identifier,contract.spec.paths[0])
            pytest.fail('429 cannot produce an accepted contract')
    monkeypatch.setattr(mod,'BondContractAdapter',Adapter)
    def response(request):
        requests.append(str(request.url));return httpx.Response(429,headers={'Retry-After':'172800'},content=b'limited')
    def factory(registry,**kwargs):
        return PublicHTTP(registry,transport=httpx.MockTransport(response),resolve_host=lambda _:['93.184.216.34'],
            sleep=clock.advance,clock=clock.monotonic,**kwargs)
    monkeypatch.setattr(mod,'PublicHTTP',factory)
    collector=mod.ConfirmedBondCollectors.__new__(mod.ConfirmedBondCollectors)
    collector.clock=clock.utc;collector.store=None;collector.owners=None;collector.contract_client=None
    collector._start=lambda _:None;collector._done=lambda *args:False;collector._scope=lambda *args:None
    collector.batch_claimer=lambda _:None
    reports=[];collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1),config={'codes':['269953','260016']})
    with pytest.raises(MarketJobFailure):collector.contracts(context)
    assert len(requests)==1
    assert reports[0]['counts']==dict(requested=1,received=1,published=0,failed=1)
    assert [i['status'] for i in reports[0]['items']]==['FAILED','SKIPPED']
    assert reports[0]['items'][1]['reason']=='SOURCE06_UPSTREAM_BACKOFF'


class Coordinator:
    """DB reservation seam only; production feedback parsing remains real."""
    def __init__(self):
        self.clock=Clock();self.completion=None;self.blocked=False;self.delay=None;self.closed=None
    def acquire_one_shot(self,profile_id):return SimpleNamespace(opportunity_id=uuid4())
    def _claim_send(self,attempt):return SimpleNamespace(attempt=attempt)
    def _sample(self):
        from pam.market.source_policy import ClockSample
        return ClockSample(self.clock.utc(),self.clock.monotonic())
    def _authorize(self,claim,sample):sample.validate()
    def _complete(self,attempt,**kwargs):
        from pam.market.source_policy import _retry_after,PolicyRejected
        assert self.closed()
        self.completion=kwargs
        try:self.delay,self.until=_retry_after(kwargs['feedback'],kwargs['wire'],self._sample())
        except PolicyRejected:self.blocked=True


class ErrorCDP:
    def __init__(self,body=b'{}'):
        self.body=body;self.closed=False;self.calls=[]
    def command(self,method,params=None,**kwargs):
        self.calls.append((method,params))
        if method=='Fetch.takeResponseBodyAsStream':return {'stream':'error-stream'}
        if method=='IO.read':return dict(data=self.body.decode(),eof=True)
        if method=='IO.close':return {}
        pytest.fail('HTTP error must not be fulfilled as a quote or replayed')
    def close(self):self.closed=True


def capture_error_response(status,*,headers=None,body=b'{}',close_unknown=False):
    from pam.market.quote_capture import _BrowserCapture,QUOTE_URL,QuoteCaptureRejected
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.market.official_network import TransportRejected
    coordinator=Coordinator();cdp=ErrorCDP(body);coordinator.closed=lambda:cdp.closed
    receipts=[]
    def capture(before_send):
        before_send()
        runner=_BrowserCapture(cdp,date(2026,10,30),before_send)
        runner.request_id='same-xhr';runner.network_id='network-xhr'
        try:
            runner.paused(dict(requestId='same-xhr',request={'url':QUOTE_URL},responseStatusCode=status,
                responseHeaders=headers if headers is not None else [
                    {'name':'Content-Type','value':'text/html'},{'name':'Content-Length','value':'2'},
                    {'name':'Retry-After','value':'60'}]))
        except QuoteCaptureRejected as error:
            receipts.append(getattr(error,'http_failure',None));raise
        finally:
            cdp.close()
            if close_unknown:raise TransportRejected('CLOSE_UNKNOWN')
    with pytest.raises(TransportRejected):
        GenericOfficialSourceTransport(coordinator).request_captured('CHINABOND_ABC_0002',
            quotation_date='2026-10-30',capture=capture,request_guard=lambda:None)
    return coordinator,cdp,receipts


@pytest.mark.parametrize('status',[429,503,401])
def test_source05_complete_error_response_keeps_actual_status_headers_and_retry_after(status):
    coordinator,cdp,receipts=capture_error_response(status)
    assert cdp.closed and coordinator.completion['outcome']=='NETWORK'
    assert coordinator.completion['feedback']==('60',) and coordinator.delay==60 and not coordinator.blocked
    assert receipts[0].response.status==status and receipts[0].response.body==b'{}'
    assert ('retry-after','60') in receipts[0].headers
    assert [m for m,_ in cdp.calls]==['Fetch.takeResponseBodyAsStream','IO.read','IO.close']


@pytest.mark.parametrize('headers,body',[
    ([{'name':'Content-Length','value':'3'},{'name':'Retry-After','value':'60'}],b'{}'),
    ([{'name':'Content-Length','value':'2097153'},{'name':'Retry-After','value':'60'}],b'{}'),
    ([{'name':'Content-Length','value':'2'},{'name':'Retry-After','value':'60, 120'}],b'{}'),
    ([{'name':'Content-Length','value':'2'},{'name':'Transfer-Encoding','value':'chunked'},{'name':'Retry-After','value':'60'}],b'{}'),
])
def test_source05_truncated_oversized_ambiguous_errors_stay_blocked(headers,body):
    coordinator,cdp,_=capture_error_response(429,headers=headers,body=body)
    assert cdp.closed and coordinator.blocked
    assert not any(m=='Fetch.fulfillRequest' for m,_ in cdp.calls)


def test_source05_complete_error_but_unknown_close_stays_pending():
    coordinator,_,_=capture_error_response(429,close_unknown=True)
    assert coordinator.completion is None


@pytest.mark.parametrize('feedback,delay',[(None,0),('Fri, 30 Oct 2026 01:02:00 GMT',120)])
def test_source05_error_without_mime_keeps_absent_or_http_date_feedback(feedback,delay):
    headers=[{'name':'Content-Length','value':'2'}]
    if feedback is not None:headers.append({'name':'Retry-After','value':feedback})
    coordinator,cdp,receipts=capture_error_response(503,headers=headers)
    assert cdp.closed and not coordinator.blocked and coordinator.delay==delay
    assert coordinator.completion['feedback']==(() if feedback is None else (feedback,))
    assert receipts[0].response.mime_type==''
