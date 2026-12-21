"""Bounded, fenced account valuation and display work in formal mode."""
from datetime import timedelta
from hashlib import sha256
import json

from django.db import connections
from django.db.models import BigIntegerField, CharField, Exists, OuterRef, Subquery, Value
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, Concat, Replace
from django.utils import timezone

from pam.authentication import managed_accounts
from pam.core.transactions import read_transaction, run_short_write
from pam.market.retention import OwnerRegistry

from .cash_simulation import process_due_simulations
from .formal_inputs import MAX_ACCOUNTS, SHANGHAI, investors, managed_input_config
from .health import JobFailure, StorageHealth
from .lease import FenceLost, assert_fence
from .models import JobBatch, JobDefinition, JobRun, SystemSetting
from .scheduler import (BatchResult, JobOutcome, RunUnavailable, SchedulerRuntime, VersionChanged,
                        _check_context, commit_batch)
from .snapshot import ensure_formal_reports, previous_month
from .valuation_refresh import ValuationRefreshJob

JOB_KEY = 'formal-account-refresh'
CURSOR_KEY = 'formal-account-cursor-v1'
SCOPE_KEY = 'account-scope'
DEFAULT_ACCOUNT_LIMIT = MAX_ACCOUNTS
RESULT_KEY = 'formal-account-refresh-result:'
VALUATION_KEY = 'formal-account-valuation:'
IDLE_REFRESH_INTERVAL = timedelta(minutes=5)
DEFINITION = dict(handler_key=JOB_KEY, enabled=True, config_version=2, config={}, version_bindings={},
                  interval_seconds=3, missed_policy='LATEST', misfire_grace_seconds=120, max_attempts=3)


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


def _fingerprint_facts(facts):
    """Ignore repeat polls only for refresh decisions, leaving capture evidence intact."""
    inputs = facts.copy()
    inputs.pop('fmsa_id', None)
    capital = inputs.get('capital')
    if isinstance(capital, dict) and isinstance(capital.get('fmsa'), dict):
        fmsa = capital['fmsa'].copy()
        fmsa.pop('fetched_at', None)
        if isinstance(fmsa.get('signals'), dict):
            fmsa['signals'] = {
                name: {k: v for k, v in signal.items() if k != 'fetched_at'} if isinstance(signal, dict) else signal
                for name, signal in fmsa['signals'].items()
            }
        inputs['capital'] = capital | {'fmsa': fmsa}
    return inputs


