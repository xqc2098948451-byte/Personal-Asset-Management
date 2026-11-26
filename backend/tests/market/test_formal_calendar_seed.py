from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
import json
from shutil import copyfile

import pytest
from django.contrib.auth import get_user_model
from django.db import connection

from pam.backup.restore import RestoreInvalid
from pam.backup.split_contract import canonical
from pam.market import calendar_store
from pam.market.calendar_models import CalendarCheck, CalendarDocument, CalendarRevision
from pam.market.evidence import BodyStore
from pam.market.models import MarketState, ProtectionOwner, RawBody, RetentionPin
from tests.backup.test_calendar_data import ARCHIVE_AT as FIXTURE_CUTOFF, env, fixed_pin_clock, market_template, seed

ARCHIVE_AT = FIXTURE_CUTOFF + timedelta(days=1)


@contextmanager
def target_database(template, tmp_path):
    source = connection.settings_dict['NAME']
    target = tmp_path / 'formal-calendar.scratch.sqlite3'
    copyfile(template, target)
    connection.close()
    connection.settings_dict['NAME'] = str(target)
    try:
        yield BodyStore(tmp_path / 'formal-calendar-bodies')
    finally:
        connection.close()
        connection.settings_dict['NAME'] = source


def import_seed(bundle, store, write_guard=lambda: None, digest=None):
    from pam.market.formal_calendar_seed import import_calendar_seed

    return import_calendar_seed(bundle, store, verified_sha256=digest or sha256(bundle).hexdigest(),
                                write_guard=write_guard, observed_at=ARCHIVE_AT + timedelta(minutes=1))


def test_public_seed_keeps_calendar_lineage_and_is_idempotent(env, market_template, tmp_path, monkeypatch):
    from pam.market.formal_calendar_seed import export_calendar_seed

    monkeypatch.setattr('pam.market.formal_calendar_seed.MAX_ROWS_PER_TABLE', 4)
    first, notice, failed, revisions = seed(env, monkeypatch)
    historical_slot = first.captured_at - timedelta(hours=1)
    old_attempt = calendar_store.record_check(slot_at=historical_slot, source_key=first.source_key,
        url=first.request_url, status='ATTEMPT', checked_at=historical_slot, write_guard=lambda: None)
    old_failure = calendar_store.record_check(slot_at=historical_slot, source_key=first.source_key,
        url=first.request_url, status='FAILED', reason='CALENDAR_SOURCE_UNAVAILABLE',
        checked_at=historical_slot, write_guard=lambda: None)
    prior_success = CalendarCheck.objects.get(document=first, status='SUCCESS')
    newest_slot = first.captured_at + timedelta(hours=1)
    paired = calendar_store.record_check(slot_at=newest_slot, source_key=first.source_key,
        url=first.request_url, status='ATTEMPT', checked_at=newest_slot, write_guard=lambda: None)
    calendar_store.record_check(slot_at=newest_slot, source_key=first.source_key,
        url=first.request_url, status='SUCCESS', checked_at=newest_slot, document=first, revision=revisions[0],
        write_guard=lambda: None)
    checks = set(CalendarCheck.objects.values_list('pk', flat=True)) - {old_attempt.pk, old_failure.pk, prior_success.pk}
    documents = {first.pk, failed.pk}
    pins = set(RetentionPin.objects.filter(reference__in=['CALENDAR_DOCUMENT:' + str(pk) for pk in documents])
               .values_list('pk', flat=True))
    user = get_user_model().objects.create_user(username='local-source-only')
    bundle = export_calendar_seed(env['store'], observed_at=ARCHIVE_AT)
    assert user.username.encode() not in bundle
    assert CalendarRevision.objects.filter(pk=revisions[1].pk).exists()
    assert CalendarDocument.objects.filter(pk=notice.pk).exists()
    assert CalendarCheck.objects.filter(pk=old_failure.pk).exists()

    with target_database(market_template, tmp_path) as store:
        investor = get_user_model().objects.create_user(username='existing-target')
        import_seed(bundle, store)
        generation = MarketState.objects.values_list('data_generation', 'protection_generation').get(pk=1)
        import_seed(bundle, store)
        assert MarketState.objects.values_list('data_generation', 'protection_generation').get(pk=1) == generation
        assert MarketState.objects.get(pk=1).policy.version == 'UDR004-v1'
        assert set(CalendarDocument.objects.values_list('pk', flat=True)) == documents
        assert set(CalendarRevision.objects.values_list('pk', flat=True)) == {revisions[0].pk, revisions[-1].pk}
        assert set(CalendarCheck.objects.values_list('pk', flat=True)) == checks
        assert CalendarCheck.objects.filter(pk=paired.pk).exists()
        assert set(RetentionPin.objects.values_list('pk', flat=True)) == pins
        assert list(ProtectionOwner.objects.values_list('pk', flat=True)) == [calendar_store.OWNER]
        assert store.read(first.body_id) == env['store']._read_bytes(first.body_id)
        assert list(get_user_model().objects.values_list('pk', 'username')) == [(investor.pk, 'existing-target')]


