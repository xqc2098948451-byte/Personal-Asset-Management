from dataclasses import replace
from datetime import date

import pytest

from .helpers import DAY, D, SERIES, SOURCE, context


def series(values=("100", "120", "90", "110"), **changes):
    from pam.calculation.drawdown import DrawdownSeries, SeriesPoint
    points = tuple(SeriesPoint(date(2026, 1, n), D(v) if v is not None else None) for n, v in enumerate(values, 1))
    return DrawdownSeries(**(dict(series_ref=SERIES, series_kind="INVESTMENT_NAV", points=points,
                                  window_start=date(2026, 1, 1), window_end=date(2026, 1, len(values)),
                                  adjustment_basis="SPLIT_DIVIDEND_ADJUSTED", return_basis="ADJUSTED_LEVEL",
                                  complete=True, reliable=True, window_complete=True, provenance=(SOURCE,)) | changes))


def test_known_complete_series_literal_peak_trough_and_nonnegative_loss():
    from pam.calculation.drawdown import maximum_drawdown
    result = maximum_drawdown(context(), series())
    assert result.loss_magnitude_fraction.value == D("0.25")
    assert result.loss_magnitude_fraction.unit == "fraction"
    assert result.peak_date == date(2026, 1, 2)
    assert result.trough_date == date(2026, 1, 3)
    assert len(result.loss_magnitude_fraction.input_dates) == 4


@pytest.mark.parametrize("values", [("1", "2", "3"), ("2", "2", "2"), ("2",)])
def test_no_loss_returns_zero_with_deterministic_anchor_dates(values):
    from pam.calculation.drawdown import maximum_drawdown
    result = maximum_drawdown(context(), series(values))
    assert result.loss_magnitude_fraction.value == D("0")
    assert result.peak_date == result.trough_date == date(2026, 1, 1)


def test_repeated_highs_choose_earliest_equal_peak():
    from pam.calculation.drawdown import maximum_drawdown
    result = maximum_drawdown(context(), series(("100", "120", "120", "60")))
    assert result.peak_date == date(2026, 1, 2) and result.trough_date == date(2026, 1, 4)
    assert result.loss_magnitude_fraction.value == D("0.5")


@pytest.mark.parametrize("changes,reason", [
    ({"complete": False}, "HISTORY_INCOMPLETE"), ({"reliable": False}, "SERIES_UNRELIABLE"),
    ({"window_complete": False}, "WINDOW_INCOMPLETE"), ({"adjustment_basis": "UNKNOWN"}, "ADJUSTMENT_UNKNOWN"),
    ({"adjustment_basis": "UNADJUSTED"}, "ADJUSTMENT_UNKNOWN"), ({"return_basis": "UNKNOWN"}, "ADJUSTMENT_UNKNOWN"),
    ({"window_start": date(2025, 12, 31)}, "WINDOW_INCOMPLETE"),
    ({"series_kind": "PERSONAL_ASSET_TOTAL"}, "INELIGIBLE_SERIES"),
])
def test_ineligible_history_is_null_with_stable_reason(changes, reason):
    from pam.calculation.drawdown import maximum_drawdown
    result = maximum_drawdown(context(), series(**changes))
    assert result.loss_magnitude_fraction.value is None
    assert result.loss_magnitude_fraction.not_evaluated_reason == reason
    assert result.peak_date is None and result.trough_date is None


@pytest.mark.parametrize("conflicting", [False, True])
def test_duplicate_dates_never_compute_known_subset(conflicting):
    from pam.calculation.drawdown import maximum_drawdown
    original = series()
    extra = replace(original.points[0], value=D("999") if conflicting else D("100"))
    result = maximum_drawdown(context(), replace(original, points=(*original.points, extra)))
    assert result.loss_magnitude_fraction.not_evaluated_reason == "DUPLICATE_SERIES_DATE"


@pytest.mark.parametrize("values", [("100", "0", "90"), ("100", "-1", "90"), ("100", None, "90")])
def test_missing_or_nonpositive_values_make_full_drawdown_ne(values):
    from pam.calculation.drawdown import maximum_drawdown
    assert maximum_drawdown(context(), series(values)).loss_magnitude_fraction.not_evaluated_reason == "INVALID_SERIES_VALUE"


def test_series_permutation_same_input_same_result_and_hash():
    from pam.calculation.drawdown import maximum_drawdown
    original = series()
    assert maximum_drawdown(context(), original) == maximum_drawdown(context(), replace(original, points=tuple(reversed(original.points))))


@pytest.mark.parametrize("bad", [1.0, D("NaN"), D("Infinity"), D("1e1000")])
def test_series_decimal_contract_rejects_invalid_values(bad):
    from pam.calculation.drawdown import SeriesPoint
    with pytest.raises((TypeError, ValueError)):
        SeriesPoint(DAY, bad)


def test_series_count_and_explicit_flags_are_bounded():
    original = series()
    with pytest.raises(ValueError):
        replace(original, points=original.points * 2501)
    with pytest.raises(TypeError):
        replace(original, complete=1)


def test_maximum_supported_point_count_can_be_evaluated():
    from datetime import timedelta
    from pam.calculation.drawdown import SeriesPoint, maximum_drawdown
    start = date(2000, 1, 1)
    points = tuple(SeriesPoint(start + timedelta(days=n), D("100")) for n in range(10000))
    original = series(points=points, window_start=start, window_end=points[-1].as_of_date)
    ctx = context(valuation_date=points[-1].as_of_date)
    assert maximum_drawdown(ctx, original).loss_magnitude_fraction.value == D("0")
