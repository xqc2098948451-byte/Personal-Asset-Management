"""Controlled QuantLib boundary for WU-010.

All QuantLib calls that can observe mutable global Settings are serialized and
wrapped in SavedSettings so evaluation-date and same-day cash-flow policy are
restored even when an exception occurs.
"""

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import math
import threading

import QuantLib as ql

from pam.calculation.context import arithmetic, require_decimal
from .contracts import (
    BondCalculationInput,
    BondConventions,
    BondMetricReason,
    BondTerms,
    BusinessDayConvention,
    DayCountConvention,
    PaymentCalendar,
    YieldCompounding,
    YieldFrequency,
)

_QL_LOCK = threading.RLock()
ADAPTER_VERSION = "WU010-1.0.1"


class QuantLibAdapterError(RuntimeError):
    def __init__(self, reason: BondMetricReason, message: str):
        super().__init__(message)
        self.reason = reason


def quantlib_version() -> str:
    return str(ql.__version__)


def calculator_version() -> str:
    return f"{ADAPTER_VERSION};QuantLib-{quantlib_version()}"


def _ql_date(value: date):
    return ql.Date(value.day, value.month, value.year)


def _py_date(value):
    return date(value.year(), value.month(), value.dayOfMonth())


def _calendar(value: PaymentCalendar):
    return {
        PaymentCalendar.NULL: ql.NullCalendar,
        PaymentCalendar.TARGET: ql.TARGET,
        PaymentCalendar.CHINA_SSE: lambda: ql.China(ql.China.SSE),
        PaymentCalendar.CHINA_IB: lambda: ql.China(ql.China.IB),
    }[value]()


def _business_day(value: BusinessDayConvention):
    return {
        BusinessDayConvention.UNADJUSTED: ql.Unadjusted,
        BusinessDayConvention.FOLLOWING: ql.Following,
        BusinessDayConvention.MODIFIED_FOLLOWING: ql.ModifiedFollowing,
        BusinessDayConvention.PRECEDING: ql.Preceding,
        BusinessDayConvention.MODIFIED_PRECEDING: ql.ModifiedPreceding,
    }[value]


def _day_counter(value: DayCountConvention):
    return {
        DayCountConvention.ACTUAL_365_FIXED: ql.Actual365Fixed,
        DayCountConvention.ACTUAL_360: ql.Actual360,
        DayCountConvention.ACTUAL_ACTUAL_BOND: lambda: ql.ActualActual(ql.ActualActual.Bond),
        DayCountConvention.THIRTY_360_BOND: lambda: ql.Thirty360(ql.Thirty360.BondBasis),
    }[value]()


def _compounding(value: YieldCompounding):
    return {
        YieldCompounding.COMPOUNDED: ql.Compounded,
        YieldCompounding.SIMPLE: ql.Simple,
        YieldCompounding.CONTINUOUS: ql.Continuous,
    }[value]


def _frequency(value: YieldFrequency):
    return {
        YieldFrequency.ANNUAL: ql.Annual,
        YieldFrequency.SEMIANNUAL: ql.Semiannual,
        YieldFrequency.QUARTERLY: ql.Quarterly,
        YieldFrequency.MONTHLY: ql.Monthly,
    }[value]


def _as_float(value: Decimal, *, label: str) -> float:
    require_decimal(value, calculated=True)
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} cannot be represented as finite binary64.")
    return result


def _as_decimal(value: float, *, label: str, reason: BondMetricReason) -> Decimal:
    if not math.isfinite(value):
        raise QuantLibAdapterError(reason, f"QuantLib returned non-finite {label}.")
    result = Decimal(str(value))
    try:
        require_decimal(result, calculated=True)
    except ValueError as exc:
        raise QuantLibAdapterError(reason, f"QuantLib {label} exceeds numeric contract.") from exc
    return result


@contextmanager
def _settings_scope(calculation: BondCalculationInput):
    with _QL_LOCK:
        with ql.SavedSettings():
            settings = ql.Settings.instance()
            settings.evaluationDate = _ql_date(calculation.evaluation_date)
            settings.includeReferenceDateEvents = calculation.conventions.include_settlement_date_flows
            settings.includeTodaysCashFlows = calculation.conventions.include_settlement_date_flows
            yield


