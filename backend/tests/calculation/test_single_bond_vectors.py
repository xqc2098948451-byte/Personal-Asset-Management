from datetime import date
from decimal import Decimal, localcontext
from uuid import UUID
from pam.core.references import RevisionRef

import QuantLib as ql
import pytest

from pam.calculation.bonds import (
    PRICE_UNIT_PER_100,
    BondCalculationInput,
    BondConventions,
    BondMetricReason,
    BondQuote,
    BondTerms,
    BusinessDayConvention,
    CouponType,
    DayCountConvention,
    PaymentCalendar,
    PriceBasis,
    QuoteSide,
    YieldCompounding,
    YieldFrequency,
    calculate_single_bond,
)
from pam.calculation.bonds.quantlib_adapter import normalized_cashflows

D = Decimal


def _raw_decimal(value):
    result = D(value)
    if result.is_finite() and result.as_tuple().exponent < -24:
        with localcontext() as ctx:
            ctx.prec = 50
            result = result.quantize(D("1e-24"))
    return result


def _terms(*, coupon="0", schedule=None, maturity=date(2027, 1, 1), ex_coupon_days=0):
    schedule = schedule if schedule is not None else (date(2026, 1, 1), maturity)
    return BondTerms(
        currency="CNY",
        issue_date=date(2026, 1, 1),
        accrual_start_date=date(2026, 1, 1),
        maturity_date=maturity,
        coupon_type=CouponType.FIXED,
        coupon_rate=D(coupon),
        schedule_dates=schedule,
        redemption_per_100=D("100"),
        ex_coupon_days=ex_coupon_days,
    )


def _conventions(*, day_count=DayCountConvention.ACTUAL_365_FIXED,
                 frequency=YieldFrequency.ANNUAL,
                 calendar=PaymentCalendar.NULL,
                 bdc=BusinessDayConvention.UNADJUSTED,
                 include_settlement=False):
    return BondConventions(
        day_count=day_count,
        compounding=YieldCompounding.COMPOUNDED,
        frequency=frequency,
        payment_calendar=calendar,
        business_day_convention=bdc,
        settlement_days=0,
        include_settlement_date_flows=include_settlement,
    )


def _calc(*, price, basis=PriceBasis.DIRTY, side=QuoteSide.CLIENT_SELL,
          terms=None, conventions=None, settlement=date(2026, 1, 1),
          official=None, face="100", unit=PRICE_UNIT_PER_100):
    return BondCalculationInput(
        face_amount=D(face),
        terms=terms or _terms(),
        conventions=conventions or _conventions(),
        quote=BondQuote(
            side=side,
            basis=basis,
            price_per_100=_raw_decimal(price) if price is not None else None,
            price_unit=unit,
            official_ytm=D(official) if official is not None else None,
            as_of_date=date(2026, 1, 1),
        ),
        settlement_date=settlement,
        evaluation_date=date(2026, 1, 1),
        conventions_revision_ref=RevisionRef("bond_instrument_revision", UUID(int=101), 1),
    )


def _assert_close(actual, expected, tol="1e-9"):
    assert actual is not None
    assert abs(actual - expected) <= D(tol)


def test_zero_coupon_hand_vector_matches_price_yield_duration_and_symmetric_dv01():
    with localcontext() as ctx:
        ctx.prec = 28
        price = D("100") / D("1.05")
    with localcontext() as ctx:
        ctx.prec = 50
        expected_duration = D("1") / D("1.05")
        expected_dv01 = (D("100") / D("1.0499") - D("100") / D("1.0501")) / D("2")
    result = calculate_single_bond(_calc(price=str(price), official="0.047"))

    _assert_close(result.dirty_price_per_100.value, price, "1e-24")
    _assert_close(result.market_value.value, price, "1e-24")
    _assert_close(result.calculated_ytm.value, D("0.05"), "1e-10")
    _assert_close(result.modified_duration.value, expected_duration, "2e-9")
    _assert_close(result.dv01.value, expected_dv01, "2e-9")
    assert result.official_ytm.value == D("0.047")
    assert result.official_ytm.value != result.calculated_ytm.value
    assert result.calculator_version.startswith("WU010-1.0.1;QuantLib-")


