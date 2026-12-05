"""Pure boundary tests; no browser, network or Linux storage qualification."""
from dataclasses import replace
from datetime import date, datetime, timezone
from hashlib import sha256
import importlib
import json
from uuid import uuid4

import pytest


def capture_module():
    return importlib.import_module('pam.market.quote_capture')


@pytest.fixture
def no_contract_debt(monkeypatch):
    """Old pure dispatcher/scope tests isolate the new persistent debt boundary."""
    from pam.market import confirmed_bonds as mod
    from pam.market.source_policy import ClockSample
    class NoDebt:
        HOST='www.chinamoney.com.cn'
        def __init__(self,*,clock=lambda:datetime(2026,10,30,1,tzinfo=timezone.utc),**kwargs):self.clock=clock
        def check(self):return ClockSample(self.clock(),100.0)
        def record(self,*args,**kwargs):pytest.fail('Synthetic non-HTTP test unexpectedly records server debt')
    monkeypatch.setattr(mod,'Source06HostBackoff',NoDebt)


def test_capture_rejects_cross_query_raw_and_ui_bindings():
    from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate
    from pam.market.bond_quotes import DateBindingEvidence
    mod = capture_module()
    candidate = ChinaBondQuoteCandidate('SOURCE05', 'CHINABOND_ABC_0002', '1',
        'S05-REAL-OBSERVED-STRICT-v2', uuid4(), 'a' * 64, '2026-10-30',
        datetime(2026, 10, 30, 1, tzinfo=timezone.utc), ())
    binding = DateBindingEvidence(date(2026, 10, 30), date(2026, 10, 30), 'request-1',
        'request-1', 'request-1', candidate.raw_evidence_id, candidate.raw_sha256,
        candidate.validator_version, True, 'CONFLICT_FREE')
    ui = mod.QuoteUIEvidence('request-1', 'request-1', mod.OFFICIAL_UI_URL,
        '农业银行2026年10月30日柜台流通式债券报价（现券买卖）', '2026-10-30',
        '0002', candidate.raw_sha256, candidate.captured_at, 0,network_request_id='42.1',fetch_request_id='fetch-1')
    matched = mod.MatchedQuoteCapture(candidate, binding, ui)
    assert matched.validate(date(2026, 10, 30)) == date(2026, 10, 30)
    for changed in (replace(ui, query_identity='other'), replace(ui, response_identity='other'),
            replace(ui, raw_sha256='b' * 64), replace(ui, selected_date='2026-10-29'),
            replace(ui, title='农业银行2026年10月29日柜台流通式债券报价（现券买卖）'),
            replace(ui, trader_code='0001'), replace(ui, captured_at=datetime(2026, 10, 29, tzinfo=timezone.utc)),
            replace(ui, row_count=1),replace(ui,network_request_id=''),replace(ui,fetch_request_id='bad/id')):
        with pytest.raises(ValueError):
            mod.MatchedQuoteCapture(candidate, binding, changed).validate(date(2026, 10, 30))
    with pytest.raises(ValueError):
        matched.validate(date(2026, 10, 29))
    for changed in (replace(candidate,source_id='SOURCE06'),replace(candidate,profile_version='2'),
            replace(candidate,validator_version='other'),replace(candidate,rows=[]),
            replace(candidate,captured_at=datetime(2026,10,30,1))):
        with pytest.raises(ValueError):
            mod.MatchedQuoteCapture(changed,binding,replace(ui,captured_at=changed.captured_at)).validate(date(2026,10,30))


def test_pre_wire_exact_abc_scope_rejects_cookies_redirect_and_duplicate_json():
    mod = capture_module()
    from pam.market.official_profiles import CHINABOND_ABC_0002 as profile
    body = profile.request_body('2026-10-30').decode()
    req = dict(url='https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation',
        method='POST', postData=body, headers={'Cookie': 'must-not-be-sent', 'Authorization': 'must-not-be-sent'})
    assert mod.checked_quote_request(req, date(2026, 10, 30)) == profile.request_body('2026-10-30')
    for changed in (dict(req, url=req['url']+'?x=1'), dict(req, method='GET'),
            dict(req, postData=body.replace('0002', '0001')), dict(req, postData=body.replace('2026-10-30','2026-10-29')),
            dict(req, postData=body[:-1]+',"traderCode":"0002"}')):
        with pytest.raises(ValueError):
            mod.checked_quote_request(changed, date(2026, 10, 30))
    assert mod.anonymous_headers(req['headers']) == []


