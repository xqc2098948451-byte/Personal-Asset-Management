import pytest
from tests.account_fixtures import accept, preview
from tests.bond_fixtures import candidate as bond_candidate, revise, direct
from tests.database.test_cashflow_book import command
from tests.unit.test_bond_purchase_lots import lot


@pytest.fixture
def historical_funding(strategy_owner):
    from pam.accounts.cashflow import record_cashflow

    record_cashflow(owner=strategy_owner, value=command())


def candidate():
    return {**bond_candidate(), 'funding_source': {'kind': 'HISTORICAL'}}


def test_manual_confirmation_binds_each_holding_to_its_bank(strategy_browser, historical_funding):
    from pam.accounts.models import BondHolding

    default, _ = accept(strategy_browser, candidate())
    assert default['holdings'][0]['bank_code'] == 'ABC'

    value = candidate()
    value['changes'][0]['bank_code'] = 'BOCOM'
    created, binding = accept(strategy_browser, value, key='create-bocom')
    holding = created['holdings'][0]
    assert binding['change_summary']['holdings'][0]['new']['bank_code'] == 'BOCOM'
    assert holding['bank_code'] == BondHolding.objects.get(pk=holding['holding_id']).bank_code == 'BOCOM'

    duplicate = candidate()
    duplicate['changes'][0]['bank_code'] = 'BOCOM'
    assert preview(strategy_browser, duplicate).status_code == 409

    change, bases = revise(created)
    change['changes'][0]['bank_code'] = 'CMB'
    assert preview(strategy_browser, change, bases).status_code == 409
    change['changes'][0]['bank_code'] = 'BOCOM'
    revised, _ = accept(strategy_browser, change, bases, key='revise-bocom')
    assert revised['holdings'][0]['bank_code'] == 'BOCOM'

    change, bases = revise(revised, as_of='2026-10-02')
    legacy, _ = accept(strategy_browser, change, bases, key='revise-bocom-legacy')
    assert legacy['holdings'][0]['bank_code'] == 'BOCOM'


@pytest.mark.parametrize('bank', ['ALL', 'UNKNOWN', None, []])
def test_manual_confirmation_rejects_invalid_bank(strategy_browser, bank):
    value = candidate()
    value['changes'][0]['bank_code'] = bank
    response = preview(strategy_browser, value)
    assert response.status_code == 400
    assert response.json()['code'] == 'INVALID_BOND_BANK'


def test_formal_confirmation_revision_carry_and_capture_preserve_lots(strategy_browser, historical_funding):
    from pam.accounts.models import BondHoldingRevision
    from pam.calculation.inputs import row_data
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot()]
    first, _ = accept(strategy_browser, value)
    assert first['holdings'][0]['purchase_lots'] == [lot()]
    row = BondHoldingRevision.objects.get()
    assert row.purchase_lots == row_data(row)['purchase_lots'] == [lot()]
    change, bases = revise(first)
    second, _ = accept(strategy_browser, change, bases, key='retain-lots')
    assert second['holdings'][0]['purchase_lots'] == [lot()]
    old = second['holdings'][0]
    carry = dict(schema_version=1, module='bond', period='2026-11', as_of='2026-11-01',
        changes=[], dca_changes=[], carry_forward=[dict(holding_id=old['holding_id'], confirmation_id=second['id'], include_dca=False)])
    bases = {old['holding_id']: dict(holding_revision=old['revision_id'], dca_revision=None)}
    third, _ = accept(strategy_browser, carry, bases, key='carry-lots')
    assert third['holdings'][0]['purchase_lots'] == [lot()]


@pytest.mark.parametrize('supplied', [False, True])
def test_known_lots_cannot_be_discarded_on_balance_change(strategy_browser, historical_funding, supplied):
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot()]
    first, _ = accept(strategy_browser, value)
    change, bases = revise(first, quantity=direct('1500'))
    if supplied:
        change['changes'][0]['purchase_lots'] = None
    assert preview(strategy_browser, change, bases).status_code == 400


def test_top_up_keeps_unknown_old_date_and_adds_real_new_settlement(strategy_browser, historical_funding):
    first, _ = accept(strategy_browser, candidate())
    from pam.accounts.models import BondHoldingRevision
    from pam.calculation.inputs import row_data
    assert 'purchase_lots' not in row_data(BondHoldingRevision.objects.get())
    change, bases = revise(first, quantity=direct('1500'), cost='1250.25')
    change['funding_source'] = {'kind': 'HISTORICAL'}
    lots = [lot(None), lot('2026-10-01', '250', '250')]
    change['changes'][0]['purchase_lots'] = lots
    second, _ = accept(strategy_browser, change, bases, key='top-up')
    assert second['holdings'][0]['purchase_lots'] == lots


def test_future_settlement_rejected_at_preview(strategy_browser):
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot('2026-10-01')]
    assert preview(strategy_browser, value).status_code == 400
