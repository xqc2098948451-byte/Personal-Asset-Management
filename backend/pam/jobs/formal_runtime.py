"""Bounded, fenced account valuation and display work in formal mode."""
from datetime import timedelta
from hashlib import sha256
import json

from django.db import connections
from django.utils import timezone

from pam.authentication import managed_accounts
from pam.core.transactions import run_short_write
from pam.market.retention import OwnerRegistry

from .cash_simulation import process_due_simulations
from .formal_inputs import MAX_ACCOUNTS, investors, managed_input_config
from .health import JobFailure, StorageHealth
from .lease import FenceLost, assert_fence
from .models import JobBatch, JobDefinition, JobRun, SystemSetting
from .scheduler import (BatchResult, JobOutcome, RunUnavailable, SchedulerRuntime, VersionChanged,
                        _check_context, commit_batch)
from .valuation_refresh import ValuationRefreshJob
from .weekly_fund_policy import STAGGERED_EFFECTIVE_FROM

JOB_KEY = 'formal-account-refresh'
CURSOR_KEY = 'formal-account-cursor-v1'
SCOPE_KEY = 'account-scope'
DEFAULT_ACCOUNT_LIMIT = 4
RESULT_KEY = 'formal-account-refresh-result:'
VALUATION_KEY = 'formal-account-valuation:'
IDLE_REFRESH_INTERVAL = timedelta(minutes=5)
DEFINITION = dict(handler_key=JOB_KEY, enabled=True, config_version=1, config={}, version_bindings={},
                  interval_seconds=60, missed_policy='LATEST', misfire_grace_seconds=120, max_attempts=3)


def _require_investor(owner_id):
    owner = investors().filter(pk=owner_id).first()
    if owner is None:
        raise JobFailure('ACCOUNT_INACTIVE')
    return owner


def _write_setting(key, value):
    row, created = SystemSetting.objects.get_or_create(pk=key, defaults={'value': value})
    if not created and row.value != value:
        row.value = value
        row.version += 1
        row.save(update_fields=['value', 'version', 'updated_at'])


def _assessment_id(owner_id):
    from pam.calculation.models import CurrentAssessment

    return CurrentAssessment.objects.filter(owner_id=owner_id).values_list('assessment_id', flat=True).first()


