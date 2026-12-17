"""A1. Literal hand calculations, isolated synthetic ledger and frozen calendar inputs."""
from datetime import date, datetime, timezone
from decimal import Decimal
import json
from types import SimpleNamespace

import pytest

from pam.accounts import cashflow_settlement, dated_fund_checks, dca_confirmation, dca_deduction
from pam.accounts import fund_reconciliation
from pam.accounts.statements import (
    BridgeResult, Dividend, Transaction, compute_period_share_bridge, deduplicate_dividends_and_txs,
    pair_custody_transfers, verify_wealth_bridge_identity,
)
from pam.calculation import liabilities
from pam.history import period_review
from pam.market.eid_product_summaries import document_url
from tests.account_fixtures import accept, candidate, commit_body, money, post, quantity
from tests.database.test_cashflow_book import command

D = Decimal
CN = ('021707', 'china_low_vol_dividend')
QDII = ('016452', 'nasdaq100')
APPLICATION = '2026-12-01'


@pytest.fixture
def calendars(monkeypatch):
    # Use the repository's offline exchange calendars, independent of live collection.
    monkeypatch.setattr('pam.market.calendar_runtime.enabled', lambda: False)
    monkeypatch.setattr('pam.jobs.calendar_collection_policy.applies_on', lambda day: False)


def forecast(applications, navs, fee, *, start='2026-11-30', end='2026-12-02', fund=CN):
    return fund_reconciliation.forecast(
        module='equity', code=fund[0], bucket=fund[1], start=date.fromisoformat(start),
        end=date.fromisoformat(end), units=D('0'), cost=D('0'), applications=applications,
        navs=navs, fee=fee, valuation_date=date.fromisoformat(end))


def purchase_terms(bank):
    if not bank:
        return dict(schema_version=1, channel='MANAGER_OWN_DIRECT', fee_amount='0')
    # Synthetic historical terms only. No source download or claim about actual rates.
    summary = dict(version='EID_PRODUCT_SUMMARY_V1', code=CN[0], currency='CNY', customer='ORDINARY',
                   source_url=document_url('1'), body_sha256='a' * 64, publication_date='2026-11-01',
                   verified_on='2026-11-02', captured_at='2026-11-02T00:00:00Z',
                   subscription=[dict(lower='0', upper=None, kind='FIXED', value='0.07')])
    return dict(schema_version=1, channel='OTHER', channel_name='模拟银行', discount='10',
                official_summary=summary)


@pytest.mark.parametrize(('bank', 'fee', 'net_minor', 'units_micro', 'shares', 'value', 'profit'), [
    (False, '0', 1000, 5_000_000, '5.00', '10.00', '0.00'),
    # 9.93 / 2 = 4.965 -> 4.97 shares. At NAV 2, rounding recovers one cent.
    (True, '0.07', 993, 4_970_000, '4.97', '9.94', '-0.06'),
])
def test_deduction_and_forecast_match_hand_rounding(
        calendars, monkeypatch, bank, fee, net_minor, units_micro, shares, value, profit):
    plan = SimpleNamespace(module='equity', fund=SimpleNamespace(fund_code=CN[0]),
                           holding_id=1, holding=SimpleNamespace(bucket=CN[1]))
    row = SimpleNamespace(plan=plan, deduction_date=date.fromisoformat(APPLICATION),
                          plan_revision=SimpleNamespace(purchase_terms=purchase_terms(bank)),
                          amount_minor=1000, status='PENDING_NAV', save=lambda **kwargs: None)
    at = datetime(2026, 12, 2, 8, tzinfo=timezone.utc)
    observations = {}
    monkeypatch.setattr(dca_deduction, '_exact_nav', lambda code, day, at: observations.get((code, day)))
    assert not dca_deduction._settle(row, at.date(), at)
    assert row.status == 'PENDING_NAV'
    observations[CN[0], date(2026, 12, 1)] = SimpleNamespace(pk=1, payload={'unit_nav': '2'})
    assert dca_deduction._settle(row, at.date(), at)
    assert (row.status, row.confirmation_nav_date) == ('CONFIRMED', date(2026, 12, 1))
    assert (row.net_amount_minor, row.fee_minor, row.confirmed_units_micro) == (
        net_minor, 7 if bank else 0, units_micro)

    result = forecast([dict(date=APPLICATION, amount='10.00')],
                      {APPLICATION: {'value': '2'}, '2026-12-02': {'value': '2'}},
                      dict(kind='FIXED', value=fee) if bank else dict(kind='NONE'))
    expected = result['expected']
    assert result['reasons'] == []
    assert (expected['units'], expected['total_cost'], expected['market_value'],
            expected['unrealized_pl']) == (shares, '10.00', value, profit)