@pytest.mark.parametrize('change', ['sha256', 'extra_member', 'body_content', 'missing_protection'])
def test_invalid_bundle_cannot_write_calendar_or_files(change, env, market_template, tmp_path, monkeypatch):
    from pam.market.formal_calendar_seed import export_calendar_seed

    seed(env, monkeypatch)
    bundle = export_calendar_seed(env['store'], observed_at=ARCHIVE_AT)
    payload = json.loads(bundle)
    digest = None
    if change == 'sha256':
        digest = '0' * 64
    elif change == 'extra_member':
        payload['tables']['auth_user'] = {'columns': ['username'], 'rows': [['user']]}
    elif change == 'body_content':
        payload['bodies'][next(iter(payload['bodies']))] = 'dGFtcGVyZWQ='
    else:
        payload['tables']['market_retentionpin']['rows'].pop()

    with target_database(market_template, tmp_path) as store:
        with pytest.raises(RestoreInvalid):
            import_seed(canonical(payload), store, digest=digest)
        assert not RawBody.objects.exists()
        assert not CalendarDocument.objects.exists()
        assert not list(store.root.iterdir())


def test_target_guard_rejection_happens_before_body_staging(env, market_template, tmp_path, monkeypatch):
    from pam.market.formal_calendar_seed import export_calendar_seed

    seed(env, monkeypatch)
    bundle = export_calendar_seed(env['store'], observed_at=ARCHIVE_AT)

    def reject():
        assert connection.in_atomic_block
        raise ValueError('target fence changed')

    with target_database(market_template, tmp_path) as store:
        with pytest.raises(ValueError, match='target fence changed'):
            import_seed(bundle, store, write_guard=reject)
        assert not RawBody.objects.exists()
        assert not list(store.root.iterdir())


def test_forward_baseline_keeps_unresolved_notice_original(env, market_template, tmp_path, monkeypatch):
    from pam.market.calendar_runtime import _select, read_revisions
    from pam.market.formal_calendar_seed import export_calendar_seed

    _, notice, _, _ = seed(env, monkeypatch)
    slot = notice.captured_at + timedelta(minutes=1)
    unresolved = calendar_store.record_check(slot_at=slot, source_key=notice.source_key,
        url=notice.request_url, status='FAILED', checked_at=slot, document=notice,
        reason='CALENDAR_REVISION_UNRESOLVED:cn_sse@2026', write_guard=lambda: None)
    bundle = export_calendar_seed(env['store'], observed_at=ARCHIVE_AT)

    with target_database(market_template, tmp_path) as store:
        import_seed(bundle, store)
        assert CalendarCheck.objects.get(pk=unresolved.pk).document_id == notice.pk
        assert _select(read_revisions(ARCHIVE_AT), ARCHIVE_AT).unresolved == {'cn_sse': slot.date()}
        assert RetentionPin.objects.get(reference='CALENDAR_DOCUMENT:' + str(notice.pk)).target_identity == notice.body_id
