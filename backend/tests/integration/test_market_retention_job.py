"""WU020: real disk SQLite, synthetic observations and temporary body storage."""
import pytest
from django.utils import timezone

from tests.collector.test_retention_foundation import env, market_template, add, NOW


def job_context():
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition
    from pam.jobs.scheduler import begin_run
    now = timezone.now()
    definition = JobDefinition.objects.create(job_key='fixture-retention', handler_key='fixture-retention',
        enabled=True, start_at=now, interval_seconds=60)
    return begin_run(definition.pk, now, acquire('fixture-retention', ttl_seconds=300))


def test_observation_mutation_and_actual_checkpoint_share_one_commit(env):
    from pam.jobs.models import JobRun, JobBatch
    from pam.jobs.scheduler import BatchResult, commit_batch
    row = add(env)
    decision = env['service'].candidate(row.pk, NOW)
    context = job_context()
    def mutation():
        deleted = env['service']._delete_observation_in_transaction(decision)
        return BatchResult(candidates=1, deleted_observations=int(deleted))
    result = commit_batch(context, 'delete-one', {'identity': str(row.pk)}, mutation)
    assert result.deleted_observations == 1
    assert not env['m'].Observation.objects.filter(pk=row.pk).exists()
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.checkpoint == {'identity': str(row.pk)}
    assert run.result['deleted_observations'] == JobBatch.objects.get(run=run).result['deleted_observations'] == 1
    assert commit_batch(context, 'delete-one', run.checkpoint,
        lambda: pytest.fail('Committed deletion replayed')) == result


@pytest.mark.parametrize('failure', ['exception', 'version', 'fence'])
def test_observation_post_mutation_failure_rolls_back_delete_counts_and_checkpoint(env, failure):
    from datetime import timedelta
    from pam.jobs.models import JobDefinition, JobRun, JobBatch, SchedulerLease
    from pam.jobs.lease import FenceLost
    from pam.jobs.scheduler import BatchResult, commit_batch, VersionChanged
    row = add(env)
    decision = env['service'].candidate(row.pk, NOW)
    context = job_context()
    def mutation():
        assert env['service']._delete_observation_in_transaction(decision)
        if failure == 'exception':
            raise RuntimeError('synthetic crash before checkpoint')
        if failure == 'version':
            JobDefinition.objects.update(config_version=2)
        else:
            SchedulerLease.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        return BatchResult(candidates=1, deleted_observations=1)
    error = {'exception': RuntimeError, 'version': VersionChanged, 'fence': FenceLost}[failure]
    with pytest.raises(error):
        commit_batch(context, 'delete-one', {'identity': str(row.pk)}, mutation)
    assert env['m'].Observation.objects.filter(pk=row.pk).exists()
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.checkpoint == run.result == {}
    assert not JobBatch.objects.filter(run=run).exists()


def test_transaction_primitive_requires_transaction_and_rechecks_generation(env):
    from pam.core.transactions import bump_generation, run_short_write
    row = add(env)
    decision = env['service'].candidate(row.pk, NOW)
    with pytest.raises(ValueError, match='transaction'):
        env['service']._delete_observation_in_transaction(decision)
    bump_generation()
    assert not run_short_write(lambda: env['service']._delete_observation_in_transaction(decision))
    assert env['m'].Observation.objects.filter(pk=row.pk).exists()


