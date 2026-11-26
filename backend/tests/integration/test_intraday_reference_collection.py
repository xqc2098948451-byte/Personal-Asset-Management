from datetime import datetime, timedelta, timezone
from uuid import uuid4
from django.db import connection, DatabaseError
import pytest
from pam.market import intraday_reference_runtime as runtime, intraday_reference_scope as scope
from pam.market.intraday_reference_models import IntradayReferenceAttempt as Attempt, IntradayReferenceSnapshot as Snapshot, IntradayReferenceResult as Result
from pam.market.intraday_reference_store import read_intraday_references
from tests.unit.test_intraday_references import FIXTURES

AT=datetime(2026,11,6,15,tzinfo=timezone.utc)


@pytest.fixture
def active(strategy_disk,monkeypatch):
    from pam.jobs.models import SystemSetting
    monkeypatch.setattr(scope,'_sealed',None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY,version=1,value=scope.expected_manifest())
    clock=[AT,1000.]
    monkeypatch.setattr(runtime,'utc_now',lambda:clock[0])
    monkeypatch.setattr(runtime,'monotonic',lambda:clock[1])
    def advance(seconds):
        clock[0]+=timedelta(seconds=seconds)
        clock[1]+=seconds
    monkeypatch.setattr(runtime,'sleep',advance)
    return clock,advance


def fetcher(clock,fail=None):
    calls=[]
    def fetch(key,url):
        assert not connection.in_atomic_block
        assert Attempt.objects.filter(feed_key=key).exists()
        calls.append((key,clock[0]))
        if key==fail:
            raise OSError('must not expose upstream details')
        name,mime={'SP500':('sp500-quote.txt','application/json'),
            'NASDAQ100':('nasdaq-quote.txt','application/json'),
            'SGE_AU9999':('sge-live.html','text/html'),'XAU_CFD':('xau-quote.txt','text/plain')}[key]
        return dict(status=200,body=(FIXTURES/name).read_bytes(),mime=mime,feedback=())
    fetch.calls=calls
    return fetch


def run(fetch,guard=lambda:None):
    return runtime.run_intraday_references(at=runtime.utc_now(),guard=guard,transport=fetch)


def test_four_source_receipts_once_per_bucket_and_no_valuation_generation_change(active):
    from pam.market.models import MarketState
    from pam.core.models import SystemState
    clock,advance=active
    generation=(MarketState.objects.get(pk=1).data_generation,SystemState.objects.get().data_generation)
    fetch=fetcher(clock)
    assert run(fetch)['requests']==4
    assert Snapshot.objects.count()==4 and Result.objects.filter(status='SUCCEEDED').count()==4
    assert (fetch.calls[1][1]-fetch.calls[0][1]).total_seconds()>=5
    assert run(fetch)['requests']==0
    assert generation==(MarketState.objects.get(pk=1).data_generation,SystemState.objects.get().data_generation)
    advance(1800)
    assert run(fetch)['requests']==4 and Snapshot.objects.count()==8


