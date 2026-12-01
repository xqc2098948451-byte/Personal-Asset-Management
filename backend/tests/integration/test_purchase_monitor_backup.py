from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3

import pytest

from pam.backup import split_all_sources_contract as backup
from pam.backup.restore import RestoreInvalid
from pam.backup.split_contract import projection as personal_projection
from pam.market import purchase_monitor_store as monitor
from pam.market.contracts import canonical
from pam.market.evidence import archive
from pam.market.fund_disclosure_store import OWNER, current_events, select_current_constraint
from pam.market.registry import register_source
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_dividend_data_backup import pdf_original


NOW = datetime(2026, 11, 22, 10, tzinfo=timezone.utc)
PARENT = '160719'
TITLE = '关于示例基金暂停申购业务的公告'
BODY = ('公告送出日期：2026年11月18日。基金主代码 160719。'
        '本基金管理人决定自2026年11月19日起暂停办理本基金申购业务。')


def originals(env, *, doc_id=123456, title=TITLE, content=BODY, at=NOW):
    from pam.market.purchase_monitor_scope import universe
    catalogue = dict(fundCode=PARENT, fundId=universe()[PARENT]['fund_id'], reportName=title,
                     reportSendDate='2026-11-18', uploadInfoId=doc_id, tableName='PDF')
    catalogue_body = json.dumps(dict(aaData=[catalogue], iTotalRecords=1, iTotalDisplayRecords=1)).encode()
    body = pdf_original(content)
    spec = monitor.monitor_spec('CATALOG', PARENT)
    cat = archive(register_source(spec), env['store'], catalogue_body, fetched_at=at,
                  mime_type='application/json', request_path=spec.paths[0], parser_version=monitor.RAW_PARSER)
    spec = monitor.monitor_spec('DOCUMENT', PARENT)
    ev = archive(register_source(spec), env['store'], body, fetched_at=at,
                 mime_type='application/pdf', request_path=spec.paths[0], parser_version=monitor.RAW_PARSER)
    return body, catalogue, catalogue_body, ev, cat


def publish(env, *, doc_id=123456):
    body, catalogue, raw_catalogue, evidence, catalog_evidence = originals(env, doc_id=doc_id)
    row = monitor.publish_notice(PARENT, body, catalogue, evidence=evidence,
                                 catalog_evidence=catalog_evidence, owners=env['owners'])
    return row, body, raw_catalogue


def test_archive_replays_monitor_pdf_and_keeps_its_evidence_out_of_execution(env):
    row, body, raw_catalogue = publish(env)
    assert row.kind == monitor.KIND
    assert row.payload['kind'] == monitor.PAYLOAD_KIND
    assert current_events(at=NOW) == []
    assert row.payload['disposition'] == 'PARSED'
    assert [(e['operation'], e['effect']) for e in row.payload['events']] == [('PURCHASE', 'SUSPENDED')]
    assert publish(env)[0].pk == row.pk
    assert publish(env, doc_id=123457)[0].pk != row.pk
    assert set(env['m'].RetentionPin.objects.filter(owner_id=OWNER, reference=str(row.pk)).values_list(
        'target_identity', flat=True)) == {row.evidence.body_id, row.catalog_evidence.body_id}
    monitor.validate_original(row, body, raw_catalogue)
    env['m'].MarketState.objects.filter(pk=1).update(
        protection_complete=True, integrity_ok=True, migration_complete=True)
    with sqlite3.connect(env['db']) as database:
        personal = personal_projection(database)
        tables = backup.select_projection(database, NOW.isoformat(), personal)[0]
    assert len(backup.records(tables, 'market_funddisclosure')) == 2
    backup.validate_semantics(tables, NOW.isoformat(), personal)
    backup.validate_body_provenance(tables, env['store'].read, NOW.isoformat())

    def corrupt_catalogue(identity):
        raw = env['store'].read(identity)
        return raw + b' ' if identity == row.catalog_evidence.body_id else raw

    with pytest.raises(RestoreInvalid):
        backup.validate_body_provenance(tables, corrupt_catalogue, NOW.isoformat())