def _schedule(terms: BondTerms, conventions: BondConventions):
    if terms.schedule_dates is None:
        raise QuantLibAdapterError(BondMetricReason.SCHEDULE_MISSING, "Complete contractual schedule is required.")
    if conventions.day_count is DayCountConvention.ACTUAL_ACTUAL_BOND:
        # DateVector alone lets QuantLib infer a nominal coupon reference period
        # from the actual period. It is wrong for stubs; yield compounding
        # frequency is not evidence of contractual coupon tenor/regularity.
        raise QuantLibAdapterError(
            BondMetricReason.ACTUAL_ACTUAL_REFERENCE_PERIOD_MISSING,
            "Explicit ACT/ACT Bond nominal reference periods are required.",
        )
    dates = [_ql_date(d) for d in terms.schedule_dates]
    return ql.Schedule(dates, _calendar(conventions.payment_calendar), ql.Unadjusted)


def redemption_payment_date(calculation: BondCalculationInput) -> date:
    """Final principal payment uses the explicit contract payment convention."""
    with _settings_scope(calculation):
        return _py_date(_calendar(calculation.conventions.payment_calendar).adjust(
            _ql_date(calculation.terms.maturity_date),
            _business_day(calculation.conventions.business_day_convention),
        ))


def _build_bond(calculation: BondCalculationInput):
    terms = calculation.terms
    conventions = calculation.conventions
    schedule = _schedule(terms, conventions)
    calendar = _calendar(conventions.payment_calendar)
    ex_period = ql.Period(terms.ex_coupon_days, ql.Days) if terms.ex_coupon_days else ql.Period()
    if terms.ex_coupon_days:
        ex_calendar = _calendar(terms.ex_coupon_calendar)
        ex_convention = _business_day(terms.ex_coupon_convention)
        ex_end_of_month = terms.ex_coupon_end_of_month
    else:
        # These arguments are inert for an empty ex-coupon period; no contract
        # convention is inferred from them.
        ex_calendar = calendar
        ex_convention = ql.Unadjusted
        ex_end_of_month = False
    try:
        return ql.FixedRateBond(
            conventions.settlement_days,
            100.0,
            schedule,
            [_as_float(terms.coupon_rate, label="coupon_rate")],
            _day_counter(conventions.day_count),
            _business_day(conventions.business_day_convention),
            _as_float(terms.redemption_per_100, label="redemption_per_100"),
            _ql_date(terms.issue_date),
            calendar,
            ex_period,
            ex_calendar,
            ex_convention,
            ex_end_of_month,
        )
    except RuntimeError as exc:
        raise QuantLibAdapterError(BondMetricReason.QUANTLIB_ACCRUAL_FAILED, str(exc)) from exc


def accrued_amount_per_100(calculation: BondCalculationInput) -> Decimal:
    with _settings_scope(calculation):
        bond = _build_bond(calculation)
        try:
            value = ql.CashFlows.accruedAmount(
                bond.cashflows(),
                calculation.conventions.include_settlement_date_flows,
                _ql_date(calculation.settlement_date),
            )
        except RuntimeError as exc:
            raise QuantLibAdapterError(BondMetricReason.QUANTLIB_ACCRUAL_FAILED, str(exc)) from exc
        return _as_decimal(value, label="accrued amount", reason=BondMetricReason.QUANTLIB_ACCRUAL_FAILED)


def solve_ytm(calculation: BondCalculationInput, dirty_price_per_100: Decimal) -> Decimal:
    with _settings_scope(calculation):
        bond = _build_bond(calculation)
        dc = _day_counter(calculation.conventions.day_count)
        compounding = _compounding(calculation.conventions.compounding)
        frequency = _frequency(calculation.conventions.frequency)
        settlement = _ql_date(calculation.settlement_date)
        dirty = _as_float(dirty_price_per_100, label="dirty_price_per_100")
        guess = 0.05
        official = calculation.quote.official_ytm
        if official is not None:
            candidate = _as_float(official, label="official_ytm")
            if -0.95 < candidate < 10:
                guess = candidate
        try:
            ytm = ql.CashFlows.yieldRate(
                bond.cashflows(), dirty, dc, compounding, frequency,
                calculation.conventions.include_settlement_date_flows,
                settlement, settlement, 1.0e-12, 200, guess,
            )
        except RuntimeError as exc:
            raise QuantLibAdapterError(BondMetricReason.YIELD_SOLVE_FAILED, str(exc)) from exc
        return _as_decimal(ytm, label="calculated YTM", reason=BondMetricReason.YIELD_SOLVE_FAILED)