def test_cdp_launch_never_disables_sandbox_or_opens_tcp(tmp_path):
    mod = capture_module()
    args = mod.browser_arguments(tmp_path / 'chrome', tmp_path / 'profile')
    assert '--remote-debugging-pipe' in args
    assert '--no-sandbox' not in args and '--single-process' not in args
    assert not any(arg.startswith('--remote-debugging-port') for arg in args)
    assert '--no-proxy-server' in args


def test_contract_scope_is_config_intersection_and_uses_shanghai_day():
    mod = importlib.import_module('pam.market.confirmed_bonds')
    assert mod.scoped_contract_codes({'codes': ['2603001', '269953']}) == ('2603001', '269953')
    for bad in ({'codes':['230407']}, {'codes':[]}, {'codes':['269953','269953']}, {'codes':['269953', '999999']},
            {'codes':['269953',{}]}):
        with pytest.raises(ValueError): mod.scoped_contract_codes(bad)
    assert mod.shanghai_day(datetime(2026,10,29,17,tzinfo=timezone.utc)) == date(2026,10,30)


def test_browser_absence_fails_before_official_attempt(tmp_path):
    mod = capture_module()
    class Transport:
        def request_captured(self, *args, **kwargs):
            pytest.fail('Missing browser must not consume an official opportunity')
    producer = mod.SandboxedQuoteCapture(None, transport=Transport(), binary=tmp_path/'absent')
    with pytest.raises(mod.QuoteCaptureRejected, match='BROWSER_UNAVAILABLE'):
        producer.capture(quotation_date=date(2026,10,30), request_guard=lambda:None)


def test_external_capture_consumes_one_claim_and_closes_before_completion():
    from tests.collector.test_official_transport import Clock, Coordinator
    from pam.market.official_transport import GenericOfficialSourceTransport, WireResponse
    mod=capture_module()
    coordinator=Coordinator(Clock())
    transport=GenericOfficialSourceTransport(coordinator)
    closed=[]
    def capture(before_send):
        before_send()
        closed.append(True)
        response=WireResponse('CHINABOND_ABC_0002','1','S05-REAL-OBSERVED-STRICT-v2',
            200,b'{}','application/json',sha256(b'{}').hexdigest(),coordinator.clock().utc)
        return mod.CapturedQuoteResponse(response,None)
    original=coordinator._complete
    def complete(*args,**kwargs):
        assert closed
        return original(*args,**kwargs)
    coordinator._complete=complete
    result=transport.request_captured('CHINABOND_ABC_0002',quotation_date='2026-10-30',capture=capture,request_guard=lambda:None)
    assert result.response.body==b'{}'
    assert coordinator.events==['reserve','claim','complete']
    assert coordinator.completion['outcome']=='OK'


def test_scope_revocation_at_actual_browser_send_never_releases_post():
    from tests.collector.test_official_transport import Clock, Coordinator
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.market.official_network import TransportRejected
    coordinator=Coordinator(Clock());transport=GenericOfficialSourceTransport(coordinator)
    guards=[];released=[]
    def guard():
        guards.append(True)
        if len(guards)>1:raise ValueError('revoked')
    def capture(before_send):
        before_send();released.append(True)
    with pytest.raises(TransportRejected):
        transport.request_captured('CHINABOND_ABC_0002',quotation_date='2026-10-30',capture=capture,request_guard=guard)
    assert not released and coordinator.completion['outcome']=='NETWORK'


def test_intercepted_xhr_is_canonical_anonymous_one_send_and_other_posts_blocked():
    mod=capture_module()
    from pam.market.official_profiles import CHINABOND_ABC_0002 as profile
    class CDP:
        def __init__(self):self.sent=[]
        def command(self,method,params=None,**kwargs):self.sent.append((method,params));return {}
    cdp=CDP();guard=[]
    browser=mod._BrowserCapture(cdp,date(2026,10,30),lambda:guard.append(True))
    browser.session='s';browser.selected=True
    request=dict(url=mod.QUOTE_URL,method='POST',headers={'Cookie':'private','Authorization':'private'},
        postData=json.dumps(json.loads(profile.request_body('2026-10-30'))))
    browser.paused(dict(requestId='one',networkId='net-one',request=request))
    browser.paused(dict(requestId='two',networkId='net-two',request=request))
    import base64
    assert guard==[True]
    allowed=cdp.sent[0]
    assert allowed[0]=='Fetch.continueRequest'
    assert base64.b64decode(allowed[1]['postData'])==profile.request_body('2026-10-30')
    assert allowed[1]['headers']==[{'name':'Accept-Encoding','value':'identity'}]
    assert cdp.sent[1][0]=='Fetch.failRequest'