def test_same_day_orders_round_separately_before_summing(calendars):
    # Two 4.965 fills yield 9.94 shares. Aggregating the net amounts would give 9.93.
    result = forecast([dict(date=APPLICATION, amount='10')] * 2,
                      {APPLICATION: {'value': '2'}, '2026-12-02': {'value': '3'}},
                      dict(kind='FIXED', value='0.07'))
    assert [r['predicted_units'] for r in result['applications']] == ['4.97', '4.97']
    assert result['expected'] == dict(units='9.94', total_cost='20.00', market_value='29.82',
                                      unrealized_pl='9.82', unrealized_return='0.49100000')


def test_rate_fee_and_reported_cost_reconcile_independently(calendars):
    # 101 / 1.01 = 100 net, 50 units at 2. Closing NAV 1.90 gives 95 and a loss of 6.
    result = forecast([dict(date=APPLICATION, amount='101')],
                      {APPLICATION: {'value': '2'}, '2026-12-02': {'value': '1.90'}},
                      dict(kind='RATE', value='0.01'))
    assert result['expected'] == dict(units='50.00', total_cost='101.00', market_value='95.00',
                                      unrealized_pl='-6.00', unrealized_return='-0.05940594')
    report = dict(market_value=money('95'), unrealized_pl=money('-6'), nav_date='2026-12-02')
    _, cost = fund_reconciliation.normalize_report_and_cost(report)
    assert D(cost['value']) == D('101')
    diff = fund_reconciliation.compare(result, dict(units='49.99', total_cost=cost['value']))
    assert diff['units']['status'] == 'DIFFERENCE' and diff['units']['difference'] == '-0.01'
    assert diff['total_cost']['status'] == 'MATCH'


def test_missing_valuation_nav_keeps_confirmed_shares_and_cost(calendars):
    result = forecast([dict(date=APPLICATION, amount='10')], {APPLICATION: {'value': '2'}}, dict(kind='NONE'))
    assert result['reasons'] == ['VALUATION_DATE_OR_NAV_MISSING']
    assert result['expected'] == dict(units='5.00', total_cost='10.00', market_value=None,
                                      unrealized_pl=None, unrealized_return=None)


@pytest.mark.parametrize(('fee', 'navs', 'reason'), [
    (None, {APPLICATION: {'value': '2'}}, 'FEE_UNCONFIRMED'),
    (dict(kind='NONE'), {'2026-12-02': {'value': '2'}}, 'APPLICATION_NAV_MISSING'),
])
def test_unknown_inputs_do_not_manufacture_shares_or_pl(calendars, fee, navs, reason):
    result = forecast([dict(date=APPLICATION, amount='10')], navs, fee)
    assert result['reasons'] == [reason]
    assert result['expected']['total_cost'] == '10.00'
    assert result['expected']['units'] is result['expected']['unrealized_pl'] is None
    assert fund_reconciliation.compare(result, {'units': '5'})['units']['status'] == 'NOT_EVALUATED'


@pytest.mark.parametrize(('fund', 'day', 'confirmed'), [
    (CN, '2026-11-25', '2026-11-26'), (QDII, '2026-11-25', '2026-11-30'),
    (CN, '2026-09-30', '2026-10-08'), (QDII, '2026-09-30', '2026-10-09'),
])
def test_confirmation_skips_only_applicable_market_closures(calendars, fund, day, confirmed):
    schedule = dca_confirmation.expected_confirmation('equity', *fund, date.fromisoformat(day))
    assert schedule['expected_confirmation_date'] == confirmed


def test_cross_month_carry_includes_application_once_at_original_nav(calendars):
    def window(start, end):
        return forecast([dict(date='2026-09-30', amount='10')],
                        {'2026-09-30': {'value': '2'}, '2026-10-09': {'value': '3'}},
                        dict(kind='NONE'), start=start, end=end, fund=QDII)
    pending = window('2026-09-29', '2026-09-30')
    assert pending['applications'][0]['predicted_units'] is None
    assert pending['expected']['total_cost'] == '0.00'
    settled = window('2026-09-30', '2026-10-09')
    assert settled['expected']['units'] == '5.00'
    assert settled['expected']['market_value'] == '15.00'
    assert window('2026-10-09', '2026-10-12')['applications'] == []


