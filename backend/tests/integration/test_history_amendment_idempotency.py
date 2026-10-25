"""Atomic receipt/domain composition, real SQLite rollback and durable replay."""
import pytest
from django.db import transaction

from tests.history.helpers import env, market_template, history_env
from tests.history.test_amendments import prepared, fact_preview


def service():
    import importlib.util
    assert importlib.util.find_spec('pam.core.idempotency') is not None, 'Receipt-first service is missing'
    from pam.core import idempotency
    return idempotency


def command(e, p, key='same-key', request_hash='a'*64, callback=None):
    from pam.history.models import SnapshotAmendment
    from pam.history.amendments import validate_amendment_record
    from pam.core.models import ApiMutationReceipt
    mod = service()
    def create():
        a = primitive()(p, owner_id=p.owner_id, token=p.token)
        return mod.MutationResult('SNAPSHOT_AMENDMENT', a.pk, a.manifest_hash)
    def resolve(kind, identity, result_hash):
        try:
            a = SnapshotAmendment.objects.get(pk=identity, owner_id=p.owner_id, original_snapshot_id=p.original_artifact_id)
            if kind != 'SNAPSHOT_AMENDMENT' or a.manifest_hash != result_hash:
                raise ValueError()
            validate_amendment_record(a)
            return a
        except Exception as exc:
            raise mod.IntegrityFailure() from exc
    return mod.execute_idempotent_mutation(owner=e['owner'], mutation_kind='HISTORY_SNAPSHOT_AMENDMENT',
        idempotency_key=key, request_hash=request_hash, first_execution_callback=callback or create,
        typed_result_resolver=resolve)


def counts():
    from pam.history.models import HistoryCorrectionRun, SnapshotAmendment
    from pam.core.models import ApiMutationReceipt
    return tuple(m.objects.count() for m in (HistoryCorrectionRun, SnapshotAmendment, ApiMutationReceipt))


def test_receipt_first_exact_replay_survives_chain_advance(history_env):
    mod = service()
    e = history_env
    s = prepared(e)
    p = fact_preview(e, s)
    a, replayed = command(e, p)
    assert not replayed and counts() == (1, 1, 1)
    later = fact_preview(e, s, amount=140000)
    command(e, later, key='later', request_hash='b'*64)
    def forbidden():
        raise AssertionError('Replay executed a mutation')
    replay, replayed = command(e, p, callback=forbidden)
    assert replayed and replay.pk == a.pk and replay.manifest_hash == a.manifest_hash
    assert counts() == (2, 2, 2)
    with pytest.raises(mod.IdempotencyConflict):
        command(e, later, request_hash='c'*64, callback=forbidden)
    assert counts() == (2, 2, 2)


@pytest.mark.parametrize('stage', ['before_amendment', 'after_amendment', 'after_receipt'])
def test_actual_transaction_faults_rollback_all_rows(history_env, monkeypatch, stage):
    from pam.history.models import SnapshotAmendment
    from pam.core.models import ApiMutationReceipt
    service()
    p = fact_preview(history_env, prepared(history_env))
    def fail(*args, **kwargs):
        raise RuntimeError('Injected transaction failure')
    if stage == 'before_amendment':
        monkeypatch.setattr(SnapshotAmendment.objects, 'create', fail)
    elif stage == 'after_amendment':
        monkeypatch.setattr(ApiMutationReceipt.objects, 'create', fail)
    else:
        original = ApiMutationReceipt.save
        def saved_then_fail(self, *args, **kwargs):
            original(self, *args, **kwargs)
            assert ApiMutationReceipt.objects.count() == 1
            fail()
        monkeypatch.setattr(ApiMutationReceipt, 'save', saved_then_fail)
    with pytest.raises(RuntimeError, match='Injected'):
        command(history_env, p)
    assert counts() == (0, 0, 0)


def process_command(e, p, key='same-key', request_hash='a'*64):
    from dataclasses import asdict
    import json
    import os
    import subprocess
    import sys
    from django.conf import settings
    environment = dict(os.environ, PAM_DB_PATH=str(e['db']), PAM_SECRET_KEY=settings.SECRET_KEY,
        DJANGO_SETTINGS_MODULE='pam.config.settings')
    environment.pop('PAM_AUTH_DB_PATH', None)
    result = subprocess.run([sys.executable, '-m', 'tests.integration.history_mutation_worker'],
        input=json.dumps(dict(preview=asdict(p), key=key, request_hash=request_hash)),
        text=True, capture_output=True, env=environment, timeout=45)
    assert result.returncode == 0, 'Independent mutation process failed'
    return json.loads(result.stdout)


