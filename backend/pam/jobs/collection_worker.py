"""One lease owner supervises isolated, fenced job attempts; no global work queue."""
from contextlib import nullcontext
from datetime import datetime,timedelta
import json,os,sys,threading,time
from uuid import UUID
from django.db import connection,connections,OperationalError
from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.market.formal_collection_window import is_supplemental_slot
from . import collection_scope as scope
from .collection_context import worker_context
from .collection_diagnostics import collection_trace, error_code, record, stage
from .collection_schedule import (FX_LANE, FX_RETRY_LOCAL_TIME, JOB_LANES, SHANGHAI, STAGGERED_LANES, YIELD_RETRY_LOCAL_TIME,
                                  dispatch_eligible, eligible, next_slot, deadline, slots)
from .collection_dispatch import ProcessSupervisor
from .lease import ProcessLock,acquire,heartbeat,FencingToken,assert_fence
from .models import JobDefinition,JobRun
from .scheduler import (SchedulerRuntime,JobContext,JobRunRef,JobOutcome,begin_run,
    finish_run,recover_interrupted,reconcile_pending,_check_context,check_context_readonly,
    RunUnavailable,verify_scheduler_database)

_entry=None


def configure_entry(command):
    """Set only by the verified outer native launcher, never inherit delegate argv."""
    global _entry
    if (type(command)is not tuple or len(command)!=3 or command[1]!='scheduler'
            or any(type(v)is not str for v in command)or len(command[2])!=64
            or _entry is not None and _entry!=command):raise ValueError('COLLECTION_NATIVE_ENTRY')
    _entry=command


