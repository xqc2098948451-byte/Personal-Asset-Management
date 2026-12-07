import pytest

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
    assert salary.json()['details'] == {
        'reason': 'SALARY_BASELINE_REQUIRED', 'period': '2026-11', 'submitted_date': '2026-11-03',
    }
    stale = post(strategy_browser, ROUTE, command('INCOME', '10', key='income'))
    assert stale.status_code == 409 and stale.json()['code'] == 'STALE_GENERATION'
    assert stale.json()['details'] == {'field': 'base_generation', 'submitted_generation': 0, 'current_generation': 1}
    assert CashflowEvent.objects.count() == 1


def test_cashflow_command_date_and_denomination_errors_expose_safe_details(strategy_browser):
    assert post(strategy_browser, ROUTE, command()).status_code == 201
    older = post(strategy_browser, ROUTE, command('INCOME', '10', generation=1,
        key='older', as_of_date='2026-11-01'))
    assert older.status_code == 409 and older.json()['code'] == 'CASHFLOW_DATE_BEFORE_LATEST'
    assert older.json()['details'] == {'latest_date': '2026-11-03', 'submitted_date': '2026-11-01'}
    invalid = post(strategy_browser, ROUTE, command('INCOME', generation=1, key='invalid') |
        {'amount': {'value': '123.45', 'unit': 'untrusted-input', 'scale': 6}})
    assert invalid.status_code == 400 and invalid.json()['code'] == 'INVALID_REQUEST'
    assert invalid.json()['message'] == 'Account confirmation rejected.'
    assert invalid.json()['details'] == {'field': 'amount', 'expected_unit': 'CNY', 'expected_scale': 2}
    assert b'untrusted-input' not in invalid.content and b'123.45' not in invalid.content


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


def test_command_context_tracks_current_plan_opt_in_and_unclosed_simulation_ids(normal_dca_evidence, strategy_browser):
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


@pytest.mark.parametrize('terminal', ['CANCEL_SIMULATION', 'RECONCILE_INVESTMENT'])
def test_removing_plan_keeps_prior_cash_simulation_eligible_to_close(normal_dca_evidence, strategy_browser, terminal):
    from pam.core.transactions import read_generation
    from tests.account_fixtures import accept, candidate, revise

    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    value['dca_changes'][0]['purchase_terms'] = dict(schema_version=1, channel='MANAGER_OWN_DIRECT', fee_amount='0')
    original, _ = accept(strategy_browser, value)
    plan = original['dca_plans'][0]
    plan_id = plan['plan_id']
    for kind, amount, fields in [('BASELINE', '1000', {}), ('SIMULATION_PLAN', None, {'plan_id': plan_id})]:
        assert post(strategy_browser, ROUTE, command(kind, amount, generation=read_generation(),
            key=kind.lower(), **fields)).status_code == 201
    simulation = post(strategy_browser, ROUTE, command('SIMULATED_INVESTMENT', None, generation=read_generation(),
        key='simulation', plan_id=plan_id)).json()['data']

    removal = {**value, 'changes': [], 'dca_changes': [{'operation': 'REMOVE', 'plan_id': plan_id}]}
    deleted, _ = accept(strategy_browser, removal, {plan_id: {'holding_revision': None,
        'dca_revision': plan['revision_id']}}, key='delete-plan')
    context = strategy_browser.get(CONTEXT).json()['data']
    assert context['available_plans'] == context['enabled_plan_ids'] == []
    assert context['pending_simulation_ids'] == [simulation['id']]

    actual = None
    if terminal == 'RECONCILE_INVESTMENT':
        change, bases = revise(original, cost='1050.50')
        change.update(period='2026-11', as_of='2026-11-03')
        bases[plan['holding_id']]['dca_revision'] = deleted['dca_plans'][0]['revision_id']
        revision, _ = accept(strategy_browser, change, bases, key='actual-confirmation')
        actual = revision['holdings'][0]['revision_id']
    result = post(strategy_browser, ROUTE, command(terminal, None, generation=read_generation(), key='close-simulation',
        simulation_id=simulation['id'], actual_revision_id=actual))
    assert result.status_code == 201, result.content
    assert result.json()['data']['plan_revision_id'] == plan['revision_id']
    assert strategy_browser.get(CONTEXT).json()['data']['pending_simulation_ids'] == []