def test_formal_round_uses_the_same_processing_with_independent_admission(active, monkeypatch):
    from pam.market import formal_reference_schedule

    clock, advance = active
    monkeypatch.setattr(scope, '_sealed', None)
    checked = []
    monkeypatch.setattr(formal_reference_schedule, 'require_schedule', checked.append)
    legacy_fetch = fetcher(clock)
    urls = {}

    def fetch(key, url):
        if key not in ('SP500', 'NASDAQ100'):
            return legacy_fetch(key, url)
        symbol, name = ('inx', '标普500指数') if key == 'SP500' else ('ndx', '纳斯达克100')
        assert url == f'https://hq.sinajs.cn/?list=gb_${symbol}'
        urls[key] = url
        fields = [''] * 30
        fields[0:8] = [name, '102.5', '2.5', '2026-11-06 22:59:00', '2.5', '101', '103', '100']
        fields[26] = '100'
        body = f'var hq_str_gb_${symbol}="{",".join(fields)}";'.encode('gb18030')
        return dict(status=200, body=body, mime='application/javascript', feedback=())

    assert run(legacy_fetch)['requests'] == 0
    result = runtime.run_intraday_references(at=AT, guard=lambda: None, transport=fetch, formal=True)
    assert result['requests'] == 4
    assert Result.objects.filter(status='SUCCEEDED').count() == 4
    assert checked[0] == AT and len(checked) > result['requests']
    for key, url in urls.items():
        attempt = Attempt.objects.get(feed_key=key)
        assert attempt.request_url == url
        snapshot = Snapshot.objects.get(feed_key=key)
        snapshot.clean()
        assert snapshot.payload['parsed']['price'] == '102.5'
        assert snapshot.payload['parsed']['source_at'] == '2026-11-06T14:59:00+00:00'
    from django.core.exceptions import ValidationError
    from pam.market.intraday_reference_contracts import request_url
    receipt = Result.objects.get(attempt__feed_key='SP500')
    prior = Snapshot(feed_key='SP500', captured_at=receipt.snapshot.captured_at,
                     payload={'source_url': request_url('SP500')})
    receipt.snapshot = prior
    receipt.reason = 'INTRADAY_UNCHANGED'
    with pytest.raises(ValidationError, match='Invalid intraday result'):
        receipt.clean()
    assert read_intraday_references(at=clock[0])['items'][0]['source'] == '新浪财经 / 标普500'
    from pam.market.intraday_reference_store import build_payload
    body = fetch('NASDAQ100', urls['NASDAQ100'])['body']
    with pytest.raises(ValueError, match='INTRADAY_INDEX_WRAPPER'):
        build_payload('SP500', urls['SP500'], body, captured_at=AT)
    with pytest.raises(ValueError, match='INTRADAY_INDEX_STALE_SESSION'):
        build_payload('NASDAQ100', urls['NASDAQ100'], body.replace(b'2026-11-06', b'2026-11-05'), captured_at=AT)
    advance(1800)
    advance(65)
    result = runtime.run_intraday_references(at=clock[0], guard=lambda: None, transport=fetch, formal=True)
    assert result['requests'] == 0 and result['reason'] == 'FORMAL_REFERENCE_WINDOW_MISSED'


def test_source_failure_does_not_stop_other_feeds_or_release_spent_opportunity(active):
    clock,_=active
    fetch=fetcher(clock,fail='SP500')
    result=run(fetch)
    assert result['requests']==4 and Snapshot.objects.count()==3
    assert Result.objects.filter(status='FAILED',reason='INTRADAY_NETWORK_FAILED').count()==1
    assert run(fetch)['requests']==0
    assert 'upstream' not in str(read_intraday_references(at=clock[0]))


def test_retry_after_applies_to_both_indices(active):
    clock,_=active
    calls=[]
    normal=fetcher(clock)
    def limited(key,url):
        calls.append(key)
        if key=='SP500':
            return dict(status=429,body=b'',mime='application/json',feedback=('7200',))
        return normal(key,url)
    run(limited)
    assert calls==['SP500','SGE_AU9999','XAU_CFD']


def test_revoked_or_expired_worker_cannot_publish_and_claim_stays_spent(active):
    clock,advance=active
    revoked=[False]
    def fetch(key,url):
        revoked[0]=True
        return fetcher(clock)(key,url)
    def guard():
        if revoked[0]:
            raise ValueError('revoked')
    with pytest.raises(ValueError,match='revoked'):
        run(fetch,guard)
    assert Attempt.objects.count()==1 and Snapshot.objects.count()==Result.objects.count()==0
    advance(36)
    assert run(fetcher(clock))['requests']==3


def test_database_guards_immutable_and_halfhour_unique(active):
    clock,_=active
    run(fetcher(clock))
    with connection.cursor() as cursor,pytest.raises(DatabaseError):
        cursor.execute('UPDATE market_intradayreferencesnapshot SET feed_key=%s',['NASDAQ100'])
    old=Attempt.objects.first()
    with pytest.raises(Exception):
        Attempt.objects.create(feed_key=old.feed_key,slot_at=old.slot_at,claimed_at=old.claimed_at,
            token=uuid4(),host=old.host,request_url=old.request_url)


