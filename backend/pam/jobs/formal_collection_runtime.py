"""Public market workers supervised under the formal account scheduler's lease."""

from datetime import timedelta
import os
from pathlib import Path
import shutil
import subprocess
import sys

from django.db import connections
from django.utils import timezone

from pam.core.values import utc_now
from pam.market.formal_collection_window import PAUSED_REASON, slot_allowed

from .collection_dispatch import ProcessSupervisor
from .collection_resources import maintenance_clear
from .collection_schedule import JOB_LANES
from .collection_worker import IndependentSchedulerRuntime
from .formal_collection_scope import JOBS, definition_fields, definition_matches, require_collection
from .models import JobDefinition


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
        if set(self.handlers) != JOBS:
            raise ValueError('FORMAL_COLLECTION_HANDLER_SET')
        self.supervisor = ProcessSupervisor(systemd=os.name == 'posix', formal=True)
        self._deferred = None

    def _collection_end(self, slot):
        # The original per-lane windows still apply. There is no trial expiry.
        return max(slot, self.profile.active_from) + timedelta(days=370)

    def _worker_command(self):
        return [sys.executable, '-B', str(Path(__file__).resolve().parents[2] / 'manage.py'),
                'run_formal_market_worker']

    def _worker_guard(self, context):
        self.profile.check_job_scope(context, 'wire')

    def _slot_pause_reason(self, slot):
        return None if slot_allowed(self.profile.operations_root, slot) else PAUSED_REASON

    def guard(self):
        if require_collection(utc_now()) != self.profile:
            raise ValueError('FORMAL_COLLECTION_SCOPE_CHANGED')
        fields = definition_fields(self.profile.active_from)
        rows = {row.job_key: row for row in JobDefinition.objects.filter(job_key__in=JOBS, enabled=True)}
        if set(rows) != JOBS or any(not definition_matches(rows[key], values) for key, values in fields.items()):
            raise ValueError('FORMAL_COLLECTION_DEFINITION_CHANGED')

    def prepare_bound(self, token):
        self.token = token
        with self.profile.policy_context():
            self.guard()
            now = timezone.now()
            for job in JobDefinition.objects.filter(enabled=True, job_key__in=JOBS):
                start = max(now + timedelta(microseconds=1), job.start_at)
                slot = job.next_slot or self._next_calendar_slot(JOB_LANES[job.job_key], start)
                if slot is not None:
                    self.due[job.job_key] = slot
            self._refresh_calendar_due(now)

    def tick(self):
        from .health import log_event

        try:
            self._poll()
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
