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


@pytest.mark.django_db
def test_private_schedule_and_database_admission_must_match(settings, tmp_path, monkeypatch):
    from pam.jobs.models import SystemSetting
    from pam.market import formal_reference_schedule as schedule

    monkeypatch.setattr(schedule, 'deployment_binding', lambda: (ORIGIN, DATABASE, tmp_path))
    tmp_path.chmod(0o700)
    manifest = schedule.reference_manifest(ORIGIN, DATABASE, SLOT)
    path = tmp_path / schedule.FILENAME
    path.write_text(json.dumps(manifest), encoding='utf-8')
    path.chmod(0o600)
    with pytest.raises(ValueError):
        schedule.require_schedule(SLOT)
    SystemSetting.objects.create(key='formal-reference-schedule-v1', version=1, value=manifest)
    with pytest.raises(ValueError):
        schedule.require_schedule(SLOT)
    SystemSetting.objects.create(key=schedule.SETTING_KEY, version=1, value=manifest)
    assert schedule.require_schedule(SLOT + timedelta(minutes=1)) == SLOT
    with pytest.raises(ValueError):
        schedule.require_schedule(SLOT - timedelta(seconds=1))
    (tmp_path / schedule.STOP_MARKER).touch()
    with pytest.raises(ValueError):
        schedule.require_schedule(SLOT)


def test_eligible_start_keeps_the_original_cadence_and_refuses_catch_up():
    from pam.market.formal_reference_schedule import eligible_start

    assert eligible_start(SLOT + timedelta(seconds=5))
    assert eligible_start(SLOT + timedelta(minutes=30, seconds=5))
    assert not eligible_start(SLOT + timedelta(seconds=65))
    assert not eligible_start(SLOT + timedelta(minutes=5))


def test_monitor_waits_for_a_current_round_and_never_relabels_old_receipts(monkeypatch):
    from pam.market import formal_references as references

    monkeypatch.setattr(references, 'session', lambda key, at: at.date() if key == 'SP500' else None)
    old = {'lane': 'SP500', 'status': 'FAILED', 'scheduled_slot': SLOT, 'source_label': '东方财富'}
    waiting = references.scheduled_reference_lanes([old], at=SLOT, active_from=SLOT)
    assert [row['status'] for row in waiting] == ['PENDING'] * 4
    assert waiting[0]['source_label'] == '新浪财经'
    receipt = {**old, 'status': 'CHANGED', 'source_label': '新浪财经'}
    checked = references.scheduled_reference_lanes([receipt], at=SLOT + timedelta(minutes=1), active_from=SLOT)
    assert {row['lane']: row['status'] for row in checked}['SP500'] == 'CHANGED'
    late = references.scheduled_reference_lanes([receipt], at=SLOT + timedelta(minutes=33), active_from=SLOT)
    assert {row['lane']: row['status'] for row in late}['SP500'] == 'UNKNOWN'
