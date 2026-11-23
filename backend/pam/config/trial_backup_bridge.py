"""Fixed V2 backup bridge into the already approved, route-less tmux runtime.

No namespace creation, arbitrary commands, key ownership or old gate launcher.
The default remains the original borrowed budget. Only a sealed native resource
policy changes the actual supervisor/slice/worker kernel limits.
"""
import argparse
import ctypes
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import signal
import stat
import subprocess
import sys
import time
from typing import NamedTuple
from uuid import UUID, uuid4

if 'pam' not in sys.modules:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'backend'))
from pam.config.trial_profile import RUNNING_RELEASE, private_bytes as _private_bytes, strict_json, load_trial_profile, assert_trial_operation_allowed
from pam.config.trial_lifecycle import atomic_private_json
from pam.config.trial_resource_policy import business_limits, process_limits

RELEASE = RUNNING_RELEASE

ROOT = Path('/home/pamtest/pam-wu040')
PYTHON = ROOT / 'runtime/venv/bin/python'
TMUX = Path('/home/pamtest/wu039-phase1-testdata-linux-20261026/tmp/wu039-p1.tmux')
NETNS = 4026532223
UNITS = {'daily': 'pam-trial-backup-check.service', 'weekly': 'pam-trial-restore-check.service'}
PAUSED = ('pam-scheduler.service', 'pam-trial-monitor.timer', 'pam-trial-monitor.service')

class BackupTimeouts(NamedTuple):
    application: int
    worker: int
    supervisor: int


# The daily job builds and encrypts both packages before checking the restore.
# The weekly job validates the published pair and restores both encrypted components.
# The supervisor also borrows time to drain any already-running reference job.
TIMEOUTS = {
    'daily': BackupTimeouts(application=3600, worker=3630, supervisor=3840),
    'weekly': BackupTimeouts(application=3600, worker=3630, supervisor=3840),
}
WEEKLY_UNIT_RUNTIME_MAX_SECONDS = 3960
APP_ENV = ('DJANGO_SETTINGS_MODULE', 'PAM_ENVIRONMENT', 'PAM_TRANSPORT_MODE', 'PAM_RELEASE_ROOT',
    'PAM_DATA_ROOT', 'PAM_CONFIG_ROOT', 'PAM_DB_PATH', 'PAM_TEST_ORIGIN', 'PAM_SECRET_KEY')


class BridgeRejected(ValueError):
    """Only fixed categories may reach the operational log."""


def require(condition, category):
    if not condition:
        raise BridgeRejected(category)


def bus_env():
    return dict(PATH='/usr/bin:/bin', HOME='/home/pamtest', LANG='C.UTF-8',
        XDG_RUNTIME_DIR='/run/user/1006', DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1006/bus',
        PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(ROOT / 'data/tmp'))


def scope_name(operation):
    return 'pam-trial-backup-worker-' + UUID(str(operation)).hex + '.scope'


def output_root(operation):
    return ROOT / 'data/trial-reports' / ('backup-native-' + UUID(str(operation)).hex)


def child_argv(mode, operation, parent_pid):
    require(mode in UNITS and type(parent_pid) is int and parent_pid > 0, 'FIXED_BACKUP_MODE')
    budget = process_limits('backup_worker')
    return ['/usr/bin/systemd-run', '--user', '--scope', '--quiet', '--unit=' + scope_name(operation),
        '-p', 'Slice=pam-trial.slice', '-p', 'MemoryMax=' + str(budget['memory_mib']) + 'M',
        '-p', 'CPUQuota=' + str(budget['cpu_percent']) + '%', '-p', 'TasksMax=' + str(budget['tasks_max']),
        '-p', 'RuntimeMaxSec=' + str(TIMEOUTS[mode].worker), '-p', 'BindsTo=' + UNITS[mode], '-p', 'After=' + UNITS[mode],
        str(PYTHON), '-I', '-B', str(RELEASE / 'backend/pam/config/trial_backup_bridge.py'),
        '--mode', mode, '--worker', '--operation', str(operation), '--supervisor-pid', str(parent_pid)]