class IndependentSchedulerRuntime(SchedulerRuntime):
    def __init__(self,profile,**kwargs):
        self.profile=profile
        super().__init__(**kwargs)
        self.supervisor=ProcessSupervisor(systemd=os.name=='posix');self.running={};self.due={}
        self.running_slots={}
        self._finished_workers = {}
        self._diagnostic_waits={}
        self.packet=os.environ.get('PAM_COLLECTION_RUN')
        self._calendar_epoch=None

    def _collection_end(self, slot):
        return scope.TRIAL_END

    def _worker_command(self):
        if _entry is None:
            raise ValueError('COLLECTION_NATIVE_ENTRY_NOT_CONFIGURED')
        return [sys.executable, '-I', '-B', *_entry]

    def _worker_guard(self, context):
        from .trial_runtime import _metric_progress_scope
        _metric_progress_scope(self.profile, at=timezone.now())
        scope.require_live_setting()
        if connection.in_atomic_block:
            _check_context(context)
        elif connection.vendor == 'postgresql':
            check_context_readonly(context)
        else:
            run_short_write(lambda: _check_context(context))

    def _next_calendar_slot(self,lane,after):
        from . import weekly_fund_policy as weekly
        bound = weekly.enabled() and lane in {JOB_LANES[job] for job in weekly.BOUND | weekly.EXTRA.keys()}
        try:
            if bound:
                after = max(after,datetime.fromisoformat(weekly._value['effective_from_utc']))
            slot = next_slot(lane,after)
            if (lane in weekly.HOURS and weekly.active_at(slot) and not weekly.weekend_active_at(slot)
                    and not weekly.staggered_active_at(slot)
                    and not is_supplemental_slot(lane, slot)):
                start, end = weekly.week_bounds(slot)
                job = next(job for job, key in JOB_LANES.items() if key == lane)
                spent = JobRun.objects.filter(definition__job_key=job,version_bindings__has_key=weekly.KEY,
                    scheduled_slot__gte=start, scheduled_slot__lt=end).exists()
                if spent:
                    end = end.astimezone(slot.tzinfo)
                    if slot < weekly.WEEKEND_EFFECTIVE_FROM < end:
                        end = weekly.WEEKEND_EFFECTIVE_FROM
                    slot = next_slot(lane,end)
            bounded = bound or weekly.enabled() and lane in weekly.WEEKEND_CHANGED_LANES
            return None if bounded and slot >= self._collection_end(slot) else slot
        except ValueError as exc:
            if str(exc)!='COLLECTION_CALENDAR_UNCOVERED':raise
            return None

    def _dispatch_floor(self, lane, now):
        from . import weekly_fund_policy as weekly
        after = now + timedelta(microseconds=1)
        if (lane == FX_LANE or lane in STAGGERED_LANES and weekly.staggered_active_at(now)
                or lane in weekly.WEEKEND_CHANGED_LANES and weekly.weekend_active_at(now)):
            return next((slot for slot in slots(lane, now.astimezone(SHANGHAI).date())
                         if dispatch_eligible(lane, slot, now)), after)
        return after

    def _refresh_calendar_due(self,now):
        from . import weekly_fund_policy as weekly
        from pam.market import calendar_scope,calendar_runtime
        if not calendar_scope.enabled():return
        staggered = weekly.staggered_active_at(now)
        epoch = (calendar_runtime.epoch(), staggered)
        if self._calendar_epoch==epoch:return
        affected={'fund-universe-refresh','dividend-metadata-refresh','gold-metadata-refresh','bond-quote-refresh','yield-curve-refresh','dividend-nav-refresh',
            'dividend-fee-refresh','dividend-return-refresh','gold-fee-refresh'}
        if weekly.enabled():
            changed = STAGGERED_LANES if staggered else weekly.WEEKEND_CHANGED_LANES
            affected.update(key for key, lane in JOB_LANES.items() if lane in changed)
        for job in JobDefinition.objects.filter(enabled=True,job_key__in=affected & self.handlers.keys()):
            lane = JOB_LANES[job.job_key]
            previous=job.next_slot
            weekend_lane = lane in weekly.WEEKEND_CHANGED_LANES
            replaced = (previous is not None and (weekly.staggered_active_at(previous) and lane in STAGGERED_LANES
                        or weekend_lane and weekly.weekend_active_at(previous))
                        and previous not in slots(lane, previous.astimezone(SHANGHAI).date()))
            if previous is not None and previous<=now and not replaced:continue
            last=JobRun.objects.filter(definition=job).order_by('-scheduled_slot').values_list('scheduled_slot',flat=True).first()
            earliest = self._dispatch_floor(lane, now)
            after=max(earliest,job.start_at,
                last+timedelta(microseconds=1)if last else job.start_at)
            following=self._next_calendar_slot(lane,after)
            if previous!=following:
                def update():
                    assert_fence(self.token)
                    return JobDefinition.objects.filter(pk=job.pk,config_version=job.config_version,
                        enabled=True,next_slot=previous).update(next_slot=following)
                if run_short_write(update,idempotent=True,max_attempts=3)!=1:
                    raise ValueError('CALENDAR_FUTURE_SLOT_CAS')
            if following is None:self.due.pop(job.job_key,None)
            else:self.due[job.job_key]=following
        self._calendar_epoch=epoch

    def guard(self):
        from .trial_runtime import _metric_progress_scope,validate_trial_definitions
        from pam.core.transactions import _is_lock_error
        # These checks only read policy. Retry the entire boundary on database
        # contention; never retry mutations or accept unverified admission.
        for attempt in range(3):
            try:
                _metric_progress_scope(self.profile,at=timezone.now())
                scope.recheck_config();scope.require_live_setting();validate_trial_definitions(self.profile)
                return
            except OperationalError as exc:
                if connection.in_atomic_block or not _is_lock_error(exc) or attempt==2:
                    raise
                connection.close()
                time.sleep(.05)

    def prepare(self):
        verify_scheduler_database()
        self.guard()
        expected={r['job_key']for r in scope.expected_rows()if r['enabled']}
        if set(self.handlers)!=expected:raise ValueError('COLLECTION_HANDLER_SET')
        self._lock=ProcessLock.for_connection(connection);self._lock.__enter__()
        try:
            self.token=acquire(__import__('uuid').uuid4().hex,ttl_seconds=self.ttl_seconds)
            heartbeat(self.token,ttl_seconds=self.ttl_seconds)
            while recover_interrupted(self.token):pass
            now=timezone.now()
            # Close only persisted pending identities under the new fence. The
            # legacy interval-slot generator must never run in this dispatcher.
            for run_id,definition_id in JobRun.objects.filter(status='QUEUED',scheduled_slot__lte=now).values_list('pk','definition_id'):
                reconcile_pending(definition_id,self.token,startup=True,run_id=run_id)
            for job in JobDefinition.objects.filter(enabled=True):
                following=job.next_slot or self._next_calendar_slot(JOB_LANES[job.job_key],now+timedelta(microseconds=1))
                if following is not None:self.due[job.job_key]=following
            self._refresh_calendar_due(now)
        except BaseException:self.close();raise

    def _slot_pause_reason(self, slot, lane):
        return None

    def dispatch_due(self,now):
        self.guard();self._refresh_calendar_due(now);started=[]
        from .collection_resources import ordered_due
        from . import weekly_fund_policy as weekly
        pending=ordered_due(self.due.items())
        for key,slot in pending:
            if slot>now:continue
            lane=JOB_LANES[key];job=JobDefinition.objects.get(job_key=key)
            if lane in self._finished_workers:
                continue
            from .collection_resources import can_start, postgres_worker_available
            connection_wait = (connection.vendor == 'postgresql'
                               and not postgres_worker_available(self.running_slots))
            worker_active = lane in self.running or lane in self.supervisor.active
            pause_reason = self._slot_pause_reason(slot, lane)
            window_open = pause_reason is None and dispatch_eligible(lane, slot, now)
            fx_already_collected = False
            if lane == FX_LANE and slot.astimezone(SHANGHAI).time() == FX_RETRY_LOCAL_TIME:
                from pam.market.fx_rates import retry_is_due
                fx_already_collected = not retry_is_due(slot)
            if window_open and not fx_already_collected and (worker_active and (weekly.weekend_active_at(slot) or weekly.staggered_active_at(slot))
                    or lane not in self.supervisor.active
                    and (connection_wait or not can_start(lane,slot,self.running_slots))):
                # Keep the real pending slot. Do not spend an attempt, advance
                # its next_slot, or manufacture UNCHANGED when capacity is busy.
                wait_reason = 'DB_CONNECTION_WAIT' if connection_wait and not worker_active else 'RESOURCE_WAIT'
                if self._diagnostic_waits.get(key) != wait_reason:
                    self._diagnostic_waits[key] = wait_reason
                    with collection_trace(getattr(self.profile,'data_root',None),lane,slot,origin='scheduler'):
                        record('schedule','WAIT',code=wait_reason)
                continue
            wait_reason = self._diagnostic_waits.pop(key, None)
            following = self._next_calendar_slot(lane, max(self._dispatch_floor(lane, now),
                                                           slot + timedelta(microseconds=1)))
            def advance():
                assert_fence(self.token)
                if JobDefinition.objects.filter(pk=job.pk,config_version=job.config_version,enabled=True,
                                                next_slot=job.next_slot).update(next_slot=following)!=1:
                    raise ValueError('COLLECTION_DEFINITION_MOVED')
            retry_unneeded = fx_already_collected
            if lane == 'yield-curve' and slot.astimezone(SHANGHAI).time() == YIELD_RETRY_LOCAL_TIME:
                from pam.market.yield_runtime import retry_is_due
                retry_unneeded = not retry_is_due(slot)
            if retry_unneeded:
                run_short_write(advance, idempotent=True, max_attempts=3)
                if following is None:
                    self.due.pop(key, None)
                else:
                    self.due[key] = following
                continue
            context = None
            if worker_active or not window_open:
                skip_reason = pause_reason or 'MISSED_SLOT'
                def skip():
                    advance()
                    JobRun.objects.get_or_create(definition=job,scheduled_slot=slot,defaults=dict(
                        config_version=job.config_version,version_bindings=job.version_bindings,status='SKIPPED',
                        finished_at=now,error_category=skip_reason))
                with collection_trace(getattr(self.profile,'data_root',None),lane,slot,origin='scheduler'):
                    with stage('schedule'):
                        run_short_write(skip,idempotent=True,max_attempts=3)
                    record('schedule','SKIPPED',code=pause_reason or wait_reason or skip_reason)
            else:
                with collection_trace(getattr(self.profile,'data_root',None),lane,slot,origin='scheduler'):
                    with stage('schedule'):
                        try:
                            context=begin_run(job.pk,slot,self.token,check_schedule=False,advance_slot=advance)
                        except RunUnavailable:
                            run_short_write(advance,idempotent=True,max_attempts=3)
            if following is None:self.due.pop(key,None)
            else:self.due[key]=following
            if context is None:
                continue
            until=deadline(lane,slot,self._collection_end(slot))
            packet=dict(run_id=str(context.ref.run_id),owner=self.token.owner,generation=self.token.generation)
            env={**os.environ,'PAM_COLLECTION_RUN':json.dumps(packet,separators=(',',':')),
                'PAM_COLLECTION_SLOT':slot.isoformat()}
            with collection_trace(getattr(self.profile,'data_root',None),lane,slot,context.ref.run_id,
                                  context.ref.attempt,origin='scheduler'):
                try:
                    with stage('dispatch',default_error='WORKER_LAUNCH'):
                        launched=self.supervisor.launch(lane,self._worker_command(),until,env=env)
                        if not launched:raise ValueError('COLLECTION_WORKER_NOT_STARTED')
                    self.running[lane]=context;self.running_slots[lane]=slot;started.append(lane)
                except Exception:
                    self.running[lane]=context
                    self.running_slots[lane]=slot
                    self._finished_workers[lane]=(False, False)
        return tuple(started)

    def _poll(self):
        for lane,code in self.supervisor.poll().items():
            context=self.running[lane]
            slot=self.running_slots[lane]
            timed_out=lane in self.supervisor.timed_out
            self._finished_workers[lane]=(timed_out, False)
            self.supervisor.timed_out.discard(lane)
            with collection_trace(getattr(self.profile,'data_root',None),lane,slot,context.ref.run_id,
                                  context.ref.attempt,origin='scheduler'):
                record('process','FAILED' if code or timed_out else 'OK',
                       code='TIMEOUT' if timed_out else 'WORKER_EXIT')
        for lane,(timed_out,waiting) in tuple(self._finished_workers.items()):
            context=self.running[lane]
            def trace():
                return collection_trace(getattr(self.profile,'data_root',None),lane,self.running_slots[lane],
                                        context.ref.run_id,context.ref.attempt,origin='scheduler')
            with nullcontext() if waiting else trace():
                try:
                    if JobRun.objects.filter(pk=context.ref.run_id,status='RUNNING').exists():
                        finish_run(context,succeeded=False,error_category='TIMEOUT'if timed_out else'JOB_ERROR',
                                   error='Request timed out' if timed_out else None)
                except Exception as exc:
                    if error_code(exc) != 'DB_LOCKED':
                        raise
                    if not waiting:
                        record('persist','RETRY',code='DB_LOCKED')
                        self._finished_workers[lane]=(timed_out, True)
                    continue
            with trace():
                record('finish','OK')
            del self._finished_workers[lane], self.running[lane], self.running_slots[lane]

    def run_worker(self):
        verify_scheduler_database(component="collection_worker")
        packet=json.loads(self.packet)
        if set(packet)!={'run_id','owner','generation'}or type(packet['owner'])is not str or type(packet['generation'])is not int:
            raise ValueError('COLLECTION_WORKER_PACKET')
        run=JobRun.objects.select_related('definition').get(pk=UUID(packet['run_id']))
        context=JobContext(JobRunRef(run.pk,run.attempt),FencingToken(packet['owner'],packet['generation']),
            run.config_version,run.version_bindings,run.checkpoint,run.definition.config)
        self.token=context.token;lane=JOB_LANES[run.definition.job_key]
        until=deadline(lane,run.scheduled_slot,self._collection_end(run.scheduled_slot))
        with collection_trace(getattr(self.profile,'data_root',None),lane,run.scheduled_slot,run.pk,run.attempt):
            return self._run_collection_worker(context,run,lane,until)

    def _run_collection_worker(self,context,run,lane,until):
        def guard():
            self._worker_guard(context)
        try:
            record('worker','START')
            with worker_context(lane,run.scheduled_slot,until,guard):
                self.guard();guard()
                if not eligible(lane,run.scheduled_slot,timezone.now()):raise ValueError('COLLECTION_WORKER_EXPIRED')
                with stage('handler'):
                    outcome=self.handlers[run.definition.handler_key](context)
                guard()
                if not isinstance(outcome,JobOutcome):raise ValueError('COLLECTION_OUTCOME')
                with stage('finish'):
                    finish_run(context,succeeded=outcome.complete,latest_source_as_of=outcome.latest_source_as_of,
                        last_success_data_date=outcome.last_success_data_date)
                record('worker','OK' if outcome.complete else 'FAILED',
                       code=None if outcome.complete else 'SOURCE_FAILED')
        except Exception as exc:
            category=self.storage.classify(exc)
            record('worker','FAILED',code=error_code(exc,default=category))
            if JobRun.objects.filter(pk=run.pk,status='RUNNING').exists():
                with stage('finish'):
                    finish_run(context,succeeded=False,error_category=category,error=exc)
            raise
        finally:connections.close_all()

    def run(self):
        if self.packet:return self.run_worker()
        self.prepare()
        self._heartbeat_thread=threading.Thread(target=self._heartbeat,name='scheduler-heartbeat',daemon=True)
        self._heartbeat_thread.start()
        try:
            while not self._stop.is_set():
                self._poll()
                try:
                    self.dispatch_due(timezone.now())
                except Exception as exc:
                    if error_code(exc) != 'DB_LOCKED':
                        raise
                    from .health import log_event
                    log_event(self.logger, 'scheduler_write_failed', status='DEFERRED', error_category='DB_LOCKED')
                    self._stop.wait(2)
                self._stop.wait(.5)
        finally:self.close()
        self._raise_heartbeat_failure()

    def close(self):
        if self.packet:connections.close_all();return
        for lane,(process,_,_) in self.supervisor.active.items():
            context=self.running.get(lane)
            if context is None or process.poll() is not None:
                continue
            with collection_trace(getattr(self.profile,'data_root',None),lane,self.running_slots[lane],
                                  context.ref.run_id,context.ref.attempt,origin='scheduler'):
                record('process','WAIT',code='SCHEDULER_STOP')
        self.supervisor.close()
        super().close()
