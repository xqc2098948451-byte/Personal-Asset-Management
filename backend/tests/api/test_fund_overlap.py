from django.db import connection
from django.test.utils import CaptureQueriesContext
from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser, post

URL = '/api/v1/equity/overlap/'


def test_read_only(history_browser):
    fund = dict(fund_code='A', portfolio_weight='1', report_end_date='2023-12-31',
                published_at='2024-01-02', holdings=[dict(market='X', security_id='1', weight_of_nav='0.1')])
    with CaptureQueriesContext(connection) as queries:
        response = post(history_browser, URL, dict(funds=[fund]))
        missing = post(history_browser, URL, {})
        invalid = post(history_browser, URL, {'funds': 'invalid'})
    assert invalid.status_code == 400
    assert response.status_code == 200, response.content
    assert response['Cache-Control'] == 'no-store'
    assert response.json()['data']['status'] == 'PARTIAL'
    assert missing.json()['data']['status'] == 'DISCLOSURES_MISSING'
    assert not missing.json()['data']['pairs']
    assert not any(q['sql'].lstrip().startswith(('INSERT', 'UPDATE', 'DELETE')) for q in queries)
    assert post(history_browser, URL, dict(funds=[fund], valuation_date='2024-01-01')).json()[
        'data']['status'] == 'REJECTED_FUTURE_DISCLOSURE'
    assert post(history_browser, URL, dict(funds=[dict(fund, holdings=[{}])])).json()[
        'data']['status'] == 'MANUAL_REVIEW_REQUIRED'
