"""Formal account work uses the existing fenced scheduler and private projections."""
from datetime import timedelta
import json
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
import pytest


def test_formal_scheduler_refuses_base_mode(strategy_disk):
    with pytest.raises(CommandError, match='FORMAL_ACCOUNT_MODE_REQUIRED'):
        call_command('run_scheduler', '--managed-accounts', '--once')


@pytest.fixture
def managed_users(settings, request, monkeypatch):
    import socket

    def forbidden(*args, **kwargs):
        pytest.fail('Formal valuation must not start a source request.')

    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, 'pam.managed_accounts']
    settings.PAM_MANAGED_ACCOUNTS = True
    request.getfixturevalue('strategy_disk')
    settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = True
    from pam.managed_accounts.models import ManagedAccount

    def create(name, *, role='INVESTOR', state='ACTIVE'):
        user = get_user_model().objects.create(username=name, is_active=(state == 'ACTIVE'))
        ManagedAccount.objects.create(user=user, role=role, state=state, activated_at=timezone.now())
        return user

    return create


def _holding(owner, code):
    from zoneinfo import ZoneInfo
    from pam.accounts.models import AccountConfirmation, FundInstrument, Holding, HoldingRevision
    from pam.core.transactions import bump_generation, run_short_write

    now = timezone.now()
    day = now.astimezone(ZoneInfo('Asia/Shanghai')).date()

    def write():
        confirmation = AccountConfirmation.objects.create(owner=owner, module='equity',
            period=day.isoformat()[:7], as_of_date=day, confirmed_at=now, source_kind='USER_MANUAL',
            content_hash='1' * 64, preview_id=uuid4(), idempotency_key='test-holding',
            request_hash='2' * 64, published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')
        instrument, _ = FundInstrument.objects.get_or_create(fund_code=code)
        holding = Holding.objects.create(owner=owner, module='equity', bucket='sp500', fund=instrument)
        HoldingRevision.objects.create(holding=holding, confirmation=confirmation, logical_entity_type='holding',
            logical_entity_id=holding.pk, as_of_date=day, created_at=now, source_timezone='Asia/Shanghai',
            units_scaled=1_000_000, total_cost_minor=200, pending_kind='NONE', conflict_status='CLEAR',
            operation='CREATE')
        return holding, confirmation

    return run_short_write(write)


def test_formal_scheduler_publishes_private_assessments_and_displays(managed_users, tmp_path):
    from decimal import Decimal
    from pam.api.display_snapshot_registry import get_spec
    from pam.api.display_snapshots import read_snapshot
    from pam.calculation.models import CurrentAssessment
    from pam.market.contracts import NAV
    from pam.market.evidence import BodyStore, archive
    from pam.market.fund_live_nav import resolve_live_nav_contract
    from pam.market.observations import accept
    from pam.market.registry import register_source
    from pam.market.retention import Policy, configure_policy

    first = managed_users('first-investor')
    second = managed_users('second-investor')
    admin = managed_users('accounts-admin', role='ACCOUNT_ADMIN')
    _, confirmation = _holding(first, '017641')
    nav_day = confirmation.as_of_date - timedelta(days=1)
    configure_policy(Policy(version='UDR004-v1'))
    contract = resolve_live_nav_contract('017641')
    source = register_source(contract.spec)
    evidence = archive(source, BodyStore(tmp_path / 'bodies'), b'synthetic official NAV fixture',
        fetched_at=timezone.now(), as_of_date=nav_day, mime_type=contract.spec.mime_types[0],
        request_path=contract.spec.paths[0], parser_version=contract.parser)
    observation = accept(source, evidence, NAV('017641', contract.share_class, contract.currency,
        nav_day, Decimal('1.24')), observed_on=confirmation.as_of_date)

    call_command('run_scheduler', '--managed-accounts', '--once')

    assessments = {row.owner_id: row.assessment for row in CurrentAssessment.objects.select_related('assessment__run')}
    assert set(assessments) == {first.pk, second.pk}
    first_manifest = json.loads(assessments[first.pk].run.input_manifest)
    second_manifest = json.loads(assessments[second.pk].run.input_manifest)
    assert [item['entity']['fund_code'] for item in first_manifest['accounts']] == ['017641']
    assert first_manifest['selected_observation_ids'] == [str(observation.pk)]
    assert second_manifest['accounts'] == [] and second_manifest['selected_observation_ids'] == []
    route = get_spec('/api/v1/equity/')
    assert '017641' in json.dumps(read_snapshot(route, first.pk, {}).payload)
    assert '017641' not in json.dumps(read_snapshot(route, second.pk, {}).payload)
    assert read_snapshot(route, admin.pk, {}) is None


def test_managed_batches_continue_after_failed_owner_and_resume_at_next_owner(managed_users, monkeypatch):
    from pam.api.display_snapshot_registry import get_spec
    from pam.api.display_snapshots import read_snapshot
    from pam.calculation.models import CurrentAssessment
    from pam.jobs import formal_runtime
    from pam.jobs.models import JobBatch, JobDefinition
    from pam.jobs.scheduler import begin_run, finish_run

    first = managed_users('broken-investor')
    second = managed_users('second-investor')
    third = managed_users('third-investor')
    input_config = formal_runtime.managed_input_config
    has_failure = True

    def broken_input(owner_id, **kwargs):
        if owner_id == first.pk and has_failure:
            raise ValueError('synthetic private failure text')
        return input_config(owner_id, **kwargs)

    monkeypatch.setattr(formal_runtime, 'managed_input_config', broken_input)
    runtime = formal_runtime.FormalSchedulerRuntime(account_limit=2)
    try:
        runtime.prepare()
        definition = JobDefinition.objects.get(job_key='formal-account-refresh')
        context = begin_run(definition.pk, definition.start_at, runtime.token)
        handler = runtime.handlers[definition.handler_key]
        assert handler(context).complete
        assert handler(context).complete  # Resuming the same logical slot must not move the cursor twice.
        finish_run(context, succeeded=True)
        assert set(CurrentAssessment.objects.values_list('owner_id', flat=True)) == {second.pk}
        receipts = {int(row.batch_key.split(':')[1]): row.checkpoint
                    for row in JobBatch.objects.filter(run_id=context.ref.run_id, batch_key__startswith='account:')}
        assert all('owner_id' not in receipt for receipt in receipts.values())
        assert receipts[first.pk]['valuation'] == 'FAILED'
        assert receipts[second.pk]['valuation'] == 'SUCCEEDED'
        assert 'synthetic private failure text' not in json.dumps(receipts)

        next_context = begin_run(definition.pk, definition.start_at + timedelta(minutes=1), runtime.token)
        assert handler(next_context).complete
        finish_run(next_context, succeeded=True)
        assert set(CurrentAssessment.objects.values_list('owner_id', flat=True)) == {second.pk, third.pk}

        has_failure = False
        retry = begin_run(definition.pk, definition.start_at + timedelta(minutes=2), runtime.token)
        assert handler(retry).complete
        finish_run(retry, succeeded=True)
        assert set(CurrentAssessment.objects.values_list('owner_id', flat=True)) == {first.pk, second.pk, third.pk}
        route = get_spec('/api/v1/equity/')
        previous = read_snapshot(route, first.pk, {})
        assert previous is not None
        has_failure = True
        for minutes in (3, 4):
            slot = begin_run(definition.pk, definition.start_at + timedelta(minutes=minutes), runtime.token)
            assert handler(slot).complete
            finish_run(slot, succeeded=True)
        failed = read_snapshot(route, first.pk, {})
        assert failed.payload == previous.payload and failed.metadata['reason'] == 'ACCOUNT_VALUATION_FAILED'
        assert read_snapshot(route, third.pk, {}).metadata['reason'] != 'ACCOUNT_VALUATION_FAILED'
    finally:
        runtime.close()


def test_nav_demand_excludes_admin_and_disabled_books(managed_users):
    from pam.jobs.formal_inputs import managed_nav_demand

    first = managed_users('first-investor')
    second = managed_users('second-investor')
    admin = managed_users('accounts-admin', role='ACCOUNT_ADMIN')
    disabled = managed_users('former-investor', state='DISABLED')
    for owner, code in ((first, '017641'), (second, '016452'), (admin, '020602'), (disabled, '021707')):
        _holding(owner, code)

    demand = managed_nav_demand(owner_ids=(first.pk, second.pk, admin.pk, disabled.pk), at=timezone.now())
    assert demand.codes == {'017641', '016452'} and demand.unmapped_count == 0


def test_formal_retry_recovers_published_valuation_before_cursor_receipt(managed_users, monkeypatch):
    from pam.calculation.models import ValuationRun
    from pam.jobs import formal_runtime
    from pam.jobs.models import JobBatch, JobDefinition
    from pam.jobs.scheduler import begin_run, finish_run

    owner = managed_users('investor')
    real_commit = formal_runtime.commit_batch

    def interrupt(context, batch_key, checkpoint, mutation):
        if batch_key == f'account:{owner.pk}':
            raise RuntimeError('interruption after valuation')
        return real_commit(context, batch_key, checkpoint, mutation)

    runtime = formal_runtime.FormalSchedulerRuntime()
    try:
        runtime.prepare()
        definition = JobDefinition.objects.get(job_key='formal-account-refresh')
        handler = runtime.handlers[definition.handler_key]
        context = begin_run(definition.pk, definition.start_at, runtime.token)
        with monkeypatch.context() as patch:
            patch.setattr(formal_runtime, 'commit_batch', interrupt)
            with pytest.raises(RuntimeError, match='interruption after valuation'):
                handler(context)
        finish_run(context, succeeded=False, error_category='INTERRUPTED')
        assert not JobBatch.objects.filter(run_id=context.ref.run_id, batch_key=f'account:{owner.pk}').exists()
        before = ValuationRun.objects.get(owner=owner)

        retry = begin_run(definition.pk, definition.start_at, runtime.token)
        assert retry.ref.attempt == 2 and handler(retry).complete
        finish_run(retry, succeeded=True)
        assert ValuationRun.objects.get(owner=owner).pk == before.pk
        finished = JobBatch.objects.get(run_id=retry.ref.run_id, batch_key=f'account:{owner.pk}')
        assert finished.checkpoint['valuation'] == 'SUCCEEDED'
    finally:
        runtime.close()


def test_formal_simulation_runs_explicit_opt_in_on_eligible_account(managed_users, normal_dca_evidence, monkeypatch):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.models import CashflowEvent, DCAPlan, DCAPlanRevision
    from pam.core.transactions import read_generation, run_short_write
    from tests.database.test_cashflow_book import command
    from tests.integration.test_cash_simulation import AT, DAY

    monkeypatch.setattr('django.utils.timezone.now', lambda: AT)
    monkeypatch.setattr(CashflowEvent._meta.get_field('created_at'), 'get_default', lambda: AT)
    first = managed_users('first-investor')
    second = managed_users('second-investor')
    holding, confirmation = _holding(first, '017641')

    def write():
        plan = DCAPlan.objects.create(owner=first, module='equity', fund=holding.fund, holding=holding)
        DCAPlanRevision.objects.create(plan=plan, confirmation=confirmation, logical_entity_type='dca_plan',
            logical_entity_id=plan.pk, as_of_date=DAY, created_at=AT, source_timezone='Asia/Shanghai',
            amount_minor=10_000, frequency_kind='DAILY', active=True, effective_date=DAY,
            purchase_terms={'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0'})
        return plan

    plan = run_short_write(write)
    record_cashflow(owner=first, value=command(generation=read_generation()))
    record_cashflow(owner=first, value=command('SIMULATION_PLAN', None, generation=read_generation(),
        plan_id=str(plan.pk), key='formal-opt-in'))
    call_command('run_scheduler', '--managed-accounts', '--once')

    event = CashflowEvent.objects.get(kind='SIMULATED_INVESTMENT')
    assert event.owner_id == first.pk and event.amount_minor == 10_000
    assert not CashflowEvent.objects.filter(owner=second).exists()


def test_snapshot_errors_are_aggregated_and_fenced(db, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from pam.history import daily_assets
    from pam.jobs import formal_runtime as runtime

    handler = runtime.ManagedAccountRefresh(account_limit=3)
    context = SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=2))
    sync = Mock(side_effect=[OSError('private /path'), RuntimeError('amount 123.45'), None])
    commit = Mock()
    monkeypatch.setattr(daily_assets, 'ensure_daily_snapshots_for_owners', sync)
    monkeypatch.setattr(runtime, 'commit_batch', commit)
    handler._sync_snapshots(context, [111, 222, 333])
    assert sync.call_count == 3
    commit.assert_called_once_with(context, 'snapshot-sync:2',
        {'stage': 'SNAPSHOT_SYNC_FAILED', 'categories': ['IO_ERROR', 'JOB_ERROR']}, runtime.BatchResult)
    sync.side_effect = runtime.FenceLost()
    with pytest.raises(runtime.FenceLost):
        handler._sync_snapshots(context, [111])
    assert commit.call_count == 1


def test_swallowed_snapshot_write_failure_has_a_single_private_receipt(managed_users, monkeypatch):
    from pam.history import daily_assets
    from pam.jobs import formal_runtime as runtime
    from pam.jobs.models import JobBatch, JobDefinition
    from pam.jobs.scheduler import begin_run, finish_run

    managed_users('snapshot-investor')
    monkeypatch.setattr(daily_assets, 'upsert_daily_snapshot', lambda *args: None)
    scheduler = runtime.FormalSchedulerRuntime()
    try:
        scheduler.prepare()
        job = JobDefinition.objects.get(job_key=runtime.JOB_KEY)
        context = begin_run(job.pk, job.start_at, scheduler.token)
        refresh = scheduler.handlers[job.handler_key]
        assert refresh(context).complete and refresh(context).complete
        receipt = JobBatch.objects.get(run_id=context.ref.run_id, batch_key='snapshot-sync:1')
        assert receipt.checkpoint == {'stage': 'SNAPSHOT_SYNC_FAILED', 'categories': ['NO_SNAPSHOT']}
        finish_run(context, succeeded=True)
    finally:
        scheduler.close()
