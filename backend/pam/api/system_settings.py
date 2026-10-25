"""Explicit non-secret operational settings, without generic JSON serialization."""
from typing import TypedDict

from django.db import connection
from django.db.migrations.recorder import MigrationRecorder

from pam.core.models import SystemState
from pam.jobs.models import JobDefinition
from pam.market.models import MarketSource, MarketState, SourceRefreshPolicy
from .system_retention import retention_policy, count


class AllowedSettingsDTO(TypedDict):
    retention_policy: dict
    retention_job: dict
    source_refresh_policies: list
    source_validation: list
    software_release: dict
    data_versions: dict
    api_schemas: list


def _retention_job():
    row = JobDefinition.objects.filter(job_key='market-data-retention').first()
    if row is None:
        return dict(status='UNKNOWN', reason='NO_JOB_DEFINITION', config=None)
    if type(row.config) is not dict:
        raise ValueError('Invalid job configuration.')
    config = {}
    for key in ('cleanup_enabled', 'batch_size', 'runtime_budget_seconds'):
        value = row.config.get(key)
        if value is not None:
            if key == 'cleanup_enabled':
                if type(value) is not bool:
                    raise ValueError('Invalid cleanup flag.')
            elif type(value) is not int or not 1 <= value <= (1000 if key == 'batch_size' else 300):
                raise ValueError('Invalid maintenance budget.')
        config[key] = value
    return dict(status='HEALTHY', reason=None, enabled=row.enabled, config_version=row.config_version,
        interval_seconds=row.interval_seconds, missed_policy=row.missed_policy,
        misfire_grace_seconds=row.misfire_grace_seconds, max_attempts=row.max_attempts, config=config)


def read_settings(owner_id=None) -> AllowedSettingsDTO:
    from .system_health import identity, category, maintenance
    from pam.market.source_policy import _policy, PolicyRejected
    policies = []
    for row in SourceRefreshPolicy.objects.order_by('policy_id'):
        try:
            _policy(row.policy_id)  # existing typed validation; read only
        except PolicyRejected:
            raise ValueError('Invalid typed refresh policy.') from None
        policies.append({key: getattr(row, key) for key in ('policy_id', 'version', 'timezone',
            'active_start', 'active_end', 'min_interval_seconds', 'max_opportunities_per_day', 'enabled')})
    core = SystemState.objects.first()
    market = MarketState.objects.select_related('policy').filter(pk=1).first()
    migrations = {}
    recorder = MigrationRecorder(connection)
    if recorder.has_table():
        for row in recorder.migration_qs.filter(app__in=(
                'core', 'jobs', 'market', 'accounts', 'strategy', 'calculation', 'history')).order_by('app', '-applied', '-id'):
            migrations.setdefault(identity(row.app), identity(row.name))
    return AllowedSettingsDTO(retention_policy=retention_policy(), retention_job=_retention_job(),
        source_refresh_policies=policies,
        source_validation=[dict(source_id=str(s.pk), identifier=identity(s.identifier), version=identity(s.version),
            validation_status=category(s.validation_status)) for s in MarketSource.objects.only(
                'id', 'identifier', 'version', 'validation_status').order_by('identifier', 'version', 'id')],
        software_release=maintenance(releases_only=True), data_versions=dict(
            system_data_generation=count(core.data_generation) if core else None,
            market_data_generation=count(market.data_generation) if market else None,
            market_protection_generation=count(market.protection_generation) if market else None,
            retention_policy_version=identity(market.policy.version, 64) if market and market.policy else None,
            job_config_versions=[dict(job_key=identity(j.job_key), version=j.config_version)
                for j in JobDefinition.objects.order_by('job_key')], applied_migrations=migrations),
        api_schemas=['asset-read-v1', 'risk-goal-read-v1', 'history-read-v1', 'system-read-v1'])
