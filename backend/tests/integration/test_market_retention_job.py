"""WU020: real disk SQLite, synthetic observations and temporary body storage."""
import pytest
from django.utils import timezone

from tests.collector.test_retention_foundation import env, market_template, add, NOW


def job_context(config=None):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition
    from pam.jobs.scheduler import begin_run
    now = timezone.now()
    definition = JobDefinition.objects.create(job_key='fixture-retention', handler_key='fixture-retention',
        enabled=True, start_at=now, interval_seconds=60, config=config or {})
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
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA synchronous')
            assert cursor.fetchone()[0] == 3, 'PRUNING intent must be durably qualified before physical removal'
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
    assert env['store'].path(body.pk).exists() == (stage == 'before_remove')
    if stage == 'before_remove':
        assert env['store']._read_bytes(body.pk) == b'official-fixture'
    bump_generation()
    with pytest.raises(ValueError, match='generation'):
        with env['service']._prepared_body_prune(decision):
            pytest.fail('Changed generation resumed')
    assert env['m'].RawBody.objects.get(pk=body.pk).availability == 'PRUNING'


def test_retention_job_defaults_to_cleanup_disabled(env):
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.jobs.models import JobRun
    row = add(env)
    context = job_context()
    assert MarketDataRetentionJob(env['service'], clock=lambda: NOW)(context).complete
    assert env['m'].Observation.objects.filter(pk=row.pk).exists()
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.result['deleted_observations'] == run.result['pruned_bodies'] == 0
    assert run.checkpoint['reason'] == 'CLEANUP_DISABLED'


def test_retention_job_deletes_old_unprotected_and_records_actual_summary(env):
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.jobs.models import JobRun
    row = add(env)
    context = job_context({'cleanup_enabled': True})
    outcome = MarketDataRetentionJob(env['service'], clock=lambda: NOW)(context)
    assert outcome.complete and outcome.last_success_data_date is None
    assert not env['m'].Observation.objects.filter(pk=row.pk).exists()
    assert env['m'].RawBody.objects.get(pk=row.evidence.body_id).availability == 'PRUNED'
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.result['deleted_observations'] == run.result['pruned_bodies'] == 1
    assert run.result['pruned_bytes'] == len(b'official-fixture')
    assert run.checkpoint['run_started_at'] == NOW.isoformat()
    assert run.checkpoint['policy_version'] == 'UDR004-v1'
    assert run.checkpoint['phase'] == 'complete'
    assert run.checkpoint['last_prune_intent'] == str(env['m'].RawBody.objects.get(pk=row.evidence.body_id).prune_intent)


def test_observation_selection_skips_cutoff_and_newer_rows_for_each_kind(env):
    from datetime import timedelta
    from decimal import Decimal
    from pam.jobs.market_retention import MarketDataRetentionJob

    policy = env['r'].Policy(version='fixture', observation_days=730, observation_overrides={'fx': 30})
    nav_cutoff = policy.cutoff(NOW, 'observation', 'nav')
    fx_cutoff = policy.cutoff(NOW, 'observation', 'fx')
    at_cutoff = add(env, nav_cutoff)
    add(env, NOW.date())
    expired = fx_cutoff - timedelta(days=1)
    evidence = add(env, expired, parsed=False)
    fx = env['o'].accept(env['source'], evidence, env['c'].FX('USD', 'CNY', expired, Decimal('7'), Decimal(1), 'FIXTURE'),
                         observed_on=NOW.date())

    select = MarketDataRetentionJob._observation_after
    assert select(None, policy, NOW).pk == fx.pk
    assert select(['fx', expired.isoformat(), str(fx.pk)], policy, NOW) is None
    assert env['service'].candidate(at_cutoff.pk, NOW).reason == 'CUTOFF_NOT_STRICTLY_EARLIER'


