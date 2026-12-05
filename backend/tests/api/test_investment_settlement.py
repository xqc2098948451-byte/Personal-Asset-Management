from copy import deepcopy
from datetime import date

import pytest
from django.core.exceptions import ValidationError

from tests.account_fixtures import accept, candidate, commit_body, money, post, preview, quantity, revise
from tests.accounts.test_dca_deduction import book as dca_book  # noqa: F401
from tests.database.test_cashflow_book import command


def baseline(owner, amount='10000'):
    from pam.accounts.cashflow import record_cashflow
    return record_cashflow(owner=owner, value=command(amount=amount))


def test_abandon_unknown_preview_fences_any_late_original_submission(strategy_owner,strategy_browser):
    from pam.accounts.models import InvestmentSettlement
    from pam.core.transactions import read_generation
    baseline(strategy_owner)
    binding=preview(strategy_browser,purchase()).json()['data']
    before=read_generation()
    body={key:binding[key] for key in ('preview_id','content_hash','base_generation')}
    stopped=post(strategy_browser,'/api/v1/investments/abandon/',body,'abandon-only')
    assert stopped.status_code==200,stopped.content
    assert stopped.json()['data']['lookup']=='ABANDONED'
    assert read_generation()==before+1 and InvestmentSettlement.objects.count()==0
    late=post(strategy_browser,'/api/v1/manual-confirmations/commit/',commit_body(binding),'old-request')
    assert late.status_code==409
    assert InvestmentSettlement.objects.count()==0


def test_abandon_after_success_returns_success_proof_without_undoing_trade(strategy_owner,strategy_browser):
    from pam.core.transactions import read_generation
    baseline(strategy_owner)
    accepted,binding=accept(strategy_browser,purchase(),key='already-committed')
    before=read_generation()
    body={key:binding[key] for key in ('preview_id','content_hash','base_generation')}
    result=post(strategy_browser,'/api/v1/investments/abandon/',body,'do-not-undo')
    assert result.status_code==200,result.content
    assert result.json()['data']['lookup']=='FOUND'
    assert result.json()['data']['id']==accepted['id']
    assert read_generation()==before


def purchase():
    value = candidate(dca=False, code='SYNTH-SETTLE')
    value.update(period='2026-11', as_of='2026-11-03')
    value['changes'][0].update(units=quantity('100'), total_cost=money('1000'))
    value['cash_settlement'] = {'kind': 'BUY', 'amount': money('1000')}
    return value


def test_confirmed_purchase_atomically_creates_holding_and_cash_with_one_generation(strategy_owner, strategy_browser):
    from pam.accounts.cashflow import project_cashflow, snapshot_cashflow
    from pam.accounts.models import InvestmentSettlement
    from pam.core.transactions import read_generation
    baseline(strategy_owner)
    accepted, binding = accept(strategy_browser, purchase(), key='settled-buy')
    assert read_generation() == 2
    result = project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 3))
    assert result['balance'] == 9000
    row = InvestmentSettlement.objects.get()
    assert row.cash_event.published_generation == row.confirmation.published_generation == 2
    assert row.cash_position_revision_id is None
    assert str(row.holding_revision_id) == accepted['holdings'][0]['revision_id']
    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'settled-buy')
    assert replay.status_code == 200
    assert InvestmentSettlement.objects.count() == 1 and read_generation() == 2


def test_partial_sale_proceeds_and_realized_profit_are_separate(strategy_owner, strategy_browser):
    from pam.accounts.cashflow import project_cashflow, snapshot_cashflow
    from pam.accounts.models import InvestmentSettlement
    baseline(strategy_owner)
    accepted, _ = accept(strategy_browser, purchase(), key='buy')
    changed, bases = revise(accepted, units='50', cost='500')
    changed.update(period='2026-11', as_of='2026-11-03')
    changed['cash_settlement'] = {'kind': 'SELL', 'amount': money('600')}
    accepted, _ = accept(strategy_browser, changed, bases, key='sell')
    settlement = InvestmentSettlement.objects.get(kind='SELL')
    assert settlement.amount_minor == 60000 and settlement.removed_cost_minor == 50000
    assert settlement.realized_pl_minor == 10000
    assert project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 3))['balance'] == 9600
    assert accepted['holdings'][0]['total_cost']['value'] == '500'


