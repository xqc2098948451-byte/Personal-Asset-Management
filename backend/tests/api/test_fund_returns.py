import json
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.db import connection
from pam.api.fund_returns import fund_returns


def request(user,query='index=SP500'):
    req=RequestFactory().get('/api/v1/equity/fund-returns/?'+query)
    req.user,req.request_id=user,'fund-return-read'
    return req


def test_anonymous_rejected():
    assert fund_returns(request(AnonymousUser())).status_code==403


def test_owner_read_is_offline_and_validates_selectors(strategy_disk,monkeypatch):
    import socket
    monkeypatch.setattr(socket,'getaddrinfo',lambda *args:(_ for _ in ()).throw(AssertionError('GET network')))
    owner=get_user_model().objects.create(username='owner')
    with CaptureQueriesContext(connection) as sql:response=fund_returns(request(owner))
    assert response.status_code==200
    assert json.loads(response.content)['data']['rows']==[]
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE','REPLACE')) for q in sql)
    assert fund_returns(request(owner,'index=WRONG')).status_code==400
    assert fund_returns(request(owner,'index=SP500&period=rolling')).status_code==400
