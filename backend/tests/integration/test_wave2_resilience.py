from datetime import datetime, timedelta, timezone

import httpx
import pytest

from pam.market import collection_reports as reports, host_admission as admission
from pam.market.eid_transport import EIDHTTP, EIDRequest
from tests.collector.test_retention_foundation import env, market_template

AT = datetime(2026, 11, 7, 10, tzinfo=timezone.utc)
HOST = 'eid.csrc.gov.cn'


def reader(wire):
    elapsed = [0.]
    def sleep(delay):
        elapsed[0] += delay
    return EIDHTTP(transport=httpx.MockTransport(wire), resolve_host=lambda _: ['8.8.8.8'],
                   sleep=sleep, monotonic=lambda: elapsed[0], clock=lambda: AT)


@pytest.mark.parametrize('failure', [502, 503, 'timeout'])
def test_eid_recovery_respects_gate_and_does_not_defer(env, failure):
    starts = []
    def wire(request):
        starts.append(client.monotonic())
        assert 'cookie' not in request.headers
        if len(starts) == 1:
            if failure == 'timeout':
                raise httpx.ReadTimeout('fixture')
            return httpx.Response(failure, headers={'set-cookie': 'test=secret'})
        return httpx.Response(200, json={})
    client = reader(wire)
    assert client.get(EIDRequest.detail('017641'), guard=lambda: None).body == b'{}'
    assert starts == pytest.approx([0, 5.1])
    reports.assert_eid_host_available(AT)


@pytest.mark.parametrize('status', [200, 503, 429, 403])
def test_eid_shared_cooldown_tiers(env, status):
    calls = []
    def wire(request):
        calls.append(request)
        return httpx.Response(status, json={'success': False},
                              headers={'retry-after': '10800'} if status == 429 else {})
    client = reader(wire)
    with pytest.raises((ValueError, httpx.HTTPStatusError)) as error:
        client.get(EIDRequest.fc('017641', AT.date(), AT.date()), guard=lambda: None)
    if status == 200:
        assert str(error.value) == 'EID_CATALOGUE_BACKOFF'
    durable = status in (403, 429)
    assert client.blocked is durable
    assert len(calls) == (1 if durable else 3)
    seconds = {429: 10800, 403: 3600}.get(status, 240)
    with pytest.raises(reports.BudgetUnavailable):
        reports.assert_eid_host_available(AT + timedelta(seconds=seconds - 1))
    reports.assert_eid_host_available(AT + timedelta(seconds=seconds))


@pytest.mark.parametrize('status, retry_after, seconds', [(503, 10800, 10800), (501, 1, 240), (501, 600, 600)])
def test_eid_terminal_5xx_preserves_retry_floor(env, status, retry_after, seconds):
    calls = []
    def wire(request):
        calls.append(request)
        return httpx.Response(status, headers={'retry-after': str(retry_after)})
    with pytest.raises(httpx.HTTPStatusError):
        reader(wire).get(EIDRequest.detail('017641'), guard=lambda: None)
    assert len(calls) == 1
    with pytest.raises(reports.BudgetUnavailable):
        reports.assert_eid_host_available(AT + timedelta(seconds=seconds - 1))
    reports.assert_eid_host_available(AT + timedelta(seconds=seconds))


@pytest.mark.parametrize('limit', [32, 45, 128, 133])
def test_eid_retries_stop_at_slot_limit(env, limit):
    from pam.jobs.collection_context import SlotRequests
    calls = []
    totals = {'attempted': 0}
    budget = SlotRequests(limit, totals)
    for _ in range(limit - 2):
        budget.charge()
    def wire(request):
        calls.append(request)
        return httpx.Response(503)
    with pytest.raises(httpx.HTTPStatusError), budget.request():
        reader(wire).get(EIDRequest.detail('017641'), guard=lambda: None)
    assert len(calls) == 2 and totals['attempted'] == limit
    with pytest.raises(reports.BudgetUnavailable):
        reports.assert_eid_host_available(AT + timedelta(seconds=239))
    with pytest.raises(ValueError, match='REQUEST_BUDGET'), budget.request():
        pytest.fail('exhausted slot admitted another request')


def test_gold_initial_and_slot_count_each_send_once(env, monkeypatch):
    from pam.jobs.models import SystemSetting
    from pam.market import gold_collectors, gold_initial, gold_scope
    from pam.market.gold_nav import GoldEIDRequest

    activity = gold_initial.InitialActivity(AT, AT + timedelta(minutes=15), ('160719',), 2, 0, 1024, 0, 'a'*64)
    initial = gold_initial.Budget(activity)
    monkeypatch.setattr(gold_scope, '_value', gold_scope.expected_manifest())
    SystemSetting.objects.create(key=gold_scope.KEY, version=1, value=gold_scope._value)
    SystemSetting.objects.create(key=gold_initial.KEY, version=1, value=activity.manifest())
    monkeypatch.setattr(gold_collectors, 'utc_now', lambda: AT)
    calls = []
    def wire(request):
        calls.append(request)
        return httpx.Response(502) if len(calls) == 1 else httpx.Response(200, json={})

    token = gold_initial._current.set(initial)
    try:
        client = reader(wire)
        client.scheme = 'http'
        run = gold_collectors._Run('nav', slot=AT, store=env['store'], guard=lambda: None,
                                   write_guard=lambda: None, transport=client)
        run.get(GoldEIDRequest('detail', activity.parents[0]))
        assert run.totals['attempted'] == initial.requests == len(calls) == 2
    finally:
        gold_initial._current.reset(token)


def test_edf_without_policy_and_aimd_floor(env):
    end = AT + timedelta(minutes=15)
    assert admission.acquire(HOST, 'first', end, at=AT)
    assert not admission.acquire(HOST, 'long', end, at=AT)
    short = AT + timedelta(minutes=1)
    assert not admission.acquire(HOST, 'short', short, at=AT)
    admission.feedback(HOST, congested=True)
    assert not admission.acquire(HOST, 'short', short, at=AT + timedelta(seconds=6))
    assert admission.acquire(HOST, 'short', short, at=AT + timedelta(seconds=10.2))
    for _ in range(8):
        admission.feedback(HOST, congested=False)
    assert not admission.acquire(HOST, 'long', end, at=AT + timedelta(seconds=15.299))
    assert admission.acquire(HOST, 'long', end, at=AT + timedelta(seconds=15.3))


def test_waf_on_gateway_error_is_durable(env):
    client = reader(lambda _: httpx.Response(503, text='<title>WAF</title>'))
    with pytest.raises(ValueError, match='security'):
        client.get(EIDRequest.detail('017641'), guard=lambda: None)
    assert client.blocked
    with pytest.raises(reports.BudgetUnavailable):
        reports.assert_eid_host_available(AT + timedelta(minutes=59))


def test_eid_retry_cannot_fit_gate_before_guard_deadline(env):
    calls = []
    def wire(request):
        calls.append(request)
        return httpx.Response(502)
    def guard():
        pass
    guard.deadline = AT + timedelta(seconds=5)
    client = reader(wire)
    with pytest.raises(httpx.HTTPStatusError):
        client.get(EIDRequest.detail('017641'), guard=guard)
    assert client.monotonic() == 0 and len(calls) == 1
    assert calls[0].extensions['timeout']['read'] < 5
