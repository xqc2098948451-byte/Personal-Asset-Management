"""The operator entry points reject expired or overlong test windows."""

from datetime import datetime, timedelta, timezone
import json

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


@pytest.mark.parametrize('record', [None, [], {'test_root': None, 'starts_at': 1, 'expires_at': 2}])
def test_malformed_lifetime_is_a_closed_validation_failure(tmp_path, record):
    from pam.config.lifetime import validate_lifetime

    target = tmp_path / 'test-lifetime.json'
    target.write_text(json.dumps(record), encoding='utf-8')
    target.chmod(0o600)
    with pytest.raises(ValueError):
        validate_lifetime(tmp_path, tmp_path)