def _fingerprint(config, facts):
    # The time of an otherwise unchanged same-day attempt is not new evidence.
    from pam.accounts.monthly_expenses import RECURRING_POLICY

    transient = {'valuation_at', 'expected_generation', 'expected_market_generation'}
    values = {key: sorted(value, key=str) if key.endswith('_ids') else value
              for key, value in config.items() if key not in transient}
    values['business_inputs'] = _fingerprint_facts(facts)
    values['expense_budget_policy'] = RECURRING_POLICY
    return sha256(json.dumps(values, default=str, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _refresh_due(definition_id, at):
    """One read-only statement over the ledger, generations and active account bindings."""
    from pam.accounts.dca_deduction import cutoff
    from pam.accounts.models import DCACashBinding
    from pam.calculation.models import CurrentAssessment
    from pam.core.models import SYSTEM_STATE_ID, SystemState
    from pam.market.models import MarketState

    runs = JobRun.objects.filter(definition_id=definition_id, scheduled_slot__lte=at)
    previous = runs.filter(status='SUCCEEDED').order_by('-scheduled_slot').values('scheduled_slot')[:1]
    pending = runs.filter(status__in=('QUEUED', 'FAILED'), attempt__lt=DEFINITION['max_attempts'],
                          config_version=DEFINITION['config_version']).exclude(error_category='VERSION_CHANGED')
    active = investors()
    assessment = CurrentAssessment.objects.filter(owner_id=OuterRef(OuterRef('pk'))).values('assessment_id')
    # SQLite stores UUIDs without dashes. Normalize the comparison on both DBs.
    observed = SystemSetting.objects.filter(pk=Concat(Value(VALUATION_KEY), Cast(OuterRef('pk'), CharField())))
    observed = observed.alias(
        core=Cast(KeyTextTransform('generation', 'value'), BigIntegerField()),
        market=Cast(KeyTextTransform('market_generation', 'value'), BigIntegerField()),
        assessment=Replace(KeyTextTransform('assessment_id', 'value'), Value('-'), Value(''), output_field=CharField()),
    ).filter(core=Subquery(SystemState.objects.filter(pk=SYSTEM_STATE_ID).values('data_generation')),
             market=Subquery(MarketState.objects.filter(pk=1).values('data_generation')),
             assessment=Replace(Cast(Subquery(assessment), CharField()), Value('-'), Value('')))
    stale = active.filter(~Exists(observed))
    bindings = DCACashBinding.objects.filter(plan__owner_id__in=active, cash_position__owner_id__in=active)
    previous_slot, has_pending, has_stale, has_deductions = JobDefinition.objects.filter(pk=definition_id).annotate(
        previous=Subquery(previous), pending=Exists(pending), stale=Exists(stale), deductions=Exists(bindings),
    ).values_list('previous', 'pending', 'stale', 'deductions').get()
    return (has_pending or has_stale or previous_slot is None or at >= previous_slot + IDLE_REFRESH_INTERVAL
            or has_deductions and previous_slot < cutoff(at.astimezone(SHANGHAI).date()) <= at)


class ManagedAccountRefresh:
    def __init__(self, *, account_limit):
        if type(account_limit) is not int or not 1 <= account_limit <= MAX_ACCOUNTS:
            raise ValueError('FORMAL_ACCOUNT_BATCH_BOUND')
        self.account_limit = account_limit
        self.require_announcement_ready = False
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
        refresh_deductions(owner_id, at=at, guard=guard,
                           require_announcement_ready=self.require_announcement_ready)
        with read_transaction():
            config, facts = managed_input_config(owner_id, at=at, with_business_inputs=True)
            previous = SystemSetting.objects.filter(pk=key).values_list('value', flat=True).first()
            identity = _assessment_id(owner_id)
        fingerprint = _fingerprint(config, facts)
        generations = dict(generation=config['expected_generation'], market_generation=config['expected_market_generation'])
        if (identity is not None and previous and previous.get('inputs') == fingerprint
                and previous.get('assessment_id') == str(identity)):
            return 'UNCHANGED', previous | generations
        valuation = ValuationRefreshJob(self.owners, input_provider=lambda _: config.copy(),
            scope_checker=lambda _context, _operation: _require_investor(owner_id))
        valuation(context)
        # Bind to this publication, even if another writer has advanced the pointer.
        from pam.calculation.models import RiskAssessment
        checkpoint = JobBatch.objects.get(run_id=context.ref.run_id, batch_key__startswith='valuation-',
                                          checkpoint__owner_id=owner_id).checkpoint
        identity, compact = RiskAssessment.objects.filter(run__owner_id=owner_id,
            run__strategy_version_id=config['strategy_version_id'], run__data_generation=generations['generation'],
            run__valuation_date=config['valuation_date'], run__context_hash=checkpoint['context_hash'],
            run__input_hash=checkpoint['input_hash']).values_list('pk', 'run__compact_manifest').get()
        if 'capital' in facts:
            # Mirror publish_capital from its immutable report. A later user
            # command can already have changed the live phase or reservations.
            report = json.loads(compact)['financial'].get('capital')
            if report:
                capital = facts['capital']
                capital['phase'] = report['phase']
                if report['plan'] is not None:
                    capital['queue'] = report['plan']['q1_minor']
                if capital['history'] is None:
                    capital['history'] = {'valid': False}
                fingerprint = _fingerprint(config, facts)
        return 'SUCCEEDED', {'inputs': fingerprint, 'assessment_id': str(identity), **generations}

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
        receipt = dict(cash=cash['status'], simulations=cash['recorded'],
                       simulations_pending=len(cash['skipped']), valuation=valuation, display=snapshots, errors=errors)

        def advance():
            _write_setting(CURSOR_KEY, {'owner_id': owner_id})
            _write_setting(f'{RESULT_KEY}{owner_id}', {'valuation': valuation})
            if latest is not None:
                _write_setting(key, latest)
            return BatchResult(skipped=int(valuation != 'SUCCEEDED'))

        commit_batch(context, f'account:{owner_id}', receipt, advance)

    def _sync_snapshots(self, context, selected):
        from pam.calculation.models import CurrentAssessment
        from pam.history.daily_assets import ensure_daily_snapshots_for_owners
        from pam.history.models import DailyAssetSnapshot
        from .collection_diagnostics import safe_category

        batch_key = f'snapshot-sync:{context.ref.attempt}'
        if not selected or JobBatch.objects.filter(run_id=context.ref.run_id, batch_key=batch_key).exists():
            return
        failures = set()
        for owner_id in selected:
            errors = {}
            self._checked(lambda: ensure_daily_snapshots_for_owners([owner_id]), None, errors, 'snapshot')
            if errors:
                failures.add(safe_category(errors['snapshot']) or 'UNCLASSIFIED')
        # The best-effort writer absorbs database errors. Check coverage without reading amounts.
        def missing_snapshot():
            snapshots = DailyAssetSnapshot.objects.filter(
                owner_id=OuterRef('owner_id'), business_date=OuterRef('assessment__run__valuation_date'))
            return CurrentAssessment.objects.filter(owner_id__in=selected,
                assessment__run__valuation_date__isnull=False).filter(~Exists(snapshots)).exists()

        errors = {}
        if self._checked(missing_snapshot, False, errors, 'snapshot'):
            failures.add('NO_SNAPSHOT')
        if errors:
            failures.add(safe_category(errors['snapshot']) or 'UNCLASSIFIED')
        if failures:
            commit_batch(context, batch_key,
                         {'stage': 'SNAPSHOT_SYNC_FAILED', 'categories': sorted(failures)}, BatchResult)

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
        if run.scheduled_slot.astimezone(SHANGHAI).day >= 2:
            period = previous_month(run.scheduled_slot)
            # Historical capture has its own coverage checks for each active book.
            for owner_id in investors().filter(pk__in=selected).values_list('pk', flat=True):
                batch_key = f'account-reports:{owner_id}:{period}'
                if JobBatch.objects.filter(run=run, batch_key=batch_key).exists():
                    continue
                errors = {}
                statuses = self._checked(lambda: ensure_formal_reports(owner_id=owner_id, period=period,
                    owners=self.owners, at=timezone.now(), job_context=context), {}, errors, 'reports')
                if errors or any(status == 'CREATED' for status in statuses.values()):
                    commit_batch(context, batch_key, {'periods': statuses, 'errors': errors}, BatchResult)
        self._sync_snapshots(context, selected)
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
        # Market policy ContextVars do not cross into the account executor.
        self.handlers[JOB_KEY].require_announcement_ready = self.market is not None or self.market_stopped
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
        from .formal_retention import JOB_KEY as RETENTION_JOB_KEY, prepare_retention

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
            if self.market is not None or self.market_stopped:
                allowed.add(RETENTION_JOB_KEY)
            if JobDefinition.objects.filter(enabled=True).exclude(job_key__in=allowed).exists():
                raise JobFailure('FORMAL_ACCOUNT_JOB_SCOPE')
            definition, _ = JobDefinition.objects.get_or_create(job_key=JOB_KEY,
                defaults={**DEFINITION, 'start_at': timezone.now()})
            legacy = {**DEFINITION, 'interval_seconds': 60, 'config_version': 1}
            if all(getattr(definition, key) == value for key, value in legacy.items()):
                # Version the cadence change under the existing definition guard.
                # Existing receipts keep their bindings, and stale attempts close via reconciliation.
                definition.interval_seconds = DEFINITION['interval_seconds']
                definition.config_version = DEFINITION['config_version']
                if definition.next_slot is not None:
                    definition.next_slot = min(definition.next_slot, timezone.now())
                definition.save(update_fields=['interval_seconds', 'config_version', 'next_slot'])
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
            if self.market is not None:
                return prepare_retention(self.market.profile)

        retention = self.storage.write(lambda: run_short_write(prepare, idempotent=True, max_attempts=3))
        if retention is not None:
            self.market.bind_retention(self.token, retention)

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