def test_retention_job_resumes_own_pending_body_and_does_not_repeat_counts(env, monkeypatch):
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import begin_run, finish_run
    row = add(env)
    context = job_context({'cleanup_enabled': True})
    remove = env['store']._remove
    def crash(identity):
        remove(identity)
        raise OSError('synthetic crash after physical removal')
    with monkeypatch.context() as fail:
        fail.setattr(env['store'], '_remove', crash)
        with pytest.raises(OSError):
            MarketDataRetentionJob(env['service'], clock=lambda: NOW)(context)
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.result['deleted_observations'] == 1 and run.result['pruned_bodies'] == 0
    assert run.checkpoint['pending_body']['identity'] == row.evidence.body_id
    finish_run(context, succeeded=False, error_category='IO_ERROR')
    retry = begin_run(run.definition_id, run.scheduled_slot, context.token)
    service = env['r'].RetentionService(env['store'], env['owners'])
    assert MarketDataRetentionJob(service, clock=lambda: NOW)(retry).complete
    run.refresh_from_db()
    assert run.result['deleted_observations'] == run.result['pruned_bodies'] == 1
    assert run.result['pruned_bytes'] == len(b'official-fixture')
    assert run.checkpoint['run_started_at'] == NOW.isoformat()


@pytest.mark.parametrize('protection', ['cutoff', 'recent', 'fallback', 'window', 'durable', 'temporary', 'conflict', 'shared'])
def test_retention_job_protection_overrides_aggressive_policy(env, protection):
    from datetime import date, timedelta
    from pam.jobs.market_retention import MarketDataRetentionJob
    env['r'].configure_policy(env['r'].Policy(version='aggressive-job', observation_days=30, raw_body_days=30))
    day = NOW.date()-timedelta(days=30 if protection == 'cutoff' else 1 if protection == 'recent' else 500)
    row = add(env, day)
    if protection == 'fallback':
        env['r'].activate_scope('test-owner', row.source_id, row.semantic_key, 'fixture-active-holding')
    elif protection == 'window':
        env['r'].declare_window('test-owner', 'fixture-window', row.source_id, row.semantic_key,
            day, day+timedelta(days=1), 'calendar-v1', [row.pk], required_complete=True)
    elif protection in ('durable', 'temporary', 'shared'):
        if protection == 'temporary':
            env['owners'].register('test-owner', lambda reference: True)
        env['r'].pin_inputs('test-owner', 'fixture-pin', [row.pk], pin_class='EXPLICIT_HISTORICAL_EVIDENCE',
            reason='Required exact dependency', durable=protection != 'temporary', require_body=protection == 'shared')
        if protection == 'shared':
            other = add(env, day+timedelta(days=1), body_required=True)
            assert other.evidence.body_id == row.evidence.body_id
    elif protection == 'conflict':
        add(env, day, value='2')
    context = job_context({'cleanup_enabled': True})
    assert MarketDataRetentionJob(env['service'], clock=lambda: NOW)(context).complete
    assert env['m'].Observation.objects.filter(pk=row.pk).exists()
    row.refresh_from_db()
    assert row.as_of_date == day
    if protection == 'shared':
        assert env['m'].RawBody.objects.get(pk=row.evidence.body_id).availability == 'PRESENT'


@pytest.mark.parametrize('invalid', ['policy', 'owner', 'coverage'])
def test_retention_job_unknown_policy_or_protection_fails_closed(env, invalid):
    from pam.jobs.market_retention import MarketDataRetentionJob, RetentionUnavailable
    row = add(env)
    if invalid == 'policy':
        env['m'].MarketState.objects.filter(pk=1).update(policy=None)
    elif invalid == 'owner':
        env['m'].ProtectionOwner.objects.create(name='future-unknown-owner', version='v1')
    else:
        env['m'].MarketState.objects.filter(pk=1).update(protection_complete=False)
    context = job_context({'cleanup_enabled': True})
    with pytest.raises(RetentionUnavailable) as failure:
        MarketDataRetentionJob(env['service'], clock=lambda: NOW)(context)
    if invalid == 'coverage':
        from pam.jobs.models import JobRun
        from pam.jobs.scheduler import finish_run
        assert str(failure.value) == failure.value.reason == 'INCOMPLETE_PROTECTION_OR_INTEGRITY'
        finish_run(context, succeeded=False, error_category=failure.value.category)
        assert JobRun.objects.get(pk=context.ref.run_id).error_category == 'RETENTION_PROTECTION_INCOMPLETE'
    assert env['m'].Observation.objects.filter(pk=row.pk).exists()
    assert env['store'].read(row.evidence.body_id) == b'official-fixture'


