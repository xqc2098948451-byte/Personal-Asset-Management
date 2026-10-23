"""The common dirty-price valuation primitive, independent of yield conventions."""
from decimal import Decimal
from pam.calculation.context import arithmetic, require_decimal

VERSION = 'wu010-dirty-price-v1'


def dirty_market_value(face_amount, dirty_price_per_100):
    require_decimal(face_amount)
    require_decimal(dirty_price_per_100, calculated=True)
    if face_amount < 0 or dirty_price_per_100 < 0:
        raise ValueError('Nonnegative face amount and price required.')
    with arithmetic():
        value = face_amount * dirty_price_per_100 / Decimal('100')
    return require_decimal(value, calculated=True)