def launch_command(mode, operation, parent_pid):
    env = dict(bus_env(), PAM_TEST_CGROUP_VIEW_PID=str(parent_pid))
    # tmux's historical app environment is never forwarded to systemd-run.
    command = 'umask 077; exec ' + shlex.join(['/usr/bin/env', '-i', *(k + '=' + v for k, v in env.items()),
        *child_argv(mode, operation, parent_pid)])
    return command + ' > ' + shlex.quote(str(output_root(operation) / 'stdout.log')) + ' 2> ' + shlex.quote(str(output_root(operation) / 'stderr.log'))


def worker_argv(mode):
    require(mode in UNITS, 'FIXED_BACKUP_MODE')
    argv = [str(PYTHON), '-B', str(RELEASE / 'backend/manage.py'), 'trial_backup_check',
        '--trial-profile', str(ROOT / 'config/trial-profile.json')]
    if mode == 'weekly':
        argv += ['--verify-existing', '--identity-path', str(ROOT / 'data/trial-exercise/keys/wu042-test-identity.txt')]
    return argv


def application_env():
    env = bus_env()
    found = {}
    for line in _private_bytes(ROOT / 'config/web.env').decode().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, sep, value = line.partition('=')
        if sep and (key in APP_ENV or key == 'PAM_DATABASE_BACKEND'):
            words = shlex.split(value)
            require(key not in found and len(words) == 1, 'FIXED_APPLICATION_ENV')
            found[key] = words[0]
    expected = dict(DJANGO_SETTINGS_MODULE='pam.config.production', PAM_ENVIRONMENT='isolated_linux_test',
        PAM_TRANSPORT_MODE='https', PAM_RELEASE_ROOT=str(RELEASE), PAM_DATA_ROOT=str(ROOT / 'data'),
        PAM_CONFIG_ROOT=str(ROOT / 'config'), PAM_DB_PATH=str(ROOT / 'data/sqlite/pam-test.sqlite3'),
        PAM_TEST_ORIGIN='https://110.42.240.113')
    selector = found.pop('PAM_DATABASE_BACKEND', None)
    require(set(found) == set(APP_ENV) and all(found[k] == v for k, v in expected.items())
        and len(found['PAM_SECRET_KEY']) >= 50, 'FIXED_APPLICATION_ENV')
    from pam.config.postgresql_production import MARKER_NAME

    try:
        (ROOT / 'config' / MARKER_NAME).lstat()
    except FileNotFoundError:
        marker_present = False
    else:
        marker_present = True
    require(selector in (None, 'sqlite', 'postgresql') and marker_present == (selector == 'postgresql'),
        'FIXED_APPLICATION_ENV')
    if marker_present:
        env.update(PAM_DATABASE_BACKEND='postgresql', PAM_PG_LOCAL_SOCKET='1')
    env.update(found)  # secret stays in worker memory/environment, never argv/logs
    return env


def control(argv, *, allowed=(0,)):
    result = subprocess.run([str(a) for a in argv], env=bus_env(), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=10)
    require(result.returncode in allowed and len(result.stdout) < 65536 and len(result.stderr) < 65536, 'BACKUP_CONTROL_FAILED')
    return result.stdout


def show(unit):
    require(unit in (*UNITS.values(), *PAUSED, 'pam-trial.slice','pam-intraday-reference.service','pam-intraday-reference.timer') or re.fullmatch(r'pam-trial-backup-worker-[0-9a-f]{32}\.scope', unit), 'FIXED_UNIT')
    raw = control(['/usr/bin/systemctl', '--user', 'show', unit,
        '--property=LoadState,ActiveState,MainPID,ControlGroup,Slice,DropInPaths,BindsTo,After,RuntimeMaxUSec,InvocationID,ExecMainStatus'], allowed=(0, 4))
    return dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)


