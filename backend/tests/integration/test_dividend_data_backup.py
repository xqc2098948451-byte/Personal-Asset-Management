"""Dividend revisions retain originals and replay through archive-local relations."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
from shutil import copyfile
import sqlite3
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

from pam.backup import split_all_sources_contract as contract
from pam.backup.restore import RestoreInvalid
from pam.backup.schema_compat import trusted_migrations
from pam.backup.split_contract import projection as personal_projection
from pam.market.dividend_data_store import profile_from_detail, publish_revision, revision_hash
from pam.market.fund_return_store import archive_evidence
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_dividend_live_collection import detail, SLOT


DATA_TABLE = 'market_dividenddatarevision'
MIGRATION = ('market', '0034_dividend_data_revisions')
PREVIOUS = ('market', '0033_dividend_return_observations')
CALENDAR_MIGRATION = ('market', '0035_trading_calendars')
GOLD_MIGRATION = ('market', '0036_gold_fund_data_revisions')
POST_GOLD = {('market', name) for name in (
    '0037_purchase_notice_override', '0038_chinabond_bank_guards', '0039_fund_portfolio_disclosures')}
CALENDAR_TABLES = set(contract.PORTFOLIO_TABLES) | {'market_calendardocument','market_calendarrevision','market_calendarcheck','market_goldfunddatarevision'}
FIXTURES = Path(__file__).parents[1] / 'fixtures'


def pdf_original(text):
    """A real searchable PDF using Unicode CID text; no extractor substitution."""
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
        NameObject('/Subtype'): NameObject('/Type0'), NameObject('/BaseFont'): NameObject('/HeiseiMin-W3'),
        NameObject('/Encoding'): NameObject('/Identity-H'), NameObject('/DescendantFonts'): ArrayObject([
            DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/CIDFontType0'),
                NameObject('/BaseFont'): NameObject('/HeiseiMin-W3'), NameObject('/CIDSystemInfo'): DictionaryObject({
                    NameObject('/Registry'): NameObject('/Adobe'), NameObject('/Ordering'): NameObject('/Identity')})})])})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({
        NameObject('/F0'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(('BT /F0 10 Tf 50 750 Td <' + text.encode('utf-16be').hex() + '> Tj ET').encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def publish_originals(env, monkeypatch):
    from pam.market.dividend_benchmarks import history_url, parse_history
    from pam.market.dividend_fee_parser import parse_fee
    from pam.market.fund_return_parsers import extract_report_pdf
    from pam.market.models import MarketState

    monkeypatch.setattr('django.utils.timezone.now', lambda: SLOT)
    captured = datetime(2026, 11, 6, 16, 30, tzinfo=timezone.utc)
    body = detail('009051').replace(b'2026-11-06', b'2026-11-07')
    profiles = []
    for original in (body, body.replace(b'1.2345', b'1.2500')):
        evidence = archive_evidence(body=original,
            url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=7756',
            captured_at=captured, store=env['store'], write_guard=lambda: None)
        payload = profile_from_detail('009051', original, observed_on=captured.astimezone(ZoneInfo('Asia/Shanghai')).date())
        profiles.append(publish_revision('PROFILE', '009051', payload, evidence, observed_at=captured))
    source = json.loads((FIXTURES / 'dividend_fees/provenance.json').read_text(encoding='utf-8'))['records'][0]
    fee_body = pdf_original((FIXTURES / 'dividend_fees/009051.txt').read_text(encoding='utf-8'))
    fee_evidence = archive_evidence(body=fee_body, url=source['document_url'], captured_at=captured,
        store=env['store'], write_guard=lambda: None)
    fee_payload = parse_fee('009051', extract_report_pdf(fee_body), row=source['row'], body_sha256=sha256(fee_body).hexdigest())
    fee = publish_revision('FEE', '009051', fee_payload, fee_evidence, observed_at=captured)
    history = json.loads((FIXTURES / 'dividend-h00922-official-2026.json').read_bytes())
    history['data'] = [row for row in history['data'] if '20260616' <= row['tradeDate'] <= '20260930']
    benchmark_body = json.dumps(history, ensure_ascii=False).encode()
    benchmark_at = datetime(2026, 9, 30, 16, 30, tzinfo=timezone.utc)
    benchmark_evidence = archive_evidence(body=benchmark_body, url=history_url('H00922', '2026Q3'),
        captured_at=benchmark_at, store=env['store'], write_guard=lambda: None)
    benchmark_payload = parse_history(benchmark_body, code='H00922', period='2026Q3',
        observed_on=benchmark_at.astimezone(ZoneInfo('Asia/Shanghai')).date())
    benchmark = publish_revision('BENCHMARK', 'H00922:2026Q3', benchmark_payload,
        benchmark_evidence, observed_at=benchmark_at)
    MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    with sqlite3.connect(env['db']) as database:
        personal = personal_projection(database)
        tables = contract.select_projection(database, (SLOT + timedelta(minutes=1)).isoformat(), personal)[0]
    return tables, personal, profiles, fee, benchmark


def test_all_dividend_revision_kinds_replay_and_restore_with_original_history(env, market_template, tmp_path, monkeypatch):
    tables, personal, profiles, fee, benchmark = publish_originals(env, monkeypatch)
    assert DATA_TABLE in tables, 'Operational dividend revisions must enter the market projection'
    assert len(contract.records(tables, DATA_TABLE)) == 4
    cutoff = (SLOT + timedelta(minutes=1)).isoformat()
    originals = {row['content_hash']: env['store'].read(row['content_hash'])
                 for row in contract.records(tables, 'market_rawbody')}
    with connection.execute_wrapper(lambda execute, sql, params, many, context: pytest.fail('Archive validation queried the live database')):
        contract.validate_semantics(tables, cutoff, personal)
        contract.validate_body_provenance(tables, originals.__getitem__, cutoff)
    restored = tmp_path / 'dividend-data-restored.sqlite3'
    copyfile(market_template, restored)
    with sqlite3.connect(restored) as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('PRAGMA recursive_triggers=ON')
        before = personal_projection(database)
        contract.import_projection(database, tables)
        assert contract.read_tables(database) == tables
        assert personal_projection(database) == before
        assert database.execute('PRAGMA foreign_key_check').fetchall() == []
        assert database.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert database.execute('SELECT count(*) FROM market_dividenddatarevision').fetchone() == (4,)
        with pytest.raises(sqlite3.IntegrityError):
            database.execute('UPDATE market_dividenddatarevision SET kind="PROFILE"')


def test_original_wide_benchmark_evidence_survives_backup_replay(env):
    from pam.backup.dividend_data import validate_originals
    from pam.market.dividend_benchmarks import ENDPOINT, parse_history

    body = (FIXTURES / 'dividend-h00922-official-2026.json').read_bytes()
    url = ENDPOINT + '?indexCode=H00922&startDate=20251231&endDate=20260930'
    captured = datetime(2026, 11, 7, 3, tzinfo=timezone.utc)
    payload = parse_history(body, code='H00922', period='2026Q3', observed_on=captured.date(), request_url=url)
    evidence = archive_evidence(body=body, url=url, captured_at=captured, store=env['store'], write_guard=lambda: None)
    revision = publish_revision('BENCHMARK', 'H00922:2026Q3', payload, evidence, observed_at=captured)
    assert revision.evidence.request_url == url
    assert revision.payload['base_date'] == '2026-06-30'
    validate_originals({DATA_TABLE: {revision.pk: revision}}, env['store'].read)


def test_detached_evidence_and_rehashed_payload_tampering_cannot_pass_backup_replay(env, monkeypatch):
    tables, personal, profiles, fee, benchmark = publish_originals(env, monkeypatch)
    assert DATA_TABLE in tables, 'Operational dividend revisions must enter the market projection'
    cutoff = (SLOT + timedelta(minutes=1)).isoformat()
    detached = deepcopy(tables)
    detached[DATA_TABLE]['rows'][0][detached[DATA_TABLE]['columns'].index('evidence_id')] = uuid4().hex
    with pytest.raises(RestoreInvalid):
        contract.validate_semantics(detached, cutoff, personal)
    # Keep each payload internally valid and rehash it: only original replay can
    # detect the fabricated official name, legal excerpt or index display name.
    for original, field in ((profiles[0], 'fund_name'), (fee, 'legal_fee_excerpt'), (benchmark, 'name')):
        changed = deepcopy(tables)
        columns = changed[DATA_TABLE]['columns']
        row = next(row for row in changed[DATA_TABLE]['rows'] if row[0] == original.pk.hex)
        payload = json.loads(row[columns.index('payload')])
        payload[field] = 'fabricated official text'
        row[columns.index('payload')] = json.dumps(payload, ensure_ascii=False)
        row[columns.index('payload_hash')] = revision_hash(original.kind, original.key, payload, original.evidence)
        contract.validate_semantics(changed, cutoff, personal)
        with pytest.raises(RestoreInvalid):
            contract.validate_body_provenance(changed, env['store'].read, cutoff)
    with pytest.raises(RestoreInvalid):
        contract.validate_body_provenance(tables, lambda identity: b'changed original', cutoff)


def test_old_dividend_schema_is_a_valid_prefix_but_dependency_holes_are_rejected(env):
    current = set(MigrationLoader(None).disk_migrations)
    encode = lambda values: [list(value) for value in sorted(values)]
    assert trusted_migrations(encode(current - POST_GOLD - {MIGRATION,CALENDAR_MIGRATION,GOLD_MIGRATION}))
    assert trusted_migrations(encode(current - POST_GOLD - {MIGRATION, PREVIOUS,CALENDAR_MIGRATION,GOLD_MIGRATION}))
    assert not trusted_migrations(encode(current - {PREVIOUS}))
    with sqlite3.connect(env['db']) as database:
        tables = contract.read_tables(database)
    assert DATA_TABLE in tables
    legacy = {table: value for table, value in tables.items() if table not in CALENDAR_TABLES|{DATA_TABLE}}
    contract.validate_tables(legacy)
    # Empty newly installed table cannot excuse omitting its required ancestor.
    missing = {table: value for table, value in tables.items() if table != 'market_dividendreturnobservation'}
    with pytest.raises(RestoreInvalid):
        contract.validate_tables(missing)
    malformed = deepcopy(tables)
    malformed[DATA_TABLE]['columns'] = malformed[DATA_TABLE]['columns'][:-1]
    with pytest.raises(RestoreInvalid):
        contract.validate_tables(malformed)


@pytest.mark.parametrize('missing_heading', [False, True])
def test_combined_fee_replay_accepts_legacy_null_and_versioned_rate_on_same_original(env, missing_heading):
    import re
    from pam.backup.dividend_data import validate_originals
    from pam.market.dividend_fee_parser import COMPREHENSIVE_PARSER_VERSION, COMPREHENSIVE_V2, parse_fee
    from pam.market.fund_announcements import extract_pdf

    source = next(row for row in json.loads((FIXTURES / 'dividend_fees/provenance.json').read_text(encoding='utf-8'))['records']
                  if row['code'] == '020456')
    fixture = (FIXTURES / 'dividend_fees/020456.txt').read_text(encoding='utf-8')
    if missing_heading:
        fixture = re.sub(r'平安上证红利低波动指数\s+A(?=\s+基金运作综合费率)', '未标注份额', fixture)
    body = pdf_original(fixture)
    evidence = archive_evidence(body=body, url=source['document_url'], captured_at=SLOT,
                                store=env['store'], write_guard=lambda: None)
    text = extract_pdf(body)
    code = '020457' if missing_heading else '020456'
    old = parse_fee(code, text, row=source['row'], body_sha256=evidence.body_id,
        legacy=not missing_heading, parser_version=COMPREHENSIVE_V2 if missing_heading else None)
    new = parse_fee(code, text, row=source['row'], body_sha256=evidence.body_id)
    assert old['comprehensive_rate'] is None
    assert new['comprehensive_rate'] == ('1.07' if missing_heading else '0.67')
    assert new['comprehensive_parser_version'] == (COMPREHENSIVE_PARSER_VERSION if missing_heading else COMPREHENSIVE_V2)
    rows = [publish_revision('FEE', code, payload, evidence, observed_at=SLOT) for payload in (old, new)]
    validate_originals({DATA_TABLE: {row.pk: row for row in rows}}, env['store'].read)


def test_operational_dividend_data_always_selects_the_full_source_contract(env, monkeypatch):
    from pam.backup.split_market import _snapshot_contract
    publish_originals(env, monkeypatch)
    with sqlite3.connect(env['db']) as database:
        assert _snapshot_contract(database).SCHEMA_VERSION == 2


def test_unparsed_dividend_original_still_selects_a_backup_with_its_evidence(env, monkeypatch):
    from pam.backup.split_market import _snapshot_contract
    monkeypatch.setattr('django.utils.timezone.now', lambda: SLOT)
    evidence = archive_evidence(body=b'%PDF-unreadable-official-original',
        url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1549489',
        captured_at=SLOT, store=env['store'], write_guard=lambda: None)
    with sqlite3.connect(env['db']) as database:
        selected_contract = _snapshot_contract(database)
        assert selected_contract.SCHEMA_VERSION == 2
        tables = selected_contract.select_projection(database, (SLOT + timedelta(minutes=1)).isoformat(),
            personal_projection(database))[0]
    assert evidence.pk.hex in {row['id'] for row in contract.records(tables, 'market_fundreturnevidence')}
    assert evidence.body_id in {row['content_hash'] for row in contract.records(tables, 'market_rawbody')}


def test_manifest_cannot_claim_a_new_schema_without_its_revision_table(env, monkeypatch):
    from pam.backup.split_market import _validate_projection
    publish_originals(env, monkeypatch)
    with sqlite3.connect(env['db']) as database:
        personal = personal_projection(database)
        tables, vector, exceptions, projection = contract.select_projection(
            database, (SLOT + timedelta(minutes=1)).isoformat(), personal)
    manifest = dict(schema_version=2, migrations=[list(key) for key in sorted(MigrationLoader(None).disk_migrations)],
        projection=projection, date_vector=vector, exceptions=exceptions,
        retention_state='PARTIAL_PROTECTED' if exceptions else 'LATEST_ONLY')
    _validate_projection(manifest, tables, personal)
    missing = deepcopy(tables)
    del missing[DATA_TABLE]
    missing_manifest = deepcopy(manifest)
    for field in ('source_counts', 'omitted_counts', 'source_table_hashes'):
        del missing_manifest['projection'][field][DATA_TABLE]
    with pytest.raises(RestoreInvalid):
        _validate_projection(missing_manifest, missing, personal)
    old_manifest = deepcopy(manifest)
    old_manifest['migrations'].remove(list(MIGRATION))
    with pytest.raises(RestoreInvalid):
        _validate_projection(old_manifest, tables, personal)
    missing_manifest['migrations'].remove(list(MIGRATION))
    for migration in POST_GOLD | {GOLD_MIGRATION, CALENDAR_MIGRATION}:
        missing_manifest['migrations'].remove(list(migration))
    for table in CALENDAR_TABLES:
        del missing[table]
        for field in ('source_counts', 'omitted_counts', 'source_table_hashes'):
            del missing_manifest['projection'][field][table]
    _validate_projection(missing_manifest, missing, personal)


def test_actual_pre_revision_database_restores_into_current_schema(env, market_template, tmp_path):
    from django.db.migrations.executor import MigrationExecutor
    # 0038 is irreversible. Construct an actual historical database forward.
    old_path = tmp_path / 'before-dividend-revisions.sqlite3'
    connection.close()
    original = connection.settings_dict['NAME']
    connection.settings_dict['NAME'] = str(old_path)
    try:
        executor = MigrationExecutor(connection)
        targets = [key for key in executor.loader.graph.leaf_nodes() if key[0] != 'market']
        executor.migrate([*targets, PREVIOUS])
    finally:
        connection.close()
        connection.settings_dict['NAME'] = original
    with sqlite3.connect(old_path) as database:
        before = contract.read_tables(database)
        recorded = database.execute('SELECT app,name FROM django_migrations ORDER BY app,name').fetchall()
    assert DATA_TABLE not in before
    assert trusted_migrations([list(key) for key in recorded])
    contract.validate_tables(before)
    restored = tmp_path / 'old-dividend-restored.sqlite3'
    copyfile(market_template, restored)
    with sqlite3.connect(restored) as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(database, before)
        after = contract.read_tables(database)
        assert after.pop(DATA_TABLE)['rows'] == []
        for table in CALENDAR_TABLES:assert after.pop(table)['rows']==[]
        assert after == before
        assert database.execute('PRAGMA foreign_key_check').fetchall() == []
