from datetime import datetime, timedelta, timezone
from django.db import connection,DatabaseError
import pytest
from pam.market import daily_reference_runtime as runtime, daily_reference_scope as scope
from pam.market.daily_reference_models import DailyReferenceAttempt,DailyReferenceSnapshot,DailyReferenceResult
from pam.market.daily_reference_store import read_daily_references
from tests.unit.test_daily_reference_parsers import sge
from tests.unit.test_mainland_daily_references import bars,xau

AT=datetime(2026,11,5,10,tzinfo=timezone.utc)


@pytest.fixture
def active(strategy_disk,monkeypatch):
    from pam.jobs.models import SystemSetting
    monkeypatch.setattr(scope,'_sealed',None);scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY,version=1,value=scope.expected_manifest())
    clock=[AT,1000.]
    monkeypatch.setattr(runtime,'utc_now',lambda:clock[0]);monkeypatch.setattr(runtime,'monotonic',lambda:clock[1])
    def advance(seconds):clock[0]+=timedelta(seconds=seconds);clock[1]+=seconds
    monkeypatch.setattr(runtime,'sleep',advance)
    return clock,advance


def transport(clock,*,fail=None):
    calls=[]
    def fetch(key,url):
        assert not connection.in_atomic_block
        assert DailyReferenceAttempt.objects.filter(feed_key=key).exists()
        calls.append((key,url,clock[0]))
        if key==fail:raise OSError('upstream secret')
        if key=='SGE_AU9999':body,mime=sge(day='2026-11-05'),'text/html'
        elif key=='XAU_CFD':body,mime=xau(),'application/javascript'
        else:body,mime=bars('SPX' if key=='SP500' else 'NDX100'),'application/json'
        return dict(status=200,body=body,mime=mime,feedback=())
    fetch.calls=calls
    return fetch


def run(fetch,**kw):
    return runtime.run_daily_references(at=runtime.utc_now(),guard=lambda:None,write_guard=lambda:None,transport=fetch,**kw)


def test_four_durable_mainland_feeds_and_daily_dedup(active):
    clock,_=active;fetch=transport(clock)
    assert run(fetch)['requests']==4 and DailyReferenceSnapshot.objects.count()==4
    assert (fetch.calls[1][2]-fetch.calls[0][2]).total_seconds()>=5
    assert run(fetch)['requests']==0
    items=read_daily_references(at=clock[0])['items']
    assert [r['status'] for r in items]==['AVAILABLE']*4
    assert items[3]['name'].endswith('CFD参考') and items[0]['source'].startswith('东方财富')


def test_failed_feed_retries_at_hour_but_never_over_daily_cap(active):
    clock,advance=active;fetch=transport(clock,fail='SP500')
    assert run(fetch)['requests']==4 and DailyReferenceSnapshot.objects.count()==3
    assert 'secret' not in str(read_daily_references(at=clock[0]))
    assert run(fetch)['requests']==0
    advance(3601);assert run(fetch)['requests']==1
    advance(3601);assert run(fetch)['requests']==0
    assert DailyReferenceAttempt.objects.filter(feed_key='SP500').count()==2


def test_retry_after_is_shared_by_both_eastmoney_indices(active):
    clock,advance=active;calls=[];normal=transport(clock)
    def limited(key,url):
        calls.append(key)
        if key in ('SP500','NASDAQ100'):return dict(status=429,body=b'',mime='application/json',feedback=('7200',))
        return normal(key,url)
    run(limited);assert calls==['SP500','SGE_AU9999','XAU_CFD']
    advance(3601);run(limited);assert len(calls)==3


def test_revoked_worker_keeps_spent_attempt_without_publication(active):
    clock,_=active;revoked=[False];normal=transport(clock)
    def fetch(key,url):result=normal(key,url);revoked[0]=True;return result
    def guard():
        if revoked[0]:raise ValueError('revoked')
    with pytest.raises(ValueError,match='revoked'):
        runtime.run_daily_references(at=AT,guard=guard,write_guard=guard,transport=fetch)
    assert DailyReferenceAttempt.objects.count()==1
    assert DailyReferenceSnapshot.objects.count()==DailyReferenceResult.objects.count()==0


def test_disabled_scope_never_fetches_or_writes(strategy_disk,monkeypatch):
    monkeypatch.setattr(scope,'_sealed',None)
    assert run(lambda *a:pytest.fail('disabled wire'))['requests']==0
    assert DailyReferenceAttempt.objects.count()==0


def test_one_time_new_host_initial_capture_preserves_old_host_attempt(active):
    clock,advance=active
    from pam.market.daily_reference_store import target_date,request_url
    day=target_date('SP500',clock[0])
    old=DailyReferenceAttempt.objects.create(feed_key='SP500',local_date=clock[0].date(),sequence=1,host='fred.stlouisfed.org',
        request_url=request_url('SP500',day,legacy=True),requested_date=day,claimed_at=clock[0],initial=True)
    DailyReferenceResult.objects.create(attempt=old,status='FAILED',reason='REFERENCE_NETWORK_FAILED',completed_at=clock[0])
    advance(3*3600)
    fetch=transport(clock)
    assert run(fetch)['requests']==0
    assert run(fetch,initial=True)['requests']==4
    assert run(fetch,initial=True)['requests']==0
    assert DailyReferenceAttempt.objects.filter(feed_key='SP500').count()==2
    assert DailyReferenceAttempt.objects.get(pk=old.pk).host=='fred.stlouisfed.org'


def test_exact_native_tls_get_keeps_query_and_no_auth(active,monkeypatch):
    from tests.market.test_yield_runtime import TLS
    from pam.market.daily_reference_store import request_url,target_date
    tls=TLS(body=bars());monkeypatch.setattr(runtime,'_resolve_public',lambda *a:'93.184.216.34')
    monkeypatch.setattr(runtime,'_connect_tls',lambda *a:tls)
    url=request_url('SP500',target_date('SP500',AT))
    result=runtime.BoundedReferenceTransport(guard=lambda:None)('SP500',url)
    assert result['status']==200 and result['body']==bars() and tls.closed
    assert tls.sent[0].startswith(b'GET /api/qt/stock/kline/get?secid=100.SPX&')
    assert b'Authorization:' not in tls.sent[0] and b'Cookie:' not in tls.sent[0]
    with pytest.raises(ValueError):runtime.BoundedReferenceTransport(guard=lambda:None)('SP500',url+'&extra=1')


def test_raw_sql_cannot_modify_or_exceed_daily_cap(active):
    clock,_=active;run(transport(clock))
    with connection.cursor() as cursor:
        with pytest.raises(DatabaseError,match='IMMUTABLE'):cursor.execute('DELETE FROM market_dailyreferencesnapshot')
        with pytest.raises(DatabaseError,match='INVALID_DAILY_REFERENCE_ATTEMPT'):
            cursor.execute("INSERT INTO market_dailyreferenceattempt SELECT '11111111111111111111111111111111',feed_key,local_date,3,host,request_url,requested_date,claimed_at,initial FROM market_dailyreferenceattempt LIMIT 1")