def test_default_page_query_cannot_spend_post_before_visible_date_selection():
    mod=capture_module()
    class CDP:
        def __init__(self):self.sent=[]
        def command(self,method,params=None,**kwargs):self.sent.append(method);return {}
    cdp=CDP()
    browser=mod._BrowserCapture(cdp,date(2026,10,30),lambda:pytest.fail('unsolicited wire'))
    from pam.market.official_profiles import CHINABOND_ABC_0002 as profile
    browser.paused(dict(requestId='initial',networkId='net',request=dict(url=mod.QUOTE_URL,
        method='POST',headers={},postData=profile.request_body('2026-10-30').decode())))
    assert cdp.sent==['Fetch.failRequest']


def test_contract_client_refuses_unselected_codes_before_external_io():
    from pam.market.confirmed_bonds import ScopedContractClient
    from pam.market.bond_conventions import DOCUMENTS
    class Client:
        def get(self,*args):pytest.fail('out-of-scope GET reached client')
    client=ScopedContractClient(['269953'],lambda **kwargs:None,client=Client())
    other=next(c for c in DOCUMENTS.values() if c.code=='260016')
    with pytest.raises(ValueError,match='SOURCE06_SCOPE'):
        client.get(other.spec.identifier,other.spec.paths[0])
    assert client.requested==0


def test_cdp_redirect_and_external_document_never_followed():
    mod=capture_module()
    class CDP:
        def __init__(self):self.sent=[]
        def command(self,method,params=None,**kwargs):self.sent.append(method);return {}
    cdp=CDP();browser=mod._BrowserCapture(cdp,date(2026,10,30),lambda:None)
    with pytest.raises(ValueError,match='REDIRECT'):
        browser.paused(dict(requestId='r',request={'url':mod.OFFICIAL_UI_URL},responseStatusCode=302,responseHeaders=[]))
    browser.paused(dict(requestId='external',resourceType='Script',request=dict(url='https://other.example/x.js',method='GET')))
    assert cdp.sent==['Fetch.failRequest','Fetch.failRequest']


def test_browser_numeric_dns_pin_rejects_private_peer():
    mod=capture_module()
    args=mod.browser_arguments('/runtime/chrome','/private/profile',selected_ip='93.184.216.34')
    assert '--host-resolver-rules=MAP www.chinabond.com.cn 93.184.216.34,MAP * ~NOTFOUND' in args
    with pytest.raises(RuntimeError):
        mod.browser_arguments('/runtime/chrome','/private/profile',selected_ip='127.0.0.1')


def test_legacy_adapter_invalid_date_still_rejects_before_any_wire(tmp_path, monkeypatch):
    from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter, ChinaBondAdapterRejected
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.market.evidence import BodyStore
    transport=GenericOfficialSourceTransport(None)
    calls=[]
    monkeypatch.setattr(transport,'request',lambda *args,**kwargs:calls.append(True))
    adapter=ChinaBondABCAdapter(transport,BodyStore(tmp_path/'raw'))
    with pytest.raises(ChinaBondAdapterRejected):adapter.fetch(quotation_date='2026-02-30')
    assert not calls


def test_failure_after_browser_post_reports_actual_attempt_and_preserves_last_good(tmp_path):
    from types import SimpleNamespace
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    from pam.jobs.market_refresh import MarketJobFailure
    class Capture:
        attempted=True;received=True
        def capture(self,**kwargs):raise ValueError('UI title unavailable after response')
    collector=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
    collector.clock=lambda:datetime(2026,10,30,1,tzinfo=timezone.utc)
    collector._start=lambda _:None;collector._done=lambda *args:False
    collector._scope=lambda *args:None
    from pam.market.quote_diagnostics import QuoteDiagnostics
    collector._diagnostic=lambda ctx:QuoteDiagnostics(tmp_path,str(ctx.ref.run_id),1,collector.clock(),clock=collector.clock)
    collector.quote_capture=Capture()
    saved=[];reports=[]
    collector.quote_store=SimpleNamespace(failed_refresh=lambda **kwargs:saved.append(True))
    collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1))
    with pytest.raises(MarketJobFailure):collector.quotes(context)
    assert saved==[True]
    assert reports[0]['status']=='FAILED'
    assert reports[0]['counts']==dict(requested=1,received=1,published=0,failed=1)


