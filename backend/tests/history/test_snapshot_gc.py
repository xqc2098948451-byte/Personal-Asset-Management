"""Compact history remains verifiable while ordinary market inputs are reclaimed."""
from datetime import date, timedelta
import json

import pytest

from tests.collector.test_retention_foundation import add, NOW
from tests.history.helpers import (env, market_template, history_env, historical_run, snapshot,
    END, CONFIRMED)


def supersede(e):
    from pam.core.transactions import bump_generation
    bump_generation()
    return historical_run(e, valuation_date=date(2026, 11, 1), valuation_at=CONFIRMED+timedelta(days=1))


def test_gc_after_history_publication_does_not_change_hashes_or_original_strategy(history_env):
    from pam.history.snapshots import validate_snapshot_integrity, snapshot_replay_status
    from pam.market.models import RetentionPin
    e = history_env
    nav = add(e, date(2020, 1, 2), '77')
    run = historical_run(e, observation_ids=(nav.pk,), data_status='STALE')
    row = snapshot(e).snapshot
    frozen = (row.payload, row.payload_hash, row.input_manifest, row.manifest_hash, row.input_root)
    assert json.loads(row.payload)['data_status'] == run.assessment.data_status
    assert row.valuation_run_id == run.pk
    assert not RetentionPin.objects.filter(owner_id='WU022_SNAPSHOT_CAPTURE').exists()
    supersede(e)
    assert e['service'].delete_observation(e['service'].candidate(nav.pk, NOW))
    assert not e['m'].Observation.objects.filter(pk=nav.pk).exists()
    assert e['service'].prune_body(e['service'].body_candidate(nav.evidence.body_id, NOW))
    assert e['m'].RawBody.objects.get(pk=nav.evidence.body_id).availability == 'PRUNED'
    row.refresh_from_db()
    assert frozen == (row.payload, row.payload_hash, row.input_manifest, row.manifest_hash, row.input_root)
    assert validate_snapshot_integrity(row, owner_id=e['owner'].pk)
    assert snapshot_replay_status(row, owner_id=e['owner'].pk) == 'UNAVAILABLE'


def test_gc_during_compact_capture_has_no_unprotected_live_read(history_env, monkeypatch):
    from pam.history import snapshots
    e = history_env
    nav = add(e)
    old = historical_run(e, observation_ids=(nav.pk,))
    supersede(e)
    original = snapshots._prepare
    def prepare(*a, **k):
        result = original(*a, **k)
        assert e['service'].delete_observation(e['service'].candidate(nav.pk, NOW))
        return result
    monkeypatch.setattr(snapshots, '_prepare', prepare)
    row = snapshot(e).snapshot
    assert row.valuation_run_id == old.pk
    assert snapshots.validate_snapshot_integrity(row, owner_id=e['owner'].pk)


def test_explicit_replay_pin_is_independent_of_normal_snapshot(history_env):
    from pam.calculation.inputs import pin_exact_replay, REPLAY_OWNER
    from pam.history.snapshots import snapshot_replay_status
    from pam.market.models import PinRelease
    e = history_env
    nav = add(e)
    run = historical_run(e, observation_ids=(nav.pk,))
    evidence = pin_exact_replay(run.pk, e['owners'], authorization_reference='synthetic-WU022-replay-test')
    row = snapshot(e).snapshot
    supersede(e)
    assert not PinRelease.objects.filter(group__in=evidence.pin_groups).exists()
    assert not e['service'].candidate(nav.pk, NOW).eligible
    assert snapshot_replay_status(row, owner_id=e['owner'].pk) == 'AVAILABLE'
    assert e['m'].RetentionPin.objects.filter(owner_id=REPLAY_OWNER).count() > 0


@pytest.mark.parametrize('pin_class', ['CURRENT_CALCULATION', 'SOURCE_VALIDATION', 'EXPLICIT_HISTORICAL_EVIDENCE',
    'LATEST_ACCEPTED_FALLBACK', 'REQUIRED_HISTORY_WINDOW'])
def test_capture_never_releases_other_owner_protection(history_env, pin_class):
    from pam.market.retention import pin_inputs
    from pam.market.models import PinRelease
    e = history_env
    nav = add(e)
    historical_run(e, observation_ids=(nav.pk,))
    e['owners'].register('wu022-independent-consumer', lambda ref: True)
    group = pin_inputs('wu022-independent-consumer', 'independent-input', (nav.pk,),
        pin_class=pin_class, reason='independent protection fixture', durable=True)
    snapshot(e)
    supersede(e)
    assert not PinRelease.objects.filter(group=group).exists()
    assert not e['service'].candidate(nav.pk, NOW).eligible


def test_normal_window_snapshot_contains_digests_not_series_or_bodies(history_env):
    from pam.calculation.inputs import HistoryWindow
    e = history_env
    first, last = add(e, date(2020, 1, 1), '123.4567'), add(e, date(2020, 1, 2), '100')
    window = HistoryWindow(first.source_id, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (first.pk, last.pk), calendar_version='synthetic-calendar-v1',
        calendar_dates=(first.as_of_date, last.as_of_date), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    historical_run(e, observation_ids=(last.pk,), windows=(window,))
    row = snapshot(e).snapshot
    manifest = json.loads(row.input_manifest)
    assert len(manifest['windows']) == 1 and manifest['windows'][0]['sample_count'] == 2
    assert len(manifest['windows'][0]['window_input_root']) == 64
    assert manifest['windows'][0]['calendar_version'] == 'synthetic-calendar-v1'
    assert all('unit_metadata' in leaf['metadata'] for leaf in manifest['leaves'] if leaf['item_type'] == 'MARKET_EVIDENCE')
    frozen = row.payload + row.input_manifest
    for prohibited in ('unit_nav', '123.4567', 'official-fixture', 'sample_ids', 'calendar_dates'):
        assert prohibited not in frozen
