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
