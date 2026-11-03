from tests.account_fixtures import post
from tests.database.test_cashflow_book import command


ROUTE = '/api/v1/cash/events/'


def test_owner_csrf_cashflow_post_is_idempotent_and_read_only_method_rejects(strategy_browser):
    response = post(strategy_browser, ROUTE, command())
    assert response.status_code == 201, response.content
    first = response.json()
    assert first['data']['kind'] == 'BASELINE'
    assert first['data_generation'] == 1
    replay = post(strategy_browser, ROUTE, command())
    assert replay.status_code == 201 and replay.json()['data'] == first['data']
    assert strategy_browser.get(ROUTE).status_code == 405
    assert strategy_browser.post(ROUTE, command(), content_type='application/json').status_code == 403


def test_cashflow_bad_transition_and_stale_generation_leave_accepted_fact_unchanged(strategy_browser):
    from pam.accounts.models import CashflowEvent
    assert post(strategy_browser, ROUTE, command()).status_code == 201
    salary = post(strategy_browser, ROUTE, command('SALARY', '10', generation=1, key='salary'))
    assert salary.status_code == 409 and salary.json()['code'] == 'INVALID_CASHFLOW_TRANSITION'
    stale = post(strategy_browser, ROUTE, command('INCOME', '10', key='income'))
    assert stale.status_code == 409 and stale.json()['code'] == 'STALE_GENERATION'
    assert CashflowEvent.objects.count() == 1
