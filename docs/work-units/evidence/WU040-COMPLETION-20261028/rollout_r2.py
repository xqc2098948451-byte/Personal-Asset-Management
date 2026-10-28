"""Bounded WU040 operational rollout; no source, scheduler, migration or cleanup."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, importlib.util, json, os, re, subprocess, sys, time

ROOT = Path('/home/pamtest/pam-wu040')
RUN = ROOT / 'data/completion-20261028/rollout-r2'
NEW = ROOT / 'releases/74658829b71fdeed86e99e46828a04f54d59b29c'
OLD = ROOT / 'releases/f52c8b789f7026713a3a74a127835d07b1eb3cad'
UNITS = Path('/home/pamtest/.config/systemd/user')
CONFIG = ROOT / 'config'
PYTHON = ROOT / 'runtime/venv/bin/python'
CADDY = ROOT / 'runtime/caddy-2.11.7/caddy'
NAMES = ['pam-web.service', 'pam-caddy.service', 'pam-storage-guard.service', 'pam-test-expiry.service']
os.umask(0o077)
assert os.geteuid() == 1006 and ROOT.is_dir() and not ROOT.is_symlink()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private(path, body):
    assert not path.is_symlink()
    path.write_text(body)
    path.chmod(0o600)


def run(args, env=None, cwd=None):
    p = subprocess.run(list(map(str, args)), env=env, cwd=cwd, capture_output=True, text=True, timeout=90)
    if p.returncode:
        # Do not include environment values or arbitrary process output in errors.
        raise RuntimeError(f'Operator command failed: {args[0]} (exit {p.returncode})')
    return p.stdout.strip()


def environment(text, root):
    env = dict(os.environ)
    env.update(dict(line.split('=', 1) for line in text.splitlines() if line))
    env['PAM_RELEASE_ROOT'] = str(root)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    assert env['PAM_DB_PATH'] == str(ROOT / 'data/sqlite/pam-test.sqlite3')
    assert env['PAM_DATA_ROOT'] == str(ROOT / 'data')
    return env


def preflight(root, text):
    env = environment(text, root)
    run([PYTHON, '-m', 'pam.config.preflight', '--release-root', root,
         '--config-root', CONFIG, '--data-root', ROOT / 'data', '--test-root', ROOT],
        env=env, cwd=root / 'backend')
    run([PYTHON, '-m', 'pam.config.storage_guard', '--root', ROOT, '--check-only'],
        env=env, cwd=root / 'backend')


def operator():
    spec = importlib.util.spec_from_file_location('prior_readonly_operator', CONFIG / 'verify_live.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ready(module):
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        try:
            if module.Browser().request('GET', '/alive/')[0] == 200:
                return
        except (OSError, ConnectionError):
            pass
        time.sleep(0.25)
    raise RuntimeError('Trusted HTTPS readiness failed')


def evidence(name, body):
    private(RUN / name, json.dumps(dict(recorded_at=datetime.now(timezone.utc).isoformat(), **body), indent=2) + '\n')


action = sys.argv[1]
if action == 'prepare':
    backup = RUN / 'private-rollback'
    backup.mkdir(mode=0o700)
    (RUN / 'staged').mkdir(mode=0o700)
    for name in NAMES:
        private(backup / name, (UNITS / name).read_text())
    old_env = (CONFIG / 'web.env').read_text()
    assert dict(line.split('=', 1) for line in old_env.splitlines() if line)['PAM_RELEASE_ROOT'] == str(OLD)
    for name in ['web.env', 'Caddyfile', 'test-lifetime.json']:
        private(backup / name, (CONFIG / name).read_text())
    assert not (CONFIG / 'logrotate.conf').exists()
    replacement = re.sub(r'^PAM_RELEASE_ROOT=.*$', 'PAM_RELEASE_ROOT=' + str(NEW), old_env, flags=re.M)
    assert sum(a != b for a,b in zip(old_env.splitlines(), replacement.splitlines())) == 1
    private(RUN / 'staged/web.env', replacement)
    bindings = dict(RELEASE_ROOT=str(NEW), CONFIG_ROOT=str(CONFIG), DATA_ROOT=str(ROOT / 'data'),
        VENV_ROOT=str(ROOT / 'runtime/venv'), TEST_ROOT=str(ROOT), API_PORT='18000', CADDY_BIN=str(CADDY))
    for name in NAMES:
        text = (NEW / 'ops/server' / (name + '.in')).read_text()
        for key,value in bindings.items():
            text = text.replace('@' + key + '@', value)
        assert not re.search(r'@[A-Z_]+@', text)
        private(RUN / 'staged' / name, text)
    private(RUN / 'staged/logrotate.conf', (NEW / 'ops/server/logrotate.conf.in').read_text().replace('@DATA_ROOT@', str(ROOT / 'data')))
    preflight(NEW, replacement)
    run([CADDY, 'validate', '--config', CONFIG / 'Caddyfile', '--adapter', 'caddyfile'])
    run(['systemd-analyze', '--user', 'verify', *[RUN / 'staged' / n for n in NAMES]])
    run(['/usr/sbin/logrotate', '--debug', '--state', RUN / 'staged/logrotate.state', RUN / 'staged/logrotate.conf'])
    module = operator()
    baseline = module.state()
    assert baseline == json.loads((ROOT / 'data/evidence/persistence-before.json').read_text())
    evidence('rollout-prepared.json', dict(status='PREPARED_NOT_DEPLOYED', previous_backend=str(OLD), candidate_backend=str(NEW),
        unchanged_caddy_config_sha256=sha(CONFIG / 'Caddyfile'), unchanged_lifetime_sha256=sha(CONFIG / 'test-lifetime.json'),
        before_state=baseline, staged_unit_sha256={n:sha(RUN / 'staged' / n) for n in NAMES},
        actions_excluded=['migration','VACUUM','source','scheduler','GC','backup','restore','expiry_extension']))
else:
    assert action in ('switch', 'rollback', 'resume')
    prepared = json.loads((RUN / 'rollout-prepared.json').read_text())
    module = operator()
    assert module.state() == prepared['before_state']
    assert sha(CONFIG / 'test-lifetime.json') == prepared['unchanged_lifetime_sha256']
    assert sha(CONFIG / 'Caddyfile') == prepared['unchanged_caddy_config_sha256']
    source = RUN / ('private-rollback' if action == 'rollback' else 'staged')
    selected = OLD if action == 'rollback' else NEW
    run(['systemctl','--user','stop','pam-caddy.service','pam-web.service','pam-storage-guard.timer'])
    try:
        run(['systemctl','--user','stop','pam-storage-guard.service'])
        for name in NAMES:
            private(UNITS / name, (source / name).read_text())
        private(CONFIG / 'web.env', (source / 'web.env').read_text())
        # Retain private operational output/config across rollback; old units do not invoke it.
        if action != 'rollback':
            for name in ('web.log','caddy.log'):
                path = ROOT / 'data/logs' / name
                if not path.exists():
                    with path.open('x') as f:
                        os.fchmod(f.fileno(),0o600)
                assert not path.is_symlink() and path.stat().st_mode & 0o077 == 0
            private(CONFIG / 'logrotate.conf', (RUN / 'staged/logrotate.conf').read_text())
        preflight(selected, (CONFIG / 'web.env').read_text())
        run(['systemctl','--user','daemon-reload'])
        run(['systemctl','--user','start','pam-web.service','pam-caddy.service'])
        ready(module)
        run(['systemctl','--user','start','pam-storage-guard.timer'])
        run(['systemctl','--user','start','pam-storage-guard.service'])
        assert module.state() == prepared['before_state']
        assert sha(CONFIG / 'Caddyfile') == prepared['unchanged_caddy_config_sha256']
        assert sha(CONFIG / 'test-lifetime.json') == prepared['unchanged_lifetime_sha256']
        enabled = subprocess.run(['systemctl','--user','is-enabled','pam-web.service'],
                                 capture_output=True,text=True)
        assert enabled.stdout.strip() == 'disabled' and enabled.returncode == 1
    except Exception:
        # Fail closed, preserve the full rollback snapshot and durable data.
        subprocess.run(['systemctl','--user','stop','pam-caddy.service','pam-web.service'])
        raise
    evidence('rollout-' + action + '.json', dict(status='PASS', action=action, selected_backend=str(selected),
        stable_business_tables=len(prepared['before_state'])-2, all_stable_rows_schema_bodies_unchanged=True,
        lifetime_unchanged=True, caddy_static_root_and_acl_unchanged=True,
        web_pid=run(['systemctl','--user','show','pam-web.service','-p','MainPID','--value']),
        unit_sha256={n:sha(UNITS / n) for n in NAMES}, no_migration_or_gc_or_source_or_scheduler=True))
print(json.dumps(dict(status='PASS', action=action)), flush=True)
