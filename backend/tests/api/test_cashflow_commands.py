from tests.account_fixtures import post
from tests.database.test_cashflow_book import command


ROUTE = '/api/v1/cash/events/'
CONTEXT = '/api/v1/cash/command-context/'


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


def test_command_context_reflects_accepted_cash_before_any_valuation_and_never_writes(strategy_browser):
    from pam.accounts.models import CashflowEvent
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    first = strategy_browser.get(CONTEXT)
    assert first.status_code == 200, first.content
    assert first['Cache-Control'] == 'no-store'
    assert first.json()['schema_version'] == 'cashflow-command-context-v1'
    assert first.json()['data_generation'] == 0 and first.json()['data']['configured'] is False
    assert first.json()['data']['available_plans'] == []
    assert post(strategy_browser, ROUTE, command()).status_code == 201
    before = (CashflowEvent.objects.count(), CoreAudit.objects.count(), read_generation())
    current = strategy_browser.get(CONTEXT).json()
    assert current['data_generation'] == 1 and current['data']['configured'] is True
    income = post(strategy_browser, ROUTE, command('INCOME', '10', generation=current['data_generation'], key='next-income'))
    assert income.status_code == 201 and income.json()['data_generation'] == 2
    after = (CashflowEvent.objects.count(), CoreAudit.objects.count(), read_generation())
    assert after == tuple(value + 1 for value in before)
    assert strategy_browser.get(CONTEXT).json()['data_generation'] == 2
    assert (CashflowEvent.objects.count(), CoreAudit.objects.count(), read_generation()) == after


def test_command_context_is_owner_only_and_rejects_extra_selectors(strategy_browser):
    from django.test import Client
    assert Client().get(CONTEXT).status_code == 403
    assert strategy_browser.get(CONTEXT + '?as_of=2026-11-03').status_code == 400
    assert post(strategy_browser, CONTEXT, {}).status_code == 405


def test_command_context_tracks_current_plan_opt_in_and_unclosed_simulation_ids(strategy_browser):
    from tests.account_fixtures import accept, candidate, revise
    from pam.core.transactions import read_generation
    value = candidate(code='017641')
    value['dca_changes'][0]['purchase_terms'] = dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    value.update(period='2026-11', as_of='2026-11-03')
    accepted, _ = accept(strategy_browser, value)
    plan_id = accepted['dca_plans'][0]['plan_id']
    assert post(strategy_browser, ROUTE, command(generation=read_generation())).status_code == 201
    assert post(strategy_browser, ROUTE, command('SIMULATION_PLAN', None, generation=read_generation(),
        key='plan-opt-in', plan_id=plan_id)).status_code == 201
    context = strategy_browser.get(CONTEXT).json()['data']
    assert context['enabled_plan_ids'] == [plan_id]
    assert context['available_plans'][0]['revision_id'] == accepted['dca_plans'][0]['revision_id']
    assert context['available_plans'][0]['amount'] == '50.25'
    simulation = post(strategy_browser, ROUTE, command('SIMULATED_INVESTMENT', None,
        generation=read_generation(), key='simulation', plan_id=plan_id)).json()['data']
    assert strategy_browser.get(CONTEXT).json()['data']['pending_simulation_ids'] == [simulation['id']]
    assert post(strategy_browser, ROUTE, command('CANCEL_SIMULATION', None, generation=read_generation(),
        key='cancel', simulation_id=simulation['id'])).status_code == 201
    assert strategy_browser.get(CONTEXT).json()['data']['pending_simulation_ids'] == []
    changed, bases = revise(accepted, dca=True)
    changed.update(period='2026-11', as_of='2026-11-03')
    changed['dca_changes'][0]['active'] = True
    revised, _ = accept(strategy_browser, changed, bases, key='changed-plan')
    context = strategy_browser.get(CONTEXT).json()['data']
    assert context['enabled_plan_ids'] == []
    assert context['available_plans'][0]['revision_id'] == revised['dca_plans'][0]['revision_id']
    assert set(context) == {'configured', 'available_plans', 'enabled_plan_ids', 'pending_simulation_ids'}