def test_manual_bond_confirmation_warns_about_same_day_sell(strategy_owner, strategy_browser):
    from tests import bond_fixtures

    baseline(strategy_owner)
    holding, _ = accept(strategy_browser, purchase(), key='reconciliation-buy')
    sale, sale_bases = revise(holding, units='50', cost='500')
    sale.update(period='2026-11', as_of='2026-11-03', cash_settlement={'kind': 'SELL', 'amount': money('600')})
    accept(strategy_browser, sale, sale_bases, key='reconciliation-sell')

    create = dict(bond_fixtures.candidate(), period='2026-11', as_of='2026-11-03')
    create['funding_source'] = {'kind': 'HISTORICAL'}
    bond, first = accept(strategy_browser, create, key='reconciliation-bond')
    revise_bond, bases = bond_fixtures.revise(bond, period='2026-11', as_of='2026-11-03', cost='1100')
    revise_bond['funding_source'] = {'kind': 'HISTORICAL'}
    _, second = accept(strategy_browser, revise_bond, bases, key='reconciliation-bond-revise')
    for binding in (first, second):
        assert binding['change_summary']['holdings'][0]['cashflow_reconciliation_required'] is True


def test_cash_write_failure_rolls_back_holding_generation_and_audit(strategy_owner, strategy_browser, monkeypatch):
    from pam.accounts.models import InvestmentSettlement, HoldingRevision, AccountConfirmation, CashflowEvent
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    baseline(strategy_owner)
    binding = preview(strategy_browser, purchase()).json()['data']
    before = (HoldingRevision.objects.count(), AccountConfirmation.objects.count(), CashflowEvent.objects.count(), CoreAudit.objects.count(), read_generation())
    def fail(*args, **kwargs):
        raise ValidationError('synthetic injected receipt failure')
    monkeypatch.setattr(InvestmentSettlement.objects, 'create', fail)
    response = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'must-rollback')
    assert response.status_code == 503
    assert (HoldingRevision.objects.count(), AccountConfirmation.objects.count(), CashflowEvent.objects.count(), CoreAudit.objects.count(), read_generation()) == before


def test_total_payment_tampering_is_rejected_after_preview(strategy_owner, strategy_browser):
    baseline(strategy_owner)
    response = preview(strategy_browser, purchase())
    assert response.status_code == 200, response.content
    body = commit_body(response.json()['data'])
    body['candidate']['cash_settlement']['amount'] = money('999')
    response = post(strategy_browser, '/api/v1/manual-confirmations/commit/', body, 'tampered')
    assert response.status_code == 409 and response.json()['code'] == 'CONTENT_HASH_MISMATCH'


def test_insufficient_or_unset_cash_does_not_allow_trade(strategy_owner, strategy_browser):
    assert preview(strategy_browser, purchase()).status_code == 409
    baseline(strategy_owner, '999')
    response = preview(strategy_browser, purchase())
    assert response.status_code == 409 and response.json()['code'] == 'INSUFFICIENT_SETTLEMENT_CASH'
    assert response.json()['details'] == {'field': 'amount', 'balance_scope': 'cash_book'}


def test_regular_manual_correction_does_not_silently_move_cash(strategy_owner, strategy_browser):
    from pam.accounts.cashflow import project_cashflow, snapshot_cashflow
    baseline(strategy_owner)
    value = purchase()
    del value['cash_settlement']
    rejected = preview(strategy_browser, value)
    assert rejected.json()['code'] == 'HOLDING_FUNDING_SOURCE_REQUIRED'
    value['funding_source'] = {'kind': 'HISTORICAL'}
    accept(strategy_browser, value)
    assert project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 3))['balance'] == 10000


def test_raw_cash_command_cannot_forge_investment_receipt(strategy_owner, strategy_browser):
    from pam.accounts.models import CashflowEvent
    baseline(strategy_owner)
    response = post(strategy_browser, '/api/v1/cash/events/', command('INVESTMENT_SELL', '100', generation=1, key='forge'))
    assert response.status_code == 400
    assert CashflowEvent.objects.count() == 1


