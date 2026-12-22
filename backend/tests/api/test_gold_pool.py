import json
import socket

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import resolve


def call(user, query='', method='get', *, csrf=False):
    path = '/api/v1/gold/fund-pool/'
    request = getattr(RequestFactory(), method)(path + query)
    request.user, request.request_id = user, 'gold-pool-read'
    if csrf:
        from django.middleware.csrf import get_token
        request.META['HTTP_X_CSRFTOKEN'] = get_token(request)
        request.COOKIES['csrftoken'] = request.META['CSRF_COOKIE']
    return resolve(path).func(request)


def test_gold_pool_requires_owner_and_is_read_only(strategy_disk, monkeypatch):
    assert call(AnonymousUser()).status_code == 403
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a: (_ for _ in ()).throw(AssertionError('GET network')))
    owner = get_user_model().objects.create(username='owner')
    response = call(owner)
    assert response.status_code == 200
    assert response['Cache-Control'] == 'no-store'
    body = json.loads(response.content)
    assert body['schema_version'] == 'gold-fund-pool-v1'
    assert body['request_id'] == 'gold-pool-read'
    assert len(body['rows']) == 43
    assert body['periods'] == {'quarter': None, 'annual': None}
    assert all(r['nav'] is None and r['fees'] is None for r in body['rows'])
    assert all(r['comparison']['report']['deviation_pp'] is None for r in body['rows'])
    assert all(r['nav_collection_mode'] == 'ON_DEMAND' and r['nav_reason'] == 'ON_DEMAND_NOT_HELD'
               for r in body['rows'])
    assert call(owner, method='post').status_code == 403
    assert call(owner, method='post', csrf=True).status_code == 405
    stranger = get_user_model().objects.create(username='stranger')
    assert call(stranger).status_code == 403


@pytest.mark.parametrize('query', ['?kind=year', '?kind=quarter&kind=annual', '?period=2026Q3', '?amount=1'])
def test_gold_pool_rejects_unpublished_selectors(strategy_disk, query):
    owner = get_user_model().objects.create(username='owner')
    assert call(owner, query).status_code == 400


def test_gold_pool_annual_selects_independent_unavailable_period(strategy_disk):
    owner = get_user_model().objects.create(username='owner')
    body = json.loads(call(owner, '?kind=annual').content)
    assert body['selected_kind'] == 'annual'
    assert body['periods']['annual'] is None
    assert next(r for r in body['rows'] if r['code'] == '160719')['share_class'] == 'BASE'
