import json
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.db import connection
from pam.api.daily_references import daily_references


def request(user, method="get"):
    req = getattr(RequestFactory(), method)("/api/v1/market-references/")
    req.user, req.request_id = user, "synthetic-reference-read"
    return req


def test_authenticated_get_without_valuation_is_offline_and_read_only(strategy_disk, monkeypatch):
    import socket
    monkeypatch.setattr(socket,"getaddrinfo",lambda *a: (_ for _ in ()).throw(AssertionError("GET network")))
    owner = get_user_model().objects.create(username="owner")
    with CaptureQueriesContext(connection) as sql:
        response = daily_references(request(owner))
    assert response.status_code == 200
    payload = json.loads(response.content)
    assert payload["schema_version"] == "daily-market-references-v2"
    assert len(payload["data"]["items"]) == 4
    assert payload["data"]["items"][-1]["status"] == "MISSING"
    assert not any(q["sql"].lstrip().upper().startswith(("INSERT","UPDATE","DELETE","REPLACE")) for q in sql)
    assert not any("accounts_" in q["sql"] or "calculation_" in q["sql"] for q in sql)
    assert daily_references(request(owner,"post")).status_code == 405


def test_anonymous_is_rejected_without_db():
    assert daily_references(request(AnonymousUser())).status_code == 403


def test_formal_reference_reader_serves_intraday_without_the_trial_scope(strategy_disk, settings, monkeypatch):
    from pam.api import display_snapshot_response

    settings.ENVIRONMENT = 'formal'
    settings.PAM_MANAGED_ACCOUNTS = True
    settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = True
    def cached(*args):
        raise AssertionError('Formal references must read the current receipts')
    monkeypatch.setattr(display_snapshot_response, 'read_snapshot', cached)
    assert display_snapshot_response.cached_response(request(AnonymousUser()), {}) is None
    payload = daily_references._display_reader(None, {})
    assert payload['schema_version'] == 'intraday-market-references-v1'
    assert [row['key'] for row in payload['data']['items']][:2] == ['SP500', 'NASDAQ100']
