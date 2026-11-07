import json
import socket

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from pam.api.dividend_returns import dividend_returns


def request(user, query='?kind=quarter'):
    req = RequestFactory().get('/api/v1/equity/dividend-returns/' + query)
    req.user, req.request_id = user, 'dividend-returns-read'
    return req


def test_official_report_deviation_read_is_owner_only_and_does_not_fetch(strategy_disk, monkeypatch):
    assert dividend_returns(request(AnonymousUser())).status_code == 403
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args: (_ for _ in ()).throw(AssertionError('GET network')))
    owner = get_user_model().objects.create(username='owner')
    response = dividend_returns(request(owner))
    assert response.status_code == 200
    body = json.loads(response.content)
    assert body['schema_version'] == 'dividend-report-deviation-v1'
    assert len(body['rows']) == 149
    assert all(row['deviation_pp'] is None and row['status'] == 'PENDING' for row in body['rows'])
    assert dividend_returns(request(owner, '?kind=unknown')).status_code == 400
