from decimal import Decimal
import pytest
from pam.market.fund_return_contracts import period_bounds, calculate_comparison


def test_natural_periods_have_previous_endpoint_base():
    assert period_bounds('2026Q3')==dict(kind='QUARTERLY',start='2026-07-01',end='2026-09-30',base='2026-06-30')
    assert period_bounds('2025Y')==dict(kind='ANNUAL',start='2025-01-01',end='2025-12-31',base='2024-12-31')
    assert period_bounds('2026Q1')['base']=='2025-12-31'
    for period in ['2026Q0','2026Q5','2026H1','2026YTD','2026-09-30',None]:
        with pytest.raises((ValueError,TypeError)):period_bounds(period)


def test_verified_voo_quarter_currency_conversion_and_signed_pp():
    r=calculate_comparison('1.08','2.30','6.8109','6.7351')
    assert abs(Decimal(r['benchmark_cny_return_pct'])-Decimal('1.161480861560146236'))<Decimal('1e-18')
    assert abs(Decimal(r['deviation_pp'])-Decimal('-0.081480861560146236'))<Decimal('1e-18')


def test_zero_and_negative_returns_are_real_values():
    assert calculate_comparison('0','0','7','7')==dict(benchmark_cny_return_pct='0',deviation_pp='0')
    assert calculate_comparison('-5','-10','7','7')==dict(benchmark_cny_return_pct='-10',deviation_pp='5')


@pytest.mark.parametrize('args',[(None,'1','7','7'),('NaN','1','7','7'),('1','Infinity','7','7'),
    ('1','1','0','7'),('1','1','7','-1'),('-101','1','7','7'),('1','1',7,'7')])
def test_missing_nonfinite_or_invalid_inputs_not_computed(args):
    with pytest.raises((ValueError,TypeError)):calculate_comparison(*args)
