import pytest
from tests.account_fixtures import accept, preview
from tests.bond_fixtures import candidate, revise, direct
from tests.unit.test_bond_purchase_lots import lot


def test_formal_confirmation_revision_carry_and_capture_preserve_lots(strategy_browser):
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
def test_known_lots_cannot_be_discarded_on_balance_change(strategy_browser, supplied):
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot()]
    first, _ = accept(strategy_browser, value)
    change, bases = revise(first, quantity=direct('1500'))
    if supplied:
        change['changes'][0]['purchase_lots'] = None
    assert preview(strategy_browser, change, bases).status_code == 400


def test_top_up_keeps_unknown_old_date_and_adds_real_new_settlement(strategy_browser):
    first, _ = accept(strategy_browser, candidate())
    from pam.accounts.models import BondHoldingRevision
    from pam.calculation.inputs import row_data
    assert 'purchase_lots' not in row_data(BondHoldingRevision.objects.get())
    change, bases = revise(first, quantity=direct('1500'), cost='1250.25')
    lots = [lot(None), lot('2026-10-01', '250', '250')]
    change['changes'][0]['purchase_lots'] = lots
    second, _ = accept(strategy_browser, change, bases, key='top-up')
    assert second['holdings'][0]['purchase_lots'] == lots


def test_future_settlement_rejected_at_preview(strategy_browser):
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot('2026-10-01')]
    assert preview(strategy_browser, value).status_code == 400