def trade(kind='BUY', **changes):
    return dict(module='equity', holding_id=None, instrument_code='SYNTH-SETTLE', bucket='sp500', kind=kind,
        quantity=quantity('100'), amount=money('1000'), as_of='2026-11-03', base_generation=1) | changes


def purchase_account(browser, factory):
    accepted, _ = accept(browser, factory(kind='PENDING_ALLOCATION', amount='2000'), key='purchase-source')
    return accepted['cash_positions'][0]['position_id']


@pytest.mark.parametrize('module', ['equity', 'gold', 'bond'])
def test_buy_and_top_up_debit_selected_account(strategy_owner, strategy_browser, module):
    from pam.accounts.models import InvestmentSettlement
    from pam.core.transactions import read_generation
    from tests.cash_fixtures import candidate as cash_candidate

    baseline(strategy_owner)
    account, _ = accept(strategy_browser, cash_candidate(amount='100.25'), key='buy-source')
    cash = account['cash_positions'][0]
    buy = trade(module=module, bucket='sp500' if module == 'equity' else None,
        instrument_code='250420' if module == 'bond' else 'SYNTH-SETTLE', base_generation=read_generation(),
        amount=money('40.21'), cash_position_id=cash['position_id'],
        quantity={'value': '5', 'unit': 'bond_units', 'scale': 6} if module == 'bond' else quantity('12.345678'))
    for expected, key in ((6004, 'buy-debit'), (1983, 'top-up-debit')):
        response = post(strategy_browser, '/api/v1/investments/preview/', buy)
        assert response.status_code == 200, response.content
        binding = response.json()['data']
        response = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), key)
        assert response.status_code == 201, response.content
        result = response.json()['data']
        receipt = InvestmentSettlement.objects.get(confirmation_id=result['id'])
        assert receipt.cash_position_revision.amount_minor == expected
        assert receipt.cash_event.kind == 'INVESTMENT_BUY'
        assert post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), key).status_code == 200
        buy.update(holding_id=result['holdings'][0]['holding_id'], instrument_code=None, bucket=None,
            base_generation=read_generation())
    assert post(strategy_browser, '/api/v1/investments/preview/', buy).status_code == 409