def test_restart_reopens_same_disk_database_and_recovers_lost_response(history_env):
    from django.db import connections
    e = history_env
    p = fact_preview(e, prepared(e))
    a, _ = command(e, p)
    connections.close_all()
    result = process_command(e, p)
    assert result == dict(id=str(a.pk), manifest_hash=a.manifest_hash, replayed=True, counts=[1, 1, 1])
    assert counts() == (1, 1, 1)


@pytest.mark.parametrize('case', ['same_request', 'different_request', 'different_keys'])
def test_independent_process_concurrency_serializes_receipt_and_chain(history_env, case):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connections
    e = history_env
    s = prepared(e)
    first = fact_preview(e, s)
    second = first if case == 'same_request' else fact_preview(e, s, amount=140000)
    key2 = 'other-key' if case == 'different_keys' else 'same-key'
    hash2 = 'a'*64 if case == 'same_request' else 'b'*64
    connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        left = pool.submit(process_command, e, first)
        right = pool.submit(process_command, e, second, key2, hash2)
        results = [left.result(), right.result()]
    assert counts() == (1, 1, 1)
    if case == 'same_request':
        assert sorted(r['replayed'] for r in results) == [False, True]
        assert results[0]['id'] == results[1]['id']
    else:
        code = 'IDEMPOTENCY_CONFLICT' if case == 'different_request' else 'AMENDMENT_CHAIN_CONFLICT'
        assert sum(r.get('error') == code for r in results) == 1
        assert sum(r.get('replayed') is False for r in results) == 1


def test_busy_exhaustion_then_retry_is_safe(history_env):
    import sqlite3
    from django.db import connection, connections
    from pam.core.errors import PersistenceBusy
    e = history_env
    p = fact_preview(e, prepared(e))
    connections.close_all()
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA busy_timeout=1')
    blocker = sqlite3.connect(e['db'], timeout=0.001)
    try:
        blocker.execute('BEGIN IMMEDIATE')
        with pytest.raises(PersistenceBusy):
            command(e, p)
    finally:
        blocker.rollback()
        blocker.close()
    assert counts() == (0, 0, 0)
    assert command(e, p)[1] is False and counts() == (1, 1, 1)


@pytest.mark.parametrize('field,value', [('result_hash', 'c'*64), ('result_id', '0'*31+'1'),
    ('result_kind', 'REPORT_AMENDMENT')])
def test_corrupted_receipt_fails_closed_without_repair(history_env, field, value):
    from django.db import connection
    from pam.core.models import ApiMutationReceipt
    mod = service()
    e = history_env
    p = fact_preview(e, prepared(e))
    command(e, p)
    # Corruption fixture deliberately bypasses DB guards; ordinary SQL tampering
    # is independently rejected by the receipt schema tests.
    with connection.cursor() as cursor:
        cursor.execute('DROP TRIGGER core_api_receipt_no_update')
        cursor.execute('PRAGMA ignore_check_constraints=ON')
        try:
            cursor.execute(f'UPDATE core_apimutationreceipt SET {field}=%s', [value])
        finally:
            cursor.execute('PRAGMA ignore_check_constraints=OFF')
    with pytest.raises(mod.IntegrityFailure):
        command(e, p)
    assert counts() == (1, 1, 1)


def primitive():
    from pam.history import amendments
    assert hasattr(amendments, 'commit_snapshot_amendment_in_transaction'), 'Transaction primitive is missing'
    return amendments.commit_snapshot_amendment_in_transaction


def test_transaction_primitive_requires_controlled_root(history_env):
    from pam.core.transactions import run_short_write
    p = fact_preview(history_env, prepared(history_env))
    commit = primitive()
    args = dict(owner_id=history_env['owner'].pk, token=p.token)
    with pytest.raises(ValueError, match='controlled'):
        commit(p, **args)
    with transaction.atomic(), pytest.raises(ValueError, match='controlled'):
        commit(p, **args)
    result = run_short_write(lambda: commit(p, **args))
    assert result.manifest_hash == p.manifest_hash


def test_controlled_root_rejects_nested_wrapper_and_hooks(history_env):
    from pam.core.transactions import run_short_write
    from pam.history.amendments import commit_snapshot_amendment
    from pam.history.models import HistoryCorrectionRun, SnapshotAmendment
    p = fact_preview(history_env, prepared(history_env))
    primitive()
    with pytest.raises(ValueError, match='outermost'):
        run_short_write(lambda: commit_snapshot_amendment(p, owner_id=p.owner_id, token=p.token))
    def write():
        result = primitive()(p, owner_id=p.owner_id, token=p.token)
        transaction.on_commit(lambda: None)
        return result
    with pytest.raises(ValueError, match='commit hooks'):
        run_short_write(write)
    assert HistoryCorrectionRun.objects.count() == SnapshotAmendment.objects.count() == 0
    assert commit_snapshot_amendment(p, owner_id=p.owner_id, token=p.token).manifest_hash == p.manifest_hash
