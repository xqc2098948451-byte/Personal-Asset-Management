"""Disabled monthly-snapshot capability on the existing WU019 execution ledger."""
from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.history.snapshots import capture_snapshot, period_bounds

from .models import JobDefinition
from .scheduler import JobOutcome, _check_context, _json, _versions

JOB_KEY = 'monthly-snapshot'


def _config(config):
    value = _json(config)
    if set(value) - {'owner_id', 'target_period'} or type(value.get('owner_id')) is not int or value['owner_id'] < 1:
        raise ValueError('Explicit owner and optional target_period required.')
    if 'target_period' in value:
        period_bounds(value['target_period'])
    return value


def register_snapshot_job(*, start_at, version_bindings, config, config_version=1):
    require_utc(start_at)
    config = _config(config)
    if type(config_version) is not int or config_version < 1 or not version_bindings:
        raise ValueError('Explicit versioned operational configuration required.')
    def write():
        _versions(version_bindings)
        # Daily opportunities use the persisted slot's previous month. INITIAL is
        # monthly and idempotent; days 1-5 remain ineligible. No timer is started.
        values = dict(handler_key=JOB_KEY, enabled=False, config_version=config_version,
            config=config, version_bindings=version_bindings, start_at=start_at,
            interval_seconds=86400, missed_policy='LATEST', misfire_grace_seconds=120, max_attempts=3)
        existing = JobDefinition.objects.filter(job_key=JOB_KEY).first()
        if existing:
            if any(getattr(existing, k) != v for k, v in values.items()):
                raise ValueError('Existing monthly snapshot registration differs.')
            return existing
        return JobDefinition.objects.create(job_key=JOB_KEY, **values)
    return run_short_write(write)


@dataclass(frozen=True)
class MonthlySnapshotOutcome(JobOutcome):
    snapshot_id: object = None
    snapshot_status: str = ''
    coverage_status: str = ''


class MonthlySnapshotJob:
    def __init__(self, owners, *, clock=utc_now):
        self.owners, self.clock = owners, clock

    def __call__(self, context):
        run = run_short_write(lambda: _check_context(context))
        if run.definition.job_key != JOB_KEY or run.definition.handler_key != JOB_KEY:
            raise ValueError('Monthly snapshot requires its own persisted JobDefinition.')
        config = _config(run.definition.config)
        if 'target_period' in config:
            period = config['target_period']
        else:
            slot = run.scheduled_slot.astimezone(ZoneInfo('Asia/Shanghai'))
            period = (slot.date().replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
        result = capture_snapshot(owner_id=config['owner_id'], period=period, owners=self.owners,
            clock=self.clock, job_context=context)
        return MonthlySnapshotOutcome(True, last_success_data_date=result.snapshot.period_end,
            snapshot_id=result.snapshot.pk, snapshot_status=result.status, coverage_status=result.snapshot.coverage_status)