@pytest.mark.parametrize('module', ['equity', 'gold', 'bond'])
def test_full_close_credits_selected_cash_and_archives_once(strategy_owner, strategy_browser, module, monkeypatch):
    from decimal import Decimal
    from uuid import uuid4
    from pam.accounts.cashflow import project_cashflow, snapshot_cashflow
    from pam.accounts.models import CashflowEvent, CashPositionRevision, DCAPlanRevision, InvestmentSettlement
    from pam.calculation.inputs import account_inputs
    from pam.core.transactions import read_generation
    from tests.cash_fixtures import candidate as cash_candidate

    baseline(strategy_owner)
    account, _ = accept(strategy_browser, cash_candidate(amount='100.25'), key='cash-location')
    cash = account['cash_positions'][0]
    source = purchase_account(strategy_browser, cash_candidate)
    buy = trade(module=module, bucket='sp500' if module == 'equity' else None,
        instrument_code='250420' if module == 'bond' else 'SYNTH-SETTLE', base_generation=read_generation(),
        cash_position_id=source,
        quantity={'value': '5', 'unit': 'bond_units', 'scale': 6} if module == 'bond' else quantity('12.345678'))
    bought = post(strategy_browser, '/api/v1/investments/preview/', buy).json()['data']
    original = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(bought), 'buy-close-test').json()['data']
    holding = original['holdings'][0]['holding_id']
    linked = None
    if module == 'equity':
        plan = {**candidate(code='SYNTH-SETTLE'), 'changes': [], 'as_of': '2026-11-03', 'period': '2026-11'}
        plan['dca_changes'][0]['holding_id'] = holding
        original_base = {holding: {'holding_revision': original['holdings'][0]['revision_id'], 'dca_revision': None}}
        added, _ = accept(strategy_browser, plan, original_base, key='linked-plan')
        linked = added['dca_plans'][0]
    close = trade('CLOSE', module=module, holding_id=holding, instrument_code=None, bucket=None, quantity=None,
        amount=money('40.21'), cash_position_id=cash['position_id'], base_generation=read_generation())
    if module == 'equity':
        bad_target = post(strategy_browser, '/api/v1/investments/preview/', {**close, 'cash_position_id': str(uuid4())})
        assert bad_target.status_code == 409 and bad_target.json()['code'] == 'SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE'
        bad_quantity = post(strategy_browser, '/api/v1/investments/preview/', {**close, 'quantity': quantity('1')})
        assert bad_quantity.status_code == 400 and bad_quantity.json()['code'] == 'INVALID_FULL_CLOSE'
    response = post(strategy_browser, '/api/v1/investments/preview/', close)
    assert response.status_code == 200, response.content
    binding = response.json()['data']
    assert binding['candidate']['cash_settlement']['close_to'] == {
        'position_id': cash['position_id'], 'revision_id': cash['revision_id']}
    projection = binding['change_summary']['cash_settlement']
    assert projection['close_to']['cash_before'] == '100.25' and projection['close_to']['cash_after'] == '140.46'
    assert projection['realized_pl'] == '-959.79'
    if module == 'equity':
        from pam.accounts import investment_settlement

        def reject_archive(*args, **kwargs):
            raise ValidationError('synthetic archive failure after the credit')

        before = (read_generation(), CashPositionRevision.objects.count(), CashflowEvent.objects.count())
        changed = commit_body(binding)
        changed['candidate']['cash_settlement']['close_to']['position_id'] = str(uuid4())
        tamper = post(strategy_browser, '/api/v1/manual-confirmations/commit/', changed, 'tampered-close')
        assert tamper.status_code == 409 and tamper.json()['code'] == 'CONTENT_HASH_MISMATCH'
        with monkeypatch.context() as patch:
            patch.setattr(investment_settlement, '_write_close_archive', reject_archive)
            failed = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'full-close')
        assert failed.status_code == 503
        assert (read_generation(), CashPositionRevision.objects.count(), CashflowEvent.objects.count()) == before
    result = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'full-close')
    assert result.status_code == 201, result.content
    settlement = InvestmentSettlement.objects.get(kind='SELL')
    credit = settlement.cash_position_revision
    assert credit.amount_minor == 14046 and str(credit.previous_revision_id) == cash['revision_id']
    sold = settlement.bond_revision if module == 'bond' else settlement.fund_revision
    archive = sold.holding.revisions.get(previous_revision=sold)
    assert archive.operation == 'ARCHIVE' and archive.holding.archived_at == archive.created_at
    assert (settlement.confirmation.published_generation, credit.confirmation.published_generation,
        archive.confirmation.published_generation) == tuple(range(binding['base_generation'] + 1, binding['base_generation'] + 4))
    if linked:
        retired = DCAPlanRevision.objects.get(previous_revision_id=linked['revision_id'])
        assert retired.confirmation_id == archive.confirmation_id and retired.removed and not retired.active
    receipt = dict(archive_revision_id=str(archive.pk), cash_position_id=cash['position_id'],
        cash_revision_id=str(credit.pk), cash_before='100.25', cash_after='140.46')
    assert result.json()['data']['full_close'] == receipt
    lookup = strategy_browser.get('/api/v1/investments/settlements/?preview_id=' + binding['preview_id']).json()['data']
    assert lookup['lookup'] == 'FOUND' and lookup['records'][0]['full_close'] == receipt
    assert not any(row['entity']['id'] == holding for row in account_inputs(strategy_owner.pk))
    assert project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 3))['balance'] == Decimal('9040.21')
    before = (read_generation(), CashPositionRevision.objects.count(), InvestmentSettlement.objects.count())
    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'full-close')
    assert replay.status_code == 200 and replay.json()['data'] == result.json()['data']
    repeated = post(strategy_browser, '/api/v1/investments/preview/', {**close, 'base_generation': read_generation()})
    assert repeated.status_code == 409 and repeated.json()['code'] == 'HOLDING_UNAVAILABLE_FOR_SETTLEMENT'
    assert (read_generation(), CashPositionRevision.objects.count(), InvestmentSettlement.objects.count()) == before


