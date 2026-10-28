"""Trial authority is rechecked outside transactions before wire and publication."""
from django.db import connection
import pytest

from tests.collector.test_retention_foundation import env, market_template  # noqa: F401
from tests.collector.test_fund_nav import Client
from tests.integration.test_market_refresh_jobs import api, execute


def test_rejected_trial_callback_cannot_send_or_publish(env):
    client = Client()
    def reject(context, operation):
        assert not connection.in_atomic_block
        raise ValueError('Trial authority expired')
    jobs, definitions = api(env, nav_client=client, scope_checker=reject)
    with pytest.raises(ValueError, match='Trial authority expired'):
        execute(jobs, definitions, 'fund-nav-refresh', config={'codes':['000307']})
    assert client.calls == []
    assert env['m'].Observation.objects.count() == 0
    assert env['m'].RawMarketEvidence.objects.count() == 0


def test_trial_scope_checks_each_wire_and_publication_outside_transaction(env):
    operations = []
    def check(context, operation):
        assert not connection.in_atomic_block
        operations.append(operation)
    class CheckedClient(Client):
        def get(self, identifier, path):
            assert operations[-1] == 'wire'
            return super().get(identifier, path)
    jobs, definitions = api(env, nav_client=CheckedClient(), scope_checker=check)
    context, result = execute(jobs, definitions, 'fund-nav-refresh', config={'codes':['000307']})
    assert result.complete
    assert 'callback' in operations and 'publication' in operations
    assert operations.count('wire') == 1
    assert env['m'].Observation.objects.count() == 1


def test_trial_revocation_after_response_prevents_business_publication(env):
    from pam.jobs.market_refresh import MarketJobFailure
    client = Client()
    def check(context, operation):
        assert not connection.in_atomic_block
        if operation == 'publication':
            raise MarketJobFailure('TRIAL_REVOKED_AFTER_RESPONSE')
    jobs, definitions = api(env, nav_client=client, scope_checker=check)
    with pytest.raises(MarketJobFailure, match='TRIAL_REVOKED_AFTER_RESPONSE'):
        execute(jobs, definitions, 'fund-nav-refresh', config={'codes':['000307']})
    assert len(client.calls) == 1
    assert env['m'].Observation.objects.count() == 0


def test_request_guard_is_after_rate_wait_and_before_any_http_stream(monkeypatch):
    import httpx
    from pam.market.http import PublicHTTP
    from pam.market.registry import SourceRegistry
    from pam.market.funds import NAV_CONTRACTS
    contract = NAV_CONTRACTS['000307']
    events = []
    def revoked():
        assert events == ['rate_wait']
        events.append('revoked')
        raise ValueError('expired after rate wait')
    def wire(request):
        events.append('wire')
        return httpx.Response(200, content=b'never allowed')
    client = PublicHTTP(SourceRegistry((contract.spec,)), max_attempts=1,
        transport=httpx.MockTransport(wire), resolve_host=lambda host:['8.8.8.8'], request_guard=revoked)
    monkeypatch.setattr(client, '_budget', lambda spec: events.append('rate_wait'))
    with pytest.raises(ValueError, match='expired after rate wait'):
        client.get(contract.spec.identifier, contract.spec.paths[0])
    assert events == ['rate_wait', 'revoked']