def test_coupon_bond_uses_independent_cashflow_price_vector():
    schedule = (date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1))
    terms = _terms(coupon="0.06", schedule=schedule)
    conventions = _conventions(day_count=DayCountConvention.THIRTY_360_BOND,
                               frequency=YieldFrequency.SEMIANNUAL)
    with localcontext() as ctx:
        ctx.prec = 28
        half = D("1.02")
        price = D("3") / half + D("103") / (half * half)
    result = calculate_single_bond(_calc(price=str(price), terms=terms, conventions=conventions))
    _assert_close(result.calculated_ytm.value, D("0.04"), "2e-10")
    _assert_close(result.accrued_per_100.value, D("0"), "1e-12")
    assert result.dv01.value is not None and result.dv01.value > 0


def test_negative_yield_is_solved_without_fabricating_positive_yield():
    with localcontext() as ctx:
        ctx.prec = 28
        price = D("100") / D("0.995")
    result = calculate_single_bond(_calc(price=str(price)))
    _assert_close(result.calculated_ytm.value, D("-0.005"), "2e-10")


@pytest.mark.parametrize("schedule", [
    (date(2026, 1, 1), date(2026, 3, 1), date(2026, 9, 1), date(2027, 3, 1)),
    (date(2026, 1, 1), date(2026, 10, 1), date(2027, 3, 1)),
])
def test_explicit_short_or_long_first_period_uses_contract_schedule(schedule):
    maturity = schedule[-1]
    terms = _terms(coupon="0.05", schedule=schedule, maturity=maturity)
    conventions = _conventions(day_count=DayCountConvention.ACTUAL_365_FIXED,
                               frequency=YieldFrequency.SEMIANNUAL)
    y = D("0.03")
    # Independent ACT/365 cash-flow benchmark for fixed simple coupons and annualized
    # compounded yield; the explicit dates, not a generated regular schedule, drive it.
    with localcontext() as ctx:
        ctx.prec = 28
        price = D("0")
        for start, end in zip(schedule, schedule[1:]):
            accrual = D((end - start).days) / D("365")
            t = D((end - schedule[0]).days) / D("365")
            coupon = D("100") * D("0.05") * accrual
            amount = coupon + (D("100") if end == maturity else D("0"))
            price += amount / ((D("1") + y / D("2")) ** (D("2") * t))
    result = calculate_single_bond(_calc(price=str(price), terms=terms, conventions=conventions))
    _assert_close(result.calculated_ytm.value, y, "2e-8")


def test_non_business_day_payment_is_adjusted_by_explicit_calendar_convention():
    # 2027-01-02 is Saturday.  Contract accrual end stays explicit; payment is Following.
    maturity = date(2027, 1, 2)
    terms = _terms(coupon="0.05", schedule=(date(2026, 1, 1), maturity), maturity=maturity)
    conventions = _conventions(calendar=PaymentCalendar.CHINA_SSE,
                               bdc=BusinessDayConvention.FOLLOWING)
    calculation = _calc(price="100", terms=terms, conventions=conventions)
    flows = normalized_cashflows(calculation)
    assert flows
    assert flows[-1][0] > maturity
    assert flows[-1][0].weekday() < 5


def test_settlement_date_cashflow_policy_and_maturity_principal_are_explicit():
    schedule = (date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1))
    terms = _terms(coupon="0.10", schedule=schedule)
    include = _conventions(day_count=DayCountConvention.THIRTY_360_BOND,
                           frequency=YieldFrequency.SEMIANNUAL,
                           include_settlement=True)
    exclude = _conventions(day_count=DayCountConvention.THIRTY_360_BOND,
                           frequency=YieldFrequency.SEMIANNUAL,
                           include_settlement=False)

    included = normalized_cashflows(_calc(price="100", terms=terms, conventions=include,
                                          settlement=date(2026, 7, 1)))
    excluded = normalized_cashflows(_calc(price="100", terms=terms, conventions=exclude,
                                          settlement=date(2026, 7, 1)))
    assert date(2026, 7, 1) in dict(included)
    assert date(2026, 7, 1) not in dict(excluded)

    at_maturity = normalized_cashflows(_calc(price="100", terms=terms, conventions=include,
                                             settlement=date(2027, 1, 1)))
    # 5 coupon + 100 redemption, aggregated on the same date; principal occurs once.
    _assert_close(dict(at_maturity)[date(2027, 1, 1)], D("105"), "1e-10")


