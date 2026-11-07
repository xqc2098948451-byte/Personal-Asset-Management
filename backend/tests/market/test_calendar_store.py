"""Calendar publication boundaries on migrated disk SQLite and real BodyStore files."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import importlib.util
import json
from uuid import uuid4

import pytest
from django.db import DatabaseError, connection, transaction

from tests.collector.test_retention_foundation import env, market_template


AT = datetime(2026, 11, 7, 4, tzinfo=timezone.utc)
URL = 'https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml'


def metadata(**changes):
    value = dict(calendar_id='cn_sse', year=2026, timezone='Asia/Shanghai', kind='ANNUAL',
        published_on='2025-12-22', complete=True, coverage_start='2026-01-01',
        coverage_end='2026-12-31', closed_dates=['2026-01-01'], open_dates=[], early_closes={})
    value.update(changes)
    return value


@pytest.fixture
def calendar_env(env, monkeypatch):
    from pam.market import calendar_store
    # The store's external parser boundary is deterministic here. Real bytes,
    # hashes, files, publication replay, transactions and DB guards remain live.
    monkeypatch.setattr(calendar_store, '_parse_document',
        lambda source_key, url, body, at, request=None: json.loads(body))
    return env, calendar_store


def archive(calendar_env, value=None, *, captured_at=AT, url=URL, source_key='sse'):
    env, store = calendar_env
    value = metadata() if value is None else value
    body = json.dumps([value], sort_keys=True).encode()
    return store.archive_document(source_key, url, body, captured_at, env['store'], lambda: None,
        {'calendar': [value], 'ETag': '"calendar-v1"', 'Set-Cookie': 'must-not-persist'})


def publish(calendar_env, documents, *, at=AT):
    env, store = calendar_env
    payload = store.make_payload('cn_sse', 2026, documents)
    return store.publish_revision('cn_sse', 2026, payload, at, lambda: None, store=env['store'])


def test_calendar_store_contract_exists():
    assert importlib.util.find_spec('pam.market.calendar_store') is not None, 'calendar store is missing'


def test_archive_is_content_deduplicated_and_pins_exact_raw_body(calendar_env):
    env, store = calendar_env
    first = archive(calendar_env)
    assert archive(calendar_env, captured_at=AT + timedelta(hours=1)).pk == first.pk
    assert env['store'].read(first.body_id) == json.dumps([metadata()], sort_keys=True).encode()
    assert first.body_id == sha256(env['store'].read(first.body_id)).hexdigest()
    assert first.headers == {'etag': '"calendar-v1"'}
    assert env['m'].RetentionPin.objects.filter(target_identity=first.body_id, durable=True).exists()


def test_publish_deduplicates_and_historical_reads_keep_old_revision(calendar_env):
    _, store = calendar_env
    annual = archive(calendar_env)
    first = publish(calendar_env, [annual])
    assert publish(calendar_env, [annual], at=AT + timedelta(seconds=1)).pk == first.pk
    notice = archive(calendar_env, metadata(kind='NOTICE', published_on='2026-11-07', complete=False,
        coverage_start=None, coverage_end=None, closed_dates=['2026-11-09']),
        captured_at=AT + timedelta(seconds=2), url=URL.replace('10802507', '10802508'))
    second = publish(calendar_env, [annual, notice], at=AT + timedelta(seconds=3))
    assert second.pk != first.pk
    assert second.payload['closed_dates'] == ['2026-01-01', '2026-11-09']
    assert store.latest_revision('cn_sse', 2026, AT + timedelta(seconds=1)).pk == first.pk
    assert store.latest_revision('cn_sse', 2026, AT + timedelta(seconds=3)).pk == second.pk
    assert store.latest_revision('cn_sse', 2027, AT) is None


def test_notice_cannot_establish_annual_coverage_or_modify_unstated_dates(calendar_env):
    env, store = calendar_env
    notice = archive(calendar_env, metadata(kind='NOTICE', published_on='2026-11-07', complete=False,
        coverage_start=None, coverage_end=None, closed_dates=['2026-11-09']))
    with pytest.raises(ValueError):
        store.make_payload('cn_sse', 2026, [notice])
    annual = archive(calendar_env)
    payload = store.make_payload('cn_sse', 2026, [annual, notice])
    payload['closed_dates'].append('2026-11-10')
    with pytest.raises(ValueError):
        store.publish_revision('cn_sse', 2026, payload, AT, lambda: None, store=env['store'])
    assert store.latest_revision('cn_sse', 2026, AT) is None


def test_reopen_notice_and_official_early_close_replay(calendar_env):
    _, store = calendar_env
    annual = archive(calendar_env)
    close = archive(calendar_env, metadata(kind='NOTICE', complete=False, coverage_start=None,
        coverage_end=None, published_on='2026-11-01', closed_dates=['2026-11-09']),
        url=URL.replace('10802507', '10802508'))
    reopen = archive(calendar_env, metadata(kind='NOTICE', complete=False, coverage_start=None,
        coverage_end=None, published_on='2026-11-02', closed_dates=[], open_dates=['2026-11-09'],
        early_closes={'2026-11-09': '13:00'}), url=URL.replace('10802507', '10802509'))
    row = publish(calendar_env, [annual, close, reopen])
    assert row.payload['closed_dates'] == ['2026-01-01']
    assert row.payload['open_dates'] == ['2026-11-09']
    assert row.payload['early_closes'] == {'2026-11-09': '13:00'}


@pytest.mark.parametrize('changes', [
    {'coverage_end': '2026-12-30'}, {'complete': False}, {'year': 2027},
    {'timezone': 'America/New_York'}, {'closed_dates': ['2027-01-01']},
    {'closed_dates': ['2026-01-01'], 'open_dates': ['2026-01-01']},
    {'early_closes': {'2026-01-01': '13:00'}}, {'published_on': '2026-11-08'},
])
def test_invalid_or_incomplete_metadata_cannot_be_archived_as_valid(calendar_env, changes):
    with pytest.raises(ValueError):
        archive(calendar_env, metadata(**changes))


def test_conflicting_same_publication_date_notices_are_rejected(calendar_env):
    _, store = calendar_env
    annual = archive(calendar_env)
    close = archive(calendar_env, metadata(kind='NOTICE', complete=False, coverage_start=None,
        coverage_end=None, published_on='2026-11-01', closed_dates=['2026-11-09']),
        url=URL.replace('10802507', '10802508'))
    reopen = archive(calendar_env, metadata(kind='NOTICE', complete=False, coverage_start=None,
        coverage_end=None, published_on='2026-11-01', closed_dates=[], open_dates=['2026-11-09']),
        url=URL.replace('10802507', '10802509'))
    with pytest.raises(ValueError):
        store.make_payload('cn_sse', 2026, [annual, close, reopen])


def test_missing_or_forged_document_hash_and_raw_body_tamper_refuse_activation(calendar_env):
    env, store = calendar_env
    doc = archive(calendar_env)
    payload = store.make_payload('cn_sse', 2026, [doc])
    forged = deepcopy(payload)
    forged['evidence'][str(doc.pk)] = '0' * 64
    with pytest.raises(ValueError):
        store.publish_revision('cn_sse', 2026, forged, AT, lambda: None, store=env['store'])
    env['store'].path(doc.body_id).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        store.publish_revision('cn_sse', 2026, payload, AT, lambda: None, store=env['store'])
    assert store.latest_revision('cn_sse', 2026, AT) is None


def test_stale_fence_rolls_back_archive_revision_and_check(calendar_env):
    env, store = calendar_env
    from pam.market.calendar_models import CalendarCheck, CalendarDocument
    def stale():
        assert connection.in_atomic_block
        raise RuntimeError('stale lease')
    with pytest.raises(RuntimeError, match='stale lease'):
        store.archive_document('sse', URL, b'invalid', AT, env['store'], stale, {})
    assert CalendarDocument.objects.count() == 0
    doc = archive(calendar_env)
    payload = store.make_payload('cn_sse', 2026, [doc])
    with pytest.raises(RuntimeError, match='stale lease'):
        store.publish_revision('cn_sse', 2026, payload, AT, stale, store=env['store'])
    with pytest.raises(RuntimeError, match='stale lease'):
        store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED', checked_at=AT,
            reason='PARSE_FAILED', write_guard=stale)
    assert store.latest_revision('cn_sse', 2026, AT) is None
    assert CalendarCheck.objects.count() == 0


def test_invalid_response_and_failures_remain_visible_without_activating(calendar_env):
    env, store = calendar_env
    doc = store.archive_document('sse', URL, b'<html>truncated', AT, env['store'], lambda: None, {})
    assert doc.metadata == []
    check = store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED', checked_at=AT,
        reason='ANNUAL_INCOMPLETE', document=doc, write_guard=lambda: None)
    assert store.read_status(AT)['last_check']['reason'] == 'ANNUAL_INCOMPLETE'
    assert store.read_status(AT)['revisions'] == []
    assert store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED', checked_at=AT,
        reason='ANNUAL_INCOMPLETE', document=doc, write_guard=lambda: None).pk == check.pk


@pytest.mark.parametrize('url', [
    'https://www.sse.com.cn.evil.example/calendar', 'https://www.sse.com.cn@evil.example/calendar',
    'http://www.sse.com.cn/calendar', 'https://www.sse.com.cn/calendar#fragment',
])
def test_nonofficial_or_ambiguous_url_is_rejected(calendar_env, url):
    with pytest.raises(ValueError):
        archive(calendar_env, url=url)


def test_all_calendar_tables_have_sql_immutability_guards(calendar_env):
    _, store = calendar_env
    doc = archive(calendar_env)
    row = publish(calendar_env, [doc])
    store.record_check(slot_at=AT, source_key='sse', url=URL, status='SUCCESS', checked_at=AT,
        document=doc, revision=row, write_guard=lambda: None)
    for table in ('market_calendardocument', 'market_calendarrevision', 'market_calendarcheck'):
        for operation in ('UPDATE ' + table + ' SET id=id', 'DELETE FROM ' + table):
            with pytest.raises(DatabaseError), transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(operation)


def test_us_annual_without_published_date_covers_only_its_explicit_year(calendar_env):
    env, store = calendar_env
    value = metadata(calendar_id='us_nyse', year=2027, timezone='America/New_York',
        published_on=None, coverage_start='2027-01-01', coverage_end='2027-12-31',
        closed_dates=['2027-01-01'], early_closes={'2027-11-26': '13:00'})
    document = archive(calendar_env, value, source_key='nyse', url='https://www.nyse.com/markets/hours-calendars')
    payload = store.make_payload('us_nyse', 2027, [document])
    revision = store.publish_revision('us_nyse', 2027, payload, AT, lambda: None, store=env['store'])
    assert document.published_on is None
    assert store.latest_revision('us_nyse', 2026, AT) is None
    assert store.latest_revision('us_nyse', 2027, AT).pk == revision.pk
    assert revision.payload['early_closes'] == {'2027-11-26': '13:00'}


def test_original_parser_replay_must_match_archived_metadata(calendar_env, monkeypatch):
    env, store = calendar_env
    document = archive(calendar_env)
    payload = store.make_payload('cn_sse', 2026, [document])
    monkeypatch.setattr(store, '_parse_document', lambda *args, **kwargs:
        [metadata(closed_dates=['2026-01-01', '2026-01-02'])])
    with pytest.raises(ValueError, match='CALENDAR_ORIGINAL_REPLAY'):
        store.publish_revision('cn_sse', 2026, payload, AT, lambda: None, store=env['store'])
    assert store.latest_revision('cn_sse', 2026, AT) is None


def test_unparsed_original_can_later_get_distinct_validated_lineage(calendar_env):
    env, store = calendar_env
    body = json.dumps([metadata()], sort_keys=True).encode()
    failed = store.archive_document('sse', URL, body, AT, env['store'], lambda: None, {})
    parsed = archive(calendar_env)
    assert failed.pk != parsed.pk
    assert failed.body_id == parsed.body_id
    assert failed.metadata == []
    assert publish(calendar_env, [parsed]).annual_document_id == parsed.pk


def test_post_source_channels_keep_request_identity_and_checks_separate(calendar_env):
    env, store = calendar_env
    from pam.market.calendar_contracts import digest
    from pam.market.calendar_models import CalendarCheck
    url = 'https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents'
    requests = [dict(method='POST', data=dict(channelId=channel, pageSize='100', pageNo='1'))
        for channel in ('2860', '2497', '2839')]
    documents = []
    for request in requests:
        document = store.archive_document('chinamoney', url, b'{"records":[]}', AT, env['store'],
            lambda: None, {'request': request})
        store.record_check(slot_at=AT, source_key='chinamoney', url=url, request_key=digest(request),
            status='SUCCESS', checked_at=AT, document=document, write_guard=lambda: None)
        documents.append(document)
    assert len({document.pk for document in documents}) == 3
    assert len({document.body_id for document in documents}) == 1
    assert CalendarCheck.objects.count() == 3
    with pytest.raises(ValueError):
        store.record_check(slot_at=AT, source_key='chinamoney', url=url, request_key=digest(requests[1]),
            status='NOT_MODIFIED', checked_at=AT, document=documents[0], write_guard=lambda: None)
    with pytest.raises(ValueError):
        store.archive_document('chinamoney', url, b'bad form', AT, env['store'], lambda: None,
            {'request': dict(method='POST', data=dict(channelId='9999', pageSize='100', pageNo='1'))})


def test_terminal_check_wins_same_instant_attempt_for_status(calendar_env):
    _, store = calendar_env
    store.record_check(slot_at=AT, source_key='sse', url=URL, status='ATTEMPT', checked_at=AT,
        write_guard=lambda: None)
    store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED', checked_at=AT,
        reason='SOURCE_UNAVAILABLE', write_guard=lambda: None)
    assert store.read_status(AT)['last_check']['status'] == 'FAILED'


def test_terminal_result_cannot_change_within_same_request_slot(calendar_env):
    _, store = calendar_env
    document = archive(calendar_env)
    store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED', checked_at=AT,
        reason='PARSE_FAILED', document=document, write_guard=lambda: None)
    with pytest.raises(ValueError):
        store.record_check(slot_at=AT, source_key='sse', url=URL, status='SUCCESS', checked_at=AT,
            document=document, write_guard=lambda: None)


def test_unchanged_calendar_with_new_original_is_a_check_not_new_business_version(calendar_env):
    env, store = calendar_env
    from pam.market.calendar_models import CalendarDocument, CalendarRevision
    original = archive(calendar_env)
    first = publish(calendar_env, [original])
    # A changed HTML wrapper/URL is new evidence, with exactly the same parsed
    # annual dates. Its existence must not invalidate all future schedules.
    changed = archive(calendar_env, url=URL.replace('10802507', '10802508'),
        captured_at=AT + timedelta(seconds=1))
    unchanged = publish(calendar_env, [changed], at=AT + timedelta(seconds=2))
    assert unchanged.pk == first.pk
    assert unchanged.payload['document_ids'] == [str(original.pk)]
    assert CalendarDocument.objects.count() == 2
    assert CalendarRevision.objects.count() == 1
    store.record_check(slot_at=AT, source_key='sse', url=changed.request_url, status='SUCCESS',
        checked_at=AT + timedelta(seconds=2), document=changed, revision=None, write_guard=lambda: None)


def test_republished_earlier_content_reactivates_without_rewriting_history(calendar_env):
    _, store = calendar_env
    first_document = archive(calendar_env)
    first = publish(calendar_env, [first_document])
    corrected_document = archive(calendar_env, metadata(closed_dates=['2026-01-01', '2026-11-09']),
        captured_at=AT + timedelta(seconds=1))
    corrected = publish(calendar_env, [corrected_document], at=AT + timedelta(seconds=2))
    restored = publish(calendar_env, [first_document], at=AT + timedelta(seconds=3))
    assert restored.pk != first.pk
    assert restored.payload_hash == first.payload_hash
    assert store.latest_revision('cn_sse', 2026, AT + timedelta(seconds=2)).pk == corrected.pk
    assert store.latest_revision('cn_sse', 2026, AT + timedelta(seconds=3)).pk == restored.pk


def test_attempt_claim_atomically_reports_only_one_request_opportunity(calendar_env):
    _, store = calendar_env
    from pam.market.calendar_models import CalendarCheck
    arguments = dict(slot_at=AT, source_key='sse', url=URL, status='ATTEMPT', checked_at=AT,
        write_guard=lambda: None, return_created=True)
    first, created = store.record_check(**arguments)
    second, repeated = store.record_check(**arguments)
    assert created is True and repeated is False
    assert first.pk == second.pk
    assert CalendarCheck.objects.count() == 1


def test_completed_slot_cannot_be_reclaimed_when_old_attempt_is_absent(calendar_env):
    _, store = calendar_env
    terminal = store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED',
        checked_at=AT, reason='RECORDED_BEFORE_RESTART', write_guard=lambda: None)
    result, created = store.record_check(slot_at=AT, source_key='sse', url=URL, status='ATTEMPT',
        checked_at=AT, write_guard=lambda: None, return_created=True)
    assert created is False
    assert result.pk == terminal.pk


def test_database_rejects_two_terminal_states_for_same_request_slot(calendar_env):
    _, store = calendar_env
    doc = archive(calendar_env)
    failed = store.record_check(slot_at=AT, source_key='sse', url=URL, status='FAILED', checked_at=AT,
        reason='PARSE_FAILED', document=doc, write_guard=lambda: None)
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO market_calendarcheck '
                '(id, slot_at, source_key, request_url, request_key, status, checked_at, reason, document_id, revision_id) '
                'SELECT %s, slot_at, source_key, request_url, request_key, %s, checked_at, reason, document_id, revision_id '
                'FROM market_calendarcheck WHERE id=%s', [uuid4().hex, 'SUCCESS', failed.pk.hex])
