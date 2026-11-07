from datetime import datetime, timedelta, timezone

import httpx
import pytest

from pam.jobs import collection_context as context
from pam.market import collection_reports
from pam.market.eid_transport import EIDHTTP, EIDRequest
from pam.market.http import PublicHTTP
from pam.market.registry import SourceRegistry, SourceSpec

AT = datetime(2026, 11, 7, 10, tzinfo=timezone.utc)


@pytest.fixture
def clock(monkeypatch):
    now = [AT]
    monkeypatch.setattr(context, 'utc_now', lambda: now[0])
    monkeypatch.setattr(context, 'wait_for_host', lambda *args: None)
    monkeypatch.setattr(collection_reports, 'assert_eid_host_available', lambda *args: None)
    return now


def client_for(kind, wire, resolver, *, guard=lambda: None, sleep=lambda _: None):
    if kind == 'eid':
        client = EIDHTTP(transport=httpx.MockTransport(wire), resolve_host=resolver,
                         monotonic=lambda: 0, clock=lambda: AT, sleep=sleep)
        return lambda: client.get(EIDRequest.detail('017641'), guard=guard)
    spec = SourceSpec('fixture', 'v1', 'www.example.com', ('/fixture',),
                      ('application/json',), 4096, 'FIXTURE_ONLY', .1, 'fixture', 'Asia/Shanghai')
    client = PublicHTTP(SourceRegistry([spec]), transport=httpx.MockTransport(wire),
                        resolve_host=resolver, max_attempts=1, request_guard=guard, sleep=sleep)
    return lambda: client.get('fixture', '/fixture')


@pytest.mark.parametrize('kind', ['eid', 'public'])
def test_expired_context_prevents_dns_or_network(kind, clock):
    request = client_for(kind, lambda r: pytest.fail('network'), lambda h: pytest.fail('DNS'))
    with context.worker_context('fund-metadata', AT-timedelta(minutes=15), AT, lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
            request()


@pytest.mark.parametrize('kind', ['eid', 'public'])
def test_transport_timeout_is_capped_to_remaining_budget(kind, clock):
    seen = []
    def wire(request):
        seen.append(request.extensions['timeout'])
        return httpx.Response(200, headers={'content-type': 'application/json'}, content=b'{}')
    request = client_for(kind, wire, lambda _: ['8.8.8.8'])
    with context.worker_context('fund-metadata', AT, AT+timedelta(seconds=2), lambda: None):
        assert request().body == b'{}'
    assert all(0 < value <= 2 for value in seen[0].values())


@pytest.mark.parametrize('kind', ['eid', 'public'])
def test_late_chunk_is_rejected_and_response_closed(kind, clock):
    closed = []
    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            yield b'first'
            clock[0] += timedelta(seconds=3)
            yield b'late'
        def close(self):
            closed.append(True)
    request = client_for(kind, lambda r: httpx.Response(200,
        headers={'content-type': 'application/json'}, stream=Stream()), lambda _: ['8.8.8.8'])
    with context.worker_context('fund-metadata', AT, AT+timedelta(seconds=2), lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
            request()
    assert closed


@pytest.mark.parametrize('kind', ['eid', 'public'])
def test_request_guard_is_rechecked_before_return(kind, clock):
    valid = [True]
    def guard():
        if not valid[0]:
            raise ValueError('SCOPE_REVOKED')
    def wire(request):
        valid[0] = False
        return httpx.Response(200, headers={'content-type': 'application/json'}, content=b'{}')
    request = client_for(kind, wire, lambda _: ['8.8.8.8'], guard=guard)
    with context.worker_context('fund-metadata', AT, AT+timedelta(seconds=2), lambda: None):
        with pytest.raises(ValueError, match='SCOPE_REVOKED'):
            request()


def test_retry_sleep_cannot_outlive_remaining_context(clock):
    spec = SourceSpec('fixture', 'v1', 'www.example.com', ('/fixture',),
                      ('application/json',), 4096, 'FIXTURE_ONLY', .1, 'fixture', 'Asia/Shanghai')
    sleeps, sends = [], []
    def sleep(delay):
        sleeps.append(delay)
        clock[0] += timedelta(seconds=delay)
    def wire(request):
        sends.append(request)
        return httpx.Response(429, headers={'retry-after': '30'})
    client = PublicHTTP(SourceRegistry([spec]), transport=httpx.MockTransport(wire),
        resolve_host=lambda _: ['8.8.8.8'], sleep=sleep, max_attempts=2)
    with context.worker_context('fund-metadata', AT, AT+timedelta(seconds=2), lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
            client.get('fixture', '/fixture')
    assert sleeps == [2] and len(sends) == 1
