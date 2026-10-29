"""Explicit synthetic trial dispatch. Imports never register or activate work."""
from collections.abc import Mapping
from datetime import timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import connection
from django.utils import timezone

from pam.config.trial_profile import assert_trial_operation_allowed
from pam.core.transactions import read_generation, run_short_write
from pam.core.values import require_utc
from .models import JobAttempt, JobDefinition, JobRun
from .scheduler import (BatchResult, JobOutcome, SchedulerRuntime, _check_context,
                        _versions, commit_batch)

IMPLEMENTED_HANDLERS = frozenset(('fund-nav-refresh', 'valuation-risk-refresh'))


def _plain(value):
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


def _expected(profile):
    result = {}
    for item in profile.jobs:
        if item['key'] not in IMPLEMENTED_HANDLERS or item['handler'] != item['key']:
            raise ValueError('Trial handler is not implemented with its required proof provider.')
        if item['key'] in result:
            raise ValueError('Duplicate trial handler.')
        if type(item['config_version']) is not int or item['config_version'] < 2:
            raise ValueError('Trial activation requires a version after disabled registration.')
        if _plain(item['version_bindings']) != {'trial-runtime': 1}:
            raise ValueError('Exact trial runtime version binding required.')
        result[item['key']] = dict(handler_key=item['handler'], config_version=item['config_version'],
            config=_plain(item['config']), version_bindings=_plain(item['version_bindings']),
            interval_seconds=item['interval_seconds'], max_attempts=item['max_attempts'],
            missed_policy='LATEST', misfire_grace_seconds=120)
    if set(result) != IMPLEMENTED_HANDLERS:
        raise ValueError('Required trial handler is missing.')
    return result


def _database(profile):
    if Path(connection.settings_dict['NAME']).absolute() != profile.db_path:
        raise ValueError('Trial database binding differs.')


def validate_trial_definitions(profile, *, require_enabled=True):
    _database(profile)
    if getattr(profile, 'schema_version', 1) == 2:
        from pam.config.trial_v2 import validate_carry_database
        validate_carry_database(profile)
    expected = _expected(profile)
    enabled = set(JobDefinition.objects.filter(enabled=True).values_list('job_key', flat=True))
    if enabled - set(expected) or (require_enabled and enabled != set(expected)):
        raise ValueError('Trial enabled job set differs.')
    for key, fields in expected.items():
        definition = JobDefinition.objects.filter(job_key=key).first()
        if definition is None or any(getattr(definition, field) != value for field, value in fields.items()):
            raise ValueError('Trial definition or configuration differs.')
        _versions(definition.version_bindings)


def configure_trial_jobs(profile, *, start_at, activate=False):
    """Operator-only, atomic exact registration; normal process startup never enables jobs."""
    if getattr(profile, 'schema_version', 1) == 2:
        raise ValueError('V2 cannot register or activate existing carried jobs.')
    require_utc(start_at)
    if type(activate) is not bool:
        raise ValueError('Explicit activation flag required.')
    assert_trial_operation_allowed(profile, operation='start')
    _database(profile)
    expected = _expected(profile)
    def configure():
        if JobDefinition.objects.filter(enabled=True).exclude(job_key__in=expected).exists():
            raise ValueError('Unexpected enabled job blocks trial registration.')
        rows = {}
        for key, fields in expected.items():
            _versions(fields['version_bindings'])
            row = JobDefinition.objects.filter(job_key=key).first()
            if row is None:
                disabled = dict(fields, config_version=fields['config_version'] - 1)
                row = JobDefinition.objects.create(job_key=key, start_at=start_at, enabled=False, **disabled)
            expected_version = fields['config_version'] if row.enabled else fields['config_version'] - 1
            if (row.start_at != start_at or row.config_version != expected_version
                    or any(getattr(row, f) != v for f, v in fields.items() if f != 'config_version')):
                raise ValueError('Existing trial definition differs; no silent reconfiguration.')
            if activate and not row.enabled:
                row.enabled = True
                row.config_version = fields['config_version']
                row.save(update_fields=['enabled', 'config_version'])
            rows[key] = row
        return rows
    return run_short_write(configure)


def check_job_scope(profile, context, operation):
    """Private-file checks precede, and never execute inside, short writer transactions."""
    assert_trial_operation_allowed(profile, operation=operation)
    validate_trial_definitions(profile)
    run = JobRun.objects.select_related('definition').get(pk=context.ref.run_id)
    if run.definition.job_key not in _expected(profile):
        raise ValueError('Run is outside the admitted trial handler set.')
    if (context.config_version != run.definition.config_version or
            context.config != run.definition.config or context.version_bindings != run.definition.version_bindings):
        raise ValueError('Trial callback configuration differs.')
    if run.definition.job_key == 'fund-nav-refresh':
        # Count physical attempts on their real local execution day, never on an
        # operator-supplied historical/future slot. The current attempt is included.
        now = timezone.now()
        day = now.astimezone(ZoneInfo('Asia/Shanghai')).replace(hour=0, minute=0, second=0, microsecond=0)
        attempts = JobAttempt.objects.filter(run__definition=run.definition,
            started_at__gte=day, started_at__lt=day + timedelta(days=1)).count()
        if attempts > profile.sources['nav_max_runs_per_local_day']:
            raise ValueError('Trial NAV daily attempt budget exhausted.')
    run_short_write(lambda: _check_context(context))


