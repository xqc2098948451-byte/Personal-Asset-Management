"""Real cash/plan/audit/job DB boundaries; the published permission DTO is fixed.

This exercises scheduling and writes, not the separately tested market collector
or valuation pipeline. No network, timer or real investment is started.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from tests.account_fixtures import accept, candidate, money, revise
from tests.database.test_cashflow_book import command

AT = datetime(2026, 11, 3, 8, tzinfo=timezone.utc)
DAY = AT.date()


@pytest.fixture
def simulation_env(strategy_owner, strategy_browser, monkeypatch):
    from pam.accounts.models import CashflowEvent
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition
    from pam.jobs.scheduler import begin_run, set_setting
    from pam.market import calculation_closure_scope as scope

    monkeypatch.setattr('pam.accounts.confirmation.utc_now',lambda:AT)
    value = candidate(code='017641')
    value.update(period='2026-11', as_of=DAY.isoformat())
    value['dca_changes'][0].update(amount=money('100'), frequency={'schema_version': 1, 'kind': 'DAILY'},
                                   effective_date=DAY.isoformat(),purchase_terms=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0'))
    accepted, _ = accept(strategy_browser, value)
    # Freeze only event creation and operational clocks, so the explicit capture
    # cutoff includes these synthetic commands without depending on wall time.
    monkeypatch.setattr(CashflowEvent._meta.get_field('created_at'), 'get_default', lambda: AT)
    monkeypatch.setattr('django.utils.timezone.now', lambda: AT)
    monkeypatch.setattr(scope, '_sealed', None)
    manifest = scope.expected_manifest()
    scope.install_scope(manifest)
    set_setting(scope.SETTING_KEY, manifest)
    set_setting(scope.SETTING_KEY, manifest, expected_version=1)
    token = acquire('cash-simulation-test')
    definition = JobDefinition.objects.create(job_key='valuation-risk-refresh', handler_key='fixture',
        start_at=AT, interval_seconds=60)
    context = begin_run(definition.pk, AT, token)

    return dict(owner=strategy_owner, browser=strategy_browser, accepted=accepted,
                plan_id=accepted['dca_plans'][0]['plan_id'], context=context)


def setup_cash(e):
    from pam.accounts.cashflow import record_cashflow
    from pam.core.transactions import read_generation
    record_cashflow(owner=e['owner'], value=command(generation=read_generation()))
    return record_cashflow(owner=e['owner'], value=command('SIMULATION_PLAN', None,
        generation=read_generation(), key='simulation-opt-in', plan_id=e['plan_id']))


def financial_rows():
    from pam.accounts.models import CashflowEvent, HoldingRevision
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    return dict(events=list(CashflowEvent.objects.order_by('published_generation').values()),
                holdings=list(HoldingRevision.objects.order_by('pk').values()),
                audits=list(CoreAudit.objects.order_by('pk').values()), generation=read_generation())


def test_due_simulation_unset_cash_preserves_every_existing_fact(simulation_env):
    from pam.jobs.cash_simulation import process_due_simulations
    before = financial_rows()
    result = process_due_simulations(simulation_env['owner'], simulation_env['context'], at=AT, guard=lambda: None)
    assert result == {'status': 'UNSET', 'recorded': 0, 'skipped': []}
    assert financial_rows() == before and before['events'] == []


def test_current_open_day_requires_exact_plan_opt_in_and_deducts_only_once(normal_dca_evidence, simulation_env):
    from pam.accounts.cashflow import project_cashflow, record_cashflow, snapshot_cashflow
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import read_generation
    from pam.jobs.cash_simulation import process_due_simulations
    e = simulation_env
    original_opt_in = setup_cash(e)
    assert original_opt_in['plan_revision_id'] == e['accepted']['dca_plans'][0]['revision_id']

    # A real confirmed DCA revision changes the amount. The earlier opt-in must
    # not authorize this new revision, even with current NORMAL permission.
    change, bases = revise(e['accepted'], dca=True)
    change.update(period='2026-11', as_of=DAY.isoformat())
    change['dca_changes'][0].update(amount=money('200'), frequency={'schema_version': 1, 'kind': 'DAILY'},
        active=True, effective_date=DAY.isoformat(),purchase_terms=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0'))
    accepted, _ = accept(e['browser'], change, bases, key='revised-confirmed-plan')
    before = financial_rows()
    assert process_due_simulations(e['owner'], e['context'], at=AT, guard=lambda: None)['recorded'] == 0
    assert financial_rows() == before

    opt_in = record_cashflow(owner=e['owner'], value=command('SIMULATION_PLAN', None,
        generation=read_generation(), key='new-version-opt-in', plan_id=e['plan_id']))
    assert opt_in['plan_revision_id'] == accepted['dca_plans'][0]['revision_id']
    before = financial_rows()
    result = process_due_simulations(e['owner'], e['context'], at=AT, guard=lambda: None)
    assert result == {'status': 'CHECKED', 'recorded': 1, 'skipped': []}
    after = financial_rows()
    assert after['holdings'] == before['holdings']
    assert len(after['events']) == len(before['events']) + 1
    assert len(after['audits']) == len(before['audits']) + 1
    assert after['generation'] == before['generation'] + 1
    deduction = CashflowEvent.objects.get(kind='SIMULATED_INVESTMENT')
    assert str(deduction.plan_revision_id) == opt_in['plan_revision_id'] and deduction.amount_minor == 20000
    projection = project_cashflow(snapshot_cashflow(e['owner'].pk, DAY, valuation_at=AT), DAY)
    assert projection['balance'] == Decimal('800') and projection['pending_investment'] == Decimal('200')

    assert process_due_simulations(e['owner'], e['context'], at=AT, guard=lambda: None)['recorded'] == 0
    assert financial_rows() == after


def test_expired_real_job_fence_prevents_every_cash_and_audit_write(simulation_env):
    from pam.jobs.cash_simulation import process_due_simulations
    from pam.jobs.lease import FenceLost
    from pam.jobs.models import SchedulerLease
    e = simulation_env
    setup_cash(e)
    SchedulerLease.objects.filter(pk=1).update(expires_at=AT - timedelta(seconds=1))
    before = financial_rows()
    with pytest.raises(FenceLost):
        process_due_simulations(e['owner'], e['context'], at=AT, guard=lambda: None)
    assert financial_rows() == before


@pytest.mark.parametrize('with_schedule_setting', [False, True])
def test_scheduled_simulation_checks_current_receipt_at_cash_publication(simulation_env,monkeypatch,with_schedule_setting):
    from pam.accounts import cashflow
    from pam.jobs import weekly_fund_policy as weekly
    from pam.jobs.cash_simulation import process_due_simulations
    from pam.jobs.models import SystemSetting
    setup_cash(simulation_env)
    now=datetime(2026,11,19,12,tzinfo=timezone.utc)
    if with_schedule_setting:
        SystemSetting.objects.create(key=weekly.KEY,version=1,value=weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(cashflow,'utc_now',lambda:now)
    from pam.market import announcement_checks
    monkeypatch.setattr(announcement_checks,'_assessment_constraints',lambda owner_id,day,at:
        [dict(code='017641',identity='fact-1',state='NORMAL',channel='ALL_CHANNELS')])
    result=process_due_simulations(simulation_env['owner'],simulation_env['context'],at=now,guard=lambda:None)
    assert result['recorded']==0 and result['skipped']==[
        {'plan_id':simulation_env['plan_id'],'reason':'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'}]


def test_share_outside_catalog_still_requires_evidence(strategy_owner):
    from types import SimpleNamespace
    from pam.accounts.errors import ConfirmationError
    from pam.market.announcement_checks import require_simulation

    plan = SimpleNamespace(plan=SimpleNamespace(fund=SimpleNamespace(fund_code='SYNTH-UNLISTED')),
                           purchase_terms={'channel': 'MANAGER_OWN_DIRECT'})
    with pytest.raises(ConfirmationError, match='DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'):
        require_simulation(strategy_owner.pk, plan, DAY, AT)
