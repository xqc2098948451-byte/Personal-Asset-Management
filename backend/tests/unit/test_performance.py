from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from pam.calculation.performance import calculate_performance, window_start

START = date(2025, 1, 1)


def series(*values, step=1):
    return [(START + timedelta(days=i * step), D(v) if v is not None else None)
            for i, v in enumerate(values)]


def test_eod_link_recovery_and_opening_exclusion():
    points = series(100, 180, 135, 180, 225)
    result = calculate_performance(points, {START: D(50), points[1][0]: D(100)})
    assert result['twr'] == 0
    assert result['max_drawdown'] == D('.4')
    assert result['peak_date'] == START and result['trough_date'] == points[2][0]
    assert result['recovery_date'] == points[4][0] and result['duration_days'] == 4
    assert result['unrecovered_days'] == 0
    pending = calculate_performance(points[:4], {points[1][0]: D(100)})
    assert pending['unrecovered_days'] == 3 and pending['recovery_date'] is None


def test_xirr_actual_dates_and_signed_external_flows():
    points = series(100, 211, step=730)
    result = calculate_performance(points, {START + timedelta(days=365): D(100), points[-1][0]: D(-20)})
    assert result['annualized_mwr'] == D('.1')
    assert result['twr'] == D('.31')
    assert result['max_drawdown'] == 0


def test_multiple_and_missing_roots():
    points = series(100, 1, 10, step=365)
    result = calculate_performance(points, {points[1][0]: D(-230), points[2][0]: D(142)})
    assert result['mwr_reason'] == 'MULTIPLE_ROOTS'
    assert calculate_performance(series(100, 0), {})['mwr_reason'] == 'NO_CONVERGENCE'


def test_many_alternating_external_flows_with_unique_root():
    flows = {START + timedelta(days=i): D((-1) ** i) for i in range(1, 91)}
    result = calculate_performance(series(100, 100, step=365), flows)
    assert result['annualized_mwr'] == 0


@pytest.mark.parametrize('points, reason', [
    ([], 'INSUFFICIENT_POINTS'), (series(1), 'INSUFFICIENT_POINTS'),
    (series(1, 1, step=0), 'INVALID_DATE_SPAN'), (series(0, 1), 'NON_POSITIVE_BASE'),
    (series(10, None, 9), 'MISSING_VALUATION')])
def test_missing(points, reason):
    result = calculate_performance(points, {})
    assert result['not_evaluated_reason'] == reason and result['annualized_mwr'] is None


def test_month_end():
    assert window_start(date(2024, 3, 31), '1M') == date(2024, 2, 29)
    assert window_start(START, 'YTD') == date(2024, 12, 31)


def test_gap_approximation_requires_nonzero_flow_and_evaluated_return():
    points = series(100, 120, 132, step=3)
    gap = START + timedelta(days=1)
    result = calculate_performance(points, {gap: D(10)})
    assert result['twr_is_approximated'] is True and result['twr'] == D('.21')
    exact = calculate_performance(points, {gap: D(0), points[1][0]: D(10)})
    assert exact['twr_is_approximated'] is False and exact['twr'] == result['twr']
    assert calculate_performance(points, {gap: D(130)})['twr_is_approximated'] is False
    assert calculate_performance([], {})['twr_is_approximated'] is False