@pytest.mark.parametrize('module', ['equity', 'gold', 'bond'])
def test_reduce_credits_selected_cash_and_preserves_remaining_holding(strategy_owner, strategy_browser, module):
    from pam.accounts.models import CashflowEvent, InvestmentSettlement
    from pam.core.transactions import read_generation
    from tests.cash_fixtures import candidate as cash_candidate

    baseline(strategy_owner)
    account, _ = accept(strategy_browser, cash_candidate(amount='100.25'), key='cash-destination')
    cash = account['cash_positions'][0]
    source = purchase_account(strategy_browser, cash_candidate)
    unit = 'bond_units' if module == 'bond' else 'fund_units'
    size = lambda value: dict(value=value, unit=unit, scale=6)
    buy = trade(module=module, bucket='sp500' if module == 'equity' else None,
        instrument_code='250420' if module == 'bond' else 'SYNTH-SETTLE',
        quantity=size('10'), base_generation=read_generation(), cash_position_id=source)
    started = post(strategy_browser, '/api/v1/investments/preview/', buy)
    assert started.status_code == 200, started.content
    bought = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(started.json()['data']), 'buy-reduce')
    assert bought.status_code == 201, bought.content
    holding = bought.json()['data']['holdings'][0]['holding_id']
    reduction = trade('REDUCE', module=module, holding_id=holding, instrument_code=None, bucket=None,
        amount=money('250.21'), quantity=size('2.5'), cash_position_id=cash['position_id'],
        base_generation=read_generation())
    for value in ['0', '10', '11']:
        rejected = post(strategy_browser, '/api/v1/investments/preview/', {**reduction, 'quantity': size(value)})
        assert rejected.status_code == 400, rejected.content

    prepared = post(strategy_browser, '/api/v1/investments/preview/', reduction)
    assert prepared.status_code == 200, prepared.content
    binding = prepared.json()['data']
    effect = binding['change_summary']['cash_settlement']
    assert effect['removed_cost'] == '250' and effect['realized_pl'] == '0.21'
    assert effect['reduce_to']['cash_after'] == '350.46'
    assert prepared.json()['data']['candidate']['changes'][0]['total_cost'] == money('750')
    body = commit_body(binding)
    forged_key = post(strategy_browser, '/api/v1/manual-confirmations/commit/', body, 'reduce-cash:' + holding)
    assert forged_key.status_code == 400 and forged_key.json()['code'] == 'INVALID_IDEMPOTENCY_KEY'
    committed = post(strategy_browser, '/api/v1/manual-confirmations/commit/', body, 'partial-reduction')
    assert committed.status_code == 201, committed.content
    receipt = committed.json()['data']['reduction']
    assert receipt['cash_position_id'] == cash['position_id'] and receipt['cash_after'] == '350.46'
    row = InvestmentSettlement.objects.get(confirmation__preview_id=binding['preview_id'])
    row.full_clean()
    revision = row.bond_revision if module == 'bond' else row.fund_revision
    assert revision.holding.archived_at is None and revision.total_cost_minor == 75000
    assert (revision.face_amount_minor if module == 'bond' else revision.units_scaled) == (75000 if module == 'bond' else 7500000)
    lookup = strategy_browser.get('/api/v1/investments/settlements/?preview_id=' + binding['preview_id']).json()['data']
    assert lookup['records'][0]['reduction'] == receipt
    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', body, 'partial-reduction')
    assert replay.status_code == 200 and replay.json()['data']['reduction'] == receipt
    assert CashflowEvent.objects.filter(kind='INVESTMENT_SELL').count() == 1


