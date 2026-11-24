"""Materialize and activate an exact PAM trial overlay release."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
from zoneinfo import ZoneInfo
from zipfile import ZipFile
from urllib.parse import urlsplit

import inventory as inv
import environment as ve
from model import pin_role
from inventory import (
    CONFIG, DISPLAY, MAINTENANCE, MARKERS, RELEASES, ROOT, SIMPLE, UNITS, check_binding, ctl, digest, fingerprint, packed, properties,
    read, require, run, snapshot,
)

PYTHON = ROOT / 'runtime/venv/bin/python'
CADDY = ROOT / 'runtime/caddy-2.11.7/caddy'
SCHEDULER = 'pam-scheduler.service'
MONITOR = 'pam-trial-monitor.service'
WEB = 'pam-web.service'
BASE = RELEASES / 'wu042-v2-a22d7575a3908f5304e69377309f65a754018800/backend'
TMUX = '/home/pamtest/wu039-phase1-testdata-linux-20261026/tmp/wu039-p1.tmux'
STAGE = Path(__file__).absolute().parent
RESTARTABLE = (WEB, SCHEDULER, *DISPLAY, 'pam-caddy.service')
LOCK = CONFIG / 'ui-static-release.lock'
PROBE_SCRIPT = (
    "from pathlib import Path;import runpy,sys;"
    "p=Path(sys.argv.pop(1));sys.path.insert(0,str(p.parent));"
    "runpy.run_path(str(p),run_name='__main__')"
)




def public_origin():
    from inventory import public_origin as bound_origin
    return bound_origin()


def create(path, raw, mode=0o600):
    require(not any(p.is_symlink() for p in (path, *path.parents)), 'CREATE_SYMLINK')
    if path.exists():
        require(read(path) == raw and stat.S_IMODE(path.stat().st_mode) == mode, 'EXISTING_FILE_DRIFT')
        return
    with path.open('xb') as stream:
        os.fchmod(stream.fileno(), mode)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def replace_atomic(path, old, new, mode):
    require(read(path) == old, f'PREIMAGE_DRIFT_{path.name}')
    pending = path.with_name(f'.{path.name}.project-review-{os.getpid()}')
    create(pending, new, mode)
    try:
        require(read(path) == old, f'PREIMAGE_DRIFT_{path.name}')
        os.replace(pending, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if pending.exists():
            pending.unlink()


def payload(plan):
    path = STAGE / 'payload.zip'
    require(fingerprint(read(path, 96 * 1024**2)) == plan['payload']['bytes'], 'PAYLOAD_SEAL')
    with ZipFile(path) as archive:
        declarations = archive.infolist()
        require(len(declarations) == len(plan['payload']['members']) and
                set(archive.namelist()) == set(plan['payload']['members']), 'PAYLOAD_MEMBERS')
        for entry in declarations:
            require(not entry.is_dir() and entry.file_size <= 16 * 1024**2 and
                    stat.S_IFMT(entry.external_attr >> 16) != stat.S_IFLNK, 'PAYLOAD_MEMBER_LIMIT')
            pin = plan['payload']['members'][entry.filename]
            require(entry.file_size == pin['size'], 'PAYLOAD_SIZE')
        return {name: read_payload(archive, name, pin) for name, pin in plan['payload']['members'].items()}


def read_payload(archive, name, pin):
    raw = archive.read(name)
    require(fingerprint(raw) == pin, 'PAYLOAD_FILE_SEAL')
    return raw


def path_for(name):
    return CONFIG / name if name == 'Caddyfile' else UNITS / name


def file_mode(plan, name):
    return (plan['before']['caddy'] if name == 'Caddyfile' else plan['before']['units'][name])['mode']


def save_configuration(plan, preimage, candidate, ui):
    for name, values in (('before', preimage), ('after', candidate)):
        directory = STAGE / name
        directory.mkdir(mode=0o700, exist_ok=True)
        for file, raw in values.items():
            create(directory / file, raw, mode=file_mode(plan, file))
    services = [str(STAGE / 'after' / name) for name in candidate if name != 'Caddyfile']
    if services:
        run(['/usr/bin/systemd-analyze', '--user', 'verify', *services], timeout=35)
    if 'Caddyfile' in candidate:
        config = str(STAGE / 'after/Caddyfile')
        adapted = run([str(CADDY), 'adapt', '--config', config, '--adapter', 'caddyfile'])
        require(isinstance(json.loads(adapted), dict) and ui['root'].encode() in adapted and
                plan['before']['ui']['root'].encode() not in adapted, 'CADDY_ADAPTED_ROOT')
        run([str(CADDY), 'validate', '--config', config, '--adapter', 'caddyfile'], timeout=20)
    return {name: dict(before=digest(preimage[name]), after=digest(raw)) for name, raw in candidate.items()}


def state_reader(role):
    sys.path.insert(0, str(BASE))
    for name in ('config', 'core'):
        package = __import__('pam.' + name, fromlist=['package'])
        package.__path__.insert(0, f"{role['root']}/{name}")
    os.environ.update(PAM_DATABASE_BACKEND='postgresql', PAM_PG_LOCAL_SOCKET='1')
    from pam.config.postgresql_production import read_production_postgresql

    def state(*, after_generation=None):
        with read_production_postgresql(CONFIG, timeout_seconds=4, local_socket=True) as db:
            require(db.execute('SHOW transaction_read_only').fetchone() == ('on',), 'STATE_CONNECTION_READONLY')
            leases = db.execute('SELECT generation,expires_at>now() FROM jobs_schedulerlease').fetchall()
            require(len(leases) == 1, 'LEASE_COUNT')
            generation, current = leases[0]
            active = {table: db.execute(f"SELECT count(*) FROM {table} WHERE status='RUNNING'").fetchone()[0]
                      for table in ('jobs_jobrun', 'jobs_jobattempt')}
            maintenance = db.execute('SELECT count(*) FROM backup_backuplease WHERE active').fetchone()[0]
            recorded_new_jobs = False
            if after_generation is not None:
                recorded_new_jobs = any(db.execute(
                    f'SELECT 1 FROM {table} WHERE fencing_generation > %s LIMIT 1', (after_generation,)).fetchone()
                    for table in ('jobs_jobrun', 'jobs_jobattempt'))
        return dict(generation=generation, current=bool(current), running=sum(active.values()),
                    active=active, maintenance=maintenance, recorded_new_jobs=recorded_new_jobs)

    return state


def safety():
    require(os.getuid() == 1006, 'TRIAL_USER')
    require(all(not p.exists() and not p.is_symlink() for p in (CONFIG/m for m in MARKERS)),
            'PROTECTION_ACTIVE')
    times = json.loads(read(CONFIG / 'test-lifetime.json'))
    now = datetime.now(timezone.utc)
    require(datetime.fromisoformat(times['starts_at']) <= now < datetime.fromisoformat(times['expires_at']),
            'OUTSIDE_TRIAL_WINDOW')


def inactive(unit):
    value = properties(unit, 'ActiveState', 'MainPID', 'ControlPID')
    return value['ActiveState'] in ('failed', 'inactive') and value['MainPID'] == value['ControlPID'] == '0'


def scheduler_slot(now):
    return now.minute % 15 in (4, 9) and 5 <= now.second <= 35


def safe_slot(state, *, scheduler_change=False, drained=False):
    safety()
    zone = ZoneInfo('Asia/Shanghai')
    if scheduler_change:
        require(scheduler_slot(datetime.now(zone)), 'BETWEEN_SLOTS')
    require(all(inactive(u) for u in (*MAINTENANCE, 'pam-intraday-reference.service', MONITOR)), 'SYSTEMD_ACTIVITY')
    pending = ctl('list-jobs', '--no-legend', '--plain')
    require(not pending, 'SYSTEMD_ACTIVITY')
    workers = ctl('list-units', '--type=service,scope', '--state=running,activating', '--no-legend', '--plain',
                  'pam-collection-*', 'pam-trial-backup-worker-*', 'pam-*controller*', 'pam-*cutover*')
    require(not workers, 'WORKER_ACTIVITY')
    group = ctl('show', 'pam-trial.slice', '-p', 'ControlGroup', '--value')
    require(group.startswith('/') and group.endswith('/pam-trial.slice') and '..' not in group.split('/'),
            'CGROUP_SCOPE')
    for scope in (Path('/sys/fs/cgroup') / group.lstrip('/')).glob('pam-trial-backup-worker-*.scope'):
        require('populated 0' in (scope / 'cgroup.events').read_text().splitlines(), 'WORKER_ACTIVITY')
    char = run(['/usr/bin/tmux', '-S', TMUX, 'list-windows', '-a', '-F', '#{window_name}']).decode()
    require(not any(re.fullmatch(r'pam-trial-backup-worker-[a-f0-9]{32}', n) for n in char.splitlines()),
            'WORKER_ACTIVITY')
    result = state()
    require(result['running'] == result['maintenance'] == 0 and result['current'] != drained, 'LEASE_BUSY')
    now = datetime.now(zone)
    timer = ctl('show', 'pam-trial-backup-check.timer', '-p', 'NextElapseUSecRealtime', '--value')
    due = datetime.strptime(timer, '%a %Y-%m-%d %H:%M:%S CST').replace(tzinfo=now.tzinfo)
    require((due - now).total_seconds() > 600, 'BACKUP_SLOT_NEAR')
    if scheduler_change:
        require(scheduler_slot(now), 'BETWEEN_SLOTS')
    return result


def wait_slot(state, scheduler_change, *, drained=False, deadline=None):
    if deadline is None:
        deadline = time.monotonic() + 620
    retryable = {'BETWEEN_SLOTS', 'SYSTEMD_ACTIVITY', 'WORKER_ACTIVITY', 'LEASE_BUSY'}
    while True:
        try:
            return safe_slot(state, scheduler_change=scheduler_change, drained=drained)
        except ValueError as error:
            if str(error) not in retryable or time.monotonic() >= deadline:
                raise
            time.sleep(1)


def runtime_pins(observed, expected):
    for key, pin in expected.items():
        current = observed[key]
        require((pin['root'], pin['sha256']) == (current['root'], current['sha256']), f'ROLE_DRIFT_{key}')


def config_pins(plan, observed, expected=None):
    expected = expected or {}
    for name, pin in plan['before']['units'].items():
        live = observed['units'][name]
        require(live['sha256'] == expected.get(name, pin['sha256']) and live['mode'] == pin['mode'] and
                live['dropins'] == pin['dropins'] and live['status']['NeedDaemonReload'] == 'no' and
                live['status']['UnitFileState'] == pin['enabled'],
                f'CONFIG_DRIFT_{name}')
    require(observed['caddy']['sha256'] == expected.get('Caddyfile', plan['before']['caddy']['sha256']) and
            observed['caddy']['mode'] == plan['before']['caddy']['mode'], 'CADDY_CONFIG_DRIFT')
    require(observed['profiles'] == plan['before']['profiles'], 'TRIAL_PROFILE_DRIFT')


def http(ui):
    base = public_origin()
    curl = ['/usr/bin/curl', '--silent', '--show-error', '--max-time', '5',
            '--resolve', urlsplit(base).hostname + ':443:127.0.0.1']
    deadline = time.monotonic() + 28
    while time.monotonic() < deadline:
        safety()
        try:
            health = run([*curl, '--fail', base + '/alive/']).strip()
        except ValueError:
            health = b''
        if health == b'{"status":"alive"}':
            break
        time.sleep(1)
    else:
        raise ValueError('HTTPS_HEALTH')
    status = run([*curl, '-o', '/dev/null', '-w', '%{http_code}', base + '/api/v1/system/health/'])
    require(status == b'403', 'ANONYMOUS_API_SCOPE')
    for name, want in ui['members'].items():
        path = '/equity' if name == 'index.html' else '/' + name
        require(fingerprint(run([*curl, '--fail', base + path])) == want, 'HTTPS_STATIC_SEAL')
    return 'alive'


def load_staged(plan, plan_hash, staged_sha):
    raw = read(STAGE / 'staged.json')
    require(digest(raw) == staged_sha, 'STAGED_RECEIPT_SEAL')
    staged = json.loads(raw)
    require(staged['release'] == plan['release'] and staged['plan_sha256'] == plan_hash and
            staged['source'] == plan['source'] and set(staged['roles']) == set(plan['patches']), 'STAGED_IDENTITY')
    for pin in staged['roles'].values():
        check_binding(pin)
    for name, pin in staged['ui']['members'].items():
        require(fingerprint(read(Path(staged['ui']['root']) / name)) == pin, 'STAGED_UI_SEAL')
    ui_root = Path(staged['ui']['root'])
    require({p.relative_to(ui_root).as_posix() for p in ui_root.rglob('*') if not p.is_dir()} ==
            set(staged['ui']['members']), 'STAGED_UI_UNEXPECTED_MEMBER')
    for name, change in staged['configuration'].items():
        require(name in SIMPLE or name in MAINTENANCE or name == 'Caddyfile', 'CONFIG_SCOPE')
        for side in ('before', 'after'):
            require(digest(read(STAGE / side / name)) == change[side], 'STAGED_CONFIG_SEAL')
    return staged


def install_configuration(plan, staged, forward):
    old_side, new_side = ('before', 'after') if forward else ('after', 'before')
    for name, pin in staged['configuration'].items():
        current = read(path_for(name))
        require(digest(current) in (pin[old_side], pin[new_side]), f'CONFIG_UNKNOWN_{name}')
        if digest(current) != pin[new_side]:
            replace_atomic(path_for(name), current, read(STAGE / new_side / name), file_mode(plan, name))
    if any(name != 'Caddyfile' for name in staged['configuration']):
        ctl('daemon-reload')


def start_scheduler():
    ctl('start', SCHEDULER, *DISPLAY, timeout=50)


def wait_lease(state, threshold):
    deadline = time.monotonic() + 42
    while time.monotonic() < deadline:
        safety()
        observed = state()
        if observed['current'] and observed['generation'] > threshold:
            return observed
        time.sleep(1)
    raise ValueError('LEASE_NOT_CURRENT')


def wait_drained(state):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        safety()
        observed = state()
        if not observed['current'] and observed['running'] == observed['maintenance'] == 0:
            return
        time.sleep(1)
    raise ValueError('LEASE_NOT_DRAINED')


def switch_services(staged):
    for service in (WEB, 'pam-caddy.service'):
        key = 'Caddyfile' if service == 'pam-caddy.service' else service
        if key not in staged['configuration']:
            continue
        ctl('restart', service, timeout=45)
    if WEB not in staged['configuration'] and any(name in staged['configuration'] for name in DISPLAY):
        ctl('restart', *DISPLAY, timeout=45)


def verify_current(plan, staged, state, *, new):
    safety()
    observed = snapshot()
    expected = {name: pin['after'] for name, pin in staged['configuration'].items()} if new else {}
    config_pins(plan, observed, expected)
    runtime_pins(observed['roles'], {**plan['before']['roles'], **(staged['roles'] if new else {})})
    expected_ui = staged['ui'] if new else plan['before']['ui']
    require(observed['ui'] == expected_ui, 'CURRENT_STATIC_SEAL')
    unit_proof(plan, staged, new=new)
    https = http(expected_ui)
    actual = state()
    require(actual['current'] and not actual['maintenance'], 'VERIFIED_LEASE_STATE')
    return dict(lease_generation=actual['generation'], https=https,
                roles=staged['roles'] if new else {role: plan['before']['roles'][role] for role in staged['roles']},
                ui=expected_ui, caddy_sha256=observed['caddy']['sha256'],
                next_backup=observed['units']['pam-trial-backup-check.timer']['status']['NextElapseUSecRealtime'])


def rollback(plan, staged, state, scheduler_change, stopped, started, previous_generation=None):
    safety()
    if scheduler_change and started and properties(SCHEDULER, 'ActiveState')['ActiveState'] == 'active':
        latest = wait_slot(state, scheduler_change=True)
        require(not state(after_generation=previous_generation)['recorded_new_jobs'], 'CANDIDATE_JOB_RECORDED')
        ctl('stop', SCHEDULER, timeout=45)
        wait_drained(state)
        require(not state(after_generation=previous_generation)['recorded_new_jobs'], 'CANDIDATE_JOB_RECORDED')
    elif stopped:
        wait_drained(state)
        latest = state(after_generation=previous_generation)
        require(not latest['recorded_new_jobs'], 'CANDIDATE_JOB_RECORDED')
    else:
        latest = safe_slot(state)
    ve.check_parents(plan.get('runtime_parents', []))
    install_configuration(plan, staged, forward=False)
    switch_services(staged)
    if scheduler_change:
        start_scheduler()
        wait_lease(state, latest['generation'])
    return verify_current(plan, staged, state, new=False)


def apply(plan, staged, state):
    validate_prior(plan)
    unit_proof(plan, staged, new=False)
    scheduler_change = SCHEDULER in staged['configuration']
    deadline = time.monotonic() + 620
    prior = wait_slot(state, scheduler_change, deadline=deadline)
    # The scheduler window can take minutes. Check the complete parent after waiting.
    validate_prior(plan)
    ve.check_parents(plan.get('runtime_parents', []))
    if plan.get('venv'):
        actual = ve.runtime_signature(ve.witness(Path(plan['venv']['root'])))
        require(actual == staged['environment']['signature'], 'ACTIVATION_ENVIRONMENT_DRIFT')
    stopped = started = changed = False
    try:
        if scheduler_change:
            confirmed = wait_slot(state, scheduler_change=True, deadline=deadline)
            require(confirmed['generation'] == prior['generation'], 'LEASE_GENERATION_CHANGED')
            marker = STAGE / ('attempt-generation-' + str(prior['generation']) + '.json')
            create(marker, packed(dict(generation=prior['generation'])))
            stopped = True
            ctl('stop', SCHEDULER, timeout=45)
            wait_drained(state)
        safe_slot(state, drained=stopped)
        changed = True
        install_configuration(plan, staged, forward=True)
        switch_services(staged)
        if scheduler_change:
            http(staged['ui'])
            # The guarded leases and drop-ins stay managed by existing units.
            started = True
            start_scheduler()
            wait_lease(state, prior['generation'])
        result = verify_current(plan, staged, state, new=True)
        result['previous_lease_generation'] = prior['generation']
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        if changed:
            result = rollback(plan, staged, state, scheduler_change, stopped, started, prior['generation'])
            create(STAGE / 'rollback.json', packed(dict(phase='rollback', release=plan['release'], **result)))
        elif stopped:
            wait_slot(state, scheduler_change=False, drained=True, deadline=time.monotonic() + 120)
            start_scheduler()
            wait_lease(state, prior['generation'])
            result = verify_current(plan, staged, state, new=False)
            create(STAGE / 'rollback.json', packed(dict(phase='rollback', release=plan['release'], **result)))
        raise
    return result


def validate_prior(plan):
    safety()
    observed = inv.snapshot()
    runtime_pins(observed['roles'], plan['before']['roles'])
    config_pins(plan, observed)
    require(observed['ui'] == plan['before']['ui'], 'UI_PREIMAGE')
    return observed


def unit_proof(plan, staged, *, new):
    roles = {**plan['before']['roles'], **(staged['roles'] if new else {})}
    for unit, role in inv.SIMPLE.items():
        entry = inv.ROLE_ENTRIES[role]
        props = inv.properties(unit, 'ExecStart', 'ActiveState', 'MainPID')
        require(inv.binding(props['ExecStart'], entry) == pin_role(roles[role]), 'START_BINDING_' + role)
        expected = plan['before']['roles'][role].get('venv', ve.OLD)
        if new and plan.get('venv') and role in plan['targets']:
            expected = plan['venv']['root']
        require(inv.python_root(props['ExecStart']) == expected, 'START_INTERPRETER_' + role)
        oneshot = unit in (MONITOR, 'pam-intraday-reference.service')
        status = props['ActiveState']
        if oneshot and status in ('inactive', 'failed'):
            continue
        pid = int(props['MainPID'])
        if oneshot and status == 'activating' and pid == 0:
            # The loaded entry is already pinned. safe_slot independently
            # requires this oneshot to finish before any activation.
            continue
        require(pid > 0 and (status == 'active' or oneshot and status == 'activating'),
                'PROCESS_STATUS_' + role)
        try:
            argv = Path('/proc', str(pid), 'cmdline').read_bytes().split(b'\0')
        except FileNotFoundError:
            if oneshot and inactive(unit):
                continue
            raise
        require((roles[role]['root'] + '/' + entry).encode() in argv and roles[role]['sha256'].encode() in argv,
                'PROCESS_BINDING_' + role)
        if plan.get('venv') and role in plan['targets']:
            venv_root = plan['venv']['root'] if new else plan['before']['roles'][role].get('venv', ve.OLD)
            require(argv[0] == (venv_root + '/bin/python').encode(), 'PROCESS_INTERPRETER_' + role)
    for unit in inv.MAINTENANCE:
        props = inv.properties(unit, 'ExecStart', 'ExecStopPost')
        for key, role in (('ExecStart', 'backup'), ('ExecStopPost', 'backup_finish')):
            require(inv.binding(props[key], inv.ROLE_ENTRIES[role]) == pin_role(roles[role]), 'MAINTENANCE_BINDING')
            expected = plan['before']['roles'][role].get('venv', ve.OLD)
            if new and plan.get('venv') and role in plan['targets']:
                expected = plan['venv']['root']
            require(inv.python_root(props[key]) == expected, 'MAINTENANCE_INTERPRETER')
    require(all(inv.ctl('is-active', u) == 'active' for u in (*inv.TIMERS, 'pam-postgresql.service',
                                                              'pam-caddy.service')), 'CORE_UNAVAILABLE')