def modified_duration(calculation: BondCalculationInput, ytm: Decimal) -> Decimal:
    with _settings_scope(calculation):
        bond = _build_bond(calculation)
        dc = _day_counter(calculation.conventions.day_count)
        compounding = _compounding(calculation.conventions.compounding)
        frequency = _frequency(calculation.conventions.frequency)
        settlement = _ql_date(calculation.settlement_date)
        try:
            value = ql.CashFlows.duration(
                bond.cashflows(), _as_float(ytm, label="calculated_ytm"),
                dc, compounding, frequency, ql.Duration.Modified,
                calculation.conventions.include_settlement_date_flows,
                settlement, settlement,
            )
        except RuntimeError as exc:
            raise QuantLibAdapterError(BondMetricReason.DURATION_FAILED, str(exc)) from exc
        return _as_decimal(value, label="modified duration", reason=BondMetricReason.DURATION_FAILED)


def symmetric_dv01_prices(calculation: BondCalculationInput, ytm: Decimal) -> tuple[Decimal, Decimal]:
    with _settings_scope(calculation):
        bond = _build_bond(calculation)
        dc = _day_counter(calculation.conventions.day_count)
        compounding = _compounding(calculation.conventions.compounding)
        frequency = _frequency(calculation.conventions.frequency)
        settlement = _ql_date(calculation.settlement_date)
        y = _as_float(ytm, label="calculated_ytm")
        try:
            down = ql.CashFlows.npv(
                bond.cashflows(), y - 0.0001, dc, compounding, frequency,
                calculation.conventions.include_settlement_date_flows,
                settlement, settlement,
            )
            up = ql.CashFlows.npv(
                bond.cashflows(), y + 0.0001, dc, compounding, frequency,
                calculation.conventions.include_settlement_date_flows,
                settlement, settlement,
            )
        except RuntimeError as exc:
            raise QuantLibAdapterError(BondMetricReason.DV01_FAILED, str(exc)) from exc
        return (
            _as_decimal(down, label="dirty price at y-1bp", reason=BondMetricReason.DV01_FAILED),
            _as_decimal(up, label="dirty price at y+1bp", reason=BondMetricReason.DV01_FAILED),
        )


def normalized_cashflows(calculation: BondCalculationInput) -> tuple[tuple[date, Decimal], ...]:
    """Aggregate contractual bond cash flows by adjusted payment date.

    This is an evidence helper used by WU-010 tests.  Coupon and redemption may be
    separate QuantLib CashFlow objects on maturity, but the aggregate makes it
    explicit that principal is counted exactly once.
    """
    with _settings_scope(calculation):
        bond = _build_bond(calculation)
        settlement = _ql_date(calculation.settlement_date)
        totals: dict[date, Decimal] = {}
        try:
            for cashflow in bond.cashflows():
                payment_ql_date = cashflow.date()
                if payment_ql_date < settlement or (
                    payment_ql_date == settlement
                    and not calculation.conventions.include_settlement_date_flows
                ):
                    continue
                payment_date = _py_date(payment_ql_date)
                amount = _as_decimal(cashflow.amount(), label="cashflow amount", reason=BondMetricReason.QUANTLIB_ACCRUAL_FAILED)
                with arithmetic():
                    totals[payment_date] = totals.get(payment_date, Decimal("0")) + amount
        except RuntimeError as exc:
            raise QuantLibAdapterError(BondMetricReason.QUANTLIB_ACCRUAL_FAILED, str(exc)) from exc
        return tuple(sorted(totals.items()))
