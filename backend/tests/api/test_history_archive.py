import json
from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import MagicMock

import pytest
from django.core.management import call_command, CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from pam.api import system_retention as retention
from pam.calculation.context import digest
from pam.calculation.models import InputCapture
from pam.strategy.models import StrategyVersion
from tests.api.test_formal_backup_health import BINDING, DAILY, INITIAL, NOW, RESTORE, write_receipt


def test_inventory_only_selects_and_uses_strict_cutoff(owner, monkeypatch):
    now = NOW.astimezone(timezone.utc)
    strategy = StrategyVersion.objects.get(source='INITIAL')
    for days in (366, 365, 30, 0):
        at = now - timedelta(days=days)
        InputCapture.objects.create(owner=owner, strategy_version=strategy, generation=days,
            valuation_date=at.date(), valuation_at=at, context_manifest='{}', context_hash=digest('{}'),
            manifest='{}', input_hash=digest('{}'), created_at=at)
    monkeypatch.setattr(retention.timezone, 'now', lambda: now)
    out = StringIO()
    with CaptureQueriesContext(connection) as queries:
        call_command('inspect_history_archive', '--dry-run', '--days', '365', stdout=out)
    assert queries and all(q['sql'].lstrip().upper().startswith('SELECT') for q in queries)
    data = json.loads(out.getvalue())
    assert data['dry_run'] and 'owner' not in out.getvalue()
    assert all(set(row) == {'age_field', 'rows', 'older_rows', 'added_30d', 'total_bytes'}
               for row in data['tables'].values())
    table = data['tables'][InputCapture._meta.db_table]
    assert (table['rows'], table['older_rows'], table['added_30d']) == (4, 1, 2)
    if connection.vendor == 'sqlite':
        assert all(t['total_bytes'] is None for t in data['tables'].values())
    assert all(t['verified_age_seconds'] is None for t in data['backup'].values())
    assert InputCapture.objects.count() == 4


@pytest.mark.parametrize('days', ['0', '-1', '36501'])
def test_inventory_rejects_invalid_threshold(days):
    with pytest.raises(CommandError):
        call_command('inspect_history_archive', '--days', days)


def test_postgres_size_is_parameterized_and_optional():
    db = MagicMock(vendor='postgresql')
    cursor = db.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (8192,)
    assert retention._relation_bytes(db, 'history_monthlysnapshot') == 8192
    cursor.execute.assert_called_once_with('SELECT pg_total_relation_size(to_regclass(%s))',
                                           ['history_monthlysnapshot'])
    cursor.fetchone.return_value = (None,)
    assert retention._relation_bytes(db, 'missing') is None


def test_verified_ages_require_bound_evidence(tmp_path, settings, monkeypatch):
    settings.ENVIRONMENT = 'formal'
    settings.PAM_FORMAL_OPERATIONS_ROOT = tmp_path
    settings.ORIGIN = BINDING['origin']
    monkeypatch.setitem(connection.settings_dict, 'NAME', BINDING['database'])
    write_receipt(tmp_path, initial=INITIAL, daily=DAILY, restore=RESTORE)
    ages = retention._backup_ages(NOW)
    assert ages['restore'] == dict(status='VERIFIED', verified_age_seconds=6900)
    assert ages['daily']['verified_age_seconds'] == 17148
    assert ages['independent']['verified_age_seconds'] is None
    later = retention._backup_ages(NOW + timedelta(days=1))
    assert later['restore'] == dict(status='PREVIOUS_VERIFIED', verified_age_seconds=93300)
    assert later['daily']['status'] == 'OVERDUE'
    write_receipt(tmp_path, initial=INITIAL, daily=DAILY, restore=dict(status='FAILED',
        ciphertext_sha256=DAILY['ciphertext_sha256'], finished_at=RESTORE['finished_at']))
    assert retention._backup_ages(NOW)['restore'] == dict(status='FAILED', verified_age_seconds=None)
    settings.ORIGIN = 'wrong'
    assert retention._backup_ages(NOW)['daily']['verified_age_seconds'] is None


def test_backup_clock_keeps_offset_guard():
    from pam.backup.trial_v2 import _business_day
    from pam.config.trial_lifecycle import shanghai_day_iso

    instant = datetime(2026, 12, 31, 16, tzinfo=timezone.utc)
    assert _business_day(instant) == shanghai_day_iso(instant) == '2027-01-01'
    with pytest.raises(ValueError):
        _business_day(instant.replace(tzinfo=None))
