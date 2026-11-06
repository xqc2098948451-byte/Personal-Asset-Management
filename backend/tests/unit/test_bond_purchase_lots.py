from copy import deepcopy
import pytest
from tests.account_fixtures import money
from tests.bond_fixtures import candidate
from pam.accounts.errors import ConfirmationError


def lot(day='2026-09-01', face='1250', cost='1000.25'):
    return dict(settlement_date=day, face_amount=money(face), total_cost=money(cost))


def test_normalization_keeps_exact_lots_and_canonicalizes_amounts():
    from pam.accounts.bonds import normalize_change
    change = candidate()['changes'][0]
    change['purchase_lots'] = [lot(cost='1000.250')]
    normalized = normalize_change(change)
    assert normalized['purchase_lots'] == [lot()]


@pytest.mark.parametrize('lots', [[], [lot()] * 129, [lot(face='1249')], [lot(cost='1000')],
    [lot(day='2026-9-1')], [lot(face='-1')], [lot(cost='0.001')], [lot(cost=1.5)],
    [dict(lot(), price='100')], 'invalid'])
def test_invalid_lots_rejected(lots):
    from pam.accounts.bonds import normalize_change
    change = candidate()['changes'][0]
    change['purchase_lots'] = deepcopy(lots)
    with pytest.raises(ConfirmationError):
        normalize_change(change)


def test_unknown_date_allowed_and_null_omitted_like_legacy():
    from pam.accounts.bonds import normalize_change
    change = candidate()['changes'][0]
    assert 'purchase_lots' not in normalize_change(dict(change, purchase_lots=None))
    assert normalize_change(dict(change, purchase_lots=[lot(None)]))['purchase_lots'] == [lot(None)]