def test_replay_rejects_body_and_catalogue_tampering(env):
    row, body, raw_catalogue = publish(env)
    with pytest.raises(ValueError):
        monitor.validate_original(row, body + b' ', raw_catalogue)
    with pytest.raises(ValueError):
        monitor.validate_original(row, body, raw_catalogue + b' ')

    changed = deepcopy(row.payload)
    changed['events'][0]['effect'] = 'OPEN'
    row.payload = changed
    row.payload_hash = sha256(canonical(changed).encode()).hexdigest()
    with pytest.raises(ValueError):
        monitor.validate_original(row, body, raw_catalogue)


def test_unreadable_pdf_leaves_no_monitor_fact(env):
    body, catalogue, _, evidence, cat = originals(env, content='')
    with pytest.raises(ValueError):
        monitor.publish_notice(PARENT, body, catalogue, evidence=evidence,
                               catalog_evidence=cat, owners=env['owners'])
    assert not env['m'].FundDisclosure.objects.filter(kind=monitor.KIND).exists()


def test_legacy_selector_ignores_monitor_payload_for_an_overlapping_share():
    from types import SimpleNamespace

    row = SimpleNamespace(pk='monitor-identity', observed_at=NOW, payload={
        'kind': monitor.PAYLOAD_KIND,
        'events': [{'share_code': '000834', 'operation': 'PURCHASE', 'effect': 'SUSPENDED'}],
    })
    assert select_current_constraint('000834', on_date=NOW.date(), disclosures=[row]) is None


def test_newest_revision_and_expired_catalogue_are_visible_in_read_api(env, monkeypatch):
    from pam.api import purchase_monitor
    from pam.jobs.models import SystemSetting
    from pam.market.purchase_monitor_collection import CHECK_PREFIX

    original, _, _ = publish(env)
    monkeypatch.setattr(purchase_monitor.timezone, 'now', lambda: NOW)
    SystemSetting.objects.create(key=CHECK_PREFIX + PARENT, value={
        'checked_on': '2026-11-21', 'checked_at': NOW.isoformat(),
        'status': 'CHECKED', 'pages': {'0': str(original.catalog_evidence_id)},
    })

    def share():
        rows = purchase_monitor.purchase_monitor.__wrapped__(OWNER, {'pool': 'gold'})['data']['shares']
        return next(row for row in rows if row['code'] == PARENT)

    assert share()['check_status'] == 'CHECK_STALE'
    assert [event['effect'] for event in share()['events']] == ['SUSPENDED']
    later = NOW + timedelta(minutes=1)
    body, catalogue, _, evidence, cat = originals(env, content='正文需要核对。', at=later)
    monitor.publish_notice(PARENT, body, catalogue, evidence=evidence, catalog_evidence=cat, owners=env['owners'])
    monkeypatch.setattr(purchase_monitor.timezone, 'now', lambda: later)
    assert share()['reason'] == 'OFFICIAL_NOTICE_PENDING'
    assert share()['events'] == []


def test_empty_catalogue_receipt_requires_retained_original(env):
    from pam.jobs.models import SystemSetting
    from pam.market.purchase_monitor_collection import CHECK_PREFIX, checks_state

    _, _, _, _, cat = originals(env)
    value = dict(checked_at=NOW.isoformat(), checked_on='2026-11-22', reviewed_on='2026-11-22',
                 pages={'0': str(cat.pk)}, status='CHECKED')
    SystemSetting.objects.create(key=CHECK_PREFIX + PARENT, value=value)
    assert checks_state()[PARENT]['status'] == 'CHECKED'
    SystemSetting.objects.filter(pk=CHECK_PREFIX + PARENT).update(
        version=2, value=dict(value, pages={'0': '5258b70c-1e9c-444c-9af0-af8a16e69a7e'}))
    assert checks_state()[PARENT]['status'] == 'CHECK_FAILED'
    assert checks_state()[PARENT]['checked_at'] is None
