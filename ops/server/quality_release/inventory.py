"""Read and verify the in-service role, systemd, Caddy, UI and protection preimages."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT = Path('/home/pamtest/pam-wu040')
CONFIG = ROOT / 'config'
RELEASES = ROOT / 'releases'
UNITS = ROOT.parent / '.config/systemd/user'
ROLE_ENTRIES = {
    'web': 'runtime.py', 'scheduler': 'runtime.py', 'display_snapshots': 'snapshot_runtime.py',
    'intraday_reference':'intraday_runtime.py', 'backup': 'backup_runtime.py', 'backup_dependency': 'runtime.py',
    'backup_finish': 'observer_runtime.py', 'monitor': 'observer_runtime.py',
}
DISPLAY = ('pam-display-account.service', 'pam-display-public.service', 'pam-display-system.service')
MAINTENANCE = ('pam-trial-backup-check.service', 'pam-trial-restore-check.service')
SIMPLE = {
    'pam-web.service': 'web', 'pam-scheduler.service': 'scheduler',
    'pam-trial-monitor.service': 'monitor', 'pam-intraday-reference.service':'intraday_reference', **{x: 'display_snapshots' for x in DISPLAY},
}
TIMERS = (
    'pam-test-expiry.timer', 'pam-trial-monitor.timer', 'pam-storage-guard.timer',
    'pam-trial-backup-check.timer', 'pam-intraday-reference.timer',
)
EXTRA = ('pam-storage-guard.service', 'pam-test-expiry.service',
         'pam-postgresql.service', 'pam-caddy.service', 'pam-trial.slice')
REF = r'[0-9a-f]{64}'
ROOT_PATTERN = re.escape(str(RELEASES)) + r'/[0-9A-Za-z_-]+'
MARKERS = ('STOP_REQUESTED', 'PG_COLLECTION_PAUSED', 'TRIAL_STORAGE_HOLD', 'TRIAL_SCHEDULER_HOLD')
PROFILES = ('trial-profile.json', 'test-lifetime.json', 'postgresql-runtime.json')


def require(condition, why):
    if not condition:
        raise ValueError(why)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint(raw):
    return dict(size=len(raw), sha256=digest(raw))


def packed(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + '\n').encode()


def read(path, size=16 * 1024**2):
    require(path.is_absolute() and '..' not in path.parts, 'FILE_BOUNDARY')
    require(not any(parent.is_symlink() for parent in (path, *path.parents)), 'FILE_SYMLINK')
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 1006 and
                info.st_nlink == 1 and not info.st_mode & 0o022 and info.st_size <= size, 'FILE_SCOPE')
        raw = stream.read(size + 1)
    require(len(raw) == info.st_size, 'FILE_CHANGED_ON_READ')
    return raw


def run(args, timeout=12):
    task = subprocess.run(args, capture_output=True, timeout=timeout)
    if task.returncode:
        output=task.stderr.decode(errors='replace')
        # Preserve only code/module identities. SQL, finance values, command
        # arguments and arbitrary diagnostic strings must stay out of receipts.
        infos=re.findall(r'(?m)^(?:ValueError|RuntimeError|CommandError|AssertionError): ([A-Z][A-Z0-9_]{0,75})$',output)
        missing=re.findall(r"(?m)^ModuleNotFoundError: No module named '(pam(?:\.[a-zA-Z0-9_]+)+)'$",output)
        locations=re.findall(r'File "[^"\n]*/([a-zA-Z0-9_]+\.py)", line (\d+)',output)
        context=infos[-1] if infos else missing[-1] if missing else ''
        if locations:context+='.'+'.'.join(locations[-1])
        raise ValueError(f'{Path(args[0]).name}_EXIT_{task.returncode}'+('_'+context if context else ''))
    return task.stdout


def ctl(*args, timeout=15):
    return run(['/usr/bin/systemctl', '--user', *args], timeout=timeout).decode().strip()


def properties(unit, *props):
    return dict(line.split('=', 1) for line in ctl('show', unit, *[f'--property={p}' for p in props]).splitlines())


def binding(text, entry):
    pattern = rf'({ROOT_PATTERN})/{re.escape(entry)}(?: --manifest-sha| web| scheduler)? ({REF})(?!\w)'
    matches = sorted(set(re.findall(pattern, text)))
    require(len(matches) == 1, f'{entry}_AMBIGUOUS')
    root, seal = matches[0]
    return dict(root=root, sha256=seal)


def merge_binding(roles, role, found):
    require(role not in roles or roles[role] == found, f'{role}_MISMATCH')
    roles[role] = found


def check_binding(found):
    root, seal = Path(found['root']), found['sha256']
    require(root.parent == RELEASES and re.fullmatch(ROOT_PATTERN, str(root)) and
            re.fullmatch(REF, seal), 'RELEASE_BOUNDARY')
    raw = read(root / 'manifest.json')
    require(digest(raw) == seal, 'RELEASE_SEAL')
    meta = json.loads(raw)
    files = {}
    require(len(meta['files']) < 2500, 'RELEASE_MEMBER_COUNT')
    for name, pin in meta['files'].items():
        piece = Path(name)
        require(not piece.is_absolute() and '..' not in piece.parts and len(piece.parts) > 0 and
                piece.as_posix() == name and re.fullmatch(r'[0-9A-Za-z_./-]+', name), 'RELEASE_MEMBER_PATH')
        body = read(root / piece)
        info = fingerprint(body)
        require(pin == (info if isinstance(pin, dict) else info['sha256']), 'RELEASE_MEMBER_SEAL')
        files[name] = info
    return root, meta, files


def backup_dependency(backup):
    root, meta, members = check_binding(backup)
    body = read(root / 'backup_runtime.py').decode()
    matches = re.findall(rf"(?m)^    here=Path\('({ROOT_PATTERN})'\)$", body)
    require(len(matches) == 1, 'BACKUP_DEPENDENCY_AMBIGUOUS')
    pin = dict(root=matches[0], sha256=meta['upstream_manifest_sha256'])
    check_binding(pin)
    return pin


def file_identity(path):
    data = read(path)
    return dict(**fingerprint(data), mode=stat.S_IMODE(path.stat().st_mode))


def python_root(value):
    found = set(re.findall(re.escape(ROOT.as_posix()) + r'/runtime/venv(?:-quality-[a-f0-9]{20})?(?=/bin/python\b)', value))
    require(len(found) == 1, 'PYTHON_BINDING')
    return found.pop()


def public_origin():
    from urllib.parse import urlsplit
    value = json.loads(read(CONFIG/'trial-profile.json'))['binding']['https_origin']
    url = urlsplit(value)
    require(url.scheme == 'https' and url.hostname and not (url.username or url.password or url.query
            or url.fragment or url.path) and url.port in (443, None), 'TRIAL_ORIGIN')
    return value


def snapshot():
    require(os.getuid() == 1006, 'TRIAL_USER')
    roles = {}
    units = {}
    interpreters = {}
    for unit in (*SIMPLE, *MAINTENANCE, *EXTRA, *TIMERS):
        values = properties(unit, 'FragmentPath', 'DropInPaths', 'NeedDaemonReload', 'ExecStart', 'ExecStopPost',
                            'MainPID', 'ControlPID', 'ActiveState', 'SubState', 'UnitFileState',
                            'NextElapseUSecRealtime', 'NextElapseUSecMonotonic')
        want = values['FragmentPath'] == str(UNITS / unit)
        require(want, 'UNIT_FRAGMENT_' + unit)
        owner = {k: values.get(k, '') for k in ('ActiveState', 'SubState', 'MainPID', 'ControlPID',
                                      'UnitFileState', 'NeedDaemonReload')}
        if unit in TIMERS:
            owner.update({k: values[k] for k in ('NextElapseUSecRealtime', 'NextElapseUSecMonotonic')})
        dropins = {}
        for name in values['DropInPaths'].split():
            path = Path(name)
            require(path.is_relative_to(UNITS), 'DROP_IN_BOUNDARY')
            dropins[path.relative_to(UNITS).as_posix()] = file_identity(path)
        units[unit] = dict(**file_identity(UNITS / unit), status=owner, dropins=dropins)
        if unit in SIMPLE:
            role = SIMPLE[unit]
            merge_binding(roles, role, binding(values['ExecStart'], ROLE_ENTRIES[role]))
            require(interpreters.setdefault(role, python_root(values['ExecStart'])) ==
                    python_root(values['ExecStart']), 'INTERPRETER_DRIFT')
        if unit in MAINTENANCE:
            for role, prop in (('backup', 'ExecStart'), ('backup_finish', 'ExecStopPost')):
                merge_binding(roles, role, binding(values[prop], ROLE_ENTRIES[role]))
                require(interpreters.setdefault(role, python_root(values[prop])) ==
                        python_root(values[prop]), 'MAINTENANCE_INTERPRETER_DRIFT')
    roles['backup_dependency'] = backup_dependency(roles['backup'])
    interpreters['backup_dependency'] = interpreters['backup']
    for role, pin in roles.items():
        root, meta, files = check_binding(pin)
        pin['kind'] = meta.get('kind')
        pin['venv'] = interpreters[role]
        pin['source_commit'] = meta.get('source_commit')
        pin['members'] = files
        text = read(root / ROLE_ENTRIES[role]).decode()
        if role == 'display_snapshots':
            text += read(root/'runtime.py').decode()
        pin['loader_sections'] = sorted({part for part in re.findall(r"(?:here|overlay|root|path)\s*/\s*'([a-z_]+)'", text)
                                         if part not in ('data', 'releases', 'config')})
    raw = read(CONFIG / 'Caddyfile')
    matches = re.findall(rf'(?m)^[ \t]+root [^\n]*? ({ROOT_PATTERN})\s*$', raw.decode())
    require(len(matches) >= 1 and len(set(matches)) == 1, 'UI_ROOT_AMBIGUOUS')
    ui = Path(matches[0])
    require(ui.name.startswith('ui-') and not ui.is_symlink(), 'UI_RELEASE_ROOT')
    paths = [p for p in ui.rglob('*') if not p.is_dir()]
    require(1 <= len(paths) <= 300, 'UI_MEMBER_COUNT')
    return dict(roles=roles, units=units, caddy=file_identity(CONFIG / 'Caddyfile'),
                ui=dict(root=str(ui), members={p.relative_to(ui).as_posix():fingerprint(read(p)) for p in paths}),
                protection={m: (CONFIG / m).exists() or (CONFIG / m).is_symlink() for m in MARKERS},
                profiles={name: file_identity(CONFIG / name) for name in PROFILES})

if __name__ == '__main__':
    require(len(sys.argv) == 1, 'READ_ONLY_ARGUMENTS')
    print(json.dumps(snapshot(), sort_keys=True))