def test_settlement_date_cashflow_policy_changes_yield_cashflow_set_consistently():
    schedule = (date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1))
    terms = _terms(coupon="0.10", schedule=schedule)
    include = _conventions(
        day_count=DayCountConvention.THIRTY_360_BOND,
        frequency=YieldFrequency.SEMIANNUAL,
        include_settlement=True,
    )
    exclude = _conventions(
        day_count=DayCountConvention.THIRTY_360_BOND,
        frequency=YieldFrequency.SEMIANNUAL,
        include_settlement=False,
    )
    # At 4% nominal compounded semiannually, the same-day coupon is undiscounted
    # only when the explicit contract says settlement-date cash flows are included.
    with localcontext() as ctx:
        ctx.prec = 28
        future = D("105") / D("1.02")
        include_price = D("5") + future
        exclude_price = future

    included = calculate_single_bond(_calc(
        price=str(include_price), terms=terms, conventions=include,
        settlement=date(2026, 7, 1),
    ))
    excluded = calculate_single_bond(_calc(
        price=str(exclude_price), terms=terms, conventions=exclude,
        settlement=date(2026, 7, 1),
    ))
    _assert_close(included.calculated_ytm.value, D("0.04"), "2e-10")
    _assert_close(excluded.calculated_ytm.value, D("0.04"), "2e-10")
    _assert_close(dict(normalized_cashflows(_calc(
        price=str(include_price), terms=terms, conventions=include,
        settlement=date(2026, 7, 1),
    )))[date(2026, 7, 1)], D("5"), "1e-12")
    assert date(2026, 7, 1) not in dict(normalized_cashflows(_calc(
        price=str(exclude_price), terms=terms, conventions=exclude,
        settlement=date(2026, 7, 1),
    )))


def test_clean_price_adds_accrued_once_and_dirty_price_is_not_accrued_twice():
    schedule = (date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1))
    terms = _terms(coupon="0.08", schedule=schedule)
    conventions = _conventions(day_count=DayCountConvention.THIRTY_360_BOND,
                               frequency=YieldFrequency.SEMIANNUAL)
    settlement = date(2026, 4, 1)
    clean_result = calculate_single_bond(_calc(price="99", basis=PriceBasis.CLEAN,
                                                terms=terms, conventions=conventions,
                                                settlement=settlement))
    assert clean_result.accrued_per_100.value is not None
    expected_dirty = D("99") + clean_result.accrued_per_100.value
    _assert_close(clean_result.dirty_price_per_100.value, expected_dirty, "1e-20")

    dirty_result = calculate_single_bond(_calc(price=str(expected_dirty), basis=PriceBasis.DIRTY,
                                                terms=terms, conventions=conventions,
                                                settlement=settlement))
    _assert_close(dirty_result.dirty_price_per_100.value, expected_dirty, "1e-20")
    _assert_close(dirty_result.clean_price_per_100.value, D("99"), "2e-10")


def test_buy_side_never_substitutes_for_required_client_sell_quote():
    result = calculate_single_bond(_calc(price="101", side=QuoteSide.CLIENT_BUY, official="0.031"))
    assert result.official_ytm.value == D("0.031")
    assert result.market_value.value is None
    assert result.market_value.reason is BondMetricReason.SELL_QUOTE_REQUIRED
    assert result.calculated_ytm.reason is BondMetricReason.SELL_QUOTE_REQUIRED


