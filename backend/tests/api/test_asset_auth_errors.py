"""Real middleware and sanitized error boundary for all current asset routes."""
from time import time

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from .test_asset_contracts import ROUTES, url


def assert_error(response, status, code):
    assert response.status_code == status, response.content
    assert response['Cache-Control'] == 'no-store'
    body = response.json()
    assert set(body) == {'code', 'message', 'field_errors', 'request_id'}
    assert body['code'] == code and body['request_id']
    for forbidden in ('Traceback', 'SELECT ', 'password', 'issuerAcct', 'private-bodies', 'session_key'):
        assert forbidden not in response.content.decode()


@pytest.mark.parametrize('route', ROUTES)
def test_anonymous_boundary(asset_env, route):
    assert_error(Client().get(url(route)), 403, 'AUTH_REQUIRED')


@pytest.mark.parametrize('route', ROUTES)
def test_absent_assessment(asset_env, asset_browser, route):
    assert_error(asset_browser.get(url(route)), 503, 'CURRENT_ASSESSMENT_UNAVAILABLE')


@pytest.mark.parametrize('route', ROUTES)
def test_wrong_owner(asset_env, route):
    user = get_user_model().objects.create(username='other')
    browser = Client()
    browser.force_login(user)
    assert_error(browser.get(url(route)), 403, 'OWNER_REQUIRED')


@pytest.mark.parametrize('route', ROUTES)
def test_expired_session(asset_env, asset_browser, route):
    session = asset_browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time() - 999999
    session.save()
    assert_error(asset_browser.get(url(route)), 403, 'SESSION_EXPIRED')


@pytest.mark.parametrize('method', ['post', 'put', 'patch', 'delete', 'head', 'options'])
@pytest.mark.parametrize('route', ROUTES)
def test_get_only(asset_env, asset_browser, method, route):
    response = getattr(asset_browser, method)(url(route), HTTP_X_CSRFTOKEN=asset_browser.cookies['csrftoken'].value)
    if method == 'head':
        assert response.status_code == 405 and response['Cache-Control'] == 'no-store'
    else:
        assert_error(response, 405, 'METHOD_NOT_ALLOWED')


@pytest.mark.parametrize('route,query', [
    ('holdings', 'limit=0'), ('holdings', 'limit=101'), ('holdings', 'offset=-1'),
    ('holdings', 'limit=1&limit=2'), ('holdings', 'archived=1'), ('holdings', 'offset=1.0'),
    ('holdings', 'offset=99999999999999999999999999999'), ('overview', 'source=../secret'),
    ('equity', 'url=https://example.org'), ('gold', 'file=D:/secret'), ('cash', 'owner=2'),
    ('equity/fund-pool', 'bucket=bad'), ('bonds/quotes', 'side=buy'),
    ('bonds/cashflows', 'instrument_code=../x'), ('bonds/quotes', 'offset=1&offset=2')])
def test_invalid_queries(asset_publication, asset_browser, route, query):
    assert_error(asset_browser.get(url(route) + '?' + query), 400, 'INVALID_REQUEST')


def test_low_vol_pool_and_explicit_missing_scope(asset_publication, asset_browser):
    assert_error(asset_browser.get(url('equity/fund-pool') + '?bucket=china_low_vol_dividend'),
        400, 'FUND_POOL_NOT_APPLICABLE')
    assert_error(asset_browser.get(url('bonds/cashflows') + '?instrument_code=999999'), 404, 'NOT_FOUND')


def test_persistence_failure_is_sanitized(asset_env, asset_browser, monkeypatch):
    from django.db import OperationalError
    def fail(*args):
        raise OperationalError('SQL password secret D:/private')
    monkeypatch.setattr('pam.calculation.publication.CurrentAssessmentView.get', fail)
    assert_error(asset_browser.get(url('overview')), 503, 'CURRENT_ASSESSMENT_UNAVAILABLE')


def test_second_owner_check_database_failure_is_sanitized(asset_publication, asset_browser, monkeypatch):
    from django.db import OperationalError
    def fail(*args):
        raise OperationalError('SQL password secret D:/private')
    monkeypatch.setattr('pam.api.common.is_owner', fail)
    assert_error(asset_browser.get(url('overview')), 503, 'CURRENT_ASSESSMENT_UNAVAILABLE')


def test_invalid_persisted_decimal_is_sanitized(asset_publication, asset_browser, monkeypatch):
    from pam.calculation.publication import CurrentAssessmentView
    original = CurrentAssessmentView.get
    def broken(self):
        result = original(self)
        for row in result['metrics']:
            if row['metric_key'] == 'allocation.equity':
                row['value'] = 'secret invalid numeric'
        return result
    monkeypatch.setattr(CurrentAssessmentView, 'get', broken)
    assert_error(asset_browser.get(url('overview')), 503, 'CURRENT_ASSESSMENT_UNAVAILABLE')