def group():
    groups = [line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::')]
    require(len(groups) == 1 and groups[0].startswith('/') and '..' not in groups[0].split('/'), 'UNIFIED_CGROUP')
    return groups[0]


def kernel(path, memory, cpu, tasks=None):
    require(path.startswith('/') and '..' not in path.split('/'), 'FIXED_CGROUP')
    root = Path('/sys/fs/cgroup') / path.lstrip('/')
    quota, period = map(int, (root / 'cpu.max').read_text().split())
    require(int((root / 'memory.max').read_text()) == memory * 1024**2
        and quota * 100 == cpu * period and period > 0, 'BACKUP_KERNEL_BUDGET')
    if tasks is not None:
        require((root / 'pids.max').read_text().strip() == str(tasks), 'BACKUP_KERNEL_TASKS')


def inactive():
    require(all(show(unit).get('ActiveState') == 'inactive' for unit in PAUSED), 'BACKUP_BORROWERS_NOT_PAUSED')
    from pam.jobs.calendar_collection_policy import enabled
    if enabled():
        require(show('pam-intraday-reference.timer').get('ActiveState')=='inactive','BACKUP_REFERENCE_TIMER_NOT_PAUSED')
        require(show('pam-intraday-reference.service').get('ActiveState')in('inactive','failed'),
            'BACKUP_REFERENCE_NOT_DRAINED')


def reference_drain(profile,end):
    """Deny new reference starts first, then let the current bounded one finish."""
    from pam.jobs.calendar_collection_policy import enabled
    if not enabled():return
    deadline=time.monotonic()+180
    while show('pam-intraday-reference.service').get('ActiveState')not in('inactive','failed'):
        alive(profile,end)
        require(time.monotonic()<deadline,'BACKUP_REFERENCE_DRAIN_TIMEOUT')
        time.sleep(.5)


def profile_and_end():
    # Reconstruct only the sealed backend selectors after env -i. Scope
    # readers run before Django and must use the same route-less transport.
    env = application_env()
    for key in ('PAM_DATABASE_BACKEND', 'PAM_PG_LOCAL_SOCKET'):
        if key in env:
            os.environ[key] = env[key]
        else:
            os.environ.pop(key, None)
    profile = load_trial_profile(ROOT / 'config', ROOT)
    require(profile.schema_version == 2 and profile.release_root == RELEASE, 'V2_BACKUP_ONLY')
    assert_trial_operation_allowed(profile, operation='backup')
    record = strict_json(_private_bytes(ROOT / 'config/test-lifetime.json'))
    return profile, datetime.fromisoformat(record['expires_at'])


def alive(profile, end):
    from hashlib import sha256
    marker = ROOT / 'config/STOP_REQUESTED'
    require(not marker.exists() and not marker.is_symlink() and datetime.now(timezone.utc) < end
        and sha256(_private_bytes(ROOT / 'config/trial-profile.json')).hexdigest() == profile.profile_sha256,
        'BACKUP_STOP_EXPIRY_OR_PROFILE_DRIFT')


def worker_isolation(mode, operation, parent_pid):
    require(sys.platform == 'linux' and os.getuid() == os.geteuid() == 1006, 'BACKUP_NATIVE_UID')
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    require(libc.prctl(38, 1, 0, 0, 0) == 0, 'BACKUP_NNP_SET_FAILED')
    status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    require(status['NoNewPrivs'].strip() == '1' and int(status['CapEff'].strip(), 16) == 0
        and [int(v) for v in status['Uid'].split()] == [1006] * 4
        and Path('/proc/self/ns/net').stat().st_ino == NETNS, 'BACKUP_WORKER_ISOLATION')
    for line in Path('/proc/net/route').read_text().splitlines()[1:]:
        fields = line.split()
        require(not (fields[1] == '00000000' and int(fields[3], 16) & 1), 'BACKUP_EXTERNAL_ROUTE')
    for line in Path('/proc/net/ipv6_route').read_text().splitlines():
        fields = line.split()
        require(not (fields[0] == '0' * 32 and fields[1] == '00' and fields[-1] != 'lo' and int(fields[8], 16) & 1), 'BACKUP_EXTERNAL_ROUTE')
    parent = show(UNITS[mode])
    require(parent_pid > 0 and os.environ.get('PAM_TEST_CGROUP_VIEW_PID') == str(parent_pid)
        and parent.get('MainPID') == str(parent_pid) and parent.get('ActiveState') == 'active'
        and Path('/proc', str(parent_pid)).stat().st_uid == 1006, 'BACKUP_LIVE_PARENT')
    # Reuse the already reviewed cgroup mount-view bridge; never execute its CLI.
    spec = importlib.util.spec_from_file_location('_pam_backup_kernel_observer', RELEASE / 'ops/server/test_release.py')
    policy = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = policy
    spec.loader.exec_module(policy)
    actual_group, limits = policy._observe_cgroup_limits()
    budget = process_limits('backup_worker')
    require(actual_group == group() and actual_group.endswith('/pam-trial.slice/' + scope_name(operation))
        and limits == dict(memory_max_bytes=budget['memory_mib'] * 1024**2,
            cpu_quota_percent=budget['cpu_percent'], tasks_max=budget['tasks_max']), 'BACKUP_WORKER_KERNEL')
    return dict(uid=1006, cap_eff=0, no_new_privs=1, external_route=False, netns=NETNS,
        control_group=actual_group, limits=limits, supervisor_pid=parent_pid, pid=os.getpid())


def worker(mode, operation, parent_pid):
    proof = worker_isolation(mode, operation, parent_pid)
    profile, end = profile_and_end()
    inactive()
    out = output_root(operation)
    atomic_private_json(out / 'worker-kernel.json', proof)
    code = 1
    failure = None
    started = time.monotonic()
    phase = 'PREPARE_APPLICATION'
    category = None
    try:
        env = application_env()
        alive(profile, end)
        phase = 'RUN_APPLICATION'
        application = subprocess.run(worker_argv(mode), env=env, cwd=RELEASE / 'backend',
            stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUTS[mode].application)
        code = application.returncode
        phase = 'SAVE_APPLICATION_LOGS'
        # The durable compact report is capped at 4MiB. The management command
        # emits default JSON spaces; 8MiB plus its newline covers that wire form.
        require(len(application.stdout)<=8*1024**2+1 and len(application.stderr)<=65536, 'BACKUP_APPLICATION_OUTPUT_BOUND')
        # Private bounded diagnostics survive even when the parent later fails.
        with (out / 'application-stdout.log').open('xb') as stream:stream.write(application.stdout)
        with (out / 'application-stderr.log').open('xb') as stream:stream.write(application.stderr)
        if code == 1:
            from pam.config.trial_backup_outcome import application_failure
            failure = application_failure(application.stderr, profile, operation=operation,
                finished=datetime.now(timezone.utc))
        phase = 'RECHECK_AUTHORITY'
        alive(profile, end)
        phase = 'RUN_APPLICATION' if code else 'COMPLETE'
        if code:
            category = failure['category'] if failure else 'BACKUP_APPLICATION_FAILED'
    except BaseException as exc:
        code = 1
        failure = None  # a later authority/isolation error revokes any safe refusal
        if isinstance(exc, subprocess.TimeoutExpired) and phase == 'RUN_APPLICATION':
            category = 'BACKUP_APPLICATION_TIMEOUT'
        elif isinstance(exc, BridgeRejected):
            category = str(exc)  # BridgeRejected is reserved for fixed guard codes.
        else:
            category = 'BACKUP_WORKER_ERROR'
        raise
    finally:
        atomic_private_json(out / 'result.json', dict(kind='PAMTrialBackupBridgeResultV2', operation_id=str(operation),
            mode=mode, supervisor_pid=parent_pid, profile_sha256=profile.profile_sha256,
            rc_manifest_sha256=profile.rc_manifest_sha256, exit_code=code, failure=failure,
            finished_at=datetime.now(timezone.utc).isoformat(), diagnostic=dict(phase=phase,
                category=category, elapsed_ms=int((time.monotonic() - started) * 1000))))
    return 0 if code == 0 else 1


def cleanup(operation, window):
    name = scope_name(operation)
    control(['/usr/bin/systemctl', '--user', '--no-block', 'stop', name], allowed=(0, 5))
    deadline = time.monotonic() + 20
    processes = Path('/sys/fs/cgroup') / (group().rsplit('/', 1)[0] + '/' + name).lstrip('/') / 'cgroup.procs'
    while time.monotonic() < deadline:
        state = show(name)
        if state.get('LoadState') == 'not-found' or state.get('ActiveState') in ('inactive', 'failed'):
            if not processes.exists() or not processes.read_text().strip():
                break
        time.sleep(.2)
    else:
        raise ValueError('BACKUP_CHILD_NOT_DRAINED')
    matches = [line.split(' ', 1)[0] for line in control(['/usr/bin/tmux', '-S', TMUX, 'list-windows', '-a',
        '-F', '#{window_id} #{window_name}']).splitlines() if line.partition(' ')[2] == name.removesuffix('.scope')]
    require(len(matches) <= 1 and (not matches or matches == [window]), 'BACKUP_OWN_WINDOW_IDENTITY')
    if matches:
        control(['/usr/bin/tmux', '-S', TMUX, 'kill-window', '-t', window])


def log_supervisor(status, mode, operation, **fields):
    try:
        print(json.dumps(dict(status=status, mode=mode, operation_id=str(operation),
            at=datetime.now(timezone.utc).isoformat(), **fields), separators=(',', ':')), flush=True)
    except (OSError, ValueError):
        # Systemd already owns the service outcome if the summary stream fails.
        pass


def supervisor(mode, *, invocation=None):
    require(sys.platform == 'linux' and os.getuid() == os.geteuid() == 1006, 'BACKUP_NATIVE_UID')
    profile, end = profile_and_end()
    # Drain time comes out of the original parent allowance, never extends it.
    parent_deadline = time.monotonic() + TIMEOUTS[mode].supervisor
    parent = show(UNITS[mode])
    require(parent.get('ActiveState') == 'active' and parent.get('MainPID') == str(os.getpid())
        and parent.get('ControlGroup') == group() and parent.get('Slice') == 'pam-trial.slice'
        and parent.get('DropInPaths') == '' and Path('/proc/self/ns/net').stat().st_ino != NETNS, 'BACKUP_PARENT_BINDING')
    parent_budget = process_limits('backup_supervisor', profile)
    slice_budget = business_limits(profile)
    kernel(group(), parent_budget['memory_mib'], parent_budget['cpu_percent'], parent_budget['tasks_max'])
    kernel(group().rsplit('/', 1)[0], slice_budget['memory_mib'], slice_budget['cpu_percent'])
    reference_drain(profile,end)
    inactive()
    info = TMUX.lstat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid == 1006 and not TMUX.is_symlink(), 'BACKUP_FIXED_TMUX_SOCKET')
    server = control(['/usr/bin/tmux', '-S', TMUX, 'display-message', '-p', '#{pid}']).strip()
    require(server.isdigit() and Path('/proc', server).stat().st_uid == 1006
        and Path('/proc', server, 'ns/net').stat().st_ino == NETNS, 'BACKUP_EXISTING_TMUX_NAMESPACE')
    operation = uuid4()
    out = output_root(operation)
    require(not any(p.is_symlink() for p in (out, *out.parents)), 'BACKUP_REPORT_LINK')
    out.mkdir(mode=0o700)
    atomic_private_json(out / 'parent-kernel.json', dict(operation_id=str(operation), supervisor_pid=os.getpid(),
        tmux_pid=int(server), netns=NETNS, control_group=group(),
        parent_memory_mib=parent_budget['memory_mib'], parent_cpu_percent=parent_budget['cpu_percent']))
    window = None
    code = 1
    worker_result = None
    started = datetime.now(timezone.utc)
    started_clock = time.monotonic()
    log_supervisor('BACKUP_RUN_STARTED', mode, operation)
    def interrupted(_number, _frame):
        raise ValueError('BACKUP_PARENT_INTERRUPTED')
    previous = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        name = scope_name(operation)
        require(show(name).get('LoadState') == 'not-found', 'BACKUP_SCOPE_EXISTS')
        window = control(['/usr/bin/tmux', '-S', TMUX, 'new-window', '-d', '-P', '-F', '#{window_id}',
            '-n', name.removesuffix('.scope'), launch_command(mode, operation, os.getpid())]).strip()
        require(re.fullmatch('@[0-9]+', window), 'BACKUP_WINDOW_ID')
        deadline = parent_deadline
        while time.monotonic() < deadline:
            alive(profile, end)
            inactive()
            child = show(name)
            if child.get('ActiveState') == 'active':
                require(UNITS[mode] in child.get('BindsTo', '').split() and UNITS[mode] in child.get('After', '').split()
                    and child.get('Slice') == 'pam-trial.slice', 'BACKUP_CHILD_PARENT_BINDING')
                worker_budget = process_limits('backup_worker', profile)
                kernel(child['ControlGroup'], worker_budget['memory_mib'], worker_budget['cpu_percent'], worker_budget['tasks_max'])
            if (out / 'result.json').exists():
                result = strict_json(_private_bytes(out / 'result.json'))
                require(result['operation_id'] == str(operation) and result['mode'] == mode and result['supervisor_pid'] == os.getpid()
                    and result['profile_sha256'] == profile.profile_sha256 and result['rc_manifest_sha256'] == profile.rc_manifest_sha256
                    and type(result['exit_code']) is int, 'BACKUP_CHILD_RESULT_BINDING')
                _private_bytes(out / 'worker-kernel.json')
                code = 0 if result['exit_code'] == 0 else 1
                worker_result = result
                break
            time.sleep(1)
    finally:
        for sig in previous:
            signal.signal(sig, signal.SIG_IGN)
        cleanup(operation, window)
        atomic_private_json(out / 'supervisor-result.json', dict(operation_id=str(operation), exit_code=code,
            own_scope_drained=True, own_window_removed=True, finished_at=datetime.now(timezone.utc).isoformat()))
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    if code == 1 and worker_result is not None and worker_result['exit_code'] == 1 and invocation is not None:
        # A nonzero worker result is still a failed backup. Only a fixed
        # refusal, from this operation, after actual cleanup/safety proof can
        # avoid OnFailure's global stop. Every unknown error remains fatal.
        from pam.config.trial_backup_outcome import (classify_refusal, assert_resume_safe,
            terminal_path, REFUSED_EXIT)
        finished = datetime.now(timezone.utc)
        category = classify_refusal(worker_result.get('failure'), profile,
            operation=operation, started=started, finished=finished)
        if category is not None:
            require(parent.get('InvocationID') == invocation, 'BACKUP_INVOCATION_BINDING')
            alive(profile,end)
            inactive()
            assert_resume_safe(profile)
            receipt = terminal_path(profile,invocation)
            require(not receipt.exists(), 'BACKUP_TERMINAL_EXISTS')
            atomic_private_json(receipt, dict(kind='PAMTrialBackupTerminalV1', operation_id=str(operation),
                invocation_id=invocation, mode=mode, supervisor_pid=os.getpid(),
                scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
                profile_sha256=profile.profile_sha256, completed_at=datetime.now(timezone.utc).isoformat(),
                outcome='REFUSED_SAFE', worker_exit_code=1, supervisor_exit_code=REFUSED_EXIT,
                failure_category=category, own_scope_drained=True, own_window_removed=True))
            log_supervisor('BACKUP_RUN_FINISHED', mode, operation, outcome='REFUSED_SAFE', exit_code=REFUSED_EXIT,
                category=category, elapsed_ms=int((time.monotonic() - started_clock) * 1000))
            return REFUSED_EXIT
    outcome = 'SUCCEEDED' if code == 0 else 'FAILED'
    log_supervisor('BACKUP_RUN_FINISHED', mode, operation, outcome=outcome, exit_code=code,
        worker_result_received=worker_result is not None, elapsed_ms=int((time.monotonic() - started_clock) * 1000))
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', required=True, choices=tuple(UNITS))
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--operation', type=UUID)
    parser.add_argument('--supervisor-pid', type=int)
    args = parser.parse_args()
    invocation = os.environ.get('INVOCATION_ID') if not args.worker else None
    bridge_pid = os.environ.get('PAM_TEST_CGROUP_VIEW_PID') if args.worker else None
    os.environ.clear()
    os.environ.update(bus_env())
    if bridge_pid is not None:
        os.environ['PAM_TEST_CGROUP_VIEW_PID'] = bridge_pid
    try:
        require((args.operation is not None and args.supervisor_pid is not None) == args.worker, 'FIXED_BACKUP_ROLE')
        return worker(args.mode, args.operation, args.supervisor_pid) if args.worker else supervisor(args.mode, invocation=invocation)
    except Exception as exc:
        print(json.dumps(dict(status='BACKUP_BRIDGE_FAILED',
            category=str(exc) if isinstance(exc, BridgeRejected) else type(exc).__name__)), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
