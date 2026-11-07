import json
import socket
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from pam.api.dividend_research import dividend_research
from pam.api.dividend_returns import dividend_returns


def request(owner, path):
    value = RequestFactory().get(path)
    value.user, value.request_id = owner, 'dividend-api-read'
    return value


def test_dividend_api_modes_are_read_only_and_never_fetch_source(strategy_disk, monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a: (_ for _ in ()).throw(AssertionError('GET network')))
    owner = get_user_model().objects.create(username='owner')
    with CaptureQueriesContext(connection) as sql:
        profile = dividend_research(request(owner, '/api/v1/equity/dividend-research/'))
        first = dividend_returns(request(owner, '/api/v1/equity/dividend-returns/?kind=quarter&mode=TRACKED_TOTAL_RETURN'))
        second = dividend_returns(request(owner, '/api/v1/equity/dividend-returns/?kind=quarter&mode=COMMON_TOTAL_RETURN'))
    assert profile.status_code == first.status_code == second.status_code == 200
    body = json.loads(profile.content)
    assert body['operational'] and body['observed_on'] is None
    for response, mode in ((first, 'TRACKED_TOTAL_RETURN'), (second, 'COMMON_TOTAL_RETURN')):
        body = json.loads(response.content)
        assert body['schema_version'] == 'dividend-unified-return-v2' and body['benchmark_policy'] == mode
        assert len(body['rows']) == 149 and all(row['status'] == 'PENDING' for row in body['rows'])
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE','REPLACE')) for q in sql)
    assert dividend_returns(request(owner, '/api/v1/equity/dividend-returns/?mode=US_ETF')).status_code == 400
    assert dividend_research(request(AnonymousUser(), '/api/v1/equity/dividend-research/')).status_code == 403
