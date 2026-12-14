from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser, post
from tests.history.helpers import cash, historical_run
from tests.test_asymmetric_capital import v4_env, publication_env, capture

URL = '/api/v1/portfolio/trial/'


def test_guards(history_browser):
    assert Client().post(URL).status_code == 403
    assert history_browser.get(URL).status_code == 405
    assert post(history_browser, URL, {}).status_code == 503
    for body in [{'owner': 1}, {'cash': '0.001'}, {'cash': True}, {'bond': 'NaN'}, {'gold': '1' * 32768}]:
        assert post(history_browser, URL, body).status_code == 400


def test_read_only(history_api, history_browser):
    cash(history_api)
    run = historical_run(history_api)
    with CaptureQueriesContext(connection) as queries:
        response = post(history_browser, URL, {'sp500': '1.01', 'cash': '-1.01'})
    assert response.status_code == 200, response.content
    assert response.json()['run_id'] == str(run.pk)
    data = response.json()['data']
    assert data['after']['personal_total'] == data['before']['personal_total']
    assert data['after']['rows']['sp500']['amount'] == '1.01'
    writes = [q['sql'].split()[0:2] for q in queries if q['sql'].lstrip().startswith(('INSERT', 'UPDATE', 'DELETE'))]
    # OwnerSessionMiddleware renews idle expiry on every authenticated route.
    assert all(write == ['UPDATE', '"django_session"'] for write in writes)
    from django.test import RequestFactory
    from pam.api.portfolio_trial import trial
    request = RequestFactory().post(URL, {'gold': '0.01'}, content_type='application/json')
    request.user = history_api['owner']
    request.request_id = 'trial'
    request._dont_enforce_csrf_checks = True
    with CaptureQueriesContext(connection) as handler:
        assert trial(request).status_code == 200
    assert not any(q['sql'].lstrip().startswith(('INSERT', 'UPDATE', 'DELETE')) for q in handler)
    bad = post(history_browser, URL, {'bond': '-1'})
    assert bad.status_code == 400 and bad.json()['code'] == 'TRIAL_NEGATIVE_BALANCE'


def test_v4_floor_from_published_run(v4_env, settings):
    from django.utils import timezone
    from pam.calculation.publication import calculate, publish
    from tests.api.history_helpers import browser_for
    from tests.integration.test_calculation_closure import liability_capture

    settings.ALLOWED_HOSTS = ['testserver']
    liability_capture(v4_env, cash='500', fixed=1000)
    captured = capture(v4_env, valuation_at=timezone.now(), financial_state_enabled=True,
                       calculation_closure_enabled=True)
    publish(calculate(captured), owners=v4_env['owners'])
    response = post(browser_for(v4_env), URL, {'gold': '310.01', 'cash': '-300'})
    assert response.status_code == 200, response.content
    data = response.json()['data']
    assert data['before']['strategic_base'] == '260'
    assert data['after']['strategic_base'] == '310.01'
    assert data['floor_delta'] == '40'