@pytest.mark.parametrize('with_schedule_setting', [False, True])
def test_manual_simulation_requires_today_exact_receipt_and_replays_after_expiry(strategy_browser,monkeypatch,with_schedule_setting):
    from datetime import datetime,timedelta,timezone
    from django.db import connection
    from pam.accounts import cashflow
    from pam.core.transactions import read_generation
    from pam.jobs import weekly_fund_policy as weekly
    from pam.jobs.models import JobBatch,JobRun,JobDefinition,SystemSetting
    from pam.market import announcement_checks
    from tests.account_fixtures import accept,candidate,money
    now=datetime(2026,11,19,12,tzinfo=timezone.utc)
    day=now.date().isoformat()
    terms=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    value=candidate(code='017641')
    value['changes'][0]['total_cost']=money('0')
    value['dca_changes'][0].update(purchase_terms=terms,effective_date=day)
    value.update(as_of=day,period=day[:7])
    accepted,_=accept(strategy_browser,value)
    plan=accepted['dca_plans'][0]['plan_id']
    for kind,amount,kwargs in [('BASELINE','1000',{}),('SIMULATION_PLAN',None,{'plan_id':plan})]:
        assert post(strategy_browser,ROUTE,command(kind,amount,generation=read_generation(),
            key=kind.lower(),as_of_date=day,**kwargs)).status_code==201
    body=command('SIMULATED_INVESTMENT',None,generation=read_generation(),key='fresh-receipt',plan_id=plan,as_of_date=day)
    if with_schedule_setting:
        SystemSetting.objects.create(key=weekly.KEY,version=1,value=weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(cashflow,'utc_now',lambda:now)
    assert post(strategy_browser,ROUTE,body).status_code==409
    condition = dict(code='017641', identity='fact-1', state='NORMAL', channel='ALL_CHANNELS')
    monkeypatch.setattr(announcement_checks, '_assessment_constraints', lambda owner_id, business_date, at: [condition])
    lookup=announcement_checks.latest
    def during_save(*args,**kwargs):
        assert connection.in_atomic_block
        return lookup(*args,**kwargs)
    monkeypatch.setattr(announcement_checks,'latest',during_save)
    denied=post(strategy_browser,ROUTE,body)
    assert denied.status_code==409 and denied.json()['code']=='DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    definition=JobDefinition.objects.create(job_key='purchase-constraint-refresh',handler_key='purchase-constraint-refresh',
        start_at=now-timedelta(hours=1),interval_seconds=3600)
    run=JobRun.objects.create(definition=definition,scheduled_slot=now-timedelta(hours=1),started_at=now-timedelta(hours=1),
                              config_version=1,status='SUCCEEDED')
    JobBatch.objects.create(run=run,batch_key=announcement_checks.PREFIX+'017641',committed_at=now,result={},
        checkpoint={'checked_at':now.isoformat(),'shares':{'017641':dict(identity='fact-1',state='OPEN',result='UNCHANGED_RECONFIRMED')}})
    for field, wrong, expected in (
            ('identity', 'different-revision', 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'),
            ('channel', 'OTHER', 'DCA_PURCHASE_CHANNEL_REQUIRES_REVIEW'),
            ('state', 'SUSPENDED', 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'),
            ('limit_text', '100', 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW')):
        original = condition.get(field)
        condition[field] = wrong
        refused = post(strategy_browser, ROUTE, body)
        assert refused.status_code == 409 and refused.json()['code'] == expected
        assert read_generation() == body['base_generation']
        condition[field] = original
    recorded=post(strategy_browser,ROUTE,body)
    assert recorded.status_code==201,recorded.content
    now+=timedelta(days=1)
    assert post(strategy_browser,ROUTE,body).json()['data']==recorded.json()['data']
    assert post(strategy_browser,ROUTE,command('CANCEL_SIMULATION',None,generation=read_generation(),key='resolve-original',
        as_of_date=now.date().isoformat(),simulation_id=recorded.json()['data']['id'])).status_code==201