def test_repeating_confirmed_dca_refresh_never_debits_again(strategy_browser, strategy_owner, tmp_path):
    from pam.accounts.models import DCADeductionRecord
    from pam.core.transactions import read_generation
    from tests.accounts.test_dca_deduction import _capture_nav
    from tests.cash_fixtures import candidate as cash_candidate

    plan = candidate(code=CN[0], bucket=CN[1])
    plan['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    plan['dca_changes'][0].update(amount=money('10'), purchase_terms=purchase_terms(False))
    fund, _ = accept(strategy_browser, plan)
    cash, _ = accept(strategy_browser, cash_candidate(amount='100'), key='a1-cash')
    at = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)
    dca_deduction.change_binding(strategy_owner.pk, fund['dca_plans'][0]['plan_id'],
                                 cash['cash_positions'][0]['position_id'], at=at)
    assert dca_deduction.refresh_deductions(strategy_owner.pk, at=at)
    assert DCADeductionRecord.objects.get().status == 'PENDING_NAV'
    confirmed = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
    nav = _capture_nav(tmp_path, at.date(), confirmed)
    instant = max(confirmed, nav.created_at)
    assert dca_deduction.refresh_deductions(strategy_owner.pk, at=instant)
    generation = read_generation()
    assert not dca_deduction.refresh_deductions(strategy_owner.pk, at=instant)
    assert read_generation() == generation
    row = DCADeductionRecord.objects.get()
    assert (row.status, row.amount_minor, row.confirmed_units_micro) == ('CONFIRMED', 1000, 5_000_000)


def test_cash_to_fund_replay_and_dated_baseline(strategy_browser, strategy_owner):
    from pam.accounts.cashflow import project_cashflow, record_cashflow, snapshot_cashflow
    from pam.accounts.models import HoldingRevision, InvestmentSettlement
    from pam.core.transactions import read_generation

    record_cashflow(owner=strategy_owner, value=command(amount='12000'))
    buy = candidate(dca=False, code='SYNTH-A1')
    buy.update(period='2026-11', as_of='2026-11-03', cash_settlement=dict(kind='BUY', amount=money('10000')))
    buy['changes'][0].update(units=quantity('5000'), total_cost=money('10000'))
    saved, binding = accept(strategy_browser, buy, key='a1-buy')
    generation = read_generation()
    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'a1-buy')
    assert replay.status_code == 200 and replay.json()['data']['id'] == saved['id']
    assert read_generation() == generation and InvestmentSettlement.objects.count() == 1
    latest = HoldingRevision.objects.get(pk=saved['holdings'][0]['revision_id'])
    basis = dated_fund_checks.basis_for(latest.holding, latest, date(2026, 11, 4), None)
    assert basis['baseline_revision_id'] == str(latest.pk)
    expected = basis['prediction']['expected']
    assert (D(expected['units']), expected['total_cost']) == (D('5000'), '10000.00')
    cash = project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 4))['balance']
    assert cash == 2000
    # Synthetic unchanged NAV 2. No external contribution and no P&L.
    closing = cash + D(expected['units']) * D(2)
    assert closing == 12000
    assert verify_wealth_bridge_identity(12000, closing, 0, 0, 0, 0, 0).delta == 0


def test_principal_reduces_debt_only_interest_reduces_wealth(strategy_browser, strategy_owner):
    from pam.accounts.cashflow import project_cashflow, record_cashflow, snapshot_cashflow
    from pam.accounts.models import CashflowEvent, FinancialStateRevision
    from pam.core.transactions import read_generation
    from tests.unit.test_liabilities import debt, state

    record_cashflow(owner=strategy_owner, value=command(amount='5000'))
    loan = debt(count=1, principal_minor=100_000, payment_minor=105_000)
    response = post(strategy_browser, '/api/v1/finance/state/', dict(
        base_revision=None, base_generation=read_generation(), payload=state(liabilities=[loan])), 'a1-state')
    assert response.status_code == 200, response.content
    before = FinancialStateRevision.objects.latest('published_generation')
    opening = liabilities.net_asset_amount(500_000, before.payload)
    assert opening == 400_000
    payment = dict(base_generation=read_generation(), base_revision=str(before.pk), as_of_date='2026-11-15',
                   amount=money('1050'), debt_id='loan-1', installment_index=1, principal_minor=100_000)
    receipt = cashflow_settlement.record_payment(strategy_owner, 'debt', payment, 'a1-repay')
    assert cashflow_settlement.record_payment(strategy_owner, 'debt', payment, 'a1-repay') == receipt
    assert CashflowEvent.objects.get(kind='EXPENSE').amount_minor == 105_000
    cash = project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 15))['balance']
    assert cash == 3950
    after = FinancialStateRevision.objects.latest('published_generation')
    assert liabilities.outstanding_principal(after.payload) == 0
    closing = liabilities.net_asset_amount(int(cash * 100), after.payload)
    assert closing == 395_000 and closing - opening == -5_000
    result = verify_wealth_bridge_identity(opening, closing, 0, 100_000, 5_000, 0, -100_000)
    assert (result.expected_closing, result.status) == (395_000, 'BALANCED')
    assert verify_wealth_bridge_identity(opening, closing, 0, 100_000, 5_000, 0, 0).delta == 100_000


