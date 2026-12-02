"""Public market workers supervised under the formal account scheduler's lease."""

from datetime import timedelta
import os
from pathlib import Path
import shutil
import subprocess
import sys

from django.db import connections
from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.core.values import utc_now
from pam.market.formal_collection_window import PAUSED_REASON, SHANGHAI, slot_allowed, supplemental_slots

from .collection_dispatch import ProcessSupervisor
from .collection_resources import maintenance_clear
from .collection_schedule import FX_JOB, JOB_LANES, deadline, dispatch_eligible
from .collection_worker import IndependentSchedulerRuntime
from .formal_collection_scope import definition_fields, definition_matches, require_collection
from .lease import assert_fence
from .models import JobDefinition, JobRun


def verify_live_host(profile):
    from .postgresql_runtime import collection_data_root

    if (collection_data_root() != profile.data_root
            or not (profile.data_root / 'tmp').is_dir()
            or not (profile.data_root / 'raw-bodies').is_dir()):
        raise ValueError('FORMAL_COLLECTION_STORAGE_BOUNDARY')
    if shutil.disk_usage(profile.data_root).free < 10 * 1024**3 or not maintenance_clear():
        raise ValueError('FORMAL_COLLECTION_STORAGE_OR_MAINTENANCE')
    output = subprocess.check_output(['/usr/bin/systemctl', '--user', 'show', 'pam-scheduler.service',
                                     '-p', 'ActiveState', '--value'], text=True, timeout=3).strip()
    if output not in ('inactive', 'failed'):
        raise ValueError('FORMAL_COLLECTION_LEGACY_SCHEDULER_ACTIVE')


class FormalMarketRuntime(IndependentSchedulerRuntime):
    def __init__(self, profile):
        from .formal_market_handlers import build_formal_market_handlers

        super().__init__(profile, handlers=build_formal_market_handlers(profile))
        if set(self.handlers) != profile.job_keys:
            raise ValueError('FORMAL_COLLECTION_HANDLER_SET')
        self.supervisor = ProcessSupervisor(systemd=os.name == 'posix', formal=True)
        self._deferred = None
        self.retention = None

    def bind_retention(self, token, definition):
        from .formal_retention import FormalRetention

        self.retention = FormalRetention(self.profile, token, definition, self.logger)

    def _collection_end(self, slot):
        # The original per-lane windows still apply. There is no trial expiry.
        return max(slot, self.profile.active_from) + timedelta(days=370)

    def _worker_command(self):
        return [sys.executable, '-B', str(Path(__file__).resolve().parents[2] / 'manage.py'),
                'run_formal_market_worker']

    def _worker_guard(self, context):
        self.profile.check_job_scope(context, 'wire')

    def _slot_pause_reason(self, slot, lane):
        return None if slot_allowed(self.profile.operations_root, slot, lane) else PAUSED_REASON

    def _supplement(self, lane, now):
        return supplemental_slots(lane, now.astimezone(SHANGHAI).date(), root=self.profile.operations_root)

    def _dispatch_floor(self, lane, now):
        ordinary = super()._dispatch_floor(lane, now)
        return next((slot for slot in self._supplement(lane, now) if dispatch_eligible(lane, slot, now)), ordinary)

    def _arm_supplement(self, job, now):
        lane = JOB_LANES[job.job_key]
        for slot in self._supplement(lane, now):
            if (slot < job.start_at or now >= deadline(lane, slot, self._collection_end(slot))
                    or JobRun.objects.filter(definition=job, scheduled_slot=slot).exists()):
                continue
            cursor = self.due.get(job.job_key)
            if cursor is not None and cursor < slot:
                return
            if job.next_slot != slot:
                def advance():
                    assert_fence(self.token)
                    return JobDefinition.objects.filter(pk=job.pk, config_version=job.config_version,
                        enabled=True, next_slot=job.next_slot).update(next_slot=slot)

                if run_short_write(advance, idempotent=True, max_attempts=3) != 1:
                    raise ValueError('COLLECTION_DEFINITION_MOVED')
            self.due[job.job_key] = slot
            return

    def guard(self):
        if require_collection(utc_now()) != self.profile:
            raise ValueError('FORMAL_COLLECTION_SCOPE_CHANGED')
        fields = definition_fields(self.profile.active_from, fx_enabled=self.profile.fx_enabled,
                                   announcement_split_from=self.profile.announcement_split_from,
                                   rolling_announcement_from=self.profile.rolling_announcement_from)
        rows = {row.job_key: row for row in JobDefinition.objects.filter(job_key__in=fields, enabled=True)}
        if set(rows) != set(fields) or any(not definition_matches(rows[key], values) for key, values in fields.items()):
            raise ValueError('FORMAL_COLLECTION_DEFINITION_CHANGED')

    def prepare_bound(self, token):
        self.token = token
        with self.profile.policy_context():
            self.guard()
            now = timezone.now()
            jobs = JobDefinition.objects.filter(enabled=True, job_key__in=self.profile.job_keys)
            for job in jobs.iterator():
                lane = JOB_LANES[job.job_key]
                floor = self._dispatch_floor(lane, now) if job.job_key == FX_JOB else now + timedelta(microseconds=1)
                start = max(floor, job.start_at)
                slot = job.next_slot or self._next_calendar_slot(lane, start)
                if slot is not None:
                    self.due[job.job_key] = slot
            self._refresh_calendar_due(now)
            for job in jobs.iterator():
                self._arm_supplement(job, now)

    def tick(self):
        from .health import log_event

        try:
            self._poll()
            at = utc_now()
            if self.retention is not None and not self.supervisor.active and not self.running:
                try:
                    self.retention.tick(at)
                except Exception as exc:
                    log_event(self.logger, 'formal_collection_deferred', job_key='market-data-retention', status='DEFERRED',
                              error_category=self.storage.classify(exc))
                at = utc_now()
            if any(slot <= at for slot in self.due.values()):
                verify_live_host(self.profile)
            with self.profile.policy_context():
                self.dispatch_due(at)
            self._deferred = None
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            category = self.storage.classify(exc)
            if self._deferred != category:
                log_event(self.logger, 'formal_collection_deferred', status='DEFERRED', error_category=category)
                self._deferred = category
        finally:
            connections.close_all()

    def run_bound_worker(self):
        if not self.packet:
            raise ValueError('FORMAL_COLLECTION_WORKER_PACKET_REQUIRED')
        verify_live_host(self.profile)
        with self.profile.policy_context():
            self.run_worker()
