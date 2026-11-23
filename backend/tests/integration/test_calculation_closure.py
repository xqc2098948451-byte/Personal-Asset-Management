import json
import sqlite3
from copy import deepcopy
from decimal import Decimal
from uuid import uuid4

import pytest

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


def test_capture_detects_unassociated_purchase_under_later_unchanged_revision(normal_dca_evidence,
        strategy_owner, strategy_browser, strategy_disk, django_db_blocker):
    from datetime import date, timedelta
    from pam.accounts.cashflow import record_cashflow
    from pam.core.values import utc_now
    from pam.core.transactions import read_generation
    from pam.calculation.inputs import capture_inputs
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from tests.account_fixtures import accept, candidate, revise, money, commit_body, post, preview
    from tests.database.test_cashflow_book import command
    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    value['changes'][0]['total_cost'] = money('100')
    value['dca_changes'][0]['amount'] = money('100')
    value['dca_changes'][0]['purchase_terms'] = dict(schema_version=1, channel='MANAGER_OWN_DIRECT', fee_amount='0')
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
    latest, _ = accept(strategy_browser, unchanged, bases, key='unchanged-reconfirmation')
    arguments = dict(owner_id=strategy_owner.pk,
        strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        valuation_date=date(2026,11,3), valuation_at=utc_now()+timedelta(seconds=1),
        owners=OwnerRegistry(), data_status='FRESH', calculation_closure_enabled=True)
    captured = capture_inputs(**arguments)
    assert json.loads(captured.manifest)['cashflow_pending_actual_changes'] == [simulation['id']]

    identity = latest['holdings'][0]['holding_id']
    _, archive_bases = revise(latest)
    archive_bases[identity]['dca_revision'] = first['dca_plans'][0]['revision_id']
    archive = dict(schema_version=1, module='equity', period='2026-11', as_of='2026-11-03',
                   changes=[dict(operation='ARCHIVE', holding_id=identity)], dca_changes=[], carry_forward=[])
    route = f'/api/v1/holdings/{identity}/archive/'
    response = preview(strategy_browser, archive, archive_bases, route=route + 'preview/')
    assert response.status_code == 409 and response.json()['code'] == 'HOLDING_NOT_CLEARED'
    cleared_candidate, bases = revise(latest, cost='0', units='0')
    cleared_candidate.update(period='2026-11', as_of='2026-11-03')
    bases[identity]['dca_revision'] = first['dca_plans'][0]['revision_id']
    cleared, _ = accept(strategy_browser, cleared_candidate, bases, key='cleared-with-pending')
    bases[identity]['holding_revision'] = cleared['holdings'][0]['revision_id']
    response = preview(strategy_browser, archive, bases, route=route + 'preview/')
    assert response.status_code == 409 and response.json()['code'] == 'HOLDING_PENDING_SETTLEMENT'

    from pam.backup.calculation_closure import validate_personal_closure
    from pam.backup.split_contract import projection
    with sqlite3.connect(strategy_disk) as database:
        tables = projection(database)
    with django_db_blocker.block():
        validate_personal_closure(tables)


