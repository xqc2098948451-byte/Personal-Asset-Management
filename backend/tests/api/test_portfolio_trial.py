from decimal import Decimal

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
    assert not writes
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


PLAN = URL + 'plan/'


def test_plan_guards_and_legacy(history_api, history_browser):
    assert Client().get(PLAN).status_code == 403
    assert history_browser.post(PLAN, {}, content_type='application/json').status_code == 403
    assert history_browser.get(PLAN + '?owner=1').status_code == 400
    for body in [{'owner': 1}, {'handoff_amount': 0}, {'hypothetical_inflow': '-1'},
                 {'handoff_amount': True}, {'hypothetical_inflow': '1.001'}, {'handoff_amount': '1e2'}]:
        assert post(history_browser, PLAN, body).status_code == 400
    for bad in (1, None, 'true'):
        assert post(history_browser, URL, {'include_coverage': bad}).status_code == 400
    cash(history_api)
    historical_run(history_api)
    legacy = history_browser.get(PLAN).json()['data']
    assert legacy['reason'] == 'LEGACY_STRATEGY' and legacy['handoff_legs_minor'] is None
    plain = post(history_browser, URL, {}).json()['data']
    assert plain == post(history_browser, URL, {'include_coverage': False}).json()['data']
    assert 'coverage_comparison' not in plain
    data = post(history_browser, URL, {'include_coverage': True}).json()['data']
    comparison = data.pop('coverage_comparison')
    assert data == plain
    assert comparison['baseline']['state'] == comparison['after']['state'] == 'UNAVAILABLE'


def test_plan_parity_partial_handoff_and_coverage(v4_env, settings):
    import json
    from pam.calculation.publication import calculate, publish
    from tests.api.history_helpers import browser_for
    from tests.integration.test_calculation_closure import liability_capture

    settings.ALLOWED_HOSTS = ['testserver']
    calculation = calculate(liability_capture(v4_env, cash='500', fixed=1000))
    capital = json.loads(calculation.financial_manifest)['capital']
    publish(calculation, owners=v4_env['owners'])
    browser = browser_for(v4_env)
    with CaptureQueriesContext(connection) as queries:
        result = browser.get(PLAN).json()
        default = post(browser, PLAN, {}).json()
        partial = post(browser, PLAN, dict(hypothetical_inflow='100.01', handoff_amount='5.01')).json()
        trial_result = post(browser, URL, dict(cash='-350', bond='350', include_coverage=True)).json()
    assert not [q['sql'].split()[0] for q in queries if q['sql'].split()[0].upper() in
                ('INSERT', 'UPDATE', 'DELETE', 'REPLACE')]
    assert result['schema_version'] == 'asset-read-v1'
    assert result['run_id'] == default['run_id'] == partial['run_id'] == trial_result['run_id']
    data = result['data']
    assert data == default['data']
    assert data['parity_verified'] and data['plan'] == capital['plan']
    steps = data['steps']
    assert steps['free_cash_minor'] == 26000
    assert data['executable_minor'] + sum(data['plan']['q1_minor'].values()) == 26000
    assert sum(data['handoff_legs_minor'].values()) == 0
    assert steps['equity']['us_cap_room_minor'] >= 0
    assert steps['qdii_remaining_minor'] == dict(sp500=0, nasdaq100=0)
    for group in ('allocation', 'equity'):
        for stage in ('lower', 'midpoint'):
            row = steps[group][stage]
            assert sum(row['shares_minor'].values()) == row['budget_minor']
    legs = partial['data']['handoff_legs_minor']
    assert sum(legs.values()) == 10001 and legs['cash'] == 9500
    handoff = {key: format(Decimal(value) / 100, 'f') for key, value in legs.items()}
    simulated = post(browser, URL, handoff).json()['data']
    assert Decimal(simulated['after']['personal_total']) - Decimal(
        simulated['before']['personal_total']) == Decimal('100.01')
    assert post(browser, PLAN, {'handoff_amount': '260'}).status_code == 400
    huge = post(browser, PLAN, {'hypothetical_inflow': '90071992547409.93'}).json()['data']
    assert huge['hypothetical_inflow_minor'] == '9007199254740993'
    comparison = trial_result['data']['coverage_comparison']
    base, after = comparison['baseline'], comparison['after']
    assert base['state'] == after['state'] == 'READY', comparison
    assert base['lowest_intraday_minor'] == 34000
    assert after['lowest_intraday_minor'] == -1000
    assert after['earliest_shortfall_minor'] == after['max_shortfall_minor'] == 1000
    assert after['earliest_shortfall_date'] == '2026-10-13'
    assert 'BOND_BUY_CASHFLOWS_EXCLUDED' in after['exclusions']