def test_full_close_requires_resolution_of_prior_simulated_debit(normal_dca_evidence, strategy_owner, strategy_browser):
    from pam.accounts.models import InvestmentSettlement
    from pam.core.transactions import read_generation
    from tests.cash_fixtures import candidate as cash_candidate

    baseline(strategy_owner)
    account, _ = accept(strategy_browser, cash_candidate(amount='100'), key='receive-proceeds')
    position = account['cash_positions'][0]
    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    value['funding_source'] = {'kind': 'HISTORICAL'}
    value['dca_changes'][0]['purchase_terms'] = {'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0'}
    original, _ = accept(strategy_browser, value, key='holding-and-plan')
    plan = original['dca_plans'][0]['plan_id']
    for kind in ('SIMULATION_PLAN', 'SIMULATED_INVESTMENT'):
        recorded = post(strategy_browser, '/api/v1/cash/events/', command(kind, None, generation=read_generation(),
            key=kind.lower(), plan_id=plan))
        assert recorded.status_code == 201, recorded.content

    close = trade('CLOSE', holding_id=original['holdings'][0]['holding_id'], instrument_code=None, bucket=None,
        quantity=None, amount=money('40.21'), cash_position_id=position['position_id'], base_generation=read_generation())
    rejected = post(strategy_browser, '/api/v1/investments/preview/', close)
    assert rejected.status_code == 409 and rejected.json()['code'] == 'HOLDING_PENDING_SETTLEMENT'
    assert read_generation() == close['base_generation'] and not InvestmentSettlement.objects.exists()

    simulation = recorded.json()['data']['id']
    cancelled = post(strategy_browser, '/api/v1/cash/events/', command('CANCEL_SIMULATION', None,
        generation=read_generation(), key='cancel-pending', simulation_id=simulation))
    assert cancelled.status_code == 201, cancelled.content
    allowed = post(strategy_browser, '/api/v1/investments/preview/', {**close, 'base_generation': read_generation()})
    assert allowed.status_code == 200, allowed.content


def test_trade_preview_builds_canonical_proportional_cost_on_server(strategy_owner, strategy_browser):
    baseline(strategy_owner)
    first = post(strategy_browser, '/api/v1/investments/preview/', trade())
    assert first.status_code == 200, first.content
    binding = first.json()['data']
    accepted_response = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'prepared-buy')
    assert accepted_response.status_code == 201, accepted_response.content
    identity = accepted_response.json()['data']['holdings'][0]['holding_id']
    selling = trade('SELL', holding_id=identity, instrument_code=None, bucket=None,
        quantity=quantity('50'), amount=money('600'), base_generation=2)
    result = post(strategy_browser, '/api/v1/investments/preview/', selling)
    assert result.status_code == 200, result.content
    assert result.json()['data']['candidate']['changes'][0]['total_cost']['value'] == '500'
    assert result.json()['data']['change_summary']['cash_settlement']['realized_pl'] == '100'


def test_bond_trade_preview_records_actual_settlement_lot_and_total(strategy_owner, strategy_browser):
    baseline(strategy_owner)
    request = trade(module='bond', instrument_code='250420', bucket=None,
        quantity={'value': '50', 'unit': 'bond_units', 'scale': 6}, amount=money('5107.12'))
    result = post(strategy_browser, '/api/v1/investments/preview/', request)
    assert result.status_code == 200, result.content
    change = result.json()['data']['candidate']['changes'][0]
    assert change['quantity']['face_amount']['value'] == '5000'
    assert change['total_cost']['value'] == '5107.12'
    assert change['purchase_lots'] == [dict(settlement_date='2026-11-03', face_amount=money('5000'), total_cost=money('5107.12'))]


def test_future_actual_settlement_is_rejected_in_both_preview_routes(strategy_owner, strategy_browser):
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from pam.core.values import utc_now

    baseline(strategy_owner)
    future = (utc_now().astimezone(ZoneInfo('Asia/Shanghai')).date() + timedelta(days=1)).isoformat()
    ordinary = purchase() | {'as_of': future, 'period': future[:7]}
    results = [preview(strategy_browser, ordinary),
               post(strategy_browser, '/api/v1/investments/preview/', trade(as_of=future))]
    assert [response.json().get('code') for response in results] == ['SETTLEMENT_DATE_IN_FUTURE'] * 2


def test_generic_bond_settlement_preview_requires_dates_from_the_trade(strategy_owner, strategy_browser):
    baseline(strategy_owner)
    request = trade(module='bond', instrument_code='250420', bucket=None,
        quantity={'value': '50', 'unit': 'bond_units', 'scale': 6}, amount=money('5107.12'))
    built = post(strategy_browser, '/api/v1/investments/preview/', request).json()['data']['candidate']
    built['changes'][0]['purchase_lots'][0]['settlement_date'] = '2026-11-02'
    response = preview(strategy_browser, built)
    assert response.json().get('code') == 'SETTLEMENT_BOND_LOTS_MISMATCH'