def liability_capture(e, *, include_bonds=False, cash, fixed, salary=None, reconciled_balance=None, all_assets=True):
    from django.contrib.auth import get_user_model
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.financial_state import save_financial_state
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.core.transactions import bump_generation, read_generation, run_short_write
    from pam.core.values import utc_now
    from tests.database.test_cashflow_book import command
    from tests.unit.test_liabilities import debt, state

    owner = e['owner'] if all_assets else get_user_model().objects.create(username='cash-only-coverage')
    def seed_expense():
        confirmation = AccountConfirmation.objects.filter(owner=owner, module='cash').first()
        if confirmation is None:
            confirmation = AccountConfirmation.objects.create(owner=owner, module='cash', period='2026-10',
                as_of_date=NOW.date(), confirmed_at=NOW, source_kind='USER_MANUAL', content_hash='1'*64,
                preview_id=uuid4(), idempotency_key='cash-only', request_hash='2'*64,
                published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')
        position = CashPosition.objects.create(owner=owner, cash_kind='FIXED_EXPENSE')
        CashPositionRevision.objects.create(position=position, confirmation=confirmation,
            logical_entity_type='cash_position', logical_entity_id=position.pk, created_at=NOW,
            as_of_date=NOW.date(), source_timezone='Asia/Shanghai', amount_minor=fixed,
            currency='CNY', cash_kind='FIXED_EXPENSE', operation='CREATE')
    run_short_write(seed_expense)
    def record(kind, amount, key=None):
        record_cashflow(owner=owner, value=command(kind, amount, generation=read_generation(),
            key=key or 'coverage-' + kind.lower(), as_of_date=NOW.date().isoformat()))
    record('BASELINE', cash)
    if salary is not None:
        record('BALANCE_CHECK', cash)
        record('SALARY', salary)
    if reconciled_balance is not None:
        record('BALANCE_CHECK', reconciled_balance, key='coverage-after-salary')
    save_financial_state(owner, state(as_of=NOW.date().isoformat(), include_bonds=include_bonds,
        salary_minor=10000 if salary else 0, salary_day=12, salary_balance_month='2026-10',
        monthly_dca_minor=0, remaining_dca_minor=0, remaining_dca_month='2026-10',
        liabilities=[debt(first_due='2026-10-13', payment_minor=15000, count=1)]),
        None, read_generation(), 'coverage-state')
    return capture(dict(e, owner=owner), valuation_at=utc_now(),
                   financial_state_enabled=True, calculation_closure_enabled=True)


def test_calculation_does_not_forecast_cash_when_required_reconciliation_is_missing(publication_env, monkeypatch):
    import pam.accounts.cashflow as book
    from pam.calculation.publication import calculate

    monkeypatch.setattr(book, 'pending_actual_changes', lambda *a: [str(uuid4())])
    calculated = calculate(liability_capture(publication_env, cash='180', fixed=0))
    assert json.loads(calculated.cashflow_manifest)['state'] == 'UNAVAILABLE'
    forecast = json.loads(calculated.financial_manifest)
    assert forecast['state'] == 'UNKNOWN'
    assert forecast['reason'] == 'CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED'


@pytest.mark.parametrize('reconciled_balance', [None, '100'])
def test_actual_same_day_payroll_is_not_added_again_in_coverage(publication_env, reconciled_balance):
    from pam.calculation.publication import calculate

    calculated = calculate(liability_capture(publication_env, cash='0', fixed=0, salary='100',
                                             reconciled_balance=reconciled_balance))
    payment, = json.loads(calculated.financial_manifest)['payments']
    assert payment['available_before_minor'] == 10000
    assert payment['shortfall_minor'] == 5000


def test_cash_only_coverage_uses_its_own_fixed_expense_and_cash_confirmation(publication_env):
    from pam.calculation.publication import calculate

    calculated = calculate(liability_capture(publication_env, cash='100', fixed=1000, all_assets=False))
    payment, = json.loads(calculated.financial_manifest)['payments']
    assert payment['available_before_minor'] == 9000
    assert payment['shortfall_minor'] == 6000
    metrics = dict(calculated.metrics)
    assert metrics['goal.cash_coverage_months'].value == 10
    assert metrics['allocation.personal_total'].value is None


@pytest.mark.parametrize('module', ['equity', 'bond'])
def test_archived_settlements_keep_cash_ready_and_replay_without_orm(
        strategy_owner, strategy_browser, strategy_disk, django_db_blocker, module):
    from datetime import date, timedelta
    from pam.backup import split_contract
    from pam.backup.calculation_closure import validate_personal_closure
    from pam.backup.restore import RestoreInvalid
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate, publish
    from pam.core.transactions import read_generation
    from pam.core.values import utc_now
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from tests.account_fixtures import commit_body, money, post, preview
    from tests.api.test_investment_settlement import baseline, trade

    baseline(strategy_owner)
    fields = dict(module=module, instrument_code='250420', bucket=None,
                  quantity={'value': '10', 'unit': 'bond_units', 'scale': 6}) if module == 'bond' else {}

    def settle(value, key):
        response = post(strategy_browser, '/api/v1/investments/preview/', value)
        assert response.status_code == 200, response.content
        response = post(strategy_browser, '/api/v1/manual-confirmations/commit/',
                        commit_body(response.json()['data']), key)
        assert response.status_code == 201, response.content
        return response.json()['data']['holdings'][0]

    bought = settle(trade(**fields), 'archived-cash-buy')
    sold = settle(trade('SELL', **(fields | dict(holding_id=bought['holding_id'], instrument_code=None,
        bucket=None, amount=money('1100'), base_generation=read_generation()))), 'archived-cash-sell')
    key = sold['holding_id']
    archive = dict(schema_version=1, module=module, period='2026-11', as_of='2026-11-03',
                   changes=[dict(operation='ARCHIVE', holding_id=key)], dca_changes=[], carry_forward=[])
    path = f'/api/v1/holdings/{key}/archive/'
    response = preview(strategy_browser, archive, {key: dict(holding_revision=sold['revision_id'], dca_revision=None)},
                       route=path + 'preview/')
    assert response.status_code == 200, response.content
    response = post(strategy_browser, path + 'commit/', commit_body(response.json()['data']), 'archived-cash-close')
    assert response.status_code == 201, response.content

    owners = OwnerRegistry()
    arguments = dict(owner_id=strategy_owner.pk, strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        valuation_date=date(2026, 11, 3), valuation_at=utc_now()+timedelta(seconds=1), owners=owners,
        data_status='FRESH', calculation_closure_enabled=True)
    previous = capture_inputs(**arguments)
    assert json.loads(calculate(previous).cashflow_manifest)['state'] == 'UNAVAILABLE'
    current = capture_inputs(**arguments, financial_state_enabled=True)
    assert json.loads(current.manifest)['cashflow_actual_revisions'] == sorted((bought['revision_id'], sold['revision_id']))
    result = calculate(current)
    assert json.loads(result.cashflow_manifest)['state'] == 'READY'
    assert dict(result.metrics)['cashflow.balance'].value == Decimal('10100')
    publish(result, owners=owners)

    with sqlite3.connect(strategy_disk) as database:
        tables = split_contract.projection(database)
    holding_table = 'accounts_bondholding' if module == 'bond' else 'accounts_holding'
    confirmation_table = 'accounts_accountconfirmation'
    confirmations = tables[confirmation_table]
    purpose_column = confirmations['columns'].index('purpose')
    terminal = next(index for index, row in enumerate(confirmations['rows'])
                    if row[purpose_column] == 'HOLDING_ARCHIVE_V1')
    with django_db_blocker.block():
        validate_personal_closure(tables)
        for name, row, field, value in (
                (holding_table, 0, 'archived_at', None),
                (confirmation_table, terminal, 'purpose', 'MANUAL_CONFIRMATION_V1'),
                (confirmation_table, terminal, 'published_generation', 2),
                (confirmation_table, terminal, 'as_of_date', '2026-11-04')):
            altered = deepcopy(tables)
            altered[name]['rows'][row][altered[name]['columns'].index(field)] = value
            with pytest.raises(RestoreInvalid, match='cashflow calculation closure differs'):
                validate_personal_closure(altered)


@pytest.mark.parametrize('ref_limit', [1024, 12])
def test_long_cash_ledger_captures_and_publishes_bounded_references(publication_env, monkeypatch, ref_limit):
    from pam.calculation import inputs
    monkeypatch.setattr(inputs, 'MAX_REFERENCES', ref_limit)
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import read_generation, run_short_write
    from pam.core.models import SystemState
    from pam.calculation.publication import calculate, publish
    env = publication_env
    generation = read_generation()
    def seed():
        for i in range(1, 1026):
            CashflowEvent.objects.create(id=uuid4(), owner=env['owner'], kind='BASELINE' if i == 1 else 'INCOME',
                as_of_date=NOW.date(), amount_minor=100, idempotency_key='long-ledger-' + str(i),
                request_hash='a' * 64, published_generation=generation + i, created_at=NOW)
        SystemState.objects.update(data_generation=generation + 1025)
    run_short_write(seed)
    captured = capture(env, calculation_closure_enabled=True)
    manifest = json.loads(captured.manifest)
    assert len(manifest['cashflow']['events']) == 1025
    assert manifest['cashflow_checkpoint']['prefix_count'] > 900
    if ref_limit == 12:
        assert manifest['cashflow_checkpoint']['schema'] == 'cashflow-prefix-v2'
        assert len(json.loads(captured.context_manifest)['account_revision_refs']) <= ref_limit
    assert len(json.loads(captured.context_manifest)['account_revision_refs']) < 150
    computed = calculate(captured)
    assert dict(computed.metrics)['cashflow.balance'].value == Decimal('1025')
    assert publish(computed, owners=env['owners']).assessment_id
    from django.db import connection
    from pam.backup import split_contract
    from pam.backup.calculation_closure import validate_personal_closure
    with sqlite3.connect(connection.settings_dict['NAME'], uri=True) as database:
        validate_personal_closure(split_contract.projection(database))

@pytest.mark.parametrize('all_assets,expected', [(True, 'READY'), (False, 'UNKNOWN')])
def test_no_bond_flows_need_positive_confirmation(publication_env, all_assets, expected):
    from pam.calculation.publication import calculate
    captured = liability_capture(publication_env, cash='180', fixed=0, all_assets=all_assets, include_bonds=True)
    forecast = json.loads(calculate(captured).financial_manifest)
    assert forecast['state'] == expected
    if expected == 'UNKNOWN':
        assert forecast['reason'] == 'BUDGET_CASH_OR_BOND_INPUT_UNSET'


def test_coverage_reads_last_bond_confirmation_available_on_valuation_date_and_replays_v1(publication_env, monkeypatch):
    from datetime import timedelta
    from django.db import connection
    from pam.accounts.models import AccountConfirmation
    from pam.backup import split_contract
    from pam.calculation import inputs, liabilities
    from pam.calculation.publication import calculate, publish, CurrentAssessmentView
    from pam.core.transactions import bump_generation, run_short_write
    from pam.core.values import utc_now

    initial = liability_capture(publication_env, cash='180', fixed=0, all_assets=False, include_bonds=True)
    owner = initial.owner
    env = dict(publication_env, owner=owner)
    day, cutoff = initial.valuation_date, utc_now()
    options = dict(financial_state_enabled=True, calculation_closure_enabled=True, valuation_at=cutoff)

    def confirm(key, business_day, confirmed_at):
        return run_short_write(lambda: AccountConfirmation.objects.create(owner=owner, module='bond',
            period=business_day.strftime('%Y-%m'), as_of_date=business_day, confirmed_at=confirmed_at,
            source_kind='USER_MANUAL', content_hash='1'*64, preview_id=uuid4(), idempotency_key=key,
            request_hash='2'*64, published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1'))

    def publish_read(captured):
        publish(calculate(captured), owners=env['owners'])
        return CurrentAssessmentView(owner.pk).get()['financial']

    future = confirm('future-empty-bonds', day + timedelta(days=2), cutoff)
    # Construct the original V1 capture with its unbounded latest-confirmation lookup.
    select = inputs.confirmation_inputs
    with monkeypatch.context() as predecessor:
        predecessor.setattr(liabilities, 'COVERAGE_POLICY', liabilities.PREVIOUS_COVERAGE_POLICY)
        predecessor.setattr(inputs, 'confirmation_inputs', lambda owner_id, **kwargs: select(owner_id))
        old = capture(env, **options)
    assert str(future.pk) in old.manifest
    frozen = calculate(old).financial_manifest
    assert publish_read(old)['state'] == 'READY'
    from pam.jobs.trial_runtime import _same_inputs
    assert not _same_inputs(owner.pk, options)
    new = capture(env, **options)
    assert publish_read(new)['reason'] == 'BUDGET_CASH_OR_BOND_INPUT_UNSET'
    assert not any(c['module'] == 'bond' for c in json.loads(new.manifest)['confirmations'])

    # A newer business date and a newer observation time must both leave
    # the earlier eligible confirmation selected. The exact boundary is inclusive.
    valid = confirm('valid-empty-bonds', day, cutoff)
    confirm('future-date-again', day + timedelta(days=1), cutoff)
    confirm('too-late-to-see', day, cutoff + timedelta(seconds=1))
    latest = capture(env, **options)
    evidence = [c for c in json.loads(latest.manifest)['confirmations'] if c['module'] == 'bond']
    assert [c['id'] for c in evidence] == [str(valid.pk)]
    assert publish_read(latest)['state'] == 'READY'
    assert calculate(old).financial_manifest == frozen
    with sqlite3.connect(connection.settings_dict['NAME'], uri=True) as database:
        tables = split_contract.projection(database)
    from pam.backup.financial_state import validate_financial_state
    from pam.backup.restore import RestoreInvalid
    captures = tables['calculation_inputcapture']
    identity, body = (captures['columns'].index(key) for key in ('id', 'manifest'))
    row = next(row for row in captures['rows'] if row[identity] == latest.pk.hex)
    modified = json.loads(row[body])
    next(c for c in modified['confirmations'] if c['module'] == 'bond')['id'] = str(future.pk)
    row[body] = json.dumps(modified)
    with pytest.raises(RestoreInvalid, match='financial state closure'):
        validate_financial_state(tables)
