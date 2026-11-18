import importlib.util
import json

import pytest
from django.db import connection, IntegrityError

from tests.history.helpers import (env, market_template, history_env, cash, historical_run, snapshot,
    END, CAPTURED, CONFIRMED)


def test_history_app_exists():
    assert importlib.util.find_spec('pam.history') is not None, 'WU022 history app is missing'


def test_incomplete_history_is_durable_without_synthetic_run(history_env, monkeypatch):
    from pam.calculation.models import ValuationRun
    from pam.history.snapshots import validate_snapshot_integrity
    def forbidden(*a, **k):
        pytest.fail('WU022 must never synthesize a historical run')
    monkeypatch.setattr('pam.calculation.inputs.capture_inputs', forbidden)
    result = snapshot(history_env)
    row = result.snapshot
    assert row.period_end == END and row.captured_at == CAPTURED
    assert row.coverage_status == 'INCOMPLETE' and row.valuation_run_id is None
    assert json.loads(row.payload)['historical_valuation_run'] == 'UNAVAILABLE'
    assert not ValuationRun.objects.exists()
    assert validate_snapshot_integrity(row, owner_id=history_env['owner'].pk)


def test_exact_historical_run_is_inherited_unchanged(history_env):
    from pam.history.snapshots import validate_snapshot_integrity
    e = history_env
    cash(e)
    run = historical_run(e)
    result = snapshot(e)
    row = result.snapshot
    assert row.valuation_run_id == run.pk and row.risk_assessment_id == run.assessment.pk
    payload = json.loads(row.payload)
    assert payload['publication']['run_id'] == str(run.pk)
    assert payload['publication']['input_hash'] == run.input_hash
    assert payload['publication']['context_hash'] == run.context_hash
    assert payload['publication']['compact_hash'] == run.compact_hash
    assert payload['publication']['risk_assessment']['coverage'] == run.assessment.coverage
    assert payload['publication']['rebalance_assessment'] == run.assessment.rebalance
    assert validate_snapshot_integrity(row, owner_id=e['owner'].pk)


@pytest.mark.parametrize('legacy_compact', [False, True])
def test_month_end_snapshot_uses_the_captured_yield_business_date(history_env, monkeypatch, legacy_compact):
    from datetime import date, datetime, timezone
    from pam.calculation import publication
    from pam.history.snapshots import validate_snapshot_integrity
    from pam.market.yield_store import publish_bundle
    from tests.market.test_yield_store import actual_bundle

    e = history_env
    cash(e)
    end = date(2026, 11, 30)
    valued = datetime(2026, 12, 1, tzinfo=timezone.utc)
    captured = datetime(2026, 12, 6, tzinfo=timezone.utc)
    benchmark = publish_bundle(*actual_bundle(), captured_at=datetime(2026, 11, 3, tzinfo=timezone.utc))
    with monkeypatch.context() as patch:
        if legacy_compact:
            patch.setattr(publication, 'market_leaf_business_date', lambda leaf: None, raising=False)
        run = historical_run(e, valuation_date=end, valuation_at=valued, yield_benchmark_id=benchmark.pk,
            calculation_closure_enabled=True)
    original = run.compact_manifest
    leaf, = json.loads(original)['leaves']
    assert leaf['business_date'] == (None if legacy_compact else '2026-11-02')
    row = snapshot(e, period='2026-11', clock=lambda: captured).snapshot
    assert row.valuation_run_id == run.pk
    assert validate_snapshot_integrity(row, owner_id=e['owner'].pk)
    run.refresh_from_db()
    assert run.compact_manifest == original


def test_initial_and_items_are_immutable_in_orm_and_database(history_env):
    from pam.core.errors import ImmutableRecord
    from pam.history.models import MonthlySnapshot, MonthlySnapshotItem
    row = snapshot(history_env).snapshot
    item = row.items.first()
    for record, model in ((row, MonthlySnapshot), (item, MonthlySnapshotItem)):
        with pytest.raises(ImmutableRecord):
            record.save()
        with pytest.raises(ImmutableRecord):
            record.delete()
        with pytest.raises(ImmutableRecord):
            model.objects.filter(pk=record.pk).delete()
        for operation in ('UPDATE', 'DELETE'):
            sql = (f'UPDATE {model._meta.db_table} SET id=id WHERE id=%s' if operation == 'UPDATE'
                else f'DELETE FROM {model._meta.db_table} WHERE id=%s')
            with pytest.raises(IntegrityError), connection.cursor() as cursor:
                cursor.execute(sql, [record.pk.hex])


def test_duplicate_initial_returns_same_artifact(history_env):
    from pam.history.models import MonthlySnapshot
    first = snapshot(history_env)
    again = snapshot(history_env)
    assert first.snapshot.pk == again.snapshot.pk and again.status == 'EXISTING'
    assert MonthlySnapshot.objects.count() == 1


