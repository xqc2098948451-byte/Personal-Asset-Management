import json
from datetime import datetime, timezone
import pytest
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


@pytest.mark.parametrize('at,kind,expected', [
    (datetime(2026,11,7,tzinfo=timezone.utc),'quarter','2026Q3'),
    (datetime(2026,11,7,tzinfo=timezone.utc),'year','2025Y'),
    (datetime(2027,1,1,tzinfo=timezone.utc),'quarter','2026Q4'),
    (datetime(2027,1,1,tzinfo=timezone.utc),'year','2026Y'),
])
def test_latest_complete_kind_is_explicit_even_without_collected_data(strategy_disk,monkeypatch,at,kind,expected):
    monkeypatch.setattr('django.utils.timezone.now',lambda:at)
    owner=get_user_model().objects.create(username='owner')
    response=fund_returns(request(owner,'index=SP500&kind='+kind))
    assert response.status_code==200
    data=json.loads(response.content)['data']
    assert data['period']==expected
    assert data['bounds']['kind']==('QUARTERLY' if kind=='quarter' else 'ANNUAL')
    assert data['rows']==[] and data['snapshot_id'] is None
    assert fund_returns(request(owner,'index=SP500&kind=month')).status_code==400
    assert fund_returns(request(owner,'index=SP500&kind=year&period=2025Y')).status_code==400
