"""Offline projection/validation only: no encryption, archive, restore or live IO."""
import json
import sqlite3
from datetime import datetime, date, timezone
from django.db import connection
from pam.market.daily_reference_models import DailyReferenceSnapshot
from pam.market.daily_reference_store import build_payload, digest, request_url
from pam.backup import split_all_sources_contract as contract
from tests.unit.test_daily_reference_parsers import fred


def test_backup_keeps_only_latest_per_feed_and_its_exact_raw_body(strategy_disk):
    from pam.backup.split_contract import TABLES, projection as personal_projection
    from pam.market.models import MarketState
    MarketState.objects.filter(pk=1).update(protection_complete=True,integrity_ok=True,migration_complete=True)
    at = datetime(2026,11,4,10,tzinfo=timezone.utc)
    for day, value in [('2026-11-02', '9'), ('2026-11-03', '10')]:
        body = fred(values=[(day, value),('2026-10-30','8')])
        payload = build_payload('SP500', request_url('SP500',date(2026,11,3),legacy=True),body,
            captured_at=at, requested_date=date(2026,11,3),legacy=True)
        DailyReferenceSnapshot.objects.create(feed_key='SP500',business_date=date.fromisoformat(day),
            payload=payload,payload_hash=digest(payload),captured_at=at)
    with sqlite3.connect(strategy_disk) as database:
        personal = personal_projection(database)
        assert not any('dailyreference' in table for table in TABLES)
        projection = contract.select_projection(database,at.isoformat(),personal)
    tables = projection[0] if isinstance(projection,tuple) else projection['tables']
    rows = contract.records(tables,'market_dailyreferencesnapshot')
    assert len(rows) == 1 and rows[0]['business_date'] == '2026-11-03'
    original = json.loads(rows[0]['payload'])
    assert original['raw_body'].encode() == fred(values=[('2026-11-03','10'),('2026-10-30','8')])
    contract.validate_tables(tables)
    contract.validate_semantics(tables,at.isoformat(),personal)
