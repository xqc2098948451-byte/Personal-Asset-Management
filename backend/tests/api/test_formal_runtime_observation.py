from datetime import datetime, timedelta, timezone
import json

import pytest

from pam.api.formal_runtime_observation import FORMAL_UNITS, read_formal_runtime

NOW = datetime(2026, 11, 25, 13, 55, tzinfo=timezone.utc)
ORIGIN = 'https://formal.example.test'


@pytest.fixture
def receipt(tmp_path):
    row = {
        'kind': 'FormalRuntimeObservationV1', 'origin': ORIGIN, 'sampled_at': NOW.isoformat(),
        'units': {name: 'active' for name in FORMAL_UNITS},
        'https_reachable': True, 'tls_not_after': (NOW + timedelta(days=12)).isoformat(),
        'memory_available_bytes': 3 * 2**30, 'memory_total_bytes': 4 * 2**30,
        'disk_free_bytes': 11 * 2**30, 'disk_total_bytes': 59 * 2**30,
        'storage_guard': 'active', 'stop_requested': False,
    }

    def save():
        file = tmp_path / 'runtime.json'
        file.write_text(json.dumps(row), encoding='utf-8')
        file.chmod(0o600)
    save()
    return tmp_path, row, save


def test_fresh_formal_telemetry_is_bounded_and_separate_from_the_storage_guard(receipt):
    root, row, save = receipt
    row['units']['pam-trial-monitor.service'] = 'active'
    row['secret'] = 'internal'
    save()
    public = read_formal_runtime(root, ORIGIN, now=NOW)
    assert public['status'] == 'HEALTHY'
    assert set(public['units']) == set(FORMAL_UNITS)
    assert public['storage_guard'] == 'active'
    assert public['stop_requested'] is False
    assert not {'secret', 'origin'} & public.keys()


def test_expired_or_mismatched_receipt_cannot_appear_healthy(receipt):
    root, _, _ = receipt
    assert read_formal_runtime(root, ORIGIN, now=NOW + timedelta(minutes=11))['reason'] == 'OBSERVATION_STALE'
    assert read_formal_runtime(root, 'https://another.example.test', now=NOW)['reason'] == 'OBSERVATION_BINDING_MISMATCH'


def test_unknown_numbers_and_first_failed_service_remain_visible(receipt):
    root, row, save = receipt
    row['memory_available_bytes'] = True
    row['units']['pam-formal-db.service'] = 'failed'
    save()
    public = read_formal_runtime(root, ORIGIN, now=NOW)
    assert public['status'] == 'DEGRADED'
    assert public['units']['pam-formal-db.service'] == 'failed'
    assert public['memory_available_bytes'] is None


def test_without_receipt_there_is_no_host_probe(tmp_path):
    assert read_formal_runtime(tmp_path, ORIGIN, now=NOW)['reason'] == 'OBSERVATION_UNAVAILABLE'
    assert list(tmp_path.iterdir()) == []


def test_inactive_protection_and_expired_certificate_do_not_count_as_healthy(receipt):
    root, row, save = receipt
    row['storage_guard'] = 'inactive'
    save()
    assert read_formal_runtime(root, ORIGIN, now=NOW)['reason'] == 'FORMAL_STORAGE_GUARD_INACTIVE'
    row['tls_not_after'] = NOW.isoformat()
    save()
    assert read_formal_runtime(root, ORIGIN, now=NOW)['reason'] == 'FORMAL_TLS_EXPIRED'
