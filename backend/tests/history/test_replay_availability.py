from datetime import date
import json
from uuid import uuid4

import pytest

from tests.collector.test_retention_foundation import add, NOW
from tests.history.helpers import env, market_template, history_env, historical_run, snapshot
from tests.history.test_snapshot_gc import supersede


def replay_history(e, *, body_required=False):
    from pam.calculation.inputs import HistoryWindow
    first = add(e, date(2020, 1, 1), '123.4567', body_required=body_required)
    last = add(e, date(2020, 1, 2), '100', body_required=body_required)
    window = HistoryWindow(first.source_id, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (first.pk, last.pk), calendar_version='synthetic-calendar-v1',
        calendar_dates=(first.as_of_date, last.as_of_date), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    run = historical_run(e, observation_ids=(last.pk,), windows=(window,))
    return snapshot(e).snapshot, run, (first, last)


def test_single_hash_or_empty_group_is_not_exact_replay(history_env):
    from pam.calculation.models import ExactReplayEvidence
    from pam.history.replay import snapshot_replay_availability
    e = history_env
    s, run, rows = replay_history(e)
    ExactReplayEvidence.objects.create(run=run, authorization_reference='hash-only-test', pin_groups=[])
    ExactReplayEvidence.objects.create(run=run, authorization_reference='nonexistent-group', pin_groups=[str(uuid4())])
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk) == 'UNAVAILABLE'


def test_single_row_pin_does_not_cover_history_members_and_boundaries(history_env):
    from pam.calculation.models import ExactReplayEvidence
    from pam.calculation.inputs import REPLAY_OWNER
    from pam.market.retention import pin_inputs
    from pam.history.replay import snapshot_replay_availability
    e = history_env
    s, run, rows = replay_history(e)
    identity = uuid4()
    group = pin_inputs(REPLAY_OWNER, str(identity), (rows[-1].pk,), pin_class='EXPLICIT_HISTORICAL_EVIDENCE',
        reason='partial synthetic replay', durable=True)
    ExactReplayEvidence.objects.create(pk=identity, run=run, authorization_reference='partial', pin_groups=[str(group)])
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk) == 'UNAVAILABLE'


def test_complete_explicit_evidence_release_and_other_owner_protection(history_env):
    from pam.history.replay import pin_historical_replay, release_historical_evidence, snapshot_replay_availability, OWNER
    from pam.market.models import RetentionPin, PinRelease
    from pam.market.retention import pin_inputs
    from pam.history.views import HistoryView
    e = history_env
    s, run, rows = replay_history(e, body_required=True)
    frozen = (s.payload_hash, s.manifest_hash, s.input_manifest)
    first = pin_historical_replay(s.pk, owner_id=e['owner'].pk, owners=e['owners'], store=e['store'],
        authorization_reference='explicit synthetic complete replay A')
    second = pin_historical_replay(s.pk, owner_id=e['owner'].pk, owners=e['owners'], store=e['store'],
        authorization_reference='explicit synthetic complete replay B')
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk, store=e['store']) == 'AVAILABLE'
    other = pin_inputs('test-owner', 'independent', (rows[0].pk,), pin_class='SOURCE_VALIDATION', reason='other', durable=True)
    release_historical_evidence(first.pk, owner_id=e['owner'].pk, owners=e['owners'], reason='explicit release A')
    assert not PinRelease.objects.filter(group__in=second.pin_groups + [str(other)]).exists()
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk, store=e['store']) == 'AVAILABLE'
    release_historical_evidence(second.pk, owner_id=e['owner'].pk, owners=e['owners'], reason='explicit release B')
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk, store=e['store']) == 'UNAVAILABLE'
    view = HistoryView(owner_id=e['owner'].pk, store=e['store']).snapshot(s.pk)
    assert view.integrity_status == 'VALID'
    s.refresh_from_db()
    assert frozen == (s.payload_hash, s.manifest_hash, s.input_manifest)
    assert e['owners'].resolve(OWNER, str(first.pk)) is False
    assert e['owners'].resolve(OWNER, str(uuid4())) is None
    assert RetentionPin.objects.filter(owner_id=OWNER).exists()


def test_complete_wu021_evidence_can_be_reused_but_necessary_body_must_be_protected(history_env):
    from pam.calculation.inputs import pin_exact_replay
    from pam.history.replay import snapshot_replay_availability
    e = history_env
    s, run, rows = replay_history(e, body_required=True)
    pin_exact_replay(run.pk, e['owners'], authorization_reference='explicit synthetic WU021')
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk, store=e['store']) == 'UNAVAILABLE'


def test_complete_wu021_evidence_without_required_raw_body_is_available(history_env):
    from pam.calculation.inputs import pin_exact_replay
    from pam.history.replay import snapshot_replay_availability
    e = history_env
    s, run, rows = replay_history(e)
    pin_exact_replay(run.pk, e['owners'], authorization_reference='explicit synthetic WU021')
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk) == 'AVAILABLE'


def test_missing_inputs_cannot_be_repinned_and_do_not_invalidate_history(history_env):
    from pam.history.replay import pin_historical_replay, snapshot_replay_availability
    from pam.history.snapshots import validate_snapshot_integrity
    e = history_env
    s, run, rows = replay_history(e)
    supersede(e)
    assert e['service'].delete_observation(e['service'].candidate(rows[0].pk, NOW))
    with pytest.raises(ValueError, match='RECOMPUTE_UNAVAILABLE'):
        pin_historical_replay(s.pk, owner_id=e['owner'].pk, owners=e['owners'], store=e['store'], authorization_reference='too late')
    assert snapshot_replay_availability(s, owner_id=e['owner'].pk) == 'UNAVAILABLE'
    assert validate_snapshot_integrity(s, owner_id=e['owner'].pk)