def test_late_correction_requires_amendment_and_preserves_original(history_env):
    from tests.history.helpers import confirmations
    first = snapshot(history_env).snapshot
    before = (first.payload, first.input_manifest, first.payload_hash, first.manifest_hash, first.input_root)
    confirmations(history_env)
    result = snapshot(history_env)
    first.refresh_from_db()
    assert result.status == 'AMENDMENT_REQUIRED'
    assert before == (first.payload, first.input_manifest, first.payload_hash, first.manifest_hash, first.input_root)


@pytest.mark.parametrize('field', ['payload_hash', 'manifest_hash', 'input_root', 'schema_version', 'selection_hash', 'owner_id'])
def test_integrity_detects_tampered_bindings(history_env, field):
    from copy import copy
    from pam.history.snapshots import validate_snapshot_integrity
    row = copy(snapshot(history_env).snapshot)
    setattr(row, field, 123456 if field == 'owner_id' else 'tampered')
    with pytest.raises(Exception):
        validate_snapshot_integrity(row, owner_id=history_env['owner'].pk)


def test_compact_capture_and_integrity_never_join_live_market_or_current_pointer(history_env, monkeypatch):
    from pam.market.models import Observation, RawBody
    from pam.calculation.models import CurrentAssessment
    from pam.history.snapshots import validate_snapshot_integrity
    cash(history_env)
    run = historical_run(history_env)
    def forbidden(*a, **k):
        pytest.fail('Live market/current pointer access during history capture')
    for model in (Observation, RawBody, CurrentAssessment):
        for method in ('filter', 'get', 'all'):
            monkeypatch.setattr(model.objects, method, forbidden)
    row = snapshot(history_env).snapshot
    assert row.valuation_run_id == run.pk
    assert validate_snapshot_integrity(row, owner_id=history_env['owner'].pk)


def test_owner_isolation_for_snapshot_and_explicit_run(history_env):
    from django.contrib.auth import get_user_model
    from pam.history.snapshots import validate_snapshot_integrity, snapshot_replay_status
    from pam.history.models import MonthlySnapshot
    from pam.calculation.models import ValuationRun
    row = snapshot(history_env).snapshot
    run = historical_run(history_env)
    other = get_user_model().objects.create(username='other-synthetic-owner')
    for function in (validate_snapshot_integrity, snapshot_replay_status):
        with pytest.raises(MonthlySnapshot.DoesNotExist):
            function(row.pk, owner_id=other.pk)
        with pytest.raises(MonthlySnapshot.DoesNotExist):
            function(row, owner_id=other.pk)
    with pytest.raises(ValuationRun.DoesNotExist):
        snapshot(history_env, owner_id=other.pk, run_id=run.pk)


def test_unique_initial_and_replace_guards_are_real_sql_constraints(history_env):
    from uuid import uuid4
    from pam.history.models import MonthlySnapshot
    row = snapshot(history_env).snapshot
    table = row._meta.db_table
    names = [f.column for f in row._meta.concrete_fields]
    cols = ','.join('"' + n + '"' for n in names)
    values = ','.join('%s' if n == 'id' else '"' + n + '"' for n in names)
    for prefix in ('INSERT', 'INSERT OR REPLACE'):
        with pytest.raises(IntegrityError), connection.cursor() as cursor:
            cursor.execute(f'{prefix} INTO {table} ({cols}) SELECT {values} FROM {table} WHERE id=%s',
                [uuid4().hex, row.pk.hex])
    assert MonthlySnapshot.objects.count() == 1


def test_offline_integrity_crosschecks_metric_output_leaf(history_env):
    from copy import copy
    from pam.calculation.context import digest
    from pam.calculation.models import json_text
    from pam.history.snapshots import validate_snapshot_integrity
    cash(history_env)
    historical_run(history_env)
    row = copy(snapshot(history_env).snapshot)
    payload, manifest = json.loads(row.payload), json.loads(row.input_manifest)
    payload['publication']['metrics'][0]['value'] = '987654321'
    row.payload = json_text(payload)
    row.payload_hash = digest(row.payload)
    manifest['payload_hash'] = row.payload_hash
    row.input_manifest = json_text(manifest)
    row.manifest_hash = digest(row.input_manifest)
    with pytest.raises(ValueError):
        validate_snapshot_integrity(row, owner_id=history_env['owner'].pk)


def test_unknown_compact_version_is_not_eligible_even_with_valid_hash(history_env):
    from copy import copy
    from pam.history.provenance import selection, eligible_publication
    from pam.calculation.context import digest
    from pam.calculation.models import json_text
    e = history_env
    run = copy(historical_run(e))
    selected = selection(e['owner'].pk, END, CAPTURED)
    compact = json.loads(run.compact_manifest)
    compact['version'] = 'unrecognized-v999'
    run.compact_manifest = json_text(compact)
    run.compact_hash = digest(run.compact_manifest)
    assert eligible_publication(run, owner_id=e['owner'].pk, end=END, captured_at=CAPTURED,
        strategy=selected['strategy'], confirmations=selected['confirmations'], accounts=selected['accounts']) is None