def test_browser_header_override_never_carries_stale_length_or_token():
    mod=capture_module()
    assert mod.anonymous_headers({'Content-Length':'999','X-CSRF-Token':'private',
        'Content-Type':'application/json','Accept':'application/json'})==[
        {'name':'Content-Type','value':'application/json'},{'name':'Accept','value':'application/json'}]


def test_full_fake_cdp_flow_returns_same_intercepted_xhr_bytes():
    mod=capture_module()
    from pam.market.official_profiles import CHINABOND_ABC_0002 as profile
    from tests.collector.test_chinabond_abc_adapter import raw
    body=raw();events=[]
    class CDP:
        def __init__(self):self.events=[];self.clicks=0;self.commands=[]
        def next_event(self,**kwargs):return self.events.pop(0) if self.events else None
        def command(self,method,params=None,**kwargs):
            self.commands.append((method,params))
            if method=='Browser.getVersion':return {'userAgent':'original-stock-agent'}
            if method=='Target.createBrowserContext':return {'browserContextId':'context'}
            if method=='Target.createTarget':return {'targetId':'target'}
            if method=='Target.attachToTarget':return {'sessionId':'session'}
            if method=='Runtime.evaluate':
                expr=params['expression']
                if 'const titles=' in expr:
                    return {'result':{'value':{'url':mod.OFFICIAL_UI_URL,
                        'titles':['农业银行2026年10月30日柜台流通式债券报价（现券买卖）'],
                        'rows':[['农业银行','999000','','','','','','','','']]}}}
                return {'result':{'value':{'x':100,'y':100}}}
            if method=='Input.dispatchMouseEvent' and params['type']=='mouseReleased':
                self.clicks+=1
                if self.clicks in (1,3):
                    self.events.append(dict(sessionId='session',method='Fetch.requestPaused',params=dict(
                        requestId='default' if self.clicks==1 else 'actual',networkId='network-actual',
                        request=dict(url=mod.QUOTE_URL,method='POST',headers={},postData=profile.request_body('2026-10-30').decode()))))
            if method=='Fetch.continueRequest' and params['requestId']=='actual':
                self.events.append(dict(sessionId='session',method='Fetch.requestPaused',params=dict(
                    requestId='actual',request={'url':mod.QUOTE_URL},responseStatusCode=200,
                    responseHeaders=[{'name':'Content-Type','value':'application/json'}])))
            if method=='Fetch.takeResponseBodyAsStream':return {'stream':'response-stream'}
            if method=='IO.read':return {'data':body.decode(),'base64Encoded':False,'eof':True}
            if method=='Fetch.fulfillRequest':
                self.events.append(dict(sessionId='session',method='Network.loadingFinished',
                    params={'requestId':'network-actual','encodedDataLength':len(body)}))
            return {}
    cdp=CDP();browser=mod._BrowserCapture(cdp,date(2026,10,30),lambda:events.append('send'))
    result=browser.run()
    assert result.response.body==body and result.response.sha256==sha256(body).hexdigest()
    assert result.ui_evidence.row_count==1 and result.ui_evidence.trader_code=='0002'
    assert result.ui_evidence.query_identity==result.ui_evidence.response_identity
    assert events==['send']
    assert [p['requestId'] for m,p in cdp.commands if m=='Fetch.failRequest']==['default']
    assert [p['requestId'] for m,p in cdp.commands if m=='Fetch.takeResponseBodyAsStream']==['actual']
    import base64
    assert [base64.b64decode(p['body']) for m,p in cdp.commands if m=='Fetch.fulfillRequest']==[body]


def test_contract_daily_budget_skip_reports_no_wire_or_new_business_date():
    from types import SimpleNamespace
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    collector=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
    collector.clock=lambda:datetime(2026,10,30,1,tzinfo=timezone.utc)
    collector._start=lambda _:None;collector._done=lambda *args:False
    collector._scope=lambda *args:None
    from pam.market.collection_reports import BudgetUnavailable
    def exhausted(_):raise BudgetUnavailable('SOURCE_BUDGET')
    collector.batch_claimer=exhausted
    reports=[];collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1),config={'codes':['269953']})
    outcome=collector.contracts(context)
    assert outcome.complete and outcome.last_success_data_date is None
    assert reports[0]['status']=='SKIPPED' and reports[0]['counts']['requested']==0
    assert reports[0]['business_dates']==[]


