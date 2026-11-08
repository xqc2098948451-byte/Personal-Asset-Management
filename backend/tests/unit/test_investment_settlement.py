"""Independent fixed-point examples for cash/cost settlement, no market data."""
import pytest


def effect(old, new, kind, amount):
    from pam.accounts.investment_settlement import settlement_effect
    return settlement_effect(old, new, kind, amount)


def fact(quantity, cost):
    return {'quantity': quantity, 'cost': cost}


def test_partial_sale_removes_proportional_cost_and_uses_actual_receipt():
    result = effect(fact(500000, 510712), fact(400000, 408570), 'SELL', 103000)
    assert result == {'kind': 'SELL', 'amount_minor': 103000, 'cash_delta_minor': 103000,
                      'quantity_delta': -100000, 'removed_cost_minor': 102142,
                      'realized_pl_minor': 858, 'interest_minor': 0}


def test_buy_total_paid_is_authoritative_and_not_charged_again():
    result = effect(fact(100, 10001), fact(200, 20124), 'BUY', 10123)
    assert result['cash_delta_minor'] == -10123
    assert result['removed_cost_minor'] == 0 and result['realized_pl_minor'] == 0


def test_full_exit_removes_all_cost_and_principal_is_not_income():
    result = effect(fact(500000, 510712), fact(0, 0), 'REDEMPTION', 500000)
    assert result['removed_cost_minor'] == 510712
    assert result['realized_pl_minor'] == -10712
    assert result['interest_minor'] == 0


def test_coupon_is_income_without_fabricating_new_units_or_cost():
    result = effect(fact(500000, 510712), fact(500000, 510712), 'COUPON', 8900)
    assert result['interest_minor'] == 8900
    assert result['realized_pl_minor'] == 0
    assert result['quantity_delta'] == 0


@pytest.mark.parametrize('old,new,kind,amount', [
    (fact(100, 100), fact(101, 101), 'SELL', 100),
    (fact(100, 100), fact(50, 100), 'SELL', 100),
    (fact(100, 100), fact(200, 199), 'BUY', 100),
    (fact(100, 100), fact(101, 100), 'COUPON', 100),
    (fact(100, 100), fact(50, 50), 'SALE', 100),
    (fact(100, 100), fact(50, 50), 'SELL', 0),
    (fact(100, 100), fact(-1, 0), 'SELL', 100),
    (fact(100, 100), fact(50, 50), 'SELL', 1.0),
])
def test_invalid_settlement_rejected(old, new, kind, amount):
    from pam.accounts.errors import ConfirmationError
    with pytest.raises(ConfirmationError):
        effect(old, new, kind, amount)


def test_first_purchase_can_start_with_no_previous_holding():
    assert effect(None, fact(1000000, 20000), 'BUY', 20000)['quantity_delta'] == 1000000


def test_proportional_rounding_does_not_leave_cost_after_exit():
    result = effect(fact(3, 100), fact(2, 67), 'SELL', 40)
    assert result['removed_cost_minor'] == 33
    assert effect(fact(2, 67), fact(0, 0), 'SELL', 60)['removed_cost_minor'] == 67


def test_partial_bond_sale_keeps_original_lot_dates_and_exact_balances():
    from pam.accounts.investment_settlement import resize_purchase_lots
    from pam.accounts.funds import scaled, MONEY
    from tests.account_fixtures import money
    lots = [dict(settlement_date='2026-01-01', face_amount=money('1000'), total_cost=money('1010')),
            dict(settlement_date='2026-03-01', face_amount=money('4000'), total_cost=money('4097.12'))]
    result = resize_purchase_lots(lots, 500000, 400000, 408570)
    assert [item['settlement_date'] for item in result] == ['2026-01-01', '2026-03-01']
    assert sum(scaled(item['face_amount'], MONEY) for item in result) == 400000
    assert sum(scaled(item['total_cost'], MONEY) for item in result) == 408570
    assert result[0]['face_amount']['value'] == '800'


def test_full_bond_sale_preserves_zero_lot_lineage():
    from pam.accounts.investment_settlement import resize_purchase_lots
    from tests.account_fixtures import money
    result = resize_purchase_lots([dict(settlement_date=None, face_amount=money('100'), total_cost=money('102'))], 10000, 0, 0)
    assert result == [dict(settlement_date=None, face_amount=money('0'), total_cost=money('0'))]


def test_receipt_cannot_overflow_cash_minor_bound(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from pam.accounts.investment_settlement import validate_settlement
    from pam.accounts.errors import ConfirmationError
    from pam.core.values import INT64_MAX
    from tests.account_fixtures import money
    import pam.accounts.cashflow as book
    row = dict(id=str(uuid4()), kind='BASELINE', as_of_date='2026-11-03', amount_minor=INT64_MAX,
        label=None, simulation_id=None, actual_revision_id=None, plan_id=None, plan_revision_id=None, generation=1)
    monkeypatch.setattr(book, 'snapshot_cashflow', lambda *args: {'schema_version': 'cashflow-v1', 'events': [row]})
    candidate = dict(module='bond', as_of='2026-11-03', cash_settlement=dict(kind='COUPON', amount=money('1')))
    holding = dict(quantity=dict(face_amount=money('100')), total_cost=money('100'))
    with pytest.raises(ConfirmationError, match='SETTLEMENT_CASH_RANGE'):
        validate_settlement(candidate, {'holdings': [dict(operation='REVISE', old=holding, new=holding)]}, SimpleNamespace(pk=1), check_cash=True)


def test_model_rejects_float_before_django_coercion():
    from django.core.exceptions import ValidationError
    from pam.accounts.models import InvestmentSettlement
    with pytest.raises(ValidationError, match='Exact investment settlement integers required'):
        InvestmentSettlement(amount_minor=1.5).save()
