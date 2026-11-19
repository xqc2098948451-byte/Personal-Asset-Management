"""Reviewed DB/file cutover for the weekly schedule. Never starts a service."""
from datetime import datetime, timedelta
from hashlib import sha256
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.db import connection
from django.utils import timezone
from pam.core.transactions import run_short_write
from pam.market.fund_product_summary_scope import _config_bytes
from . import collection_scope as scope, weekly_fund_policy as weekly
from .collection_schedule import JOB_LANES, next_slot
from .lease import ProcessLock
from .models import JobDefinition, JobRun, SchedulerLease, SystemSetting
from .trial_runtime import snapshot_trial_definitions


def plan(before, manifest, *, stop):
    active = weekly.forward_rows(before,manifest)
    if not weekly.BOUND <= {row['job_key'] for row in before}:
        raise ValueError('WEEKLY_FUND_PREDECESSOR_SCOPE')
    document = weekly.stop_manifest(manifest) if stop else manifest
    previous = active if stop else before
    desired = weekly.forward_rows(before,manifest,suspended=True) if stop else active
    return dict(key=weekly.STOP_KEY if stop else weekly.KEY,document=document,
                before=previous,after=desired)


def publish_file(root,key,document):
    from pam.config.trial_profile import strict_json
    path = root / (key+'.json')
    if not path.exists() and not path.is_symlink():
        with NamedTemporaryFile(prefix='.weekly-fund-', dir=root,delete=False) as stream:
            pending = Path(stream.name)
            try:
                stream.write(scope.encoded(document));stream.flush();os.fsync(stream.fileno())
            except BaseException:
                stream.close();pending.unlink();raise
        try:
            os.chmod(pending,0o600)
            os.link(pending,path)
        except FileExistsError:
            pass
        finally:
            pending.unlink()
    if os.name=='posix':
        directory = os.open(root,os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    if strict_json(_config_bytes(path)) != document:
        raise ValueError('WEEKLY_FUND_FILE_PREIMAGE')


def execute(root, candidate, *, reviewed_sha256, now=timezone.now):
    if sha256(scope.encoded(candidate)).hexdigest() != reviewed_sha256:
        raise ValueError('WEEKLY_FUND_REVIEW_DIGEST')
    root = Path(root).absolute()
    if not root.is_dir() or any(path.is_symlink() for path in (root,*root.parents)):
        raise ValueError('WEEKLY_FUND_CONFIG_ROOT')
    key = candidate['key']
    stop = key == weekly.STOP_KEY
    before = {row['job_key']:row for row in candidate['before']}
    changes = [row for row in candidate['after'] if row != before.get(row['job_key'])]
    def assert_drained(at):
        if SchedulerLease.objects.filter(expires_at__gt=at).exists() or JobRun.objects.filter(
                status__in=('RUNNING','QUEUED')).exists():
            raise ValueError('WEEKLY_FUND_RUNTIME_ACTIVE')

    with ProcessLock.for_connection(connection):
        at = now()
        if at >= scope.TRIAL_END:
            raise ValueError('WEEKLY_FUND_TRIAL_ENDED')
        assert_drained(at)
        actual = snapshot_trial_definitions(static=True)
        if actual not in (candidate['before'],candidate['after']):
            raise ValueError('WEEKLY_FUND_DEFINITION_PREIMAGE')
        if not stop and weekly.suspended():
            raise ValueError('WEEKLY_FUND_STOP_IS_FORWARD_ONLY')
        prior = SystemSetting.objects.filter(pk=key).first()
        if prior and (prior.version != 1 or prior.value != candidate['document']):
            raise ValueError('WEEKLY_FUND_SETTING_PREIMAGE')
        if bool(prior) != (actual == candidate['after']):
            raise ValueError('WEEKLY_FUND_PARTIAL_DATABASE')
        publish_file(root,key,candidate['document'])
        weekly.load_from_config(root)
        if stop:
            setting = SystemSetting.objects.filter(pk=weekly.KEY,version=1).first()
            if setting is None or setting.value != weekly._value:
                raise ValueError('WEEKLY_FUND_ACTIVATION_MISSING')
        if prior:
            return []
        floor = max(now()+timedelta(microseconds=1),datetime.fromisoformat(weekly._value['effective_from_utc']))
        cursors = {}
        for row in changes:
            cursor = None
            if row['enabled']:
                after = max(floor,datetime.fromisoformat(row['start_at']))
                try:
                    future = next_slot(JOB_LANES[row['job_key']],after)
                except ValueError as exc:
                    if str(exc) != 'COLLECTION_CALENDAR_UNCOVERED':raise
                else:
                    cursor = future if future < scope.TRIAL_END else None
            cursors[row['job_key']] = cursor

        def install():
            locked_at = now()
            assert_drained(locked_at)
            if (snapshot_trial_definitions(static=True) != candidate['before'] or locked_at >= scope.TRIAL_END
                    or any(cursor and cursor <= locked_at for cursor in cursors.values())):
                raise ValueError('WEEKLY_FUND_PREIMAGE_OR_SLOT_MOVED')
            SystemSetting.objects.create(key=key,version=1,value=candidate['document'])
            for row in changes:
                values = {k:v for k,v in row.items() if k not in ('id','job_key')}
                values.update(start_at=datetime.fromisoformat(row['start_at']),next_slot=cursors[row['job_key']])
                if row['job_key'] in before:
                    count = JobDefinition.objects.filter(pk=row['id'],
                        config_version=before[row['job_key']]['config_version']).update(**values)
                    if count != 1:raise ValueError('WEEKLY_FUND_DEFINITION_MOVED')
                else:
                    JobDefinition.objects.create(id=row['id'],job_key=row['job_key'],**values)
            if snapshot_trial_definitions(static=True) != candidate['after']:
                raise ValueError('WEEKLY_FUND_DEFINITION_POSTIMAGE')
            return sorted(cursors)
        return run_short_write(install)
