"""Single fixed-rate bond valuation and risk metrics for WU-010."""

from decimal import Decimal

from pam.calculation.context import arithmetic, require_decimal
from .contracts import (
    PRICE_UNIT_PER_100,
    BondCalculationInput,
    BondMetric,
    BondMetricReason,
    PriceBasis,
    QuoteSide,
    SingleBondMetrics,
)
from .quantlib_adapter import (
    QuantLibAdapterError, accrued_amount_per_100, calculator_version, modified_duration,
    redemption_payment_date, solve_ytm, symmetric_dv01_prices,
)

_CALCULATOR = "quantlib-fixed-rate-bond-adapter"


def _known(value: Decimal, unit: str, calculation: BondCalculationInput) -> BondMetric:
    require_decimal(value, calculated=True)
    return BondMetric(value, unit, calculation.quote.as_of_date, None)


def _unknown(unit: str, reason: BondMetricReason, calculation: BondCalculationInput) -> BondMetric:
    return BondMetric(None, unit, calculation.quote.as_of_date, reason)


def _unknown_set(reason: BondMetricReason, calculation: BondCalculationInput, *, quoted=None, official=None):
    quoted = quoted or _unknown(PRICE_UNIT_PER_100, reason, calculation)
    official = official or _official_yield(calculation)
    return SingleBondMetrics(
        quoted,
        official,
        _unknown(PRICE_UNIT_PER_100, reason, calculation),
        _unknown(PRICE_UNIT_PER_100, reason, calculation),
        _unknown(PRICE_UNIT_PER_100, reason, calculation),
        _unknown(calculation.terms.currency, reason, calculation),
        _unknown("DECIMAL_RATE", reason, calculation),
        _unknown("YEARS", reason, calculation),
        _unknown(f"{calculation.terms.currency}_PER_1BP", reason, calculation),
        _CALCULATOR,
        calculator_version(),
        calculation.canonical_manifest,
        calculation.input_hash,
    )


def _official_yield(calculation: BondCalculationInput) -> BondMetric:
    if calculation.quote.official_ytm is None:
        return _unknown("DECIMAL_RATE", BondMetricReason.OFFICIAL_YTM_MISSING, calculation)
    return _known(calculation.quote.official_ytm, "DECIMAL_RATE", calculation)