def _fingerprint(config):
    # The time of an otherwise unchanged same-day attempt is not new evidence.
    from pam.accounts.monthly_expenses import RECURRING_POLICY

    values = {key: value for key, value in config.items() if key != 'valuation_at'}
    values['expense_budget_policy'] = RECURRING_POLICY
    return sha256(json.dumps(values, default=str, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _refresh_due(definition_id, at):
    """Check for work before reconciling an interval slot or writing a receipt."""
    from pam.calculation.models import CurrentAssessment

    if at < STAGGERED_EFFECTIVE_FROM:
        return True
    runs = JobRun.objects.filter(definition_id=definition_id, scheduled_slot__lte=at)
    if runs.filter(status__in=('QUEUED', 'FAILED'), attempt__lt=DEFINITION['max_attempts'],
                   config_version=DEFINITION['config_version']).exclude(error_category='VERSION_CHANGED').exists():
        return True
    previous_slot = runs.filter(status='SUCCEEDED').order_by('-scheduled_slot').values_list(
        'scheduled_slot', flat=True).first()
    if previous_slot is None or at >= previous_slot + IDLE_REFRESH_INTERVAL:
        return True
    owners = list(investors().values_list('pk', flat=True))
    from pam.accounts.dca_deduction import SHANGHAI, cutoff
    from pam.accounts.models import DCACashBinding

    if previous_slot < cutoff(at.astimezone(SHANGHAI).date()) <= at and DCACashBinding.objects.filter(
            plan__owner_id__in=owners, cash_position__owner_id__in=owners).exists():
        return True
    assessments = dict(CurrentAssessment.objects.filter(owner_id__in=owners).values_list('owner_id', 'assessment_id'))
    fingerprints = dict(SystemSetting.objects.filter(pk__in=[f'{VALUATION_KEY}{owner}' for owner in owners])
                        .values_list('pk', 'value'))
    for owner in owners:
        assessment = assessments.get(owner)
        previous = fingerprints.get(f'{VALUATION_KEY}{owner}')
        if assessment is None or not previous or previous.get('assessment_id') != str(assessment):
            return True
        try:
            current = _fingerprint(managed_input_config(owner, at=at))
        except Exception:
            # The fenced handler records typed per-account failures and keeps
            # processing the other accounts in the batch.
            return True
        if previous.get('inputs') != current:
            return True
    return False


class ManagedAccountRefresh:
    def __init__(self, *, account_limit):
        if type(account_limit) is not int or not 1 <= account_limit <= MAX_ACCOUNTS:
            raise ValueError('FORMAL_ACCOUNT_BATCH_BOUND')
        self.account_limit = account_limit
        self.owners = OwnerRegistry()
        self.storage = StorageHealth()

    def _scope(self, context):
        existing = JobBatch.objects.filter(run_id=context.ref.run_id, batch_key=SCOPE_KEY).first()
        if existing is not None:
            return existing.checkpoint['owners']
        cursor = SystemSetting.objects.filter(pk=CURSOR_KEY).values_list('value', flat=True).first()
        after = cursor['owner_id'] if cursor is not None else 0
        active_ids = investors().values_list('pk', flat=True)
        selected = list(active_ids.filter(pk__gt=after)[:self.account_limit])
        if not selected and after:
            selected = list(active_ids[:self.account_limit])
        commit_batch(context, SCOPE_KEY, {'owners': selected}, BatchResult)
        return selected

    def _value(self, owner_id, context, key):
        # Publication and its owner binding are atomic. Resume without creating
        # another valuation when interruption happened after that transaction.
        if JobBatch.objects.filter(run_id=context.ref.run_id, batch_key__startswith='valuation-',
                                   checkpoint__owner_id=owner_id).exists():
            return 'SUCCEEDED', None
        from pam.accounts.dca_deduction import refresh_deductions

        def guard():
            _check_context(context)
            _require_investor(owner_id)

        at = timezone.now()
        refresh_deductions(owner_id, at=at, guard=guard)
        config = managed_input_config(owner_id, at=at)
        fingerprint = _fingerprint(config)
        previous = SystemSetting.objects.filter(pk=key).values_list('value', flat=True).first()
        identity = _assessment_id(owner_id)
        if identity is not None and previous == {'inputs': fingerprint, 'assessment_id': str(identity)}:
            return 'UNCHANGED', None
        valuation = ValuationRefreshJob(self.owners, input_provider=lambda _: config,
            scope_checker=lambda _context, _operation: _require_investor(owner_id))
        valuation(context)
        return 'SUCCEEDED', {'inputs': fingerprint, 'assessment_id': str(_assessment_id(owner_id))}

    def _checked(self, operation, fallback, errors, stage):
        try:
            return operation()
        except (FenceLost, RunUnavailable, VersionChanged):
            raise
        except Exception as exc:
            errors[stage] = self.storage.classify(exc)
            return fallback

    def _refresh(self, owner_id, context):
        from pam.api.display_snapshot_worker import refresh_account

        errors = {}
        owner = self._checked(lambda: _require_investor(owner_id), None, errors, 'account')
        cash = {'status': 'SKIPPED', 'recorded': 0, 'skipped': []}
        valuation, latest, snapshots = 'SKIPPED', None, {}
        key = f'{VALUATION_KEY}{owner_id}'
        if owner is not None:
            guard = lambda: _require_investor(owner_id)
            cash = self._checked(lambda: process_due_simulations(owner, context, at=timezone.now(),
                guard=guard, write_scope=guard), {'status': 'FAILED', 'recorded': 0, 'skipped': []}, errors, 'cash')
            valuation, latest = self._checked(lambda: self._value(owner_id, context, key),
                                               ('FAILED', None), errors, 'valuation')
            if valuation != 'FAILED':
                snapshots = self._checked(lambda: refresh_account(owner_id), {'FAILED': 1}, errors, 'display')
        receipt = dict(owner_id=owner_id, cash=cash['status'], simulations=cash['recorded'],
                       simulations_pending=len(cash['skipped']), valuation=valuation, display=snapshots, errors=errors)

        def advance():
            _write_setting(CURSOR_KEY, {'owner_id': owner_id})
            _write_setting(f'{RESULT_KEY}{owner_id}', {'valuation': valuation})
            if latest is not None:
                _write_setting(key, latest)
            return BatchResult(skipped=int(valuation != 'SUCCEEDED'))

        commit_batch(context, f'account:{owner_id}', receipt, advance)

    def __call__(self, context):
        if not managed_accounts.enabled():
            raise JobFailure('FORMAL_ACCOUNT_MODE_REQUIRED')
        run = run_short_write(lambda: _check_context(context))
        job = run.definition
        if job.job_key != JOB_KEY or any(getattr(job, key) != value for key, value in DEFINITION.items()):
            raise JobFailure('FORMAL_ACCOUNT_JOB_SCOPE')
        selected = self._scope(context)
        for owner_id in selected:
            if not JobBatch.objects.filter(run_id=context.ref.run_id, batch_key=f'account:{owner_id}').exists():
                self._refresh(owner_id, context)
        # A completed scan carries private per-account outcomes. It never
        # reports source success or substitutes its date for an account value.
        return JobOutcome(True)


class FormalSchedulerRuntime(SchedulerRuntime):
    interval_job_keys = frozenset((JOB_KEY,))

    def __init__(self, *, account_limit=DEFAULT_ACCOUNT_LIMIT, log_path=None):
        self.market = None
        self.market_stopped = False
        super().__init__(handlers={JOB_KEY: ManagedAccountRefresh(account_limit=account_limit)}, log_path=log_path)

    def prepare(self):
        if not managed_accounts.enabled():
            raise JobFailure('FORMAL_ACCOUNT_MODE_REQUIRED')
        from django.conf import settings
        from .formal_collection_scope import require_collection
        from .formal_collection_runtime import FormalMarketRuntime

        if settings.ENVIRONMENT == 'formal' and getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None):
            try:
                profile = require_collection(timezone.now())
                with profile.policy_context():
                    self.market = FormalMarketRuntime(profile)
            except FileNotFoundError:
                pass
            except (OSError, ValueError, KeyError, TypeError) as exc:
                from .health import log_event

                self.market_stopped = True
                log_event(self.logger, 'formal_collection_deferred', status='UNAVAILABLE',
                          error_category=self.storage.classify(exc))
        super().prepare()
        if self.market is not None:
            from apscheduler.executors.pool import ThreadPoolExecutor

            try:
                self.market.prepare_bound(self.token)
                self.scheduler.add_executor(ThreadPoolExecutor(max_workers=1), alias='public_market')
                self.scheduler.add_job(self.market.tick, 'interval', seconds=2, executor='public_market',
                                       id='formal-public-collection', max_instances=1, coalesce=True)
            except BaseException:
                self.close()
                raise

    def _prepare_definitions(self):
        from .formal_collection_scope import SUPPORTED_JOBS, definition_fields, definition_matches

        expected = {}
        if self.market is not None:
            profile = self.market.profile
            with profile.policy_context():
                expected = definition_fields(profile.active_from, fx_enabled=profile.fx_enabled,
                                             announcement_split_from=profile.announcement_split_from,
                                             rolling_announcement_from=profile.rolling_announcement_from)

        def prepare():
            assert_fence(self.token)
            allowed = {JOB_KEY, *(SUPPORTED_JOBS if self.market_stopped else expected)}
            if JobDefinition.objects.filter(enabled=True).exclude(job_key__in=allowed).exists():
                raise JobFailure('FORMAL_ACCOUNT_JOB_SCOPE')
            definition, _ = JobDefinition.objects.get_or_create(job_key=JOB_KEY,
                defaults={**DEFINITION, 'start_at': timezone.now()})
            if any(getattr(definition, key) != value for key, value in DEFINITION.items()):
                raise JobFailure('FORMAL_ACCOUNT_JOB_SCOPE')
            for key, fields in expected.items():
                job, _ = JobDefinition.objects.get_or_create(job_key=key, defaults=fields)
                if not definition_matches(job, fields):
                    raise JobFailure('FORMAL_COLLECTION_JOB_SCOPE')
                if not job.enabled:
                    job.enabled = True
                    job.config_version += 1
                    job.save(update_fields=['enabled', 'config_version'])

        self.storage.write(lambda: run_short_write(prepare, idempotent=True, max_attempts=3))

    def _tick(self, definition_id):
        from .health import log_event

        try:
            due = _refresh_due(definition_id, timezone.now())
        except Exception as exc:
            log_event(self.logger, 'scheduler_write_failed', error_category=self.storage.classify(exc))
            return
        finally:
            connections.close_all()
        if due:
            super()._tick(definition_id)

    def close(self):
        self._stop.set()
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
        if self.market is not None:
            self.market.supervisor.close()
        super().close()