def test_quote_daily_budget_skip_never_records_failed_refresh(tmp_path):
    from types import SimpleNamespace
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    from pam.market.source_policy import PolicyRejected
    class Capture:
        attempted=False;received=False
        def capture(self,**kwargs):raise PolicyRejected('DAILY')
    collector=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
    collector.clock=lambda:datetime(2026,10,30,1,tzinfo=timezone.utc)
    collector._start=lambda _:None;collector._done=lambda *args:False
    collector._scope=lambda *args:None;collector.quote_capture=Capture()
    from pam.market.quote_diagnostics import QuoteDiagnostics
    collector._diagnostic=lambda ctx:QuoteDiagnostics(tmp_path,str(ctx.ref.run_id),1,collector.clock(),clock=collector.clock)
    collector.quote_store=SimpleNamespace(failed_refresh=lambda **kwargs:pytest.fail('no wire occurred'))
    reports=[];collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1))
    outcome=collector.quotes(context)
    assert outcome.complete and outcome.last_success_data_date is None
    assert reports[0]['status']=='SKIPPED' and reports[0]['counts']['requested']==0


@pytest.mark.parametrize('failed_code,status,received,published,existing',[
    (None,'PUBLISHED',2,2,False),('2603001','PARTIAL',1,1,False),(None,'UNCHANGED_RECONFIRMED',2,0,True)])
def test_contract_batch_uses_only_configured_gets_and_preserves_dated_facts(monkeypatch,no_contract_debt,failed_code,status,received,published,existing):
    from types import SimpleNamespace
    from pam.market import confirmed_bonds as mod
    from pam.market.bond_conventions import DOCUMENTS
    from pam.market.http import PublicResponse
    from pam.jobs.scheduler import JobOutcome
    now=datetime(2026,10,29,17,tzinfo=timezone.utc)
    rows={code:SimpleNamespace(pk=uuid4(),document_date=date(2026,10,13)) for code in ('269953','2603001')}
    class Query:
        def __init__(self,values):self.values=values
        def values_list(self,*args,**kwargs):return [value.pk for value in self.values]
        def __iter__(self):return iter(self.values)
    class Revisions:
        def filter(self,**kwargs):
            if 'code' in kwargs:return Query([rows[kwargs['code']]] if existing else [])
            return Query([r for r in rows.values() if str(r.pk) in kwargs['pk__in']])
    class Evidence:
        def filter(self,**kwargs):return Query([SimpleNamespace(pk=uuid4())])
    requested=[]
    class Client:
        def get(self,identifier,path):
            contract=DOCUMENTS[identifier];requested.append(contract.code)
            if contract.code==failed_code:raise OSError('synthetic network failure')
            return PublicResponse(b'synthetic official dated body',{'content-type':'text/html'},contract.url,now)
    class Adapter:
        def __init__(self,store,owners,*,client):self.client=client
        def collect_code(self,code,*,as_of,_commit):
            if as_of!=date(2026,10,30):raise ValueError('UTC day was incorrectly used')
            contract=next(c for c in DOCUMENTS.values() if c.code==code)
            self.client.get(contract.spec.identifier,contract.spec.paths[0])
            row=_commit(lambda:rows[code],data_date=rows[code].document_date)
            return {'revision_refs':[str(row.pk)]}
    monkeypatch.setattr(mod,'BondInstrumentRevision',SimpleNamespace(objects=Revisions()))
    monkeypatch.setattr(mod,'RawMarketEvidence',SimpleNamespace(objects=Evidence()))
    monkeypatch.setattr(mod,'BondContractAdapter',Adapter)
    monkeypatch.setattr(mod,'_checked',lambda _:None)
    checkpoints=[]
    def batch(context,key,checkpoint,mutation):
        result=mutation();checkpoints.append(checkpoint);return result
    monkeypatch.setattr(mod,'commit_batch',batch)
    collector=mod.ConfirmedBondCollectors.__new__(mod.ConfirmedBondCollectors)
    collector.clock=lambda:now;collector.store=None;collector.owners=None
    collector._start=lambda _:None;collector._done=lambda *args:False
    operations=[];collector._scope=lambda ctx,operation:operations.append(operation)
    collector._outcome=lambda _:JobOutcome(True,last_success_data_date=date(2026,10,13))
    collector.batch_claimer=lambda _:None;collector.contract_client=Client()
    reports=[];collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1),config={'codes':['269953','2603001']})
    if failed_code:
        with pytest.raises(mod.MarketJobFailure):collector.contracts(context)
    else:
        assert collector.contracts(context).last_success_data_date==date(2026,10,13)
    assert requested==['2603001','269953']
    report=reports[0]
    assert report['status']==status
    assert report['counts']==dict(requested=2,received=received,published=published,failed=int(failed_code is not None))
    assert report['business_dates']==['2026-10-13']
    assert report['checked_at']=='2026-10-29T17:00:00+00:00'
    assert all(item['business_date'] in ('2026-10-13',None) for item in report['items'])
    assert any(c.get('publication_refs')==report['publication_refs'] for c in checkpoints)