def test_review_classifies_unexplained_cash_as_residual(monkeypatch):
    def publication(day, cash):
        return dict(valuation_date=day, metrics=[dict(metric_key='cashflow.balance',
                                                       state='EVALUATED', value=cash)])

    prior = SimpleNamespace(payload=json.dumps(dict(publication=publication('2026-10-31', '5000.00'))),
                            payload_hash='b' * 64)
    # Stand in only for the immutable snapshot store and manifest lookup.
    monkeypatch.setattr(period_review, 'validate_snapshot_integrity', lambda prior, owner_id: None)
    events = [dict(kind='BASELINE', as_of_date='2026-10-31', amount_minor=500_000),
              dict(kind='EXPENSE', as_of_date='2026-11-05', amount_minor=105_000)]
    monkeypatch.setattr(period_review, 'frozen_inputs', lambda owner, pub: {'cashflow': {'events': events}})
    payload = dict(period='2026-11', publication=publication('2026-11-30', '4250.00'))
    review = period_review.period_review(None, payload, 1, prior=prior)
    assert review['cash_movements'] == {'EXPENSE': '-1050.00'}
    assert review['unexplained_cash_change'] == '300.00'


def test_statement_share_bridge_across_agencies_and_dividend_tables():
    common = dict(normalized_fund_key='FUND_TEST_A', sales_agency='AGENCY_A',
                  confirmation_date=APPLICATION, confirm_status='CONFIRMED')

    def trade(kind, shares, amount, basis, **changes):
        return Transaction(**(common | changes), tx_type=kind, confirmed_shares=shares,
                           amount=amount, amount_basis=basis, fee='0', external_cashflow_effect=True)

    rows = [
        trade('PURCHASE', '10', '20', 'GROSS'),
        trade('DCA_PURCHASE', '5', '10', 'GROSS'),
        trade('REDEMPTION', '8', '16', 'NET'),
        trade('CUSTODY_TRANSFER_OUT', '20', '0', 'ZERO_AMOUNT'),
        trade('CUSTODY_TRANSFER_IN', '20.00', '0', 'ZERO_AMOUNT',
              sales_agency='AGENCY_B', confirmation_date='2026-12-04'),
        trade('CUSTODY_TRANSFER_IN', '3', '0', 'ZERO_AMOUNT', sales_agency='AGENCY_B'),
        trade('CUSTODY_TRANSFER_OUT', '1', '0', 'ZERO_AMOUNT'),
        trade('DIVIDEND_REINVEST', '2', '4', 'NET'),
        trade('PURCHASE', '100', '200', 'GROSS', confirm_status='PENDING'),
        trade('REDEMPTION', '50', '100', 'NET', confirm_status='FAILED'),
    ]
    dividends = [
        Dividend(**common, mode='REINVEST', confirmed_shares='2.00', amount='4'),
        Dividend(**common, mode='REINVEST', confirmed_shares='0.5', amount='1'),
        Dividend(**common, mode='CASH', confirmed_shares='0', amount='6'),
    ]
    paired = pair_custody_transfers(rows)
    assert [r.pair_id for r in paired[3:7]] == [4, 4, None, None]
    assert [r.pairing_status for r in paired[5:7]] == ['PENDING_PAIRING'] * 2
    assert not any(r.external_cashflow_effect for r in paired[3:8])
    assert deduplicate_dividends_and_txs(paired, dividends) == (paired, tuple(dividends[1:]))
    # 100 + 10 + 5 - 8 - 20 + 20 + 3 - 1 + 2 + 0.5 = 111.5
    assert compute_period_share_bridge('100', paired, dividends, '111.50') == (
        BridgeResult(D('111.5'), D(0), 'BALANCED'))
    assert compute_period_share_bridge('100', paired, dividends, '111.49') == (
        BridgeResult(D('111.5'), D('-0.01'), 'MISMATCH'))


@pytest.mark.parametrize(('inflow', 'principal', 'interest', 'profit', 'debt_change', 'closing',
                          'expected', 'delta', 'status'), [
    (1000, 0, 0, 0, 1000, 5000, 5000, 0, 'BALANCED'),  # borrowing
    (0, 1000, 50, 0, -1000, 4950, 4950, 0, 'BALANCED'),
    (-200, 0, 0, -25, 0, 4775, 4775, 0, 'BALANCED'),
    (100, 1000, 50, 25, -1000, 5375, 5075, 300, 'MISMATCH'),
    (100, 1000, 50, 25, -1000, 4775, 5075, -300, 'MISMATCH'),
])
def test_wealth_bridge_keeps_unexplained_changes_separate(
        inflow, principal, interest, profit, debt_change, closing, expected, delta, status):
    result = verify_wealth_bridge_identity(5000, closing, inflow, principal, interest, profit, debt_change)
    assert result == BridgeResult(D(expected), D(delta), status)
