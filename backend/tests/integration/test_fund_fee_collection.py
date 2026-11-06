from datetime import datetime, timedelta, timezone
import json
import pytest
from django.db import connection, DatabaseError
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.contrib.auth import get_user_model
from tests.unit.test_fund_fee_parsers import page

AT = datetime(2026, 11, 6, 1, tzinfo=timezone.utc)


def components():
    from pam.market import fund_fee_runtime as runtime, fund_fee_scope as scope
    from pam.market.fund_fee_models import FundFeeAttempt, FundFeeSnapshot, FundFeeResult
    return runtime, scope, FundFeeAttempt, FundFeeSnapshot, FundFeeResult


@pytest.fixture
def active(strategy_disk, monkeypatch):
    from pam.jobs.models import SystemSetting
    runtime, scope, *_ = components()
    monkeypatch.setattr(scope, '_sealed', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY, version=1, value=scope.expected_manifest())
    clock = [AT, 1000.]
    monkeypatch.setattr(runtime, 'utc_now', lambda: clock[0])
    monkeypatch.setattr(runtime, 'monotonic', lambda: clock[1])
    def advance(seconds):
        clock[0] += timedelta(seconds=seconds); clock[1] += seconds
    monkeypatch.setattr(runtime, 'sleep', advance)
    return clock, advance


def run(fetch, **kwargs):
    runtime, *_ = components()
    return runtime.run_fund_fees(at=runtime.utc_now(), guard=lambda: None,
        write_guard=lambda: None, transport=fetch, **kwargs)


def test_prepaid_bounded_batch_dedup_and_read_only_owner_api(active, monkeypatch):
    runtime, scope, Attempt, Snapshot, Result = components()
    clock, _ = active
    calls=[]
    def wire(code, url):
        assert not connection.in_atomic_block
        assert Attempt.objects.filter(code=code).exists()
        calls.append((code, clock[0]))
        return dict(status=200, body=page(code), mime='text/html', feedback=())
    assert run(wire)['requests'] == 12
    assert Snapshot.objects.count() == Result.objects.count() == 12
    assert all((b[1]-a[1]).total_seconds() >= 5 for a,b in zip(calls,calls[1:]))
    assert run(wire)['requests'] == 12
    assert len(set(c for c,t in calls)) == 24
    import socket
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a: pytest.fail('GET cannot fetch fees'))
    from pam.api.fund_fees import fund_fees
    monkeypatch.setattr('pam.api.fund_fees.timezone.now',lambda:clock[0])
    owner=get_user_model().objects.create(username='owner')
    req=RequestFactory().get('/api/v1/fund-fees/', {'code': calls[0][0]})
    req.user, req.request_id=owner, 'fee-read'
    with CaptureQueriesContext(connection) as sql:
        response=fund_fees(req)
    value=json.loads(response.content)
    assert response.status_code == 200 and value['schema_version'] == 'fund-fees-v1'
    assert value['data']['schedule']['subscription'][0]['standard']['value'] == '0.012'
    assert 'raw_body' not in response.content.decode()
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE','REPLACE')) for q in sql)
    req.GET=req.GET.copy(); req.GET['code']='000055'
    assert fund_fees(req).status_code == 400


def test_failure_retry_budget_and_host_feedback_survive_callbacks(active):
    _, _, Attempt, Snapshot, Result=components()
    clock, advance=active
    def limited(code,url):
        return dict(status=429,body=b'',mime='text/html',feedback=('7200',))
    assert run(limited)['requests'] == 1
    assert run(limited)['requests'] == 0
    advance(7201)
    assert run(limited)['requests'] == 1
    assert Snapshot.objects.count() == 0 and Result.objects.count() == 2


def test_guard_revocation_leaves_spent_attempt_without_publication(active):
    runtime, _, Attempt, Snapshot, Result=components()
    revoked=[False]
    def wire(code,url):
        revoked[0]=True
        return dict(status=200,body=page(code),mime='text/html',feedback=())
    def guard():
        if revoked[0]: raise ValueError('revoked')
    with pytest.raises(ValueError,match='revoked'):
        runtime.run_fund_fees(at=AT,guard=guard,write_guard=guard,transport=wire)
    assert Attempt.objects.count() == 1 and Snapshot.objects.count() == Result.objects.count() == 0


def test_scope_disabled_never_fetches_or_writes(strategy_disk, monkeypatch):
    runtime, scope, Attempt, *_ = components()
    monkeypatch.setattr(scope,'_sealed',None)
    assert run(lambda *a:pytest.fail('disabled wire'))['requests'] == 0
    assert Attempt.objects.count() == 0


def test_immutable_sql_and_same_code_day_cap(active):
    _, _, Attempt, Snapshot, Result = components()
    run(lambda code,url:dict(status=200,body=page(code),mime='text/html',feedback=()))
    with connection.cursor() as cursor:
        with pytest.raises(DatabaseError,match='IMMUTABLE'):
            cursor.execute('DELETE FROM market_fundfeesnapshot')
        with pytest.raises(DatabaseError,match='INVALID_FUND_FEE_ATTEMPT'):
            cursor.execute("INSERT INTO market_fundfeeattempt SELECT '11111111111111111111111111111111',code,local_date,3,host,request_url,claimed_at,initial FROM market_fundfeeattempt LIMIT 1")
