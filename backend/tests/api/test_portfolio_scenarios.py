from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from pam.calculation.publication import calculate, publish
from tests.api.history_helpers import browser_for, post, env, market_template
from tests.test_asymmetric_capital import v4_env, publication_env, capture
from tests.integration.test_calculation_closure import liability_capture

URL = '/api/v1/portfolio/trial/scenarios/'


def test_scenarios(v4_env, settings):
    settings.ALLOWED_HOSTS = ['testserver']
    liability_capture(v4_env, cash='500', fixed=1000)
    captured = capture(v4_env, valuation_at=timezone.now(), financial_state_enabled=True,
                       calculation_closure_enabled=True)
    publish(calculate(captured), owners=v4_env['owners'])
    browser = browser_for(v4_env)
    with CaptureQueriesContext(connection) as queries:
        response = post(browser, URL, {})
    assert response.status_code == 200, response.content
    assert response['Cache-Control'] == 'no-store'
    assert not any(q['sql'].lstrip().startswith(('INSERT', 'UPDATE', 'DELETE')) for q in queries)
    result = response.json()
    data = result['data']
    assert data['baseline_parity_ok'], data
    assert len(data['scenarios']) == 6
    assert len({r['cash_available_minor'] for r in data['scenarios']}) == 1
    context = {k: result[k] for k in ('run_id', 'strategy_version_id', 'data_generation')}
    assert post(browser, URL, context).json()['data'] == data
    for key in context:
        with CaptureQueriesContext(connection) as rejected:
            stale = post(browser, URL, {key: -1 if key == 'data_generation' else 'stale'})
        assert stale.status_code == 409 and stale.json()['code'] == 'TRIAL_CONTEXT_MISMATCH'
        assert not any(q['sql'].lstrip().startswith(('INSERT', 'UPDATE', 'DELETE')) for q in rejected)
    assert post(browser, URL, {'pause_window_months': True}).status_code == 400
