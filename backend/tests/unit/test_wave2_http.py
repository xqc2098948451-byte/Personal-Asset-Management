from datetime import datetime, timedelta, timezone

import httpx
import pytest

from pam.jobs import collection_context as context
from pam.market import http, fund_return_collection as reports

AT = datetime(2026, 11, 7, 10, tzinfo=timezone.utc)
URL = 'https://personal1.vanguard.com/pub/Pdf/p968.pdf'


@pytest.fixture
def wire(monkeypatch):
    clients, requests, sleeps, replies = [], [], [], []
    original = httpx.Client
    def send(request):
        requests.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    def create(**kwargs):
        assert not kwargs['trust_env'] and not kwargs['follow_redirects']
        assert kwargs['limits'].max_keepalive_connections > 0
        kwargs['transport'] = httpx.MockTransport(send)
        clients.append(original(**kwargs))
        return clients[-1]
    monkeypatch.setattr(httpx, 'Client', create)
    monkeypatch.setattr(http, 'public_addresses', lambda _: ['8.8.8.8'])
    monkeypatch.setattr(http.random, 'uniform', lambda lo, hi: hi / 2)
    monkeypatch.setattr(reports.time, 'sleep', sleeps.append)
    monkeypatch.setattr(reports, 'utc_now', lambda: AT)
    monkeypatch.setattr(context, 'utc_now', lambda: AT)
    monkeypatch.setattr(context, 'wait_for_host', lambda *args: None)
    return clients, requests, sleeps, replies


@pytest.mark.parametrize('document', [True, False])
@pytest.mark.parametrize('remaining, expected', [(None, 30), (90, 30), (3, 3)])
def test_timeout_ceiling_even_with_larger_defaults(document, remaining, expected):
    timeout = http.request_timeout(remaining, default=90, connect=60, document=document)
    assert timeout.read == timeout.connect == expected


def test_public_fetch_worker_reuse_jitter_and_cookie_isolation(wire):
    clients, requests, sleeps, replies = wire
    replies.extend([httpx.ReadTimeout('fixture'), httpx.Response(503, headers={'Retry-After': '4'}),
                    httpx.Response(200, headers={'Set-Cookie': 'token=secret'}, content=b'pdf'),
                    httpx.Response(200, content=b'pdf')])
    with context.worker_context('fund-returns', AT, AT + timedelta(minutes=5), lambda: None):
        for _ in range(2):
            assert reports.public_fetch(URL, lambda: None).body == b'pdf'
        assert len(clients) == 1 and not clients[0].is_closed
    assert clients[0].is_closed and sleeps == [.5, 4]
    assert all('cookie' not in r.headers and 'authorization' not in r.headers for r in requests)
    assert all(r.extensions['timeout']['read'] == 30 for r in requests)


def test_public_fetch_retries_share_slot_budget(wire):
    _, requests, sleeps, replies = wire
    replies.extend(httpx.Response(503) for _ in range(4))
    totals = {'attempted': 0}
    budget = context.SlotRequests(4, totals)
    for _ in range(2):
        with pytest.raises(httpx.HTTPStatusError), budget.request():
            reports.public_fetch(URL, lambda: None)
    assert len(requests) == totals['attempted'] == 4
    assert sleeps == [.5, 1]


def test_public_fetch_retry_after_cannot_spend_deadline(wire):
    clients, requests, sleeps, replies = wire
    replies.append(httpx.Response(429, headers={'Retry-After': '15'}))
    def guard():
        pass
    guard.deadline = AT + timedelta(seconds=10)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        reports.public_fetch(URL, guard)
    assert exc.value.retry_at == AT + timedelta(seconds=15)
    assert not sleeps and len(requests) == 1 and clients[0].is_closed


def test_public_http_reuses_session_and_refreshes_dns(wire):
    from pam.market.registry import SourceRegistry, SourceSpec
    clients, requests, sleeps, replies = wire
    hosts = []
    spec = SourceSpec('fixture', 'v1', 'www.example.com', ('/fixture.pdf',),
                      ('application/pdf',), 4096, 'FIXTURE_ONLY', .1, 'fixture', 'Asia/Shanghai')
    replies.extend([httpx.Response(502, headers={'Set-Cookie': 'token=secret'}),
                    httpx.Response(200, headers={'Content-Type': 'application/pdf'}, content=b'pdf')])
    client = http.PublicHTTP(SourceRegistry([spec]), sleep=sleeps.append,
                             resolve_host=lambda host: hosts.append(host) or ['8.8.8.8'])
    assert client.get('fixture', '/fixture.pdf').body == b'pdf'
    client.close()
    assert len(clients) == 1 and clients[0].is_closed
    assert hosts == [spec.host, spec.host]
    assert sleeps[0] == .5 and 'cookie' not in requests[1].headers
    assert requests[1].extensions['timeout']['read'] == 30


def test_checkpoint_reserves_time_before_publication(monkeypatch):
    from pam.market.collector_engine import CollectorEngine
    from pam.jobs import scheduler
    monkeypatch.setattr(context, 'utc_now', lambda: AT)
    monkeypatch.setattr(scheduler, 'commit_publication', lambda *args: pytest.fail('late commit'))
    with context.worker_context('fund-nav', AT, AT + timedelta(milliseconds=100), lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
            CollectorEngine.checkpoint(None, 'fund:fixture', {}, lambda: None, count=1, day=None)
