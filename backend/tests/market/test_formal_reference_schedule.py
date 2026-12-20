from datetime import datetime, timedelta, timezone
import json

import pytest


SLOT = datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc)
ORIGIN = 'https://example.org'
DATABASE = 'pam_formal_candidate'


def test_manifest_binds_exact_providers_and_original_half_hour_schedule():
    from pam.market.formal_reference_schedule import reference_manifest, validate_manifest

    manifest = reference_manifest(ORIGIN, DATABASE, SLOT)
    assert manifest['timer'] == '*-*-* *:00,30:05 UTC'
    assert not manifest['catch_up']
    assert set(manifest['sources']) == {'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'}
    assert manifest['sources']['SP500'] == 'https://hq.sinajs.cn/?list=gb_$inx'
    assert manifest['sources']['NASDAQ100'] == 'https://hq.sinajs.cn/?list=gb_$ndx'
    assert validate_manifest(manifest, ORIGIN, DATABASE) == SLOT
    with pytest.raises(ValueError):
        validate_manifest(manifest, ORIGIN, 'pam_formal_other')
    manifest['sources']['SP500'] = 'https://example.org/changed'
    with pytest.raises(ValueError):
        validate_manifest(manifest, ORIGIN, DATABASE)


def test_retired_timer_exits_without_admission_or_database_access():
    from io import StringIO
    from django.core.management import call_command
    from pam.market.formal_reference_schedule import eligible_start

    assert not eligible_start(SLOT + timedelta(seconds=5))
    output = StringIO()
    call_command('run_formal_references', stdout=output)
    assert json.loads(output.getvalue()) == {
        'status': 'SKIPPED', 'reason': 'INTRADAY_REFERENCE_RETIRED', 'requests': 0, 'items': [],
    }


def test_historical_receipts_never_become_active_or_overdue():
    from pam.market.formal_references import scheduled_reference_lanes

    receipts = [dict(lane='SP500', status='FAILED', scheduled_slot=SLOT)]
    assert scheduled_reference_lanes(receipts, at=SLOT + timedelta(minutes=33), active_from=SLOT) == []
    assert scheduled_reference_lanes([], at=SLOT, active_from=SLOT) == []