def test_missing_schedule_with_confirmed_dirty_price_still_values_but_does_not_invent_risk():
    terms = BondTerms(
        currency="CNY",
        issue_date=date(2026, 1, 1),
        accrual_start_date=date(2026, 1, 1),
        maturity_date=date(2027, 1, 1),
        coupon_type=CouponType.FIXED,
        coupon_rate=D("0.05"),
        schedule_dates=None,
    )
    result = calculate_single_bond(_calc(price="98", terms=terms, face="1000"))
    assert result.market_value.value == D("980")
    assert result.dirty_price_per_100.value == D("98")
    assert result.calculated_ytm.value is None
    assert result.calculated_ytm.reason is BondMetricReason.SCHEDULE_MISSING


def test_missing_schedule_with_clean_price_cannot_fabricate_dirty_market_value():
    terms = BondTerms(
        currency="CNY",
        issue_date=date(2026, 1, 1),
        accrual_start_date=date(2026, 1, 1),
        maturity_date=date(2027, 1, 1),
        coupon_type=CouponType.FIXED,
        coupon_rate=D("0.05"),
        schedule_dates=None,
    )
    result = calculate_single_bond(_calc(price="98", basis=PriceBasis.CLEAN, terms=terms))
    assert result.clean_price_per_100.value == D("98")
    assert result.dirty_price_per_100.reason is BondMetricReason.SCHEDULE_MISSING
    assert result.market_value.value is None


def test_unsupported_price_unit_fails_closed_without_unit_guessing():
    result = calculate_single_bond(_calc(price="100", unit="CURRENCY_PER_1_FACE"))
    assert result.market_value.value is None
    assert result.market_value.reason is BondMetricReason.PRICE_UNIT_UNSUPPORTED


def test_quantlib_global_settings_are_restored_after_adapter_call():
    settings = ql.Settings.instance()
    original_date = settings.evaluationDate
    original_ref = settings.includeReferenceDateEvents
    original_today = settings.includeTodaysCashFlows
    try:
        settings.evaluationDate = ql.Date(15, 9, 2025)
        settings.includeReferenceDateEvents = True
        settings.includeTodaysCashFlows = False
        calculate_single_bond(_calc(price=str(D("100") / D("1.05"))))
        assert settings.evaluationDate == ql.Date(15, 9, 2025)
        assert settings.includeReferenceDateEvents is True
        assert settings.includeTodaysCashFlows is False
    finally:
        settings.evaluationDate = original_date
        settings.includeReferenceDateEvents = original_ref
        settings.includeTodaysCashFlows = original_today


def test_ex_coupon_terms_require_explicit_calendar_convention_and_eom_policy():
    with pytest.raises(TypeError):
        BondTerms(
            currency="CNY", issue_date=date(2026, 1, 1), accrual_start_date=date(2026, 1, 1),
            maturity_date=date(2027, 1, 1), coupon_type=CouponType.FIXED, coupon_rate=D("0.05"),
            schedule_dates=(date(2026, 1, 1), date(2027, 1, 1)), ex_coupon_days=5,
        )
    terms = BondTerms(
        currency="CNY", issue_date=date(2026, 1, 1), accrual_start_date=date(2026, 1, 1),
        maturity_date=date(2027, 1, 1), coupon_type=CouponType.FIXED, coupon_rate=D("0.05"),
        schedule_dates=(date(2026, 1, 1), date(2027, 1, 1)), ex_coupon_days=5,
        ex_coupon_calendar=PaymentCalendar.CHINA_SSE,
        ex_coupon_convention=BusinessDayConvention.PRECEDING, ex_coupon_end_of_month=False,
    )
    assert terms.ex_coupon_days == 5


def test_nonfinite_and_extreme_numeric_inputs_are_rejected_before_quantlib():
    with pytest.raises(ValueError):
        _calc(price="NaN")
    with pytest.raises(ValueError):
        _calc(price="1000001")
    with pytest.raises(ValueError):
        _calc(price="100", face="1e19")