def test_valid_response_then_missing_ui_completes_validation_with_known_feedback():
    from tests.collector.test_official_transport import Clock, Coordinator
    from pam.market.official_transport import GenericOfficialSourceTransport, WireResponse
    from pam.market.official_network import TransportRejected
    mod=capture_module();coordinator=Coordinator(Clock())
    transport=GenericOfficialSourceTransport(coordinator)
    response=WireResponse('CHINABOND_ABC_0002','1','S05-REAL-OBSERVED-STRICT-v2',200,b'{}',
        'application/json',sha256(b'{}').hexdigest(),coordinator.clock().utc)
    def capture(before_send):
        before_send()
        raise mod.QuoteCaptureRejected('UI_CAPTURE_TIMEOUT',completed_capture=mod.CapturedQuoteResponse(response,None,('60',)))
    with pytest.raises(TransportRejected):
        transport.request_captured('CHINABOND_ABC_0002',quotation_date='2026-10-30',capture=capture,request_guard=lambda:None)
    assert coordinator.completion['outcome']=='VALIDATION'
    assert coordinator.completion['feedback']==('60',)


def test_unknown_browser_close_never_completes_pending_opportunity():
    from tests.collector.test_official_transport import Clock, Coordinator
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.market.official_network import TransportRejected
    coordinator=Coordinator(Clock());transport=GenericOfficialSourceTransport(coordinator)
    def capture(before_send):
        before_send();raise TransportRejected('CLOSE_UNKNOWN')
    with pytest.raises(TransportRejected,match='CLOSE_UNKNOWN'):
        transport.request_captured('CHINABOND_ABC_0002',quotation_date='2026-10-30',capture=capture,request_guard=lambda:None)
    assert coordinator.completion is None


def test_contract_revocation_after_host_wait_has_zero_actual_send_count(monkeypatch,no_contract_debt):
    from pam.market import confirmed_bonds as mod
    from pam.market.bond_conventions import DOCUMENTS
    revoked=[]
    class DelayedHTTP:
        def __init__(self,*args,request_guard,**kwargs):self.guard=request_guard
        def get(self,*args):
            revoked.append(True)
            self.guard()
            pytest.fail('revoked batch reached wire')
    def guard(**kwargs):
        if revoked:raise ValueError('scope revoked after host wait')
    monkeypatch.setattr(mod,'PublicHTTP',DelayedHTTP)
    client=mod.ScopedContractClient(['269953'],guard)
    contract=next(c for c in DOCUMENTS.values() if c.code=='269953')
    with pytest.raises(ValueError):client.get(contract.spec.identifier,contract.spec.paths[0])
    assert client.requested==0 and client.responses==[]


@pytest.mark.parametrize('reason',['SOURCE_BUDGET','SOURCE_BUDGET_CLOCK','SOURCE_BUDGET_STATE'])
def test_poisoned_budget_is_failure_never_normal_budget_skip(reason):
    from types import SimpleNamespace
    from pam.market.confirmed_bonds import ConfirmedBondCollectors,MarketJobFailure
    collector=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
    collector.clock=lambda:datetime(2026,10,30,1,tzinfo=timezone.utc)
    collector._start=lambda _:None;collector._done=lambda *args:False;collector._scope=lambda *args:None
    def bad(_):raise ValueError(reason)
    collector.batch_claimer=bad
    reports=[];collector.reporter=lambda ctx,report:reports.append(report)
    context=SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(),attempt=1),config={'codes':['269953']})
    with pytest.raises(MarketJobFailure):collector.contracts(context)
    assert reports[0]['status']=='FAILED' and reports[0]['counts']['requested']==0


