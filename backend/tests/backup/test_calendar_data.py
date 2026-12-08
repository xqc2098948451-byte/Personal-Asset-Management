"""Official calendar history closes over original bytes without live ORM reads."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import importlib.util
import json
from shutil import copyfile
import sqlite3
from uuid import uuid4

import pytest
from django.db import connection
from django.db.migrations.loader import MigrationLoader

from pam.backup import split_all_sources_contract as contract
from pam.backup.restore import RestoreInvalid
from pam.backup.schema_compat import PURCHASE_OVERRIDE_MIGRATION, trusted_migrations
from pam.backup.split_contract import projection as personal_projection
from pam.market import calendar_store
from pam.market.calendar_cn import parse_cn
from pam.market.calendar_contracts import digest, normalize_metadata
from tests.collector.test_retention_foundation import env, market_template
from tests.market.test_calendar_cn import annual, document
from tests.market.test_calendar_store import AT, URL


MIGRATION = ('market', '0035_trading_calendars')
GOLD_MIGRATION = ('market', '0036_gold_fund_data_revisions')
SUFFIX = ('market_goldfunddatarevision',)
TABLES = ('market_calendardocument', 'market_calendarrevision', 'market_calendarcheck')
ARCHIVE_AT = max(AT, datetime.now(timezone.utc)) + timedelta(minutes=1)
CUTOFF = ARCHIVE_AT.isoformat()


@pytest.fixture(autouse=True)
def fixed_pin_clock(monkeypatch):
    # The archive cutoff is fixed at module import; wall-clock pin defaults
    # otherwise drift beyond it when this file follows longer parser tests.
    from pam.market.models import RetentionPin
    monkeypatch.setattr(RetentionPin._meta.get_field('created_at'),'_get_default',lambda:AT)


def calendar_api():
    assert importlib.util.find_spec('pam.backup.calendar_data') is not None, 'Calendar backup closure is missing'
    from pam.backup import calendar_data
    return calendar_data


def seed(env, monkeypatch):
    monkeypatch.setattr('django.utils.timezone.now', lambda: AT)
    first_body = annual('sse').encode()
    first_meta = parse_cn('sse', URL, first_body, AT)
    first = calendar_store.archive_document('sse', URL, first_body, AT, env['store'], lambda: None,
        {'calendar': first_meta})
    a = calendar_store.publish_revision('cn_sse', 2026, calendar_store.make_payload('cn_sse', 2026, [first]),
        AT, lambda: None, store=env['store'])
    notice_url = URL.replace('10802507', '10802508')
    notice_body = document('sse', '关于2026年临时休市安排的公告',
        ['上海证券交易所2026年11月9日休市，11月10日起照常开市。'], '2026-11-07').encode()
    notice = calendar_store.archive_document('sse', notice_url, notice_body, AT + timedelta(seconds=1),
        env['store'], lambda: None, {'calendar': parse_cn('sse', notice_url, notice_body, AT)})
    b = calendar_store.publish_revision('cn_sse', 2026, calendar_store.make_payload('cn_sse', 2026, [first, notice]),
        AT + timedelta(seconds=2), lambda: None, store=env['store'])
    again = calendar_store.publish_revision('cn_sse', 2026, calendar_store.make_payload('cn_sse', 2026, [first]),
        AT + timedelta(seconds=3), lambda: None, store=env['store'])
    failed = calendar_store.archive_document('sse', 'https://www.sse.com.cn/disclosure/dealinstruc/closed/list/',
        b'<html>truncated official listing', AT, env['store'], lambda: None, {})
    calendar_store.record_check(slot_at=AT, source_key='sse', url=URL, status='SUCCESS', checked_at=AT,
        document=first, revision=a, write_guard=lambda: None)
    calendar_store.record_check(slot_at=AT, source_key='sse', url=failed.request_url, status='FAILED',
        checked_at=AT, reason='CALENDAR_PARSE_FAILED', document=failed, write_guard=lambda: None)
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    return first, notice, failed, (a, b, again)


def projection(env):
    with sqlite3.connect(env['db']) as database:
        personal = personal_projection(database)
        tables, vector, exceptions, details = contract.select_projection(database, CUTOFF, personal)
    return tables, personal, details, vector, exceptions


def test_calendar_backup_closure_exists():
    assert set(calendar_api().TABLES) == set(TABLES)


@pytest.mark.parametrize('status', ['SUCCESS', 'FAILED'])
def test_nasdaq_listing_backup_distinguishes_validated_success_from_archived_error(env, status):
    from pam.market.calendar_contracts import NASDAQ_HEADLINES_RPC, NASDAQ_HEADLINES_REQUEST

    request = dict(method='POST', data=dict(NASDAQ_HEADLINES_REQUEST))
    body = b'<html>Verification required</html>'
    document = calendar_store.archive_document('nasdaq', NASDAQ_HEADLINES_RPC, body, AT,
        env['store'], lambda: None, {'request': request})
    calendar_store.record_check(slot_at=AT, source_key='nasdaq', url=NASDAQ_HEADLINES_RPC,
        request_key=digest(request), status=status, checked_at=AT, document=document,
        reason='CALENDAR_SOURCE_CHECK_FAILED' if status == 'FAILED' else 'CALENDAR_SOURCE_CHECKED',
        write_guard=lambda: None)
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    tables, personal, _, _, _ = projection(env)
    contract.validate_semantics(tables, CUTOFF, personal)
    if status == 'SUCCESS':
        with pytest.raises(RestoreInvalid, match='Calendar original cannot replay'):
            contract.validate_body_provenance(tables, env['store'].read, CUTOFF)
    else:
        contract.validate_body_provenance(tables, env['store'].read, CUTOFF)


def test_history_failed_originals_and_pins_are_projected_with_archive_local_replay(env, monkeypatch):
    originals = seed(env, monkeypatch)
    tables, personal, _, _, _ = projection(env)
    assert all(table in tables for table in TABLES), 'Calendar history must enter MARKET projection'
    assert [len(contract.records(tables, table)) for table in TABLES] == [3, 3, 2]
    bodies = {row['body_id'] for row in contract.records(tables, TABLES[0])}
    assert bodies <= {row['content_hash'] for row in contract.records(tables, 'market_rawbody')}
    pins = contract.records(tables, 'market_retentionpin')
    assert all(any(pin['target_identity'] == body and pin['owner_id'] == 'OFFICIAL_CALENDAR_HISTORY' for pin in pins) for body in bodies)
    assert originals[3][0].payload_hash == originals[3][2].payload_hash
    raw = {body: env['store'].read(body) for body in bodies}
    with connection.execute_wrapper(lambda *args: pytest.fail('Archive validation queried live ORM')):
        contract.validate_semantics(tables, CUTOFF, personal)
        contract.validate_body_provenance(tables, raw.__getitem__, CUTOFF)


def test_calendar_import_replays_all_activations_under_native_guards_without_changing_personal(env, market_template, tmp_path, monkeypatch):
    seed(env, monkeypatch)
    tables, _, _, _, _ = projection(env)
    assert all(table in tables for table in TABLES), 'Calendar history must enter MARKET projection'
    target = tmp_path / 'calendar-import.scratch.sqlite3'
    copyfile(market_template, target)
    with sqlite3.connect(target) as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('PRAGMA recursive_triggers=ON')
        before = personal_projection(database)
        contract.import_projection(database, tables)
        assert contract.read_tables(database) == tables
        assert personal_projection(database) == before
        assert database.execute('PRAGMA foreign_key_check').fetchall() == []
        assert database.execute('SELECT count(*) FROM market_calendarrevision').fetchone() == (3,)
        with pytest.raises(sqlite3.IntegrityError): database.execute('DELETE FROM market_calendardocument')


@pytest.mark.parametrize('change', ['missing_doc', 'missing_pin', 'future_pin', 'future_check', 'rehashed_metadata', 'body_changed'])
def test_calendar_tampering_or_detached_history_is_rejected(env, monkeypatch, change):
    first, _, _, _ = seed(env, monkeypatch)
    tables, personal, _, _, _ = projection(env)
    assert all(table in tables for table in TABLES), 'Calendar history must enter MARKET projection'
    changed = deepcopy(tables)
    reader = env['store'].read
    if change == 'missing_doc':
        changed[TABLES[0]]['rows'] = [row for row in changed[TABLES[0]]['rows'] if row[0] != first.pk.hex]
    elif change == 'missing_pin': changed['market_retentionpin']['rows'] = []
    elif change == 'future_pin':
        column = changed['market_retentionpin']['columns'].index('created_at')
        for row in changed['market_retentionpin']['rows']: row[column] = (ARCHIVE_AT + timedelta(days=1)).isoformat()
    elif change == 'future_check':
        changed[TABLES[2]]['rows'][0][changed[TABLES[2]]['columns'].index('checked_at')] = (ARCHIVE_AT + timedelta(days=1)).isoformat()
    elif change == 'rehashed_metadata':
        columns = changed[TABLES[0]]['columns']
        row = next(row for row in changed[TABLES[0]]['rows'] if row[0] == first.pk.hex)
        value = json.loads(row[columns.index('metadata')])
        value[0]['closed_dates'].append('2026-11-12')
        value[0]['closed_dates'].sort()
        row[columns.index('metadata')] = json.dumps(value)
        row[columns.index('metadata_hash')] = calendar_store._metadata_hash('sse', URL, first.body_id, value)
        # Remove dependent revisions/checks so only source replay detects this.
        changed[TABLES[1]]['rows'] = []
        changed[TABLES[2]]['rows'] = []
    else: reader = lambda identity: b'altered original'
    with pytest.raises(RestoreInvalid):
        contract.validate_semantics(changed, CUTOFF, personal)
        contract.validate_body_provenance(changed, reader, CUTOFF)


def test_calendar_schema_is_an_optional_whole_suffix_and_selects_full_projection(env, monkeypatch):
    from pam.backup.split_market import _snapshot_contract, _validate_projection
    current = set(MigrationLoader(None).disk_migrations)
    encode = lambda values: [list(value) for value in sorted(values)]
    assert trusted_migrations(encode(current - {MIGRATION, GOLD_MIGRATION, PURCHASE_OVERRIDE_MIGRATION}))
    assert not trusted_migrations(encode(current - {('market', '0034_dividend_data_revisions')}))
    seed(env, monkeypatch)
    tables, personal, details, vector, exceptions = projection(env)
    assert all(table in tables for table in TABLES), 'Calendar history must enter MARKET projection'
    legacy = {key: value for key, value in tables.items() if key not in TABLES+SUFFIX}
    contract.validate_tables(legacy)
    broken = {key: value for key, value in tables.items() if key != TABLES[0]}
    with pytest.raises(RestoreInvalid): contract.validate_tables(broken)
    with sqlite3.connect(env['db']) as database: assert _snapshot_contract(database).SCHEMA_VERSION == 2
    manifest = dict(schema_version=2, migrations=encode(current), projection=details,
        date_vector=vector, exceptions=exceptions, retention_state='PARTIAL_PROTECTED')
    _validate_projection(manifest, tables, personal)
    mismatch = deepcopy(manifest)
    mismatch['migrations'].remove(list(MIGRATION))
    with pytest.raises(RestoreInvalid): _validate_projection(mismatch, tables, personal)


def test_failed_listing_alone_selects_projection_and_keeps_original(env, monkeypatch):
    from pam.backup.split_market import _snapshot_contract
    monkeypatch.setattr('django.utils.timezone.now', lambda: AT)
    failed = calendar_store.archive_document('sse', 'https://www.sse.com.cn/disclosure/dealinstruc/closed/list/',
        b'<html>unparsed listing', AT, env['store'], lambda: None, {})
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    with sqlite3.connect(env['db']) as database: assert _snapshot_contract(database).SCHEMA_VERSION == 2
    tables = projection(env)[0]
    assert failed.pk.hex in {row['id'] for row in contract.records(tables, TABLES[0])}


def test_unparsed_and_parsed_rows_can_share_one_original_without_reinterpreting_capture(env, monkeypatch):
    first, _, _, _ = seed(env, monkeypatch)
    capture = calendar_store.archive_document('sse', URL, env['store'].read(first.body_id), AT,
        env['store'], lambda: None, {})
    assert capture.pk != first.pk and capture.body_id == first.body_id
    tables, personal, _, _, _ = projection(env)
    raw = {row['content_hash']: env['store'].read(row['content_hash'])
           for row in contract.records(tables, 'market_rawbody')}
    with connection.execute_wrapper(lambda *args: pytest.fail('Archive validation queried live ORM')):
        contract.validate_semantics(tables, CUTOFF, personal)
        contract.validate_body_provenance(tables, raw.__getitem__, CUTOFF)


def test_old_projection_imports_with_empty_calendar_suffix_and_unchanged_personal(env, market_template, tmp_path):
    with sqlite3.connect(env['db']) as database: tables = contract.read_tables(database)
    old = {table: value for table, value in tables.items() if table not in TABLES+SUFFIX}
    contract.validate_tables(old)
    target = tmp_path / 'old-calendar-prefix.scratch.sqlite3'
    copyfile(market_template, target)
    with sqlite3.connect(target) as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('PRAGMA recursive_triggers=ON')
        before = personal_projection(database)
        contract.import_projection(database, old)
        actual = contract.read_tables(database)
        for table in TABLES+SUFFIX: assert actual.pop(table)['rows'] == []
        assert actual == old and personal_projection(database) == before
        assert database.execute('PRAGMA foreign_key_check').fetchall() == []


def test_cfets_listing_post_request_identity_survives_backup_and_shape_tampering_fails(env, monkeypatch):
    monkeypatch.setattr('django.utils.timezone.now', lambda: AT)
    url = 'https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents'
    request = {'method': 'POST', 'data': {'channelId': '2860', 'pageSize': '100', 'pageNo': '1'}}
    body = b'{"head":{"rep_code":"200"},"data":{"total":0,"pageTotalSize":0},"records":[]}'
    doc = calendar_store.archive_document('chinamoney', url, body, AT, env['store'], lambda: None,
        {'request': request})
    calendar_store.record_check(slot_at=AT, source_key='chinamoney', url=url, request_key=digest(request),
        status='SUCCESS', checked_at=AT, document=doc, write_guard=lambda: None)
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    tables, personal, _, _, _ = projection(env)
    check, = contract.records(tables, TABLES[2])
    assert check['request_key'] == digest(request)
    contract.validate_body_provenance(tables, {doc.body_id: body}.__getitem__, CUTOFF)
    changed = deepcopy(tables)
    columns = changed[TABLES[0]]['columns']
    headers = {'request': {'method': 'POST', 'data': {'channelId': '2860', 'pageSize': '100', 'pageNo': '2'}}}
    row = changed[TABLES[0]]['rows'][0]
    row[columns.index('headers')] = json.dumps(headers)
    row[columns.index('metadata_hash')] = calendar_store._metadata_hash('chinamoney', url, doc.body_id, [], headers['request'])
    with pytest.raises(RestoreInvalid): contract.validate_semantics(changed, CUTOFF, personal)


def test_nyse_real_multiyear_original_replays_early_closes_through_dispatcher(env):
    from pam.market.calendar_sources import parse_document
    from tests.market.test_calendar_us import NYSE, NYSE_URL

    body = NYSE.encode()
    values = parse_document('nyse', NYSE_URL, body, at=AT)
    doc = calendar_store.archive_document('nyse', NYSE_URL, body, AT, env['store'], lambda: None,
        {'calendar': values, 'request': {'method': 'GET', 'data': {}}})
    row = calendar_store.publish_revision('us_nyse', 2027, calendar_store.make_payload('us_nyse', 2027, [doc]),
        AT, lambda: None, store=env['store'])
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    tables, personal, _, _, _ = projection(env)
    assert row.payload['early_closes'] == {'2027-11-26': '13:00'}
    with connection.execute_wrapper(lambda *args: pytest.fail('Archive validation queried live ORM')):
        contract.validate_semantics(tables, CUTOFF, personal)
        contract.validate_body_provenance(tables, {doc.body_id: body}.__getitem__, CUTOFF)
