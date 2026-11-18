from copy import deepcopy
from datetime import date

import pytest
from django.core.exceptions import ValidationError

from tests.account_fixtures import accept, candidate, commit_body, money, post, preview, quantity, revise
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


def test_regular_manual_correction_does_not_silently_move_cash(strategy_owner, strategy_browser):
    from pam.accounts.cashflow import project_cashflow, snapshot_cashflow
    baseline(strategy_owner)
    value = purchase()
    del value['cash_settlement']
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
    assert result.status_code == 409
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