def calculate_single_bond(calculation: BondCalculationInput) -> SingleBondMetrics:
    if not isinstance(calculation, BondCalculationInput):
        raise TypeError("BondCalculationInput required.")

    official = _official_yield(calculation)
    quote = calculation.quote
    if quote.price_per_100 is None:
        return _unknown_set(BondMetricReason.PRICE_MISSING, calculation, official=official)

    quoted = _known(quote.price_per_100, quote.price_unit or "UNKNOWN_PRICE_UNIT", calculation)
    if quote.side is not QuoteSide.CLIENT_SELL:
        return _unknown_set(BondMetricReason.SELL_QUOTE_REQUIRED, calculation, quoted=quoted, official=official)
    if quote.price_unit != PRICE_UNIT_PER_100:
        return _unknown_set(BondMetricReason.PRICE_UNIT_UNSUPPORTED, calculation, quoted=quoted, official=official)
    if quote.basis is None:
        return _unknown_set(BondMetricReason.PRICE_BASIS_MISSING, calculation, quoted=quoted, official=official)
    payment_date = redemption_payment_date(calculation)
    if (calculation.settlement_date > payment_date
            or calculation.settlement_date == payment_date
            and not calculation.conventions.include_settlement_date_flows):
        return _unknown_set(BondMetricReason.SETTLEMENT_AFTER_MATURITY, calculation, quoted=quoted, official=official)

    if calculation.terms.schedule_dates is None:
        if quote.basis is PriceBasis.DIRTY:
            clean = _unknown(PRICE_UNIT_PER_100, BondMetricReason.SCHEDULE_MISSING, calculation)
            dirty = _known(quote.price_per_100, PRICE_UNIT_PER_100, calculation)
            with arithmetic():
                mv_value = calculation.face_amount * quote.price_per_100 / Decimal("100")
            market = _known(mv_value, calculation.terms.currency, calculation)
        else:
            clean = _known(quote.price_per_100, PRICE_UNIT_PER_100, calculation)
            dirty = _unknown(PRICE_UNIT_PER_100, BondMetricReason.SCHEDULE_MISSING, calculation)
            market = _unknown(calculation.terms.currency, BondMetricReason.SCHEDULE_MISSING, calculation)
        return SingleBondMetrics(
            quoted, official, clean,
            _unknown(PRICE_UNIT_PER_100, BondMetricReason.SCHEDULE_MISSING, calculation),
            dirty, market,
            _unknown("DECIMAL_RATE", BondMetricReason.SCHEDULE_MISSING, calculation),
            _unknown("YEARS", BondMetricReason.SCHEDULE_MISSING, calculation),
            _unknown(f"{calculation.terms.currency}_PER_1BP", BondMetricReason.SCHEDULE_MISSING, calculation),
            _CALCULATOR, calculator_version(),
            calculation.canonical_manifest, calculation.input_hash,
        )

    try:
        accrued_value = accrued_amount_per_100(calculation)
    except QuantLibAdapterError as exc:
        if quote.basis is PriceBasis.DIRTY:
            with arithmetic():
                mv_value = calculation.face_amount * quote.price_per_100 / Decimal("100")
            return SingleBondMetrics(
                quoted,
                official,
                _unknown(PRICE_UNIT_PER_100, exc.reason, calculation),
                _unknown(PRICE_UNIT_PER_100, exc.reason, calculation),
                _known(quote.price_per_100, PRICE_UNIT_PER_100, calculation),
                _known(mv_value, calculation.terms.currency, calculation),
                _unknown("DECIMAL_RATE", exc.reason, calculation),
                _unknown("YEARS", exc.reason, calculation),
                _unknown(f"{calculation.terms.currency}_PER_1BP", exc.reason, calculation),
                _CALCULATOR,
                calculator_version(),
                calculation.canonical_manifest,
                calculation.input_hash,
            )
        return SingleBondMetrics(
            quoted, official, _known(quote.price_per_100, PRICE_UNIT_PER_100, calculation),
            _unknown(PRICE_UNIT_PER_100, exc.reason, calculation),
            _unknown(PRICE_UNIT_PER_100, exc.reason, calculation),
            _unknown(calculation.terms.currency, exc.reason, calculation),
            _unknown("DECIMAL_RATE", exc.reason, calculation),
            _unknown("YEARS", exc.reason, calculation),
            _unknown(f"{calculation.terms.currency}_PER_1BP", exc.reason, calculation),
            _CALCULATOR, calculator_version(),
            calculation.canonical_manifest, calculation.input_hash,
        )

    with arithmetic():
        if quote.basis is PriceBasis.CLEAN:
            clean_value = quote.price_per_100
            dirty_value = clean_value + accrued_value
        else:
            dirty_value = quote.price_per_100
            clean_value = dirty_value - accrued_value
        market_value = calculation.face_amount * dirty_value / Decimal("100")

    clean = _known(clean_value, PRICE_UNIT_PER_100, calculation)
    accrued = _known(accrued_value, PRICE_UNIT_PER_100, calculation)
    dirty = _known(dirty_value, PRICE_UNIT_PER_100, calculation)
    market = _known(market_value, calculation.terms.currency, calculation)

    try:
        ytm_value = solve_ytm(calculation, dirty_value)
        calc_yield = _known(ytm_value, "DECIMAL_RATE", calculation)
    except QuantLibAdapterError as exc:
        return SingleBondMetrics(
            quoted, official, clean, accrued, dirty, market,
            _unknown("DECIMAL_RATE", exc.reason, calculation),
            _unknown("YEARS", exc.reason, calculation),
            _unknown(f"{calculation.terms.currency}_PER_1BP", exc.reason, calculation),
            _CALCULATOR, calculator_version(),
            calculation.canonical_manifest, calculation.input_hash,
        )

    try:
        duration_value = modified_duration(calculation, ytm_value)
        duration = _known(duration_value, "YEARS", calculation)
    except QuantLibAdapterError as exc:
        duration = _unknown("YEARS", exc.reason, calculation)

    try:
        down, up = symmetric_dv01_prices(calculation, ytm_value)
        with arithmetic():
            dv01_value = calculation.face_amount / Decimal("100") * (down - up) / Decimal("2")
        dv01 = _known(dv01_value, f"{calculation.terms.currency}_PER_1BP", calculation)
    except QuantLibAdapterError as exc:
        dv01 = _unknown(f"{calculation.terms.currency}_PER_1BP", exc.reason, calculation)

    return SingleBondMetrics(
        quoted,
        official,
        clean,
        accrued,
        dirty,
        market,
        calc_yield,
        duration,
        dv01,
        _CALCULATOR,
        calculator_version(),
        calculation.canonical_manifest,
        calculation.input_hash,
    )