def test_trade_preview_is_owner_csrf_and_generation_guarded(strategy_owner, strategy_browser):
    from django.test import Client
    from pam.accounts.models import InvestmentSettlement
    assert Client().get('/api/v1/investments/preview/').status_code in (403, 405)
    assert strategy_browser.post('/api/v1/investments/preview/', trade(), content_type='application/json').status_code == 403
    baseline(strategy_owner)
    result = post(strategy_browser, '/api/v1/investments/preview/', trade(base_generation=0))
    assert result.status_code == 409 and result.json()['code'] == 'STALE_GENERATION'
    assert result.json()['details'] == {'field': 'base_generation', 'submitted_generation': 0, 'current_generation': 1}
    invalid = post(strategy_browser, '/api/v1/investments/preview/', trade(
        module='bond', instrument_code='250420', bucket=None,
        quantity={'value': '50.00001', 'unit': 'bond_units', 'scale': 6}))
    assert invalid.status_code == 400 and invalid.json()['code'] == 'BOND_FACE_MINOR_PRECISION'
    assert invalid.json()['details'] == {'field': 'quantity', 'allowed_scale': 4}
    assert InvestmentSettlement.objects.count() == 0


def test_receipt_lookup_proves_unknown_commit_without_repeating_trade(strategy_owner, strategy_browser):
    from pam.core.transactions import read_generation
    baseline(strategy_owner)
    accepted, binding = accept(strategy_browser, purchase(), key='lookup-buy')
    before = read_generation()
    response = strategy_browser.get('/api/v1/investments/settlements/?preview_id=' + binding['preview_id'])
    assert response.status_code == 200, response.content
    body = response.json()['data']
    assert body['lookup'] == 'FOUND'
    assert body['records'][0]['preview_id'] == binding['preview_id']
    assert body['records'][0]['amount'] == '1000'
    assert body['records'][0]['realized_pl'] == '0'
    assert read_generation() == before


def test_pending_dca_funds_a_holding_revision_once(normal_dca_evidence, strategy_owner, strategy_browser):
    from pam.accounts.cashflow import project_cashflow, snapshot_cashflow
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import read_generation

    baseline(strategy_owner)
    initial = candidate(code='017641')
    initial.update(period='2026-11', as_of='2026-11-03', funding_source={'kind': 'HISTORICAL'})
    initial['dca_changes'][0]['purchase_terms'] = {'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0'}
    accepted, _ = accept(strategy_browser, initial, key='reserve-holding')
    plan = accepted['dca_plans'][0]['plan_id']
    for kind in ('SIMULATION_PLAN', 'SIMULATED_INVESTMENT'):
        result = post(strategy_browser, '/api/v1/cash/events/', command(kind, None, key=kind,
            generation=read_generation(), plan_id=plan))
        assert result.status_code == 201, result.content
    simulation = result.json()['data']['id']
    revised, bases = revise(accepted, cost='1050.50', units='20')
    revised.update(period='2026-11', as_of='2026-11-03',
        funding_source={'kind': 'PENDING_INVESTMENT', 'simulation_id': simulation})
    prepared = preview(strategy_browser, revised, bases).json()['data']
    result = post(strategy_browser, '/api/v1/cash/events/', command('INCOME', '1',
        generation=read_generation(), key='changed-preview-basis'))
    assert result.status_code == 201, result.content
    stale = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(prepared), 'stale-reserve')
    assert stale.status_code == 409 and stale.json()['code'] == 'STALE_GENERATION'
    completed, binding = accept(strategy_browser, revised, bases, key='consume-reserve')
    event = CashflowEvent.objects.get(kind='RECONCILE_INVESTMENT')
    assert str(event.simulation_id) == simulation and str(event.actual_revision_id) == completed['holdings'][0]['revision_id']
    projection = project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 3))
    from decimal import Decimal
    assert projection['balance'] == Decimal('9950.75') and projection['pending_investment'] == 0
    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'consume-reserve')
    assert replay.status_code == 200 and CashflowEvent.objects.filter(kind='RECONCILE_INVESTMENT').count() == 1
    duplicate, latest = revise(completed, cost='1100.75', units='21')
    latest[completed['holdings'][0]['holding_id']]['dca_revision'] = accepted['dca_plans'][0]['revision_id']
    duplicate.update(period='2026-11', as_of='2026-11-03', funding_source=revised['funding_source'])
    assert preview(strategy_browser, duplicate, latest).json()['code'] == 'INVALID_CASHFLOW_RECONCILIATION'


