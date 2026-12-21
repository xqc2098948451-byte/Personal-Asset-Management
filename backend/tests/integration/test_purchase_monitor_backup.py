from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3
from types import SimpleNamespace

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
from tests.market.test_purchase_monitor_v7 import ARCHIVE as COMBINED_ARCHIVE, TITLE as COMBINED_TITLE


NOW = datetime(2026, 11, 22, 10, tzinfo=timezone.utc)
PARENT = '160719'
TITLE = '关于示例基金暂停申购业务的公告'
BODY = ('公告送出日期：2026年11月18日。基金主代码 160719。'
        '本基金管理人决定自2026年11月19日起暂停办理本基金申购业务。')


def originals(env, *, doc_id=123456, title=TITLE, content=BODY, at=NOW, parent=PARENT, published='2026-11-18'):
    from pam.market.purchase_monitor_scope import universe
    catalogue = dict(fundCode=parent, fundId=universe()[parent]['fund_id'], reportName=title,
                     reportSendDate=published, uploadInfoId=doc_id, tableName='PDF')
    catalogue_body = json.dumps(dict(aaData=[catalogue], iTotalRecords=1, iTotalDisplayRecords=1)).encode()
    body = content if isinstance(content, bytes) else pdf_original(content)
    spec = monitor.monitor_spec('CATALOG', parent)
    cat = archive(register_source(spec), env['store'], catalogue_body, fetched_at=at,
                  mime_type='application/json', request_path=spec.paths[0], parser_version=monitor.RAW_PARSER)
    spec = monitor.monitor_spec('DOCUMENT', parent)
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


def test_archived_joint_cap_keeps_exact_share_codes_in_immutable_replay(env):
    from pam.accounts.purchase_notices import dca_notices
    from pam.market.purchase_monitor_parser import NOTICE_V7

    parent = '019524'
    body, catalogue, raw_catalogue, evidence, cat = originals(env, parent=parent, title=COMBINED_TITLE,
                                                            content=COMBINED_ARCHIVE.read_bytes(),
                                                            published='2026-09-22')
    collected = monitor.publish_notice(parent, body, catalogue, evidence=evidence, catalog_evidence=cat,
                                       owners=env['owners'])
    assert collected.payload['disposition'] == 'PARSED'
    monitor.validate_original(collected, body, raw_catalogue)
    later = NOW + timedelta(minutes=1)
    _, _, _, later_evidence, later_cat = originals(env, parent=parent, title=COMBINED_TITLE, content=body,
                                                  published='2026-09-22', at=later)
    replayed = monitor._build_payload(parent, body, catalogue, evidence=later_evidence, catalog_evidence=later_cat,
                                      parser_version=NOTICE_V7)
    assert replayed['disposition'] == 'PARSED'
    assert replayed['events'] == collected.payload['events']
    restored = monitor._publish(monitor.KIND, parent, replayed, evidence=later_evidence, catalog_evidence=later_cat,
                                owners=env['owners'])
    monitor.validate_original(restored, body, raw_catalogue)
    invalid = deepcopy(replayed['events'][0])
    invalid['aggregation_codes'] = ['019525', '022664']
    with pytest.raises(ValueError, match='joint limit scope'):
        monitor._validate_event(invalid, {'019524': 'A', '019525': 'C', '022664': 'I'}, NOTICE_V7)
    assert [item[2]['parser_version'] for item in monitor.latest_notices([parent], at=later)] == [monitor.PARSER_VERSION]
    for code in ('019524', '019525', '022664'):
        [event] = dca_notices(code, 'OTHER', later.date(), later)
        assert event['aggregation_codes'] == ['019524', '019525', '022664']
        assert event['share_code'] == code and event['limit'] == '5'
    assert current_events(at=later) == []