def accepted_input_config(profile, context, *, at):
    """Select only the admitted latest NAV identities; missing calendars remain MISSING."""
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.models import MarketSource, MarketState
    from pam.market.observations import select_latest
    from pam.strategy.service import current_activation
    require_utc(at)
    generation = read_generation()
    market_generation = MarketState.objects.values_list('data_generation', flat=True).get(pk=1)
    strategy = current_activation().strategy_version
    ids, conflict = [], False
    for code in profile.sources['source01_codes']:
        contract = NAV_CONTRACTS[code]
        source = MarketSource.objects.filter(identifier=contract.spec.identifier, version=contract.spec.version).first()
        if source is None:
            continue
        selection = select_latest(source.pk, contract.key)
        # Preserve all surviving conflicting identities so existing calculation
        # policy sees the contradiction; no last-fetch-wins selection.
        conflict |= selection.status == 'CONFLICT'
        ids.extend(row.pk for row in selection.rows)
    if len(ids) > 1024:
        raise ValueError('Trial exact input bound exceeded.')
    return dict(owner_id=profile.synthetic_owner_id, strategy_version_id=strategy.pk,
        valuation_date=at.astimezone(ZoneInfo('Asia/Shanghai')).date(), valuation_at=at,
        observation_ids=tuple(sorted(set(ids), key=str)), data_status='CONFLICT' if conflict else 'MISSING',
        expected_generation=generation, expected_market_generation=market_generation)


def _same_inputs(owner_id, config):
    from pam.calculation.models import CurrentAssessment
    pointer = CurrentAssessment.objects.select_related('assessment__run').filter(owner_id=owner_id).first()
    if pointer is None:
        return False
    run = pointer.assessment.run
    manifest = json.loads(run.input_manifest)
    return (run.strategy_version_id == config['strategy_version_id']
        and run.data_generation == config['expected_generation']
        and run.valuation_date == config['valuation_date']
        and manifest['market_generation'] == config['expected_market_generation']
        and manifest['data_status'] == config['data_status']
        and manifest['selected_observation_ids'] == sorted(str(i) for i in config['observation_ids']))


def trial_valuation_handler(profile, owners, *, clock=timezone.now):
    from .valuation_refresh import ValuationRefreshJob
    def handler(context):
        check_job_scope(profile, context, 'callback')
        config = accepted_input_config(profile, context, at=clock())
        if _same_inputs(profile.synthetic_owner_id, config):
            check_job_scope(profile, context, 'publication')
            commit_batch(context, 'trial-inputs-unchanged', {'reason':'NO_INPUT_GENERATION_CHANGE'},
                lambda: BatchResult(skipped=1))
            return JobOutcome(True, last_success_data_date=config['valuation_date'])
        job = ValuationRefreshJob(owners, input_provider=lambda _: dict(config),
            scope_checker=lambda ctx, op: check_job_scope(profile, ctx, op))
        return job(context)
    return handler


def build_trial_handlers(profile):
    from pam.market.evidence import BodyStore
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.http import PublicHTTP
    from pam.market.registry import SourceRegistry
    from pam.market.retention import OwnerRegistry
    from .market_refresh import MarketRefreshJobs, MarketJobFailure
    assert_trial_operation_allowed(profile, operation='start')
    validate_trial_definitions(profile)
    body_root = profile.data_root / 'raw-bodies'
    if not body_root.is_dir() or body_root.is_symlink():
        raise ValueError('Pre-provisioned private trial body root required.')
    owners, store = OwnerRegistry(), BodyStore(body_root)
    specs = tuple({c.spec.identifier:c.spec for code, c in NAV_CONTRACTS.items()
                   if code in profile.sources['source01_codes']}.values())
    def nav(context):
        def check(ctx, operation):
            try:
                check_job_scope(profile, ctx, operation)
            except ValueError as exc:
                raise MarketJobFailure('TRIAL_SCOPE_REJECTED') from exc
        client = PublicHTTP(SourceRegistry(specs), max_attempts=1,
            request_guard=lambda: check(context, 'wire'))
        jobs = MarketRefreshJobs(store, owners, nav_client=client, scope_checker=check,
            nav_validation_mode='NORMAL_V2' if getattr(profile, 'schema_version', 1) == 2 else 'LEGACY_VALIDATION_V1',
            trial_profile_identity={key: getattr(profile, key) for key in
                ('profile_sha256', 'contract_sha256', 'scope_sha256', 'rc_manifest_sha256')}
                if getattr(profile, 'schema_version', 1) == 2 else None)
        return jobs.fund_nav(context)
    return {'fund-nav-refresh':nav, 'valuation-risk-refresh':trial_valuation_handler(profile, owners)}


class TrialSchedulerRuntime(SchedulerRuntime):
    def __init__(self, profile, **kwargs):
        self.profile = profile
        super().__init__(**kwargs)

    def _guard(self, operation):
        try:
            assert_trial_operation_allowed(self.profile, operation=operation)
            validate_trial_definitions(self.profile)
        except Exception:
            self._stop.set()
            if self.scheduler.running:
                self.scheduler.shutdown(wait=False)
            raise

    def prepare(self):
        self._guard('start')
        if set(self.handlers) != IMPLEMENTED_HANDLERS:
            raise ValueError('Exact implemented trial handler set required.')
        return super().prepare()

    def _tick(self, definition_id):
        self._guard('tick')
        return super()._tick(definition_id)

    def _execute_pending(self, definition_id, *, startup=False):
        self._guard('retry')
        return super()._execute_pending(definition_id, startup=startup)