def test_confirmed_dca_reserve_is_absorbed_once_and_cannot_be_reversed(dca_book, tmp_path):
    from datetime import datetime, timedelta, timezone
    from pam.accounts.dca_deduction import refresh_deductions, reverse_deduction
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import DCADeductionRecord, DCAPlan, FundCalculationCheck
    from tests.accounts.test_dca_deduction import AT, BIND, DAY, _capture_nav, bind

    browser, owner, plan_id, _ = dca_book
    bind(dca_book)
    refresh_deductions(owner.pk, at=AT)
    assert post(browser, BIND, {'plan_id': plan_id, 'cash_position_id': None}).status_code == 200
    original = DCADeductionRecord.objects.get(plan_id=plan_id, deduction_date=DAY)
    due = DAY + timedelta(days=7)
    at = datetime.combine(due + timedelta(days=1), AT.time(), timezone.utc)
    nav = _capture_nav(tmp_path, due, at)
    refresh_deductions(owner.pk, at=max(at, nav.created_at))
    original.refresh_from_db()
    assert original.status == 'CONFIRMED'

    plan = DCAPlan.objects.get(pk=plan_id)
    prior = plan.holding.revisions.get()
    previous = {'module': 'equity', 'holdings': [{'holding_id': str(plan.holding_id), 'revision_id': str(prior.pk)}],
        'dca_plans': [{'revision_id': str(plan.revisions.get().pk)}]}
    value, bases = revise(previous, cost='50.25', units='25')
    value.update(as_of=due.isoformat(), period=due.isoformat()[:7],
        funding_source={'kind': 'DCA_RESERVE', 'deduction_id': str(original.pk)})
    result, _ = accept(browser, value, bases, key='absorb-confirmed-deduction')
    proof = FundCalculationCheck.objects.get(holding_revision_id=result['holdings'][0]['revision_id'])
    assert proof.payload['funding_source'] == value['funding_source']
    with pytest.raises(ConfirmationError, match='DCA_RESERVE_ALREADY_CONSUMED'):
        reverse_deduction(owner.pk, original.pk)


def test_post_baseline_backfill_requires_an_exact_unused_account_calibration(strategy_owner, strategy_browser):
    from pam.accounts.models import CashflowEvent, CashPositionRevision
    from pam.core.transactions import read_generation
    from tests.cash_fixtures import candidate as cash_candidate

    baseline(strategy_owner)
    account, _ = accept(strategy_browser, cash_candidate(amount='10000'), key='cash-for-backfill')
    cash = account['cash_positions'][0]
    day = '2026-11-04'
    value = candidate(dca=False)
    value.update(period='2026-11', as_of=day, funding_source={'kind': 'HISTORICAL'})
    assert preview(strategy_browser, value).json()['code'] == 'HISTORICAL_FUNDING_REQUIRES_CASH_ANCHOR'
    calibration = post(strategy_browser, '/api/v1/cash/calibration/', dict(as_of_date=day,
        salary_in_balance=False, accounts=[dict(position_id=cash['position_id'], revision_id=cash['revision_id'],
            amount=money('8999.75'))], base_generation=read_generation(), idempotency_key='calibrate-historical-funding'))
    assert calibration.status_code == 201, calibration.content
    anchor = CashflowEvent.objects.get(kind='BALANCE_CHECK')
    value['funding_source']['anchor_id'] = str(anchor.pk)
    result, binding = accept(strategy_browser, value, key='historical-anchor')
    assert binding['funding_source']['cash_after_minor'] == 899975
    assert result['holdings'][0]['total_cost'] == money()
    assert CashPositionRevision.objects.filter(position_id=cash['position_id']).count() == 2
    other = candidate(dca=False, code='SYNTH-OTHER')
    other.update(period='2026-11', as_of=day, funding_source=value['funding_source'])
    assert preview(strategy_browser, other).json()['code'] == 'STALE_CASHFLOW_ANCHOR'
