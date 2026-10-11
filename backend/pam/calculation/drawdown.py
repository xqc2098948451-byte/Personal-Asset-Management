"""High-water-mark loss magnitude only for explicit eligible investment history."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pam.core.references import EntityRef, SourceRef
from .context import (CalculationContext, CalculatedMetric, InputDate, Reason, MAX_POINTS,
                      arithmetic, make_metric, ordered_refs, require_bool, require_date, require_decimal)


@dataclass(frozen=True)
class SeriesPoint:
    as_of_date: date
    value: Decimal | None

    def __post_init__(self):
        require_date(self.as_of_date)
        if self.value is not None:
            require_decimal(self.value)


@dataclass(frozen=True)
class DrawdownSeries:
    series_ref: EntityRef
    series_kind: str
    points: tuple[SeriesPoint, ...]
    window_start: date
    window_end: date
    adjustment_basis: str
    return_basis: str
    complete: bool
    reliable: bool
    window_complete: bool
    provenance: tuple[EntityRef, ...]

    def __post_init__(self):
        if not isinstance(self.series_ref, EntityRef) or not self.series_ref.entity_type.endswith("_series"):
            raise TypeError("Explicit series identity required.")
        if not isinstance(self.points, tuple) or len(self.points) > MAX_POINTS or any(not isinstance(p, SeriesPoint) for p in self.points):
            raise ValueError("Bounded immutable typed series points required.")
        require_date(self.window_start)
        require_date(self.window_end)
        if self.window_start > self.window_end:
            raise ValueError("Ordered explicit observation window required.")
        for value in (self.series_kind, self.adjustment_basis, self.return_basis):
            if not isinstance(value, str) or not value or len(value) > 128:
                raise ValueError("Bounded explicit series/basis required.")
        for value in (self.complete, self.reliable, self.window_complete):
            require_bool(value)
        object.__setattr__(self, "provenance", ordered_refs(self.provenance))
        if self.series_kind in ("INVESTMENT_NAV", "INVESTMENT_INDEX") and not any(
                isinstance(ref, SourceRef) and ref.entity_type == "market_source" for ref in self.provenance):
            raise ValueError("Eligible investment series requires market source provenance.")
        object.__setattr__(self, "points", tuple(sorted(self.points, key=lambda p: (p.as_of_date, str(p.value)))))


@dataclass(frozen=True)
class DrawdownResult:
    peak_date: date | None
    trough_date: date | None
    loss_magnitude_fraction: CalculatedMetric


def maximum_drawdown(context: CalculationContext, series: DrawdownSeries) -> DrawdownResult:
    if not isinstance(series, DrawdownSeries):
        raise TypeError("DrawdownSeries required.")
    points = series.points
    reason = (Reason.INELIGIBLE_SERIES if series.series_kind not in ("INVESTMENT_NAV", "INVESTMENT_INDEX") else
              Reason.SERIES_UNRELIABLE if not series.reliable else
              Reason.HISTORY_INCOMPLETE if not series.complete or not points else
              Reason.ADJUSTMENT_UNKNOWN if series.adjustment_basis not in ("SPLIT_DIVIDEND_ADJUSTED", "TOTAL_RETURN_ADJUSTED") or series.return_basis != "ADJUSTED_LEVEL" else
              Reason.WINDOW_INCOMPLETE if not series.window_complete or points[0].as_of_date != series.window_start or points[-1].as_of_date != series.window_end else
              Reason.DUPLICATE_SERIES_DATE if len({p.as_of_date for p in points}) != len(points) else
              Reason.INVALID_SERIES_VALUE if any(p.value is None or p.value <= 0 for p in points) else None)
    loss = peak_date = trough_date = None
    if reason is None:
        peak, loss = points[0], Decimal(0)
        peak_date = trough_date = peak.as_of_date
        with arithmetic():
            for point in points:
                if point.value > peak.value:
                    peak = point
                candidate = (peak.value - point.value) / peak.value
                if candidate > loss:
                    loss, peak_date, trough_date = candidate, peak.as_of_date, point.as_of_date
    dates = tuple(InputDate("investment_series", series.series_ref, p.as_of_date) for p in points)
    # At the maximum point bound, serializing every dataclass would exceed the
    # canonical node bound. Pack each point into one dated string, preserving its
    # exact Decimal (canonical trailing-zero form) and ordered date identity.
    payload = {"series_ref": series.series_ref, "series_kind": series.series_kind,
               "window_start": series.window_start, "window_end": series.window_end,
               "adjustment_basis": series.adjustment_basis, "return_basis": series.return_basis,
               "complete": series.complete, "reliable": series.reliable,
               "window_complete": series.window_complete, "provenance": series.provenance,
               "points": tuple(f"{p.as_of_date.isoformat()}:{_value_text(p.value)}" for p in points)}
    metric = make_metric(context, loss, "fraction", dates, (series.series_ref, *series.provenance), inputs=payload, reason=reason)
    if metric.value is None:
        peak_date = trough_date = None
    return DrawdownResult(peak_date, trough_date, metric)


def _value_text(value):
    if value is None:
        return "null"
    text = format(value, "f") if value else "0"
    return text.rstrip("0").rstrip(".") if "." in text else text
