import json
import socket

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from pam.api.dividend_research import dividend_research


def request(user):
    req = RequestFactory().get('/api/v1/equity/dividend-research/')
    req.user, req.request_id = user, 'dividend-research-read'
    return req


def test_dividend_research_is_owner_only_and_offline(strategy_disk, monkeypatch):
    assert dividend_research(request(AnonymousUser())).status_code == 403
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args: (_ for _ in ()).throw(AssertionError('GET network')))
    owner = get_user_model().objects.create(username='owner')
    response = dividend_research(request(owner))
    assert response.status_code == 200
    body = json.loads(response.content)
    assert body['schema_version'] == 'dividend-research-v1'
    assert body['candidate_leads'] == 74
    assert body['purpose'] == 'RESEARCH_CANDIDATES_WITH_ACCEPTED_NAV_INPUT'
    assert all(share['live_nav']['status'] == 'MISSING'
               for record in body['records'] for share in record['shares'])