def test_rolling_slot_reparses_same_day_archive_and_publishes_a_current_revision(env, monkeypatch):
    from pam.authentication import managed_accounts, owner
    from pam.core.transactions import run_short_write
    from pam.jobs.models import SystemSetting
    from pam.market import purchase_monitor_collection as collection
    from pam.market.purchase_monitor_parser import DIVIDEND_PARSER_VERSION, PARSER_VERSION
    from pam.market.purchase_monitor_scope import universe

    parent = '009051'
    at = NOW.replace(hour=9, minute=8)  # 17:08 Asia/Shanghai
    prior = at - timedelta(minutes=5)
    day = at.date()
    title = '关于示例基金暂停接受个人投资者和机构投资者申购业务的公告'
    content = (
        '公告送出日期：2026年11月18日。基金主代码：009051。'
        '下属分级基金的交易代码 009051 009052 022925 该分级基金是否暂停申购 是 是 是'
        '2.其他需要提示的事项。'
        '本基金管理人决定自2026年11月22日起暂停接受个人投资者和机构投资者申购业务。'
    )
    body, row, raw_catalogue, evidence, catalogue = originals(
        env, title=title, content=content, at=prior, parent=parent)
    payload = monitor._build_payload(parent, body, row, evidence=evidence, catalog_evidence=catalogue,
                                     parser_version=DIVIDEND_PARSER_VERSION)
    assert payload['reason'] == 'UNRESOLVED_CUSTOMER_SCOPE'
    old = monitor._publish(monitor.KIND, parent, payload, evidence=evidence,
                           catalog_evidence=catalogue, owners=env['owners'])
    key = collection.CHECK_PREFIX + parent
    SystemSetting.objects.create(key=key, value={
        'reviewed_on': day.isoformat(), 'checked_on': day.isoformat(), 'attempt_at': prior.isoformat(),
        'status': 'CHECKED_WITH_PENDING_DOCUMENTS', 'pages': {'0': str(catalogue.pk)},
        'pending_documents': {'123456': collection._pending_entry(
            catalogue, row, day, payload['reason'], evidence, parser_version=DIVIDEND_PARSER_VERSION)},
    })

    monkeypatch.setattr(collection.settings, 'ENVIRONMENT', 'formal')
    monkeypatch.setattr(collection.collection_context, 'utc_now', lambda: at)
    monkeypatch.setattr(collection, 'universe', lambda: {parent: universe()[parent]})
    monkeypatch.setattr(collection, '_check_context', lambda _: None)
    monkeypatch.setattr(collection, 'commit_batch', lambda *args: args[-1]())
    monkeypatch.setattr(owner, 'get_owner', lambda: None)
    monkeypatch.setattr(managed_accounts, 'investor_ids', lambda: ())
    requests = []

    def get(request, *, guard):
        guard()
        requests.append((request.code, request.offset))
        return SimpleNamespace(url=request.url, body=body, fetched_at=at,
                               headers={'content-type': 'application/pdf'})

    collector = SimpleNamespace(clock=lambda: at, store=env['store'], owners=env['owners'],
                                client=SimpleNamespace(get=get), scope_checker=lambda *args: None,
                                _batch=lambda *args: run_short_write(args[-1]))
    with collection.collection_context.worker_context('dividend-announcements', at, at + timedelta(minutes=5),
                                                       lambda: None):
        collection.run_monitor(collector, object(), group='DIVIDEND', begin=lambda: at)
        collection.run_monitor(collector, object(), group='DIVIDEND', begin=lambda: pytest.fail('Redundant request'))

    assert requests == [(parent, 123456)]
    assert SystemSetting.objects.get(pk=key).value['pending_documents'] == {}
    rows = env['m'].FundDisclosure.objects.order_by('observed_at')
    previous, current = rows
    assert (previous.pk, current.observed_at, current.payload['parser_version']) == (old.pk, at, PARSER_VERSION)
    assert previous.payload == payload
    assert {event['customer'] for event in current.payload['events']} == {'ALL'}
    monitor.validate_original(previous, body, raw_catalogue)
    monitor.validate_original(current, body, raw_catalogue)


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
