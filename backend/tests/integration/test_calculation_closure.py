import json
from decimal import Decimal
from uuid import uuid4

from tests.collector.test_retention_foundation import env, market_template, NOW
from tests.calculation.test_publication import publication_env, capture


def test_closure_unset_cash_is_published_without_resetting_legacy_facts(publication_env):
    from pam.accounts.models import CashPositionRevision
    from pam.calculation.publication import calculate, publish, CurrentAssessmentView
    e = publication_env
    original = list(CashPositionRevision.objects.values_list('pk', 'amount_minor'))
    captured = capture(e, calculation_closure_enabled=True)
    result = calculate(captured)
    published = publish(result, owners=e['owners'])
    view = CurrentAssessmentView(e['owner'].pk).get()
    values = {r['metric_key']: r for r in view['metrics']}
    assert published.assessment_id
    assert values['cashflow.balance']['value'] is None
    assert values['goal.cash_coverage_months']['value'] is None
    assert view['cashflow']['state'] == 'UNSET'
    assert values['allocation.personal_total']['value'] is None
    assert list(CashPositionRevision.objects.values_list('pk', 'amount_minor')) == original


def test_closure_captures_personal_events_with_dates_and_uses_all_cash(publication_env):
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import bump_generation, run_short_write
    from pam.calculation.publication import calculate
    e = publication_env
    row = run_short_write(lambda: CashflowEvent.objects.create(id=uuid4(), owner=e['owner'], kind='BASELINE',
        as_of_date=NOW.date(), amount_minor=12000, label=None, simulation_id=None, actual_revision_id=None,
        idempotency_key='closure-baseline', request_hash='a'*64, published_generation=bump_generation(), created_at=NOW))
    captured = capture(e, calculation_closure_enabled=True)
    assert str(row.pk) in captured.context_manifest
    computed = dict(calculate(captured).metrics)
    assert computed['cashflow.balance'].value == Decimal('120')
    assert computed['allocation.cash_total'].value == Decimal('120')
    assert computed['cashflow.monthly_income'].value is None
    assert computed['allocation.monthly_fixed_expense'].value is None
    assert computed['goal.cash_coverage_months'].value is None


def test_pre_closure_capture_keeps_historical_semantics(publication_env):
    from pam.calculation.publication import calculate
    e = publication_env
    computed = dict(calculate(capture(e)).metrics)
    assert 'cashflow.balance' not in computed
    assert computed['allocation.pending_cash'].value == Decimal('1000')


def test_capture_detects_unassociated_purchase_under_later_unchanged_revision(strategy_owner, strategy_browser):
    from datetime import date, timedelta
    from pam.accounts.cashflow import record_cashflow
    from pam.core.values import utc_now
    from pam.core.transactions import read_generation
    from pam.calculation.inputs import capture_inputs
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from tests.account_fixtures import accept, candidate, revise, money
    from tests.database.test_cashflow_book import command
    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    value['changes'][0]['total_cost'] = money('100')
    value['dca_changes'][0]['amount'] = money('100')
    first, _ = accept(strategy_browser, value)
    plan = first['dca_plans'][0]['plan_id']
    record_cashflow(owner=strategy_owner, value=command(generation=read_generation()))
    record_cashflow(owner=strategy_owner, value=command('SIMULATION_PLAN', None,
        generation=read_generation(), key='enable', plan_id=plan))
    simulation = record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None,
        generation=read_generation(), key='simulate', plan_id=plan))
    changed, bases = revise(first, cost='200', units='20')
    changed.update(period='2026-11', as_of='2026-11-03')
    purchased, _ = accept(strategy_browser, changed, bases, key='actual-purchase')
    unchanged, bases = revise(purchased, cost='200', units='20')
    bases[unchanged['changes'][0]['holding_id']]['dca_revision'] = first['dca_plans'][0]['revision_id']
    unchanged.update(period='2026-11', as_of='2026-11-03')
    accept(strategy_browser, unchanged, bases, key='unchanged-reconfirmation')
    captured = capture_inputs(owner_id=strategy_owner.pk,
        strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        valuation_date=date(2026,11,3), valuation_at=utc_now()+timedelta(seconds=1),
        owners=OwnerRegistry(), data_status='FRESH', calculation_closure_enabled=True)
    assert json.loads(captured.manifest)['cashflow_pending_actual_changes'] == [simulation['id']]
