"""Typed contracts for the WU-010 single-bond calculation boundary."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pam.core.references import RevisionRef
from enum import StrEnum
import re

from pam.calculation.context import canonical_json, digest, require_date, require_decimal

PRICE_UNIT_PER_100 = "CURRENCY_PER_100_FACE"
MAX_FACE_AMOUNT = Decimal("1e18")
MAX_PRICE_PER_100 = Decimal("1e6")
MAX_ABS_RATE = Decimal("100")
MAX_SCHEDULE_DATES = 1024


class QuoteSide(StrEnum):
    CLIENT_SELL = "CLIENT_SELL"
    CLIENT_BUY = "CLIENT_BUY"


class PriceBasis(StrEnum):
    CLEAN = "CLEAN"
    DIRTY = "DIRTY"


class CouponType(StrEnum):
    FIXED = "FIXED"


class DayCountConvention(StrEnum):
    ACTUAL_365_FIXED = "ACTUAL_365_FIXED"
    ACTUAL_360 = "ACTUAL_360"
    ACTUAL_ACTUAL_BOND = "ACTUAL_ACTUAL_BOND"
    THIRTY_360_BOND = "THIRTY_360_BOND"


class YieldCompounding(StrEnum):
    COMPOUNDED = "COMPOUNDED"
    SIMPLE = "SIMPLE"
    CONTINUOUS = "CONTINUOUS"


class YieldFrequency(StrEnum):
    ANNUAL = "ANNUAL"
    SEMIANNUAL = "SEMIANNUAL"
    QUARTERLY = "QUARTERLY"
    MONTHLY = "MONTHLY"


class PaymentCalendar(StrEnum):
    NULL = "NULL"
    TARGET = "TARGET"
    CHINA_SSE = "CHINA_SSE"
    CHINA_IB = "CHINA_IB"


class BusinessDayConvention(StrEnum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"
    MODIFIED_PRECEDING = "MODIFIED_PRECEDING"


class BondMetricReason(StrEnum):
    ACTUAL_ACTUAL_REFERENCE_PERIOD_MISSING = "ACTUAL_ACTUAL_REFERENCE_PERIOD_MISSING"
    OFFICIAL_YTM_MISSING = "OFFICIAL_YTM_MISSING"
    SELL_QUOTE_REQUIRED = "SELL_QUOTE_REQUIRED"
    PRICE_MISSING = "PRICE_MISSING"
    PRICE_UNIT_UNSUPPORTED = "PRICE_UNIT_UNSUPPORTED"
    PRICE_BASIS_MISSING = "PRICE_BASIS_MISSING"
    SCHEDULE_MISSING = "SCHEDULE_MISSING"
    SETTLEMENT_AFTER_MATURITY = "SETTLEMENT_AFTER_MATURITY"
    QUANTLIB_ACCRUAL_FAILED = "QUANTLIB_ACCRUAL_FAILED"
    YIELD_SOLVE_FAILED = "YIELD_SOLVE_FAILED"
    DURATION_FAILED = "DURATION_FAILED"
    DV01_FAILED = "DV01_FAILED"


def _bounded_rate(value: Decimal | None, *, name: str, required: bool) -> Decimal | None:
    if value is None:
        if required:
            raise ValueError(f"{name} is required.")
        return None
    require_decimal(value)
    if abs(value) > MAX_ABS_RATE:
        raise ValueError(f"{name} exceeds technical rate bound.")
    return value


def _bounded_nonnegative(value: Decimal, *, name: str, maximum: Decimal) -> Decimal:
    require_decimal(value)
    if value < 0 or value > maximum:
        raise ValueError(f"{name} is outside the supported technical range.")
    return value


@dataclass(frozen=True)
class BondConventions:
    day_count: DayCountConvention
    compounding: YieldCompounding
    frequency: YieldFrequency
    payment_calendar: PaymentCalendar
    business_day_convention: BusinessDayConvention
    settlement_days: int
    include_settlement_date_flows: bool

    def __post_init__(self):
        for value, cls in (
            (self.day_count, DayCountConvention),
            (self.compounding, YieldCompounding),
            (self.frequency, YieldFrequency),
            (self.payment_calendar, PaymentCalendar),
            (self.business_day_convention, BusinessDayConvention),
        ):
            if not isinstance(value, cls):
                raise TypeError(f"{cls.__name__} required.")
        if type(self.settlement_days) is not int or not 0 <= self.settlement_days <= 30:
            raise ValueError("settlement_days must be an integer between 0 and 30.")
        if type(self.include_settlement_date_flows) is not bool:
            raise TypeError("Explicit include_settlement_date_flows boolean required.")


@dataclass(frozen=True)
class BondTerms:
    currency: str
    issue_date: date
    accrual_start_date: date
    maturity_date: date
    coupon_type: CouponType
    coupon_rate: Decimal
    schedule_dates: tuple[date, ...] | None
    redemption_per_100: Decimal = Decimal("100")
    ex_coupon_days: int = 0
    ex_coupon_calendar: PaymentCalendar | None = None
    ex_coupon_convention: BusinessDayConvention | None = None
    ex_coupon_end_of_month: bool | None = None

    def __post_init__(self):
        if not isinstance(self.currency, str) or not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("Explicit ISO-4217-style currency code required.")
        for value in (self.issue_date, self.accrual_start_date, self.maturity_date):
            require_date(value)
        if not self.issue_date <= self.accrual_start_date < self.maturity_date:
            raise ValueError("issue/accrual/maturity date order is invalid.")
        if self.coupon_type is not CouponType.FIXED:
            raise ValueError("WU-010 supports explicit fixed-rate terms only.")
        _bounded_rate(self.coupon_rate, name="coupon_rate", required=True)
        if self.coupon_rate < 0:
            raise ValueError("Negative fixed coupon rate is unsupported in WU-010.")
        _bounded_nonnegative(self.redemption_per_100, name="redemption_per_100", maximum=MAX_PRICE_PER_100)
        if self.redemption_per_100 == 0:
            raise ValueError("redemption_per_100 must be positive.")
        if type(self.ex_coupon_days) is not int or not 0 <= self.ex_coupon_days <= 366:
            raise ValueError("ex_coupon_days is outside the supported technical range.")
        ex_fields = (self.ex_coupon_calendar, self.ex_coupon_convention, self.ex_coupon_end_of_month)
        if self.ex_coupon_days:
            if not isinstance(self.ex_coupon_calendar, PaymentCalendar):
                raise TypeError("Explicit ex_coupon_calendar required when ex-coupon applies.")
            if not isinstance(self.ex_coupon_convention, BusinessDayConvention):
                raise TypeError("Explicit ex_coupon_convention required when ex-coupon applies.")
            if type(self.ex_coupon_end_of_month) is not bool:
                raise TypeError("Explicit ex_coupon_end_of_month required when ex-coupon applies.")
        elif any(value is not None for value in ex_fields):
            raise ValueError("Ex-coupon conventions must be omitted when ex_coupon_days is zero.")
        if self.schedule_dates is not None:
            if not isinstance(self.schedule_dates, tuple) or not 2 <= len(self.schedule_dates) <= MAX_SCHEDULE_DATES:
                raise ValueError("schedule_dates must be a bounded immutable tuple with at least two dates.")
            if any(type(d) is not date for d in self.schedule_dates):
                raise TypeError("Explicit calendar dates required in schedule_dates.")
            if any(a >= b for a, b in zip(self.schedule_dates, self.schedule_dates[1:])):
                raise ValueError("schedule_dates must be strictly increasing.")
            if self.schedule_dates[0] != self.accrual_start_date or self.schedule_dates[-1] != self.maturity_date:
                raise ValueError("Complete schedule must start at accrual_start_date and end at maturity_date.")


@dataclass(frozen=True)
class BondQuote:
    side: QuoteSide
    basis: PriceBasis | None
    price_per_100: Decimal | None
    price_unit: str | None
    official_ytm: Decimal | None
    as_of_date: date

    def __post_init__(self):
        if not isinstance(self.side, QuoteSide):
            raise TypeError("QuoteSide required.")
        if self.basis is not None and not isinstance(self.basis, PriceBasis):
            raise TypeError("PriceBasis or None required.")
        if self.price_per_100 is not None:
            _bounded_nonnegative(self.price_per_100, name="price_per_100", maximum=MAX_PRICE_PER_100)
        if self.price_unit is not None and (not isinstance(self.price_unit, str) or not self.price_unit or len(self.price_unit) > 64):
            raise ValueError("price_unit must be bounded explicit text when present.")
        _bounded_rate(self.official_ytm, name="official_ytm", required=False)
        require_date(self.as_of_date)


@dataclass(frozen=True)
class BondCalculationInput:
    face_amount: Decimal
    terms: BondTerms
    conventions: BondConventions
    quote: BondQuote
    settlement_date: date
    evaluation_date: date
    conventions_revision_ref: RevisionRef

    def __post_init__(self):
        if (not isinstance(self.conventions_revision_ref, RevisionRef)
                or self.conventions_revision_ref.entity_type != "bond_instrument_revision"
                or self.conventions_revision_ref.version is None):
            raise ValueError("Explicit versioned bond instrument conventions revision required.")
        _bounded_nonnegative(self.face_amount, name="face_amount", maximum=MAX_FACE_AMOUNT)
        if self.face_amount == 0:
            raise ValueError("face_amount must be positive.")
        if not isinstance(self.terms, BondTerms) or not isinstance(self.conventions, BondConventions) or not isinstance(self.quote, BondQuote):
            raise TypeError("Typed bond terms, conventions and quote are required.")
        require_date(self.settlement_date)
        require_date(self.evaluation_date)
        if self.evaluation_date < self.terms.issue_date:
            raise ValueError("evaluation_date cannot precede issue_date.")
        if self.settlement_date < self.terms.issue_date:
            raise ValueError("settlement_date cannot precede issue_date.")
        if self.quote.as_of_date > self.evaluation_date:
            raise ValueError("Future-dated quote is not an eligible valuation input.")

    @property
    def canonical_manifest(self) -> str:
        return canonical_json(self)

    @property
    def input_hash(self) -> str:
        return digest(self.canonical_manifest)


@dataclass(frozen=True)
class BondMetric:
    value: Decimal | None
    unit: str
    as_of_date: date | None
    reason: BondMetricReason | None = None

    def __post_init__(self):
        if not isinstance(self.unit, str) or not self.unit or len(self.unit) > 64:
            raise ValueError("Explicit bounded metric unit required.")
        if self.as_of_date is not None:
            require_date(self.as_of_date)
        if self.value is None:
            if not isinstance(self.reason, BondMetricReason):
                raise ValueError("Unknown metric requires a stable reason.")
        else:
            require_decimal(self.value, calculated=True)
            if self.reason is not None:
                raise ValueError("Known metric cannot carry a not-evaluated reason.")


@dataclass(frozen=True)
class SingleBondMetrics:
    quoted_price_per_100: BondMetric
    official_ytm: BondMetric
    clean_price_per_100: BondMetric
    accrued_per_100: BondMetric
    dirty_price_per_100: BondMetric
    market_value: BondMetric
    calculated_ytm: BondMetric
    modified_duration: BondMetric
    dv01: BondMetric
    calculator_name: str
    calculator_version: str
    input_manifest: str
    input_hash: str

    def __post_init__(self):
        if self.calculator_name != "quantlib-fixed-rate-bond-adapter":
            raise ValueError("Unexpected calculator identity.")
        if not isinstance(self.calculator_version, str) or not self.calculator_version:
            raise ValueError("Explicit calculator version required.")
        if digest(self.input_manifest) != self.input_hash:
            raise ValueError("Input manifest hash mismatch.")
