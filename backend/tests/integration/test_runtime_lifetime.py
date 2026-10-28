"""The operator entry points reject expired or overlong test windows."""

from datetime import datetime, timedelta, timezone

import pytest


def test_seven_day_window_allows_only_its_approved_interval():
    from pam.config.lifetime import check_window

    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(days=7)
    check_window(start, end, start)
    with pytest.raises(ValueError, match='expired'):
        check_window(start, end, end)
    with pytest.raises(ValueError):
        check_window(start, end + timedelta(seconds=1), start)
    with pytest.raises(ValueError):
        check_window(start, end, start - timedelta(seconds=1))