def test_body_finalization_and_actual_bytes_commit_with_checkpoint_without_file_io(env, monkeypatch):
    from dataclasses import replace
    from django.db import connection
    from pam.core.transactions import run_short_write
    from pam.jobs.scheduler import BatchResult, commit_batch
    from pam.jobs.models import JobRun
    row = add(env)
    service = env['service']
    decision = service.body_candidate(row.evidence.body_id, NOW)
    context = job_context()
    remove = env['store']._remove
    def remove_outside_transaction(identity):
        assert not connection.in_atomic_block
        remove(identity)
    monkeypatch.setattr(env['store'], '_remove', remove_outside_transaction)
    with service._prepared_body_prune(decision) as receipt:
        assert receipt.body_hash == row.evidence.body_id
        assert receipt.size == len(b'official-fixture')
        assert not env['store'].path(receipt.body_hash).exists()
        with pytest.raises(ValueError, match='receipt'):
            run_short_write(lambda: service._finalize_body_prune_in_transaction(replace(receipt)))
        with monkeypatch.context() as guarded:
            guarded.setattr(env['store'], 'path', lambda *a: pytest.fail('File IO in final transaction'))
            def finalize():
                size = service._finalize_body_prune_in_transaction(receipt)
                return BatchResult(candidates=1, pruned_bodies=1, pruned_bytes=size)
            result = commit_batch(context, 'body-one', {'body': receipt.body_hash}, finalize)
            assert result.pruned_bodies == 1 and result.pruned_bytes == receipt.size
        assert commit_batch(context, 'body-one', {'body': receipt.body_hash},
            lambda: pytest.fail('Repeated physical prune')) == result
    assert env['m'].RawBody.objects.get(pk=row.evidence.body_id).availability == 'PRUNED'
    assert JobRun.objects.get(pk=context.ref.run_id).result['pruned_bytes'] == len(b'official-fixture')
    with pytest.raises(ValueError, match='receipt'):
        run_short_write(lambda: service._finalize_body_prune_in_transaction(receipt))


def test_body_final_commit_failure_leaves_durable_pruning_and_retry_counts_once(env):
    from pam.jobs.scheduler import BatchResult, commit_batch
    from pam.jobs.models import JobRun, JobBatch
    row = add(env)
    service = env['service']
    decision = service.body_candidate(row.evidence.body_id, NOW)
    context = job_context()
    with service._prepared_body_prune(decision) as receipt:
        def crash():
            service._finalize_body_prune_in_transaction(receipt)
            raise RuntimeError('synthetic crash before final commit')
        with pytest.raises(RuntimeError):
            commit_batch(context, 'body-one', {'body': receipt.body_hash}, crash)
    body = env['m'].RawBody.objects.get(pk=row.evidence.body_id)
    assert body.availability == 'PRUNING' and body.prune_intent is not None
    assert not env['store'].path(body.pk).exists()
    assert JobRun.objects.get(pk=context.ref.run_id).result == {}
    assert not JobBatch.objects.exists()
    # A fresh service must qualify the existing durable intent before issuing a receipt.
    service = env['r'].RetentionService(env['store'], env['owners'])
    with service._prepared_body_prune(decision) as receipt:
        def finalize():
            size = service._finalize_body_prune_in_transaction(receipt)
            return BatchResult(candidates=1, pruned_bodies=1, pruned_bytes=size)
        assert commit_batch(context, 'body-one', {'body': body.pk}, finalize).pruned_bodies == 1
    assert env['m'].RawBody.objects.get(pk=body.pk).availability == 'PRUNED'
    assert JobRun.objects.get(pk=context.ref.run_id).result['pruned_bodies'] == 1


@pytest.mark.parametrize('stage', ['before_remove', 'after_remove'])
def test_body_interruption_preserves_intent_and_generation_change_refuses_recovery(env, monkeypatch, stage):
    from pam.core.transactions import bump_generation
    row = add(env)
    decision = env['service'].body_candidate(row.evidence.body_id, NOW)
    remove = env['store']._remove
    def crash(identity):
        if stage == 'after_remove':
            remove(identity)
        raise OSError('synthetic interruption')
    with monkeypatch.context() as failure:
        failure.setattr(env['store'], '_remove', crash)
        with pytest.raises(OSError):
            with env['service']._prepared_body_prune(decision):
                pytest.fail('No receipt after incomplete physical stage')
    body = env['m'].RawBody.objects.get(pk=row.evidence.body_id)
    assert body.availability == 'PRUNING'
    bump_generation()
    with pytest.raises(ValueError, match='generation'):
        with env['service']._prepared_body_prune(decision):
            pytest.fail('Changed generation resumed')
    assert env['m'].RawBody.objects.get(pk=body.pk).availability == 'PRUNING'