def test_scope_off_has_no_wire_or_write(strategy_disk,monkeypatch):
    monkeypatch.setattr(scope,'_sealed',None)
    assert run(lambda *args:pytest.fail('unexpected HTTP'))['requests']==0
    assert Attempt.objects.count()==0


def test_single_feed_selector_cannot_send_another_source(active):
    clock,_=active;fetch=fetcher(clock)
    result=runtime.run_intraday_references(at=clock[0],guard=lambda:None,transport=fetch,feed_keys=('SP500',))
    assert result['requests']==1 and [k for k,_ in fetch.calls]==['SP500']
    active[1](1800)
    result=runtime.run_intraday_references(at=clock[0],guard=lambda:None,transport=fetch,feed_keys=('SP500',))
    assert result['items'][0]['reason']=='INTRADAY_UNCHANGED'
    assert Snapshot.objects.count()==1
    with pytest.raises(ValueError):runtime.run_intraday_references(at=clock[0],guard=lambda:None,transport=fetch,feed_keys=('BAD',))


def test_null_index_response_does_not_block_other_feeds(active):
    clock,_=active
    normal=fetcher(clock)
    def malformed(key,url):
        return dict(status=200,body=b'{"rc":0,"data":null}',mime='application/json',feedback=()) if key=='SP500' else normal(key,url)
    assert run(malformed)['requests']==4
    assert Result.objects.filter(status='FAILED',reason='INTRADAY_PARSE_FAILED').count()==1
    assert Snapshot.objects.count()==3


@pytest.mark.parametrize('phase',['claim','finish'])
def test_sqlite_busy_uses_real_persistencebusy_contract(active,monkeypatch,phase):
    from pam.core.errors import PersistenceBusy
    clock,_=active
    real=runtime.run_short_write
    once=[False]
    def busy(operation):
        if operation.__name__==phase and not once[0]:
            once[0]=True
            raise PersistenceBusy()
        return real(operation)
    monkeypatch.setattr(runtime,'run_short_write',busy)
    result=run(fetcher(clock))
    assert result['status']=='COMPLETED'
    assert any(r['reason']=='INTRADAY_DATABASE_BUSY' for r in result['items'])
    assert Snapshot.objects.filter(feed_key__in=('SGE_AU9999','XAU_CFD')).count()==2


def test_old_sge_source_date_cannot_be_hidden_by_fresh_capture(active):
    from pam.market.intraday_reference_store import build_payload,digest
    from pam.market.intraday_reference_contracts import request_url
    clock,_=active
    body=(FIXTURES/'sge-live.html').read_bytes().replace('2026年11月06日'.encode(),'2026年11月04日'.encode())
    payload=build_payload('SGE_AU9999',request_url('SGE_AU9999'),body,captured_at=clock[0])
    Snapshot.objects.create(feed_key='SGE_AU9999',payload=payload,payload_hash=digest(payload),captured_at=clock[0])
    sge=read_intraday_references(at=clock[0])['items'][2]
    assert sge['status']=='STALE' and sge['issue']=='INTRADAY_SOURCE_LAG'


def test_regressed_source_time_does_not_replace_newer_quote(active):
    clock,advance=active
    normal=fetcher(clock)
    run(normal)
    original=Snapshot.objects.get(feed_key='XAU_CFD').pk
    advance(1800)
    def regressed(key,url):
        response=normal(key,url)
        if key=='XAU_CFD':
            response['body']=response['body'].replace(b'10:47:00',b'09:47:00')
        return response
    run(regressed)
    assert list(Snapshot.objects.filter(feed_key='XAU_CFD').values_list('pk',flat=True))==[original]
    result=Result.objects.filter(attempt__feed_key='XAU_CFD').order_by('-completed_at').first()
    assert result.reason=='INTRADAY_SOURCE_REGRESSION' and result.status=='FAILED'
    current=read_intraday_references(at=clock[0])['items'][3]
    assert current['source_at']=='2026-11-06T02:47:00+00:00'
    assert current['issue']=='INTRADAY_SOURCE_REGRESSION'
