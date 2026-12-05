"""Only typed, current, drained and independently safe refusals may resume."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID
from contextlib import nullcontext

import pytest


NOW = datetime(2026, 11, 8, tzinfo=timezone.utc)


def test_resume_identifies_incompatible_postgresql_guard_graph(monkeypatch):
    from pam.config import trial_backup_outcome as outcomes, postgresql_production, trial_monitor

    class Database:
        def execute(self, query, parameters=()):
            value = (True,) if 'pg_try_advisory_lock' in query else None
            return SimpleNamespace(fetchone=lambda: value)

        def commit(self):
            pass

    monkeypatch.setattr(postgresql_production, 'read_production_postgresql',
                        lambda *args, **kwargs: nullcontext(Database()))
    monkeypatch.setattr(outcomes, 'storage_safe', lambda profile: True)

    def incompatible(db):
        raise ValueError('Rehearsal PostgreSQL guard function differs')

    monkeypatch.setattr(trial_monitor, '_verify_postgresql_integrity', incompatible)
    with pytest.raises(ValueError, match='BACKUP_RESUME_INTEGRITY_UNSAFE') as failure:
        outcomes._assert_postgresql_resume_safe(SimpleNamespace(config_root=None), NOW)
    assert str(failure.value.__cause__) == 'Rehearsal PostgreSQL guard function differs'


@pytest.mark.parametrize(('mode', 'application', 'worker', 'supervisor', 'service', 'template'), [
    ('daily', 3600, 3630, 3840, 3960, 'pam-trial-backup-check.v2.service.in'),
    ('weekly', 3600, 3630, 3840, 3960, 'pam-trial-restore-check.service.in'),
])
def test_backup_time_envelope_covers_each_layer(monkeypatch, mode, application, worker, supervisor, service, template):
    from pathlib import Path
    from pam.config import trial_backup_bridge as m
    monkeypatch.setattr(m,'process_limits',lambda role:{'memory_mib':1536,'cpu_percent':140,'tasks_max':32})
    argv=m.child_argv(mode,UUID(int=1),123)
    assert f'RuntimeMaxSec={worker}' in argv
    assert 'MemoryMax=1536M' in argv and 'CPUQuota=140%' in argv
    assert m.TIMEOUTS[mode].application == application
    assert m.TIMEOUTS[mode].supervisor == supervisor
    root=Path(__file__).resolve().parents[3]/'ops/server'
    assert f'RuntimeMaxSec={service}s' in (root/template).read_text().splitlines()


@pytest.mark.parametrize('size,accepted',[(665838,True),(8*1024**2+1,True),(8*1024**2+2,False)])
def test_successful_large_report_obeys_full_report_wire_bound(tmp_path,monkeypatch,size,accepted):
    import json
    from pam.config import trial_backup_bridge as m
    p=SimpleNamespace(profile_sha256='c'*64,rc_manifest_sha256='b'*64)
    for name,value in [('worker_isolation',lambda *a:{}),('profile_and_end',lambda:(p,NOW)),
        ('inactive',lambda:None),('output_root',lambda *a:tmp_path),('application_env',lambda:{}),('alive',lambda *a:None)]:
        monkeypatch.setattr(m,name,value)
    def run(*a,**k):
        assert k['timeout']==3600
        return SimpleNamespace(returncode=0,stdout=b'x'*size,stderr=b'')
    monkeypatch.setattr(m.subprocess,'run',run)
    if accepted:assert m.worker('daily',UUID(int=1),123)==0
    else:
        with pytest.raises(m.BridgeRejected,match='BACKUP_APPLICATION_OUTPUT_BOUND'):m.worker('daily',UUID(int=1),123)
    assert json.loads((tmp_path/'result.json').read_bytes())['exit_code']==(0 if accepted else 1)


def test_calendar_reference_timer_is_borrowed_without_killing_running_reference(monkeypatch):
    from pathlib import Path
    from pam.config import trial_backup_bridge as m
    from pam.jobs import calendar_collection_policy as policy
    monkeypatch.setattr(policy,'enabled',lambda:True)
    states={n:{'ActiveState':'inactive'} for n in m.PAUSED}
    states['pam-intraday-reference.service']={'ActiveState':'inactive'}
    states['pam-intraday-reference.timer']={'ActiveState':'active'}
    monkeypatch.setattr(m,'show',lambda n:states[n])
    with pytest.raises(m.BridgeRejected,match='BACKUP_REFERENCE_TIMER_NOT_PAUSED'):m.inactive()
    states['pam-intraday-reference.timer']['ActiveState']='inactive'
    m.inactive()
    root=Path(__file__).resolve().parents[3]/'ops/server'
    for name in ('pam-trial-backup-check.v2.service.in','pam-trial-restore-check.service.in'):
        text=(root/name).read_text();line=next(s for s in text.splitlines() if s.startswith('Conflicts='))
        assert 'pam-intraday-reference.timer' in line.split('=',1)[1].split()
        assert 'pam-intraday-reference.service' not in line.split('=',1)[1].split()


def test_failure_category_comes_only_from_this_application_stderr():
    import json
    from pam.config.trial_backup_outcome import application_failure, classify_refusal
    p=SimpleNamespace(scope_sha256='a'*64,rc_manifest_sha256='b'*64,profile_sha256='c'*64)
    operation=UUID(int=1)
    wire=dict(schema_version=1,kind='PAMTrialBackupCheckFailure',status='FAILED',
        category='TRIAL_PERSONAL_POINT_CAPACITY',copy_scope='LOCAL_ONLY',
        failure_domain='NO_INDEPENDENT_FAILURE_DOMAIN',formal_gate5='BLOCKED_INDEPENDENT_COPY')
    raw=(b'PAM_BACKUP_DIAGNOSTIC {"outcome":"FAILED","phase":"CAPACITY_PREFLIGHT"}\n'
        +json.dumps(wire).encode()+b'\nCommandError: TRIAL_BACKUP_CHECK_FAILED\n')
    failure=application_failure(raw,p,operation=operation,finished=NOW)
    assert classify_refusal(failure,p,operation=operation,started=NOW,finished=NOW)==wire['category']
    assert failure['operation_id']==str(operation) and failure['profile_sha256']==p.profile_sha256
    preflight = b'{"event":"pam_postgresql","operation":"preflight","component":"backup","phase":"role_privileges","state":"OK"}\n'
    assert application_failure(preflight + raw, p, operation=operation, finished=NOW) == failure
    storage = b'{"event":"pam_postgresql","operation":"body_storage","component":"database","phase":"storage_hold","state":"SLOW"}\n'
    assert application_failure(preflight + storage + raw, p, operation=operation, finished=NOW) == failure
    for unsafe in [b'unknown exception',raw+raw,b'x'*65537,
        storage.replace(b'SLOW', b'FAILED') + raw,
        json.dumps(dict(wire,category='TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED')).encode()]:
        assert application_failure(unsafe,p,operation=operation,finished=NOW) is None


def test_worker_timeout_records_stage_without_captured_output(tmp_path, monkeypatch):
    import json
    from subprocess import TimeoutExpired

    from pam.config import trial_backup_bridge as bridge

    profile = SimpleNamespace(profile_sha256='c'*64, rc_manifest_sha256='b'*64)
    monkeypatch.setattr(bridge, 'worker_isolation', lambda *args: {})
    monkeypatch.setattr(bridge, 'profile_and_end', lambda: (profile, NOW))
    monkeypatch.setattr(bridge, 'inactive', lambda: None)
    monkeypatch.setattr(bridge, 'output_root', lambda *args: tmp_path)
    monkeypatch.setattr(bridge, 'application_env', lambda: {})
    monkeypatch.setattr(bridge, 'alive', lambda *args: None)

    def timeout(*args, **kwargs):
        raise TimeoutExpired(['private argv'], 1770, output=b'private stdout', stderr=b'private stderr')

    monkeypatch.setattr(bridge.subprocess, 'run', timeout)
    with pytest.raises(TimeoutExpired):
        bridge.worker('daily', UUID(int=1), 123)

    raw = (tmp_path / 'result.json').read_text(encoding='utf-8')
    result = json.loads(raw)
    assert result['exit_code'] == 1 and result['failure'] is None
    assert result['diagnostic']['phase'] == 'RUN_APPLICATION'
    assert result['diagnostic']['category'] == 'BACKUP_APPLICATION_TIMEOUT'
    assert result['diagnostic']['elapsed_ms'] >= 0
    assert 'private' not in raw


def test_supervisor_summary_correlates_failed_worker_and_cleanup(tmp_path, monkeypatch, capsys):
    import json

    from pam.config import trial_backup_bridge as bridge

    operation = UUID(int=1)
    profile = SimpleNamespace(profile_sha256='c'*64, rc_manifest_sha256='b'*64)
    group = '/user.slice/pam-trial.slice/backup.service'
    parent = {'ActiveState': 'active', 'MainPID': '123', 'ControlGroup': group,
        'Slice': 'pam-trial.slice', 'DropInPaths': ''}
    monkeypatch.setattr(bridge.os, 'getuid', lambda: 1006, raising=False)
    monkeypatch.setattr(bridge.os, 'geteuid', lambda: 1006, raising=False)
    monkeypatch.setattr(bridge.os, 'getpid', lambda: 123)
    monkeypatch.setattr(bridge.sys, 'platform', 'linux')
    monkeypatch.setattr(bridge, 'profile_and_end', lambda: (profile, NOW))
    monkeypatch.setattr(bridge, 'show', lambda unit: parent if unit == bridge.UNITS['daily'] else {'LoadState': 'not-found'})
    monkeypatch.setattr(bridge, 'group', lambda: group)
    monkeypatch.setattr(bridge, 'kernel', lambda *args: None)
    monkeypatch.setattr(bridge, 'business_limits', lambda *args: {'memory_mib': 200, 'cpu_percent': 50})
    monkeypatch.setattr(bridge, 'reference_drain', lambda *args: None)
    monkeypatch.setattr(bridge, 'inactive', lambda: None)
    monkeypatch.setattr(bridge, 'alive', lambda *args: None)
    monkeypatch.setattr(bridge, 'launch_command', lambda *args: 'fixed-test-command')
    monkeypatch.setattr(bridge, 'uuid4', lambda: operation)
    monkeypatch.setattr(bridge, 'output_root', lambda *args: tmp_path / 'attempt')
    monkeypatch.setattr(bridge.stat, 'S_ISSOCK', lambda mode: True)
    monkeypatch.setattr(bridge, 'TMUX', SimpleNamespace(lstat=lambda: SimpleNamespace(st_mode=0, st_uid=1006),
        is_symlink=lambda: False))
    path = bridge.Path

    def fake_proc_path(*parts):
        value = '/'.join(parts)
        if value.startswith('/proc/'):
            inode = bridge.NETNS + 1 if value.startswith('/proc/self') else bridge.NETNS
            return SimpleNamespace(stat=lambda: SimpleNamespace(st_uid=1006, st_ino=inode))
        return path(*parts)

    monkeypatch.setattr(bridge, 'Path', fake_proc_path)

    def control(args):
        if 'display-message' in args:
            return '123'
        output = tmp_path / 'attempt'
        (output / 'worker-kernel.json').write_text('{}', encoding='utf-8')
        (output / 'result.json').write_text(json.dumps(dict(operation_id=str(operation),
            mode='daily', supervisor_pid=123, profile_sha256=profile.profile_sha256,
            rc_manifest_sha256=profile.rc_manifest_sha256, exit_code=1,
            diagnostic={'untrusted_text': 'private worker data'})), encoding='utf-8')
        return '@1'

    drained = []
    monkeypatch.setattr(bridge, 'control', control)
    monkeypatch.setattr(bridge, 'cleanup', lambda run, window: drained.append((run, window)))
    assert bridge.supervisor('daily') == 1
    assert drained == [(operation, '@1')]
    output = capsys.readouterr().out
    started, finished = [json.loads(line) for line in output.splitlines()]
    assert started['status'] == 'BACKUP_RUN_STARTED' and finished['status'] == 'BACKUP_RUN_FINISHED'
    assert started['operation_id'] == finished['operation_id'] == str(operation)
    assert finished['worker_result_received'] is True and finished['outcome'] == 'FAILED'
    assert 'private' not in output


def test_later_worker_authority_failure_revokes_safe_refusal(tmp_path,monkeypatch):
    import json
    from pam.config import trial_backup_bridge as bridge
    profile=SimpleNamespace(scope_sha256='a'*64,rc_manifest_sha256='b'*64,profile_sha256='c'*64)
    monkeypatch.setattr(bridge,'worker_isolation',lambda *a:{'synthetic':True})
    monkeypatch.setattr(bridge,'profile_and_end',lambda:(profile,NOW))
    monkeypatch.setattr(bridge,'inactive',lambda:None)
    monkeypatch.setattr(bridge,'output_root',lambda *a:tmp_path)
    monkeypatch.setattr(bridge,'application_env',lambda:{})
    wire=dict(schema_version=1,kind='PAMTrialBackupCheckFailure',status='FAILED',
        category='TRIAL_PERSONAL_POINT_CAPACITY',copy_scope='LOCAL_ONLY',
        failure_domain='NO_INDEPENDENT_FAILURE_DOMAIN',formal_gate5='BLOCKED_INDEPENDENT_COPY')
    monkeypatch.setattr(bridge.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=1,stdout=b'',stderr=json.dumps(wire).encode()))
    calls=[]
    def alive(*args):
        calls.append(1)
        if len(calls)==2:raise bridge.BridgeRejected('BACKUP_PROFILE_OR_STOP_CHANGED')
    monkeypatch.setattr(bridge,'alive',alive)
    with pytest.raises(bridge.BridgeRejected):bridge.worker('daily',UUID(int=1),123)
    assert json.loads((tmp_path/'result.json').read_bytes())['failure'] is None


def test_safe_refusal_is_an_explicit_current_allowlist():
    from pam.config.trial_backup_outcome import classify_refusal
    profile = SimpleNamespace(scope_sha256='a'*64, rc_manifest_sha256='b'*64,profile_sha256='c'*64)
    operation=UUID(int=1)
    failure = dict(kind='PAMTrialBackupFailureV2', scope_sha256='a'*64,
        rc_manifest_sha256='b'*64,profile_sha256='c'*64,operation_id=str(operation),
        failed_at=NOW.isoformat(), category='TRIAL_PERSONAL_POINT_CAPACITY')
    assert classify_refusal(failure, profile, operation=operation,started=NOW-timedelta(seconds=1), finished=NOW) == failure['category']
    for key, value in [('category','TRIAL_SPLIT_BACKUP_FAILED'), ('category','TRIAL_EXECUTION_OWNERSHIP_ACTIVE'),
                       ('scope_sha256','c'*64),('profile_sha256','d'*64),('operation_id',str(UUID(int=2))),
                       ('category','TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED'),
                       ('failed_at',(NOW-timedelta(days=1)).isoformat()),
                       ('failed_at',(NOW+timedelta(seconds=1)).isoformat())]:
        assert classify_refusal(dict(failure, **{key:value}), profile,
            operation=operation,started=NOW-timedelta(seconds=1), finished=NOW) is None


def test_refusal_terminal_rejects_stale_wrong_invocation_and_undrained():
    from pam.config.trial_backup_outcome import validate_terminal
    p = SimpleNamespace(scope_sha256='a'*64, rc_manifest_sha256='b'*64, profile_sha256='c'*64)
    invocation = 'd'*32
    value = dict(kind='PAMTrialBackupTerminalV1', operation_id=str(UUID(int=1)), invocation_id=invocation,
        mode='daily', supervisor_pid=123, scope_sha256='a'*64, rc_manifest_sha256='b'*64,
        profile_sha256='c'*64, completed_at=NOW.isoformat(), outcome='REFUSED_SAFE',
        worker_exit_code=1, supervisor_exit_code=75, failure_category='TRIAL_PERSONAL_POINT_CAPACITY',
        own_scope_drained=True, own_window_removed=True)
    assert validate_terminal(value, p, invocation, now=NOW) == value
    for changed in [dict(invocation_id='e'*32), dict(own_scope_drained=False),
                    dict(completed_at=(NOW-timedelta(seconds=181)).isoformat()),
                    dict(worker_exit_code=0), dict(failure_category='UNKNOWN'), dict(mode='other'),
                    dict(profile_sha256='f'*64), dict(extra='unreviewed')]:
        with pytest.raises(ValueError):
            validate_terminal(dict(value, **changed), p, invocation, now=NOW)


def test_safe_refusal_requires_full_database_and_storage_proof(tmp_path, monkeypatch):
    import sqlite3
    from pam.config import trial_backup_outcome as m
    db = tmp_path/'live.sqlite3'
    with sqlite3.connect(db) as c:
        c.executescript('CREATE TABLE backup_backuplease(active INTEGER);'
            'CREATE TABLE jobs_schedulerlease(expires_at TEXT);'
            'CREATE TABLE jobs_jobrun(status TEXT);CREATE TABLE jobs_jobattempt(status TEXT);')
    for suffix in ('.scheduler.lock','.trial-backup.lock'):
        (tmp_path/(db.name+suffix)).write_bytes(b'\0')
    p=SimpleNamespace(db_path=db, test_root=tmp_path, config_root=tmp_path / 'config')
    calls=[]
    monkeypatch.setattr(m,'assert_trial_operation_allowed',lambda *a,**k:calls.append('authority'))
    monkeypatch.setattr(m,'storage_safe',lambda p:True)
    m.assert_resume_safe(p, now=NOW)
    assert calls == ['authority','authority']
    with sqlite3.connect(db) as c:
        c.execute('INSERT INTO backup_backuplease VALUES(1)')
    with pytest.raises(ValueError):m.assert_resume_safe(p, now=NOW)
    with sqlite3.connect(db) as c:
        c.execute('DELETE FROM backup_backuplease')
    monkeypatch.setattr(m,'storage_safe',lambda p:False)
    with pytest.raises(ValueError):m.assert_resume_safe(p, now=NOW)


@pytest.mark.parametrize('fault',['parent_invocation','parent_exit','other_running','child_running'])
def test_finish_rechecks_actual_service_and_child_identity(monkeypatch,fault):
    from pam.config import trial_backup_outcome as m, trial_backup_bridge as bridge
    invocation='d'*32
    row=dict(mode='daily',invocation_id=invocation,operation_id=str(UUID(int=1)))
    states={bridge.UNITS['daily']:{'InvocationID':invocation,'ExecMainStatus':'75'},
        bridge.UNITS['weekly']:{'ActiveState':'inactive','MainPID':'0'},
        bridge.scope_name(row['operation_id']):{'LoadState':'not-found'}}
    if fault=='parent_invocation':states[bridge.UNITS['daily']]['InvocationID']='e'*32
    if fault=='parent_exit':states[bridge.UNITS['daily']]['ExecMainStatus']='0'
    if fault=='other_running':states[bridge.UNITS['weekly']]['ActiveState']='active'
    if fault=='child_running':states[bridge.scope_name(row['operation_id'])]={'LoadState':'loaded','ActiveState':'active','MainPID':'42'}
    monkeypatch.setattr(bridge,'inactive',lambda:None)
    monkeypatch.setattr(bridge,'show',lambda unit:states[unit])
    with pytest.raises(ValueError):m.assert_terminal_drained(None,row)