def test_retention_budget_releases_writer_and_retry_keeps_fixed_cutoffs(env):
    from datetime import date, timedelta
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import begin_run, finish_run
    first = add(env, date(2020, 1, 1))
    second = add(env, date(2020, 1, 2))
    context = job_context({'cleanup_enabled': True, 'batch_size': 1, 'runtime_budget_seconds': 1})
    ticks = iter([0, 0, 2])
    outcome = MarketDataRetentionJob(env['service'], clock=lambda: NOW, monotonic=lambda: next(ticks))(context)
    assert not outcome.complete
    assert not env['m'].Observation.objects.filter(pk=first.pk).exists()
    assert env['m'].Observation.objects.filter(pk=second.pk).exists()
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.result['deleted_observations'] == 1
    cutoffs = run.checkpoint['cutoffs']
    finish_run(context, succeeded=False, error_category='INCOMPLETE')
    retry = begin_run(run.definition_id, run.scheduled_slot, context.token)
    assert MarketDataRetentionJob(env['service'], clock=lambda: NOW+timedelta(days=10))(retry).complete
    run.refresh_from_db()
    assert run.checkpoint['cutoffs'] == cutoffs and run.checkpoint['run_started_at'] == NOW.isoformat()
    assert run.result['deleted_observations'] == 2 and run.result['pruned_bodies'] == 1


def test_new_retention_run_refuses_an_unowned_unfinished_prune(env, monkeypatch):
    from pam.jobs.market_retention import MarketDataRetentionJob, RetentionUnavailable
    row = add(env)
    decision = env['service'].body_candidate(row.evidence.body_id, NOW)
    def deny(identity):
        raise PermissionError('synthetic unlink refusal')
    with monkeypatch.context() as fail:
        fail.setattr(env['store'], '_remove', deny)
        with pytest.raises(PermissionError):
            env['service'].prune_body(decision)
    context = job_context({'cleanup_enabled': True})
    with pytest.raises(RetentionUnavailable):
        MarketDataRetentionJob(env['service'], clock=lambda: NOW)(context)
    assert env['m'].Observation.objects.filter(pk=row.pk).exists()
    assert env['store']._read_bytes(row.evidence.body_id) == b'official-fixture'