def test_chunked_response_stops_at_size_limit_without_fulfillment():
    mod=capture_module()
    class CDP:
        def __init__(self):self.total=0;self.sizes=[];self.closed=False
        def command(self,method,params=None,**kwargs):
            if method=='Fetch.takeResponseBodyAsStream':return {'stream':'bounded'}
            if method=='IO.read':
                self.sizes.append(params['size']);self.total+=params['size']
                return {'data':'x'*params['size'],'eof':False}
            if method=='IO.close':self.closed=True;return {}
            pytest.fail('Unbounded full-body retrieval or rejected body reached UI')
    cdp=CDP();browser=mod._BrowserCapture(cdp,date(2026,10,30),lambda:None)
    browser.request_id='actual';browser.network_id='actual-network'
    with pytest.raises(mod.QuoteCaptureRejected,match='QUOTE_SIZE'):
        browser.paused(dict(requestId='actual',request={'url':mod.QUOTE_URL},responseStatusCode=200,
            responseHeaders=[{'name':'Content-Type','value':'application/json'}]))
    assert cdp.total==2097153 and cdp.sizes[-1]==1 and cdp.closed


def test_ui_receipt_payload_is_closed_content_addressed_and_carries_actual_ids():
    mod=capture_module()
    ui=mod.QuoteUIEvidence('query-1','query-1',mod.OFFICIAL_UI_URL,
        '农业银行2026年10月30日柜台流通式债券报价（现券买卖）','2026-10-30','0002','a'*64,
        datetime(2026,10,30,1,tzinfo=timezone.utc),2,network_request_id='42.1',fetch_request_id='interception-job-1')
    receipt=ui.payload()
    digest=receipt.pop('sha256')
    assert digest==sha256(json.dumps(receipt,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    assert receipt['network_request_id']=='42.1' and receipt['fetch_request_id']=='interception-job-1'
    assert receipt['captured_at']=='2026-10-30T01:00:00+00:00'
    assert set(receipt)=={'schema_version','query_identity','response_identity','network_request_id','fetch_request_id',
        'page_url','title','selected_date','trader_code','raw_sha256','captured_at','row_count'}


def test_quote_ui_receipt_is_in_same_business_publication_checkpoint(monkeypatch):
    from types import SimpleNamespace
    from pam.market import confirmed_bonds as mod
    from pam.jobs.scheduler import _json
    ui=capture_module().QuoteUIEvidence('query-1','query-1',capture_module().OFFICIAL_UI_URL,
        '农业银行2026年10月30日柜台流通式债券报价（现券买卖）','2026-10-30','0002','a'*64,
        datetime(2026,10,30,1,tzinfo=timezone.utc),1,network_request_id='42.1',fetch_request_id='actual')
    collector=mod.ConfirmedBondCollectors.__new__(mod.ConfirmedBondCollectors)
    collector._scope=lambda *args:None
    monkeypatch.setattr(mod,'_checked',lambda _:None)
    saved=[]
    def batch(context,key,checkpoint,operation):
        checked=_json(checkpoint)
        result=operation()
        saved.append((checked,result))
        return result
    monkeypatch.setattr(mod,'commit_batch',batch)
    publication=SimpleNamespace(snapshot=SimpleNamespace(sides=SimpleNamespace(count=lambda:2)))
    writer=collector._writer(None,'quote','SOURCE05','bond_quote',quote_capture=ui.payload())
    assert writer(lambda:publication,data_date=date(2026,10,30)) is publication
    assert saved[0][0]['quote_capture']==ui.payload()
    assert saved[0][1].accepted==2


def test_quote_writer_returns_publication_from_committed_attempt(monkeypatch):
    from pam.market import confirmed_bonds

    collector = confirmed_bonds.ConfirmedBondCollectors.__new__(confirmed_bonds.ConfirmedBondCollectors)
    collector._scope = lambda *_: None
    monkeypatch.setattr(confirmed_bonds, '_checked', lambda _: None)

    def retry_after_rollback(context, key, checkpoint, mutation):
        mutation()
        return mutation()

    monkeypatch.setattr(confirmed_bonds, 'commit_batch', retry_after_rollback)
    committed = object()
    attempts = iter((object(), committed))
    writer = collector._writer(None, 'reference', 'SOURCE06', 'bond_contract')
    assert writer(lambda: next(attempts)) is committed
