"""Forward report cutoffs and exact immutable evidence reuse, entirely offline."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from django.core.exceptions import ValidationError
from tests.collector.test_retention_foundation import env, market_template
from tests.unit.test_dividend_benchmarks import official_quarter_body

NEW = datetime(2026, 11, 8, 12, tzinfo=timezone.utc)
OLD = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)

@pytest.fixture
def policy(monkeypatch):
    from pam.jobs import calendar_collection_policy as p
    monkeypatch.setattr(p, '_value', None)
    monkeypatch.setattr(p, '_binding', None)
    p.install_policy(p.expected_manifest('2026-11-08T00:00:00+00:00'))
    return p

@pytest.mark.parametrize('key', ['eid.csrc.gov.cn/document/123',
    'dividend-report/009051/document/123', 'dividend-parse/009051/2026Q3/123',
    'dividend-benchmark/123', 'dividend-fee/round'])
def test_heavy_attempt_passes_real_store_after_fifteen_minutes(env, policy, key):
    from pam.market.fund_return_models import FundReturnAttempt
    row = FundReturnAttempt.objects.create(request_key=key, slot_at=NEW, claimed_at=NEW+timedelta(minutes=30))
    row.refresh_from_db()
    row.clean()

@pytest.mark.parametrize('slot,seconds,key', [
    (NEW,3000,'dividend-report/009051/document/123'), (NEW,3001,'eid.csrc.gov.cn/document/123'),
    (OLD,900,'dividend-parse/009051/2026Q3/123'), (OLD,1800,'eid.csrc.gov.cn/document/123'),
    (NEW,900,'dividend-nav/009051'), (NEW,900,'unknown/123')])
def test_expired_or_unrelated_attempt_is_not_relaxed(env, policy, slot, seconds, key):
    from pam.market.fund_return_models import FundReturnAttempt
    with pytest.raises(ValidationError):
        FundReturnAttempt.objects.create(request_key=key,slot_at=slot,claimed_at=slot+timedelta(seconds=seconds))

def test_store_clamps_to_original_trial_end(env, policy):
    from pam.market.fund_return_models import FundReturnAttempt
    with pytest.raises(ValidationError):
        FundReturnAttempt.objects.create(request_key='dividend-benchmark/123',
            slot_at=policy.TRIAL_END-timedelta(minutes=5),claimed_at=policy.TRIAL_END)

def fund_setup(monkeypatch, clock):
    from pam.market import fund_return_collection as c, fund_return_scope as s
    monkeypatch.setattr(s,'enabled',lambda:True)
    monkeypatch.setattr(s,'require_live_setting',lambda:None)
    monkeypatch.setattr(s,'recheck_config',lambda:None)
    monkeypatch.setattr(c,'utc_now',lambda:clock[0])
    monkeypatch.setattr(c,'target_periods',lambda at:('2026Q3',))
    monkeypatch.setattr(c,'report_check_due',lambda *a,**k:True)
    monkeypatch.setattr(c,'share_scope',lambda:{'017641':{'parent_code':'017641'}})
    monkeypatch.setattr(c,'catalog_data',lambda:{'parents':{'017641':{'fund_id':'13137'}}})
    monkeypatch.setattr(c,'INDEX_TICKERS',{})
    return c

CATALOG=('<tr><td>2026-10-26</td><td><a href="instance_show_pdf_id.do?instanceid=1471330">'
         '2026年第三季度报告</a></td></tr>').encode()
def fund_wire(clock,body=b'%PDF-fixture'):
    def wire(url,guard):
        guard()
        if 'fund_detail' in url:return SimpleNamespace(body=CATALOG,url=url,fetched_at=clock[0])
        if 'instance_show' in url:return SimpleNamespace(body=body,url=url,fetched_at=clock[0])
        raise ValueError('OFFLINE_MISSING_FX')
    return wire

def parsed(*a):return [dict(share_code='017641',nav_return_pct='1.08',reason=None)]
def test_fund_collector_publishes_at_thirty_minutes(env,policy,monkeypatch):
    from pam.market.fund_return_models import FundReturnInput
    clock=[NEW+timedelta(minutes=30)];c=fund_setup(monkeypatch,clock)
    monkeypatch.setattr(c,'extract_report_pdf',lambda body:'report')
    monkeypatch.setattr(c,'parse_domestic_report',parsed)
    c.run_fund_return_collection(at=clock[0],slot_at=NEW,store=env['store'],
        guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    assert FundReturnInput.objects.get(kind='DOMESTIC').payload['nav_return_pct']=='1.08'

@pytest.mark.parametrize('slot,elapsed',[(NEW,50),(OLD,15)])
def test_fund_rejects_exact_cutoff(env,policy,monkeypatch,slot,elapsed):
    clock=[slot+timedelta(minutes=elapsed)];c=fund_setup(monkeypatch,clock)
    with pytest.raises(ValueError,match='FUND_RETURN_SLOT'):
        c.run_fund_return_collection(at=clock[0],slot_at=slot,store=env['store'],
            guard=lambda:None,write_guard=lambda:None,fetch=lambda *a:pytest.fail('wire'))

def test_fund_publication_rejects_parse_reaching_cutoff(env,policy,monkeypatch):
    from pam.market.fund_return_models import FundReturnInput
    clock=[NEW+timedelta(minutes=30)];c=fund_setup(monkeypatch,clock)
    def extract(body):clock[0]=NEW+timedelta(minutes=50);return 'report'
    monkeypatch.setattr(c,'extract_report_pdf',extract)
    monkeypatch.setattr(c,'parse_domestic_report',parsed)
    with pytest.raises(ValueError,match='EXPIRED'):
        c.run_fund_return_collection(at=NEW,slot_at=NEW,store=env['store'],
            guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    assert not FundReturnInput.objects.exists()

@pytest.mark.parametrize('reason, expected_parses', [
    ('REPORT_PERIOD_NOT_COVERED', 1),
    ('FULL_PERIOD_RETURN_MISSING', 2),
])
def test_fund_reuses_exact_input_and_still_parses_new_version(env,policy,monkeypatch,reason,expected_parses):
    from pam.market.fund_return_models import FundReturnInput
    clock=[NEW];c=fund_setup(monkeypatch,clock);extracted=[]
    monkeypatch.setattr(c,'extract_report_pdf',lambda body:extracted.append(body) or 'report')
    monkeypatch.setattr(c,'parse_domestic_report',lambda *a:[dict(
        share_code='017641',nav_return_pct=None,reason=reason)])
    for hours in (0,1):
        clock[0]=NEW+timedelta(hours=hours)
        c.run_fund_return_collection(at=clock[0],slot_at=clock[0],store=env['store'],
            guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    assert extracted == [b'%PDF-fixture'] * expected_parses
    assert FundReturnInput.objects.get().payload['nav_return_pct'] is None
    monkeypatch.setattr(c,'parse_report_catalogue',lambda *a:[dict(period='2026Q3',
        publication_date='2026-10-27',instance_id='1471331',source_url=
        'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1471331')])
    clock[0]=NEW+timedelta(hours=2)
    c.run_fund_return_collection(at=clock[0],slot_at=clock[0],store=env['store'],
        guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock,b'%PDF-revised'))
    assert extracted == [b'%PDF-fixture'] * expected_parses + [b'%PDF-revised']
    assert FundReturnInput.objects.count()==2

def benchmark_setup(monkeypatch,clock):
    from pam.market import dividend_benchmark_collection as c
    monkeypatch.setattr(c,'approved_codes',lambda:('H00922',))
    monkeypatch.setattr(c,'utc_now',lambda:clock[0])
    class Reader:
        def get(self,request,*,guard):
            guard()
            return SimpleNamespace(body=official_quarter_body(),url=request.url,
                headers={'content-type':'application/json'},fetched_at=clock[0])
    return c,Reader()

def test_benchmark_uses_heavy_window_and_reuses_exact_revision(env,policy,monkeypatch):
    from pam.market.dividend_data_models import DividendDataRevision
    clock=[NEW+timedelta(minutes=30)];c,reader=benchmark_setup(monkeypatch,clock)
    result=c.run_collection(slot=NEW,periods=('2026Q3',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert (result['published'],result['failed'])==(1,0)
    monkeypatch.setattr(c,'parse_history',lambda *a,**k:pytest.fail('unchanged revision reparsed'))
    clock[0]=NEW+timedelta(hours=1,minutes=30)
    result=c.run_collection(slot=NEW+timedelta(hours=1),periods=('2026Q3',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert (result['attempted'],result['published'],result['failed'])==(1,0,0)
    assert DividendDataRevision.objects.filter(kind='BENCHMARK').count()==1

@pytest.mark.parametrize('slot,elapsed',[(NEW,50),(OLD,15)])
def test_benchmark_rejects_exact_cutoff(env,policy,monkeypatch,slot,elapsed):
    clock=[slot+timedelta(minutes=elapsed)];c,reader=benchmark_setup(monkeypatch,clock)
    with pytest.raises(ValueError,match='WINDOW_EXPIRED'):
        c.run_collection(slot=slot,periods=('2026Q3',),store=env['store'],
            guard=lambda:None,write_guard=lambda:None,transport=reader)

def dividend_setup(monkeypatch,clock):
    from pam.market import dividend_return_collection as c, dividend_return_scope as s
    from pam.market.dividend_live_nav import catalog
    from tests.integration.test_dividend_return_collection import REPORT
    full=catalog()
    monkeypatch.setattr(c,'catalog',lambda:dict(parents={'009051':full['parents']['009051']},
        shares={code:r for code,r in full['shares'].items() if r['parent_code']=='009051'}))
    monkeypatch.setattr(c,'utc_now',lambda:clock[0])
    monkeypatch.setattr(c,'selected_periods',lambda slot:('2026Q3',))
    monkeypatch.setattr(s,'require_live_setting',lambda:None)
    monkeypatch.setattr(s,'recheck_config',lambda:None)
    extracted=[]
    monkeypatch.setattr(c,'extract_report_pdf',lambda body:extracted.append(body) or REPORT)
    class Reader:
        def get(self,request,*,guard):
            guard()
            body=(CATALOG.replace(b'1471330',b'1608323') if request.kind=='detail' else b'%PDF-fixture')
            return SimpleNamespace(body=body,url=request.url.replace('https://','http://',1),
                headers={'content-type': 'text/html' if request.kind == 'detail' else 'application/pdf'},
                fetched_at=clock[0])
    return c,Reader(),extracted

def test_dividend_publishes_at_thirty_minutes_and_reuses_three_shares(env,policy,monkeypatch):
    from pam.market.dividend_return_models import DividendReturnObservation
    clock=[NEW+timedelta(minutes=30)];c,reader,extracted=dividend_setup(monkeypatch,clock)
    result=c.run_collection(slot=NEW,parents=('009051',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert (result['published'],result['failed'])==(3,0)
    clock[0]=NEW+timedelta(hours=1,minutes=30)
    result=c.run_collection(slot=NEW+timedelta(hours=1),parents=('009051',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert (result['published'],result['failed'])==(0,0)
    assert len(extracted)==1 and DividendReturnObservation.objects.count()==3

@pytest.mark.parametrize('slot,elapsed',[(NEW,50),(OLD,15)])
def test_dividend_rejects_exact_cutoff(env,policy,monkeypatch,slot,elapsed):
    clock=[slot+timedelta(minutes=elapsed)];c,reader,_=dividend_setup(monkeypatch,clock)
    with pytest.raises(ValueError,match='WINDOW_EXPIRED'):
        c.run_collection(slot=slot,parents=('009051',),store=env['store'],
            guard=lambda:None,write_guard=lambda:None,transport=reader)

@pytest.mark.parametrize('kind',['fund','dividend','benchmark'])
def test_collectors_reject_beyond_heavy_cutoff(env,policy,monkeypatch,kind):
    clock=[NEW+timedelta(minutes=51)]
    if kind=='fund':
        c=fund_setup(monkeypatch,clock)
        with pytest.raises(ValueError,match='FUND_RETURN_SLOT'):
            c.run_fund_return_collection(at=clock[0],slot_at=NEW,store=env['store'],
                guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    elif kind=='dividend':
        c,reader,_=dividend_setup(monkeypatch,clock)
        with pytest.raises(ValueError,match='WINDOW_EXPIRED'):
            c.run_collection(slot=NEW,parents=('009051',),store=env['store'],
                guard=lambda:None,write_guard=lambda:None,transport=reader)
    else:
        c,reader=benchmark_setup(monkeypatch,clock)
        with pytest.raises(ValueError,match='WINDOW_EXPIRED'):
            c.run_collection(slot=NEW,periods=('2026Q3',),store=env['store'],
                guard=lambda:None,write_guard=lambda:None,transport=reader)


def test_dividend_parse_reaching_deadline_cannot_publish(env,policy,monkeypatch):
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.fund_return_models import FundReturnResult
    from tests.integration.test_dividend_return_collection import REPORT
    clock=[NEW+timedelta(minutes=30)];c,reader,_=dividend_setup(monkeypatch,clock)
    def extract(body):clock[0]=NEW+timedelta(minutes=50);return REPORT
    monkeypatch.setattr(c,'extract_report_pdf',extract)
    result=c.run_collection(slot=NEW,parents=('009051',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert result['published']==0 and result['failed']==1
    assert not DividendReturnObservation.objects.exists()
    assert FundReturnResult.objects.get(attempt__request_key__startswith='dividend-parse/').status=='FAILED'


def test_benchmark_changed_body_is_parsed_and_validated(env,policy,monkeypatch):
    from pam.market.dividend_data_models import DividendDataRevision
    clock=[NEW+timedelta(minutes=30)];c,reader=benchmark_setup(monkeypatch,clock)
    c.run_collection(slot=NEW,periods=('2026Q3',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=reader)
    class Changed:
        def get(self,request,*,guard):
            guard()
            return SimpleNamespace(body=official_quarter_body().replace(b'"H00922"',b'"000922"'),
                url=request.url,headers={'content-type':'application/json'},fetched_at=clock[0])
    clock[0]=NEW+timedelta(hours=1,minutes=30)
    result=c.run_collection(slot=NEW+timedelta(hours=1),periods=('2026Q3',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=Changed())
    assert (result['published'],result['failed'])==(0,1)
    assert DividendDataRevision.objects.filter(kind='BENCHMARK').count()==1


def test_fund_incomplete_share_set_must_parse_again(env,policy,monkeypatch):
    clock=[NEW];c=fund_setup(monkeypatch,clock);extracted=[]
    monkeypatch.setattr(c,'extract_report_pdf',lambda body:extracted.append(body) or 'report')
    monkeypatch.setattr(c,'parse_domestic_report',parsed)
    c.run_fund_return_collection(at=NEW,slot_at=NEW,store=env['store'],
        guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    monkeypatch.setattr(c,'share_scope',lambda:{'017641':{'parent_code':'017641'},'019172':{'parent_code':'017641'}})
    clock[0]=NEW+timedelta(hours=1)
    c.run_fund_return_collection(at=clock[0],slot_at=clock[0],store=env['store'],
        guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    assert len(extracted)==2

@pytest.mark.parametrize('status',['SUCCEEDED','UNCHANGED'])
def test_forward_success_result_cannot_complete_at_or_after_deadline(env,policy,status):
    from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
    attempt=FundReturnAttempt.objects.create(request_key='dividend-report/009051/document/123',
        slot_at=NEW,claimed_at=NEW+timedelta(minutes=30))
    with pytest.raises(ValidationError):
        FundReturnResult.objects.create(attempt=attempt,status=status,
            reason='FUND_RETURN_RAW_CAPTURED',completed_at=NEW+timedelta(minutes=50))


def test_forward_expired_failure_can_still_leave_audit_and_legacy_validation_stays(env,policy):
    from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
    attempt=FundReturnAttempt.objects.create(request_key='dividend-report/009051/document/123',
        slot_at=NEW,claimed_at=NEW+timedelta(minutes=30))
    FundReturnResult.objects.create(attempt=attempt,status='FAILED',
        reason='FUND_RETURN_FETCH_FAILED',completed_at=NEW+timedelta(minutes=51))
    old=FundReturnAttempt.objects.create(request_key='dividend-report/009051/document/123',
        slot_at=OLD,claimed_at=OLD)
    FundReturnResult.objects.create(attempt=old,status='SUCCEEDED',
        reason='FUND_RETURN_RAW_CAPTURED',completed_at=OLD+timedelta(minutes=16))

@pytest.mark.parametrize('kind',['fund','dividend'])
def test_report_collectors_cannot_start_at_original_end(env,policy,monkeypatch,kind):
    slot=policy.TRIAL_END-timedelta(minutes=5);clock=[policy.TRIAL_END]
    if kind=='fund':
        c=fund_setup(monkeypatch,clock)
        with pytest.raises(ValueError,match='FUND_RETURN_SLOT'):
            c.run_fund_return_collection(at=clock[0],slot_at=slot,store=env['store'],
                guard=lambda:None,write_guard=lambda:None,fetch=fund_wire(clock))
    else:
        c,reader,_=dividend_setup(monkeypatch,clock)
        with pytest.raises(ValueError,match='WINDOW_EXPIRED'):
            c.run_collection(slot=slot,parents=('009051',),store=env['store'],
                guard=lambda:None,write_guard=lambda:None,transport=reader)

def test_public_report_http_timeout_shrinks_to_remaining_slot(monkeypatch):
    import httpx
    from pam.market import fund_return_collection as c, http
    from pam.jobs import collection_context
    original=httpx.Client;timeouts=[]
    def client(**kwargs):
        timeouts.append(kwargs['timeout'])
        kwargs['transport']=httpx.MockTransport(lambda request:httpx.Response(200,content=b'%PDF-fixture'))
        return original(**kwargs)
    monkeypatch.setattr(c.httpx,'Client',client)
    monkeypatch.setattr(c,'utc_now',lambda:NEW)
    monkeypatch.setattr(http,'public_addresses',lambda host:['1.1.1.1'])
    monkeypatch.setattr(collection_context,'wait_for_host',lambda *a:None)
    monkeypatch.setattr(collection_context,'current',lambda:None)
    def guard():pass
    guard.deadline=NEW+timedelta(seconds=2)
    c.public_fetch('https://personal1.vanguard.com/pub/Pdf/p968.pdf',guard)
    assert timeouts[0].read==2 and timeouts[0].connect==2