def test_same_hash_legacy_collector_waits_until_finalization_releases_storage_lock(env):
    import os
    import subprocess
    import sys
    import time
    if os.name != 'posix':
        pytest.skip('Cross-process flock coordination requires the Linux test harness.')
    from pam.core.transactions import run_short_write
    row = add(env)
    decision = env['service'].body_candidate(row.evidence.body_id, NOW)
    code = '''
import django,sys
from datetime import date,datetime,timezone
django.setup()
from pam.market.models import MarketSource
from pam.market.evidence import archive,BodyStore
source=MarketSource.objects.get(pk=sys.argv[2])
print('ARCHIVE_READY',flush=True)
archive(source,BodyStore(sys.argv[1]),b'official-fixture',fetched_at=datetime(2026,10,12,tzinfo=timezone.utc),
    mime_type='text/xml',request_path='/fixture',parser_version='fixture-v1',as_of_date=date(2020,1,2))
print('ARCHIVE_COMPLETE',flush=True)
'''
    child = None
    try:
        with env['service']._prepared_body_prune(decision) as receipt:
            child = subprocess.Popen([sys.executable, '-c', code, str(env['store'].root), str(row.source_id)],
                env={**os.environ, 'PAM_DB_PATH':str(env['db']), 'PAM_AUTH_DB_PATH':str(env['db']),
                    'DJANGO_SETTINGS_MODULE':'pam.config.settings'},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            assert child.stdout.readline().strip() == 'ARCHIVE_READY'
            time.sleep(0.3)
            assert child.poll() is None, 'Collector bypassed storage coordination'
            assert not env['store'].path(receipt.body_hash).exists()
            assert run_short_write(lambda: env['service']._finalize_body_prune_in_transaction(receipt)) == len(b'official-fixture')
        output, error = child.communicate(timeout=15)
        assert child.returncode == 0 and 'ARCHIVE_COMPLETE' in output, error
        assert env['m'].RawBody.objects.get(pk=row.evidence.body_id).availability == 'PRESENT'
        assert env['store'].read(row.evidence.body_id) == b'official-fixture'
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            child.communicate(timeout=10)


def test_repeated_handler_call_uses_committed_checkpoint_not_stale_context_snapshot(env):
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.jobs.models import JobRun, JobBatch
    add(env)
    context = job_context({'cleanup_enabled': True})
    handler = MarketDataRetentionJob(env['service'], clock=lambda: NOW)
    assert handler(context).complete
    first = JobRun.objects.get(pk=context.ref.run_id)
    counts, batches, checkpoint = dict(first.result), JobBatch.objects.count(), dict(first.checkpoint)
    assert context.checkpoint == {}  # The WU019 context is an immutable begin-run snapshot.
    assert handler(context).complete
    first.refresh_from_db()
    assert first.result == counts and first.checkpoint == checkpoint and JobBatch.objects.count() == batches


def test_fence_loss_during_prepare_rolls_back_intent_before_file_removal(env, monkeypatch):
    from datetime import timedelta
    from pam.jobs.lease import FenceLost
    from pam.jobs.models import SchedulerLease
    from pam.jobs.market_retention import _checked
    row = add(env)
    decision = env['service'].body_candidate(row.evidence.body_id, NOW)
    context = job_context({'cleanup_enabled': True})
    original = env['service']._receipt
    def expire_after_mutation(body):
        receipt = original(body)
        SchedulerLease.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        return receipt
    monkeypatch.setattr(env['service'], '_receipt', expire_after_mutation)
    with pytest.raises(FenceLost):
        with env['service']._prepared_body_prune(decision, check_context=lambda: _checked(context)):
            pytest.fail('Expired fence issued a physical removal receipt')
    body = env['m'].RawBody.objects.get(pk=row.evidence.body_id)
    assert body.availability == 'PRESENT' and body.prune_intent is None
    assert env['store'].read(body.pk) == b'official-fixture'


def test_same_hash_pruned_body_rebuild_reads_only_outside_write_transaction(env, monkeypatch):
    from django.db import connection
    from pam.market.evidence import archive
    row = add(env)
    identity = row.evidence.body_id
    assert env['service'].prune_body(env['service'].body_candidate(identity, NOW))
    assert env['m'].RawBody.objects.get(pk=identity).availability == 'PRUNED'
    reads = []
    original = env['store']._read_bytes
    def read_outside_transaction(body_hash):
        reads.append(connection.in_atomic_block)
        assert not connection.in_atomic_block, 'Same-hash rebuild file read holds the SQLite writer'
        return original(body_hash)
    monkeypatch.setattr(env['store'], '_read_bytes', read_outside_transaction)
    rebuilt = archive(env['source'], env['store'], b'official-fixture', fetched_at=NOW,
        mime_type='text/xml', request_path='/fixture', parser_version='fixture-v1',
        as_of_date=row.as_of_date)
    assert reads and not any(reads)
    assert rebuilt.body_id == identity
    assert env['m'].RawBody.objects.get(pk=identity).availability == 'PRESENT'
    assert env['store'].read(identity) == b'official-fixture'


def test_body_after_skips_unexpired_bodies(env):
    from pam.jobs.market_retention import MarketDataRetentionJob
    from pam.market.evidence import archive
    from pam.market.retention import Policy
    from pam.jobs.models import JobRun

    archive(env['source'], env['store'], b'fresh-body', fetched_at=NOW,
            mime_type='text/xml', request_path='/fixture', parser_version='fixture-v1',
            as_of_date=NOW.date())
    handler = MarketDataRetentionJob(env['service'], clock=lambda: NOW)
    _, policy = handler._policy()
    assert isinstance(policy, Policy)
    assert MarketDataRetentionJob._body_after(None, policy, NOW) is None

    context = job_context({'cleanup_enabled': True})
    assert handler(context).complete
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.result['candidates'] == 0


def test_pins_validation_uses_bounded_queries_across_many_pins(env):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from pam.market.evidence import archive
    import uuid

    owner = env['m'].ProtectionOwner.objects.first()
    for idx in range(25):
        ev = archive(env['source'], env['store'], f'pinned-{idx}'.encode(), fetched_at=NOW,
                     mime_type='text/xml', request_path='/fixture', parser_version='fixture-v1',
                     as_of_date=NOW.date())
        env['m'].RetentionPin.objects.create(
            group=uuid.uuid4(),
            owner=owner,
            reference='ref-1',
            pin_class='SOURCE_VALIDATION',
            reason='Pin regression test',
            target_kind='body',
            target_identity=ev.body_id,
            scope={},
            durable=False,
            policy_version=env['policy'].version,
            protection_version=0,
        )

    with CaptureQueriesContext(connection) as ctx:
        pins = env['service']._pins()
    assert len(pins) == 25
    assert len(ctx) <= 8