@pytest.mark.parametrize("basis", [PriceBasis.CLEAN, PriceBasis.DIRTY])
@pytest.mark.parametrize("schedule", [
    (date(2026, 1, 1), date(2026, 3, 1), date(2026, 9, 1), date(2027, 3, 1)),
    (date(2026, 1, 1), date(2026, 10, 1), date(2027, 4, 1)),
])
def test_actual_actual_bond_without_nominal_reference_periods_never_guesses_coupon(schedule, basis):
    # A 6% semiannual short first coupon is 3*59/181, not 1.0; a long
    # first coupon is 3+3*90/182, not 4.5. Yield frequency does not supply
    # the missing contractual nominal reference periods.
    terms = _terms(coupon="0.06", schedule=schedule, maturity=schedule[-1])
    calculation = _calc(price="100", terms=terms, basis=basis, face="1000", official="0.06",
                        conventions=_conventions(day_count=DayCountConvention.ACTUAL_ACTUAL_BOND,
                                                 frequency=YieldFrequency.SEMIANNUAL))
    result = calculate_single_bond(calculation)
    assert result.official_ytm.value == D("0.06")
    assert result.accrued_per_100.value is None
    assert result.accrued_per_100.reason.value == "ACTUAL_ACTUAL_REFERENCE_PERIOD_MISSING"
    assert result.calculated_ytm.value is None
    assert result.modified_duration.value is None
    assert result.dv01.value is None
    if basis is PriceBasis.DIRTY:
        assert result.market_value.value == D("1000")
        assert result.dirty_price_per_100.value == D("100")
    else:
        assert result.clean_price_per_100.value == D("100")
        assert result.market_value.value is None
    from pam.calculation.bonds.quantlib_adapter import QuantLibAdapterError
    with pytest.raises(QuantLibAdapterError, match="reference period"):
        normalized_cashflows(calculation)


def test_adjusted_redemption_payment_remains_valued_after_unadjusted_maturity():
    maturity = date(2027, 1, 2)  # Saturday; TARGET Following pays Jan 4.
    terms = _terms(coupon="0.06", schedule=(date(2026, 1, 1), maturity), maturity=maturity)
    conventions = _conventions(calendar=PaymentCalendar.TARGET, bdc=BusinessDayConvention.FOLLOWING)
    result = calculate_single_bond(_calc(price="100", terms=terms, conventions=conventions,
                                        settlement=date(2027, 1, 3), face="1000"))
    assert result.market_value.value == D("1000")
    assert result.calculated_ytm.value is not None
    expired = calculate_single_bond(_calc(price="100", terms=terms, conventions=conventions,
                                         settlement=date(2027, 1, 5)))
    assert expired.market_value.value is None
    assert expired.market_value.reason is BondMetricReason.SETTLEMENT_AFTER_MATURITY


def test_normalized_cashflows_ignore_ambient_decimal_precision():
    calculation = _calc(price="100", terms=_terms(coupon="0.05"))
    baseline = normalized_cashflows(calculation)
    with localcontext() as ambient:
        ambient.prec = 1
        assert normalized_cashflows(calculation) == baseline
    _assert_close(baseline[-1][1], D("105"), "1e-12")


def test_input_manifest_binds_original_conventions_revision():
    from dataclasses import replace
    from uuid import UUID
    from pam.core.references import RevisionRef
    calculation = _calc(price="100")
    assert '"conventions_revision_ref"' in calculation.canonical_manifest
    original = calculation.conventions_revision_ref
    changed = replace(calculation, conventions_revision_ref=replace(original, version=2))
    assert calculation.input_hash != changed.input_hash
    for invalid in (None, RevisionRef("holding_revision", UUID(int=9), 1),
                    RevisionRef("bond_instrument_revision", UUID(int=9), None)):
        with pytest.raises((ValueError, TypeError)):
            replace(calculation, conventions_revision_ref=invalid)


def test_final_payment_day_honors_exclusion_of_settlement_cashflows():
    maturity = date(2027, 1, 2)
    result = calculate_single_bond(_calc(
        price="100", terms=_terms(schedule=(date(2026, 1, 1), maturity), maturity=maturity),
        conventions=_conventions(calendar=PaymentCalendar.TARGET,
                                 bdc=BusinessDayConvention.FOLLOWING, include_settlement=False),
        settlement=date(2027, 1, 4),
    ))
    assert result.market_value.value is None
    assert result.market_value.reason is BondMetricReason.SETTLEMENT_AFTER_MATURITY
