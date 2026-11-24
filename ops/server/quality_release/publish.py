"""Build an immutable trial release from an audited role baseline, then publish one wave."""
import argparse
import base64
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import environment as ve
import build_support
from model import (DIVIDEND_BENCHMARK_RESOURCE, ROLES, WAVES, digest, fingerprint,
                   member_name, packed, pin_role, prepare_role, require, validate_patch)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import role_baseline as rb

FLAGS = ('root_active', 'backend_controller_in_flight', 'frontend_controller_in_flight', 'root_operation',
         'current_deployment_owner', 'deployment_window', 'serial_deployment_window')
FRONT = ('frontend_release_root', 'frontend_ui_root', 'frontend_source_commit', 'frontend_Caddyfile_sha256',
         'frontend_index_sha256', 'frontend_asset_manifest_local', 'frontend_asset_manifest_sha256')
SCRIPTS = {'inventory.py', 'guarded.py', 'native.py', 'probe.py', 'host.py', 'model.py', 'environment.py'}


def libraries(store):
    build_support.REPO = rb.REPO
    build_support.COORD = store / 'pam-parallel-deployment-20261101/coordination.json'
    return build_support, {n:(HERE/n).read_bytes() for n in SCRIPTS}


def files_changed(lib, base, source):
    rows = lib.git('diff', '--no-renames', '--name-status', base, source, '--', 'backend/pam').decode().splitlines()
    result = {}
    for row in rows:
        status, path = row.split('\t')
        name = member_name(path.removeprefix('backend/pam/'))
        require((status == 'M' and name == DIVIDEND_BENCHMARK_RESOURCE)
                or (status in ('A', 'M') and name.endswith('.py') and '/migrations/' not in name),
                'REVIEW_SCHEMA_RESOURCE_OR_DELETE_' + name)
        result[name] = status
    return result


def wave_sources(lib, wave, base, source):
    if wave == 'static':
        return {}, []
    locks = lib.git('diff', '--name-only', base, source, '--', 'backend/*.lock', 'backend/pyproject.toml',
                    ':(exclude)backend/pam').decode().splitlines()
    return files_changed(lib, base, source), locks


def lock_state(lib, ref):
    result = {}
    for n in ve.LOCKS:
        path = 'backend/' + n
        result[n] = digest(lib.blob(ref, path)[1]) if lib.git('ls-tree', ref, '--', path).strip() else None
    return result


def placement(name):
    if name == 'backup/trial_v2.py':
        # install_proof binds pam.backup.trial_v2 from the wrapper; the replay role's
        # older shadow copy is not an entry point for the daily or manual recovery unit.
        return {'backup': 'trial_v2.py'}
    if name == 'config/trial_backup_bridge.py':
        return {'backup': 'trial_backup_bridge.py'}
    if name.startswith('backup/'):
        return {'backup_dependency': name}
    if name.startswith('config/'):
        return {r: name for r in ROLES if r != 'backup'}
    if name.startswith(('accounts/', 'calculation/', 'history/', 'market/', 'jobs/', 'strategy/', 'risk/', 'core/')):
        roles = ('web', 'scheduler', 'display_snapshots', 'backup_dependency')
        if name.startswith(('core/', 'market/')) and ('intraday' in name or 'postgresql' in name):
            roles += ('intraday_reference',)
        return {r: name for r in roles}
    if name.startswith(('api/', 'authentication/')):
        return {r: name for r in ('web', 'display_snapshots', 'scheduler')}
    raise ValueError('ASSIGN_ROLE_' + name)


def read_inventory(lib, scripts, path=None, *, recording_seal=None):
    original, coord = lib.coordination()
    if recording_seal is None:
        lib.clear(coord)
    else:
        require(owns_window(coord, recording_seal) and coord['quality_release_lease']['mode'] == 'record',
                'RECORD_WINDOW_REQUIRED')
    if path:
        live = json.loads(path.read_bytes())
    else:
        result = lib.ssh([lib.PYTHON, '-I', '-B', '-'], payload=scripts['inventory.py'], timeout=100)
        require(result.returncode == 0, 'INVENTORY_READ')
        live = json.loads(result.stdout)
    require(set(live['roles']) == set(ROLES) and not any(live['protection'].values()), 'INVENTORY_SCOPE')
    lib.role_pins(live, coord)
    require(coord['current_role_runtime']['manual_restore_check']['manifest_sha256'] == live['roles']['backup']['sha256']
            and coord['current_role_runtime']['manual_restore_check']['release_root'] == live['roles']['backup']['root'],
            'MANUAL_RESTORE_BINDING')
    require(lib.COORD.read_bytes() == original, 'COORD_DRIFT')
    for unit in live['units'].values():
        unit['enabled'] = unit['status']['UnitFileState']
    return live, coord


def static_parent(lib, baseline_ui, live_ui, coord):
    expected = {'root':lib.ROOT + '/releases/' + baseline_ui['release'], 'members':baseline_ui['members']}
    require(live_ui == expected and coord['frontend_index_sha256'] == expected['members']['index.html']['sha256']
            and coord['frontend_source_commit'] == baseline_ui['source_commit'], 'STATIC_BASELINE_PREIMAGE')


def build_roles(lib, baseline, live, changes, placements, wave, base, source, release, venv=None):
    targets, data, patches = {}, {}, {}
    for role in ROLES:
        if role not in WAVES[wave]:
            continue
        selected = {name: mapping[role] for name, mapping in placements.items() if role in mapping}
        if not selected and not venv and not (role == 'backup' and 'backup_dependency' in targets):
            continue
        info = baseline.index['roles'][role]
        old = live['roles'][role]
        require(info['manifest_sha256'] == old['sha256'] and Path(old['root']).name == info['release'],
                'CAPTURE_NEW_BASELINE_' + role)
        manifest = baseline.manifest(role)
        members = {n: baseline.contents[rb.fingerprint(v)] for n, v in manifest['files'].items()}
        edits, role_patches = {}, []
        for name, member in selected.items():
            path = 'backend/pam/' + name
            require(member == name or (role == 'backup' and name in
                    ('backup/trial_v2.py', 'config/trial_backup_bridge.py') and member == name.split('/')[-1]),
                    'MEMBER_SOURCE_SCOPE')
            new_blob, new_body = lib.blob(source, path)
            base_body = None if changes[name] == 'A' else lib.blob(base, path)[1]
            active = members.get(member)
            inherited = baseline.tree.get(baseline.index['base']['release'] + '/' + path)
            before = active if active is not None else inherited
            require(before is not None or base_body is None, 'UNKNOWN_INHERITED_SOURCE_' + role + '_' + name)
            if before is not None:
                require(base_body is not None or before == new_body, 'ADDITION_EXISTS_' + name)
            if before == new_body:
                continue
            try:
                merged = rb.merge_source(before, base_body, new_body) if before is not None else new_body
            except ValueError as error:
                raise ValueError('MERGE_CONFLICT ' + role + '/' + member + ' <- ' + path) from error
            if merged == before:
                continue
            validate_patch(name, merged)
            key = 'patch/' + digest(merged)
            data[key] = merged
            require(member not in edits, 'DUPLICATE_PATCH')
            pin = fingerprint(active) if active is not None else None
            edits[member] = (pin, merged)
            role_patches.append(dict(source=name, member=member, blob_id=new_blob, old=pin, body=key,
                                     new=fingerprint(merged)))
        dependency = None
        if role == 'backup' and 'backup_dependency' in targets:
            dependency = (live['roles']['backup_dependency'], targets['backup_dependency'])
        if edits or dependency or venv:
            targets[role] = prepare_role(role, old, manifest, members, edits, release, dependency, venv)[0]
            patches[role] = role_patches
    return targets, data, patches


def current_environment(lib, scripts, path=ve.OLD):
    require(re.fullmatch(re.escape(ve.OLD) + r'(?:-quality-[a-f0-9]{20})?', path), 'VENV_ROOT')
    # Load only local, audited definitions into isolated stdin, leaving no modules on the host.
    code = ("import sys,types\nm=types.ModuleType('model');sys.modules['model']=m\nexec(" +
            repr(scripts['model.py']) + ",m.__dict__)\nexec(" + repr(scripts['environment.py']) +
            ")\nprint(json.dumps(witness(Path(" + repr(path) + "))))")
    result = lib.ssh([lib.PYTHON, '-I', '-B', '-'], payload=code.encode(), timeout=120)
    require(result.returncode == 0, 'VENV_READ')
    return json.loads(result.stdout)


def runtime_parents(lib, scripts, args, baseline, live, coord):
    roles = WAVES[args.wave]
    require(all(live['roles'][r].get('venv') for r in roles), 'RECAPTURE_ROLE_INTERPRETER_BINDINGS')
    paths = {live['roles'][r]['venv'] for r in roles}
    if args.venv_preimage:
        saved = json.loads(args.venv_preimage.read_bytes())
        parents = saved if isinstance(saved, list) else [saved]
    else:
        parents = [current_environment(lib, scripts, p) for p in sorted(paths)]
    by_root = {p['root']:p for p in parents}
    require(set(by_root) == paths and len(parents) == len(paths), 'VENV_PREIMAGE_SET')
    initial = ve.runtime_signature(json.loads((HERE/'initial_environment.json').read_bytes()))
    locked = [lock_state(lib,r) for r in (args.base,args.source)] if args.wheels else []
    for role in sorted(roles):
        path = live['roles'][role]['venv']
        adopted = initial if path == ve.OLD else None
        known = baseline.index['roles'][role].get('environment', adopted)
        coordinated = coord['current_role_runtime'][role].get('environment', adopted)
        require(known is not None and known == coordinated and (path != ve.OLD or known == initial),
                'REGISTERED_ROLE_ENVIRONMENT_' + role)
        ve.check_origin(by_root[path], known, locked)
    return [by_root[p] for p in sorted(by_root)]


def prepare(lib, scripts, args):
    for ref in (args.base, args.source):
        require(re.fullmatch(r'[0-9a-f]{40}', ref) and lib.git('rev-parse', ref + '^{commit}').decode().strip() == ref,
                'FULL_COMMIT_REQUIRED')
    lib.git('merge-base', '--is-ancestor', args.base, args.source)
    lib.BASE = args.base
    from release_baselines import current
    baseline = current()
    live, coord = read_inventory(lib, scripts, args.inventory)
    static_parent(lib, baseline.ui, live['ui'], coord)
    changes, dependency_files = wave_sources(lib, args.wave, args.base, args.source)
    overrides = json.loads(args.mapping.read_bytes()) if args.mapping else {}
    require(set(overrides) <= set(changes), 'UNUSED_ROLE_MAPPING')
    placements = {n: overrides[n] if n in overrides else placement(n) for n in changes}
    require(all(isinstance(m, dict) and m and set(m) <= set(ROLES) for m in placements.values()), 'ROLE_MAPPING')
    require(args.wave != 'static' or not args.wheels, 'VENV_REQUIRES_BACKEND_WAVE')
    parents = runtime_parents(lib, scripts, args, baseline, live, coord) if args.wave != 'static' else []
    venv = None
    if args.wheels:
        locks = {n:lib.blob(args.source, 'backend/' + n)[1] for n in ve.LOCKS}
        venv = ve.wheel_spec(locks, args.wheels)
        ve.bind_builder(venv, parents)
    elif args.wave != 'static':
        require(not ({'backend/'+n for n in ve.LOCKS} & set(dependency_files)), 'DEPENDENCY_WHEELHOUSE_REQUIRED')
    release = digest(packed([args.base, args.source, args.wave, placements, {k: pin_role(v)
                     for k, v in live['roles'].items()}, live['ui'], venv, {k:digest(v) for k,v in scripts.items()}]))[:16]
    targets, data, patches = build_roles(lib, baseline, live, changes, placements, args.wave,
                                         args.base, args.source, release, venv['root'] if venv else None)
    ui, build = {}, None
    if args.wave in ('static', 'all') and lib.git('diff', '--name-only', args.base, args.source, '--', 'frontend'):
        known = coord['frontend_source_commit']
        require(lib.git('rev-parse', known + ':frontend') == lib.git('rev-parse', args.base + ':frontend'),
                'UI_GIT_PREIMAGE')
        with tempfile.TemporaryDirectory() as scratch:
            extra, ui, build = lib.frontend(args.source, known, Path(scratch), args.node, args.npm_cli)
        data.update(extra)
    require(targets or ui, 'EMPTY_WAVE')
    payload = lib.zip_bytes(data)
    plan = dict(release=release, base=args.base, source=args.source, wave=args.wave, before=live, targets=targets,
                patches=patches, placements=placements, ui=ui, build=build, venv=venv,
                dependency_files=dependency_files, runtime_parents=parents,
                coord_before={'roles': coord['current_role_runtime'], 'frontend': {k: coord.get(k) for k in FRONT}},
                scripts={n:fingerprint(v) for n,v in scripts.items()},
                payload={'bytes':fingerprint(payload), 'members':{k:fingerprint(v) for k,v in data.items()}})
    all_files = {**scripts, 'plan.json':packed(plan), 'payload.zip':payload}
    output = args.out / digest(all_files['plan.json'])
    output.mkdir(parents=True, exist_ok=True)
    for n, raw in all_files.items():
        f = output/n
        if f.exists():
            require(f.read_bytes() == raw, 'LOCAL_OUTPUT_DRIFT')
        else:
            with f.open('xb') as stream:
                stream.write(raw)
    if venv:
        wheelhouse = output/'wheels'
        wheelhouse.mkdir(exist_ok=True)
        for n, pin in venv['wheels'].items():
            f = wheelhouse/n
            if not f.exists():
                import shutil
                shutil.copyfile(args.wheels/n, f)
            require(fingerprint(f.read_bytes()) == pin, 'LOCAL_WHEEL_COPY')
    print(json.dumps(dict(path=str(output), seal=output.name, targets=list(targets), static=len(ui),
                          dependency_changes_separate=plan['dependency_files'])))

# The bootstrap verifies the complete executable set before importing the first candidate module.
BOOT = """import base64,hashlib,json,os,pathlib,runpy,stat,sys
root=pathlib.Path(sys.argv[1]);mode,seal,staged=sys.argv[2:]
assert root.parent==pathlib.Path('/home/pamtest/pam-wu040/config') and root.name.startswith('quality-')
assert not any(p.is_symlink() for p in (root,*root.parents))
os.umask(0o077)
if mode=='release-stage':
    import types,fcntl
    package=json.load(sys.stdin.buffer)
    plan_bytes=base64.b64decode(package['plan.json'],validate=True)
    assert hashlib.sha256(plan_bytes).hexdigest()==seal
    plan=json.loads(plan_bytes)
    for label in ('model','environment','inventory','guarded'):
        name=label+'.py';body=base64.b64decode(package[name],validate=True)
        assert hashlib.sha256(body).hexdigest()==plan['scripts'][name]['sha256']
        module=types.ModuleType(label);module.__file__=str(root/name);sys.modules[label]=module
        exec(compile(body,module.__file__,'exec'),module.__dict__)
    g=sys.modules['guarded']
    with g.LOCK.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        g.validate_prior(plan);g.unit_proof(plan,{},new=False)
        print(json.dumps({'phase':mode,'plan':seal,'result':{'state':'ORIGINAL_IN_SERVICE','https':g.http(plan['before']['ui'])}}))
    raise SystemExit(0)
if mode=='stage':
    from tempfile import NamedTemporaryFile
    raw=sys.stdin.buffer.read(100*1024**2)
    package=json.loads(raw)
    sys._quality_wheels=package.pop('_wheels',{})
    assert set(package)=={'plan.json','payload.zip','model.py','host.py','inventory.py','native.py','guarded.py','probe.py','environment.py'}
    root.mkdir(mode=0o700,exist_ok=True)
    assert root.stat().st_uid==os.getuid() and stat.S_IMODE(root.stat().st_mode)==0o700
    for name,data in package.items():
        value=base64.b64decode(data,validate=True); f=root/name
        assert not f.is_symlink()
        if f.exists():
            assert f.is_file() and f.stat().st_uid==os.getuid() and f.read_bytes()==value
        else:
            with NamedTemporaryFile(dir=root,delete=False) as out:
                pending=pathlib.Path(out.name);out.write(value);out.flush();os.fsync(out.fileno())
            try: os.link(pending,f)
            finally: pending.unlink()
def load(name,limit):
    p=root/name
    assert not p.is_symlink()
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        s=os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid() and not s.st_mode&0o077 and s.st_size<=limit
        return f.read()
raw=load('plan.json',2*1024**2);assert hashlib.sha256(raw).hexdigest()==seal
plan=json.loads(raw);assert root.name=='quality-'+plan['release']
assert set(plan['scripts'])=={'model.py','host.py','inventory.py','native.py','guarded.py','probe.py','environment.py'}
for name,pin in plan['scripts'].items():
    body=load(name,1024**2)
    assert len(body)==pin['size'] and hashlib.sha256(body).hexdigest()==pin['sha256']
sys.argv=[str(root/'host.py'),mode,seal,staged]
sys.path.insert(0,str(root))
runpy.run_path(str(root/'host.py'),run_name='__main__')
"""


def ssh_failure(code, stderr):
    # inventory.run emits a bounded program, reason code and an optional Python filename and line.
    program = r'(?:python(?:3(?:[.]13)?)?|systemd-analyze|systemctl|curl|caddy)_EXIT_[0-9]{1,3}'
    module = r'(?:pam(?:[.][a-zA-Z_0-9]+)+|[A-Z][A-Z0-9_]{0,75})'
    nested = program + r'(?:_(?:' + module + r')?(?:[.][a-zA-Z_0-9]+[.]py[.][0-9]+)?)?'
    reason = r'([A-Z][A-Z0-9_.-]{1,90}|' + nested + r')'
    hints = re.findall(r'(?m)^(?:ValueError|RuntimeError|AssertionError): ' + reason + r'$', stderr.decode(errors='replace'))
    return 'SSH_' + str(code) + ('_' + hints[-1] if hints else '')


def remote(lib, path, plan, mode, seal, staged):
    stdin = None
    if mode in ('stage','release-stage'):
        files = {}
        for n in (*SCRIPTS, 'plan.json', 'payload.zip'):
            raw = (path/n).read_bytes()
            expected = ({**plan['scripts'], 'payload.zip':plan['payload']['bytes']}.get(n))
            require(fingerprint(raw) == expected if expected else digest(raw) == seal, 'LOCAL_STAGE_SEAL')
            files[n] = base64.b64encode(raw).decode('ascii')
        if mode == 'stage' and plan.get('venv'):
            wheels = {}
            for n,pin in plan['venv']['wheels'].items():
                raw = (path/'wheels'/n).read_bytes()
                require(fingerprint(raw) == pin, 'WHEEL_UPLOAD_SEAL')
                wheels[n] = base64.b64encode(raw).decode('ascii')
            files['_wheels'] = wheels
        stdin = packed(files)
        require(len(stdin) < 100 * 1024**2, 'STAGE_UPLOAD_LIMIT')
    args = [lib.PYTHON, '-I', '-B', '-c', BOOT, lib.ROOT + '/config/quality-' + plan['release'], mode, seal, staged]
    out = lib.ssh(args, payload=stdin, timeout=1300)
    if out.returncode:
        # No arbitrary native exception or environment data in command output.
        raise RuntimeError(ssh_failure(out.returncode, out.stderr))
    proof = json.loads(out.stdout)
    require(proof['phase'] == mode and proof['plan'] == seal, 'REMOTE_RECEIPT')
    return proof['result']


@contextmanager
def marker(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_TEMPORARY', 0), 0o600)
    try:
        yield
    finally:
        os.close(fd)
        if os.name != 'nt':
            path.unlink()


@contextmanager
def process_lock(path):
    with path.open('a+b') as f:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        pending = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def cas(path, preimage, obj):
    with marker(path.with_suffix('.pg-budget.tmp')), marker(path.with_suffix('.project-review.tmp')):
        require(path.read_bytes() == preimage, 'COORDINATION_CAS')
        save(path, packed(obj))


def coord_side(lib, coord, plan, staged, new):
    expected = deepcopy(plan['before'])
    if new:
        expected['roles'].update(staged['roles'])
        expected['ui'] = staged['ui']
        if 'Caddyfile' in staged['configuration']:
            expected['caddy']['sha256'] = staged['configuration']['Caddyfile']['after']
    lib.role_pins(expected, coord)
    for role in plan['before']['roles']:
        prior = plan['coord_before']['roles'][role].get('environment')
        wanted = staged['environment']['signature'] if new and plan.get('venv') and role in staged['roles'] else prior
        require(coord['current_role_runtime'][role].get('environment') == wanted, 'COORD_RUNTIME_ENVIRONMENT_' + role)
    require(coord['frontend_index_sha256'] == expected['ui']['members']['index.html']['sha256'],
            'COORD_UI_INDEX')
    if not new or not plan['ui']:
        require(all(coord.get(k) == v for k,v in plan['coord_before']['frontend'].items()),
                'COORD_FRONTEND_PREIMAGE')
    manual = coord['current_role_runtime']['manual_restore_check']
    backup = expected['roles']['backup']
    require((manual['release_root'], manual['manifest_sha256']) == (backup['root'], backup['sha256']), 'MANUAL_PIN')


def sync(coord, plan, staged, path, new):
    roles = coord['current_role_runtime']
    for role, pin in staged['roles'].items():
        if new:
            roles[role] = {**roles[role], 'release_root':pin['root'], 'manifest_sha256':pin['sha256'],
                           'patch_commit':plan['source']}
            if plan.get('venv'):
                roles[role]['environment'] = staged['environment']['signature']
        else:
            roles[role] = plan['coord_before']['roles'][role]
        if role == 'backup':
            if new:
                roles['manual_restore_check'].update(release_root=pin['root'], manifest_sha256=pin['sha256'],
                                                     patch_commit=plan['source'])
                if plan.get('venv'):
                    roles['manual_restore_check']['environment'] = staged['environment']['signature']
            else:
                roles['manual_restore_check'] = plan['coord_before']['roles']['manual_restore_check']
    if plan['ui']:
        if new:
            ui = staged['ui']
            caddy = staged['configuration']['Caddyfile']['after']
            roles['frontend'].update(release_root=ui['root'], source_commit=plan['source'], Caddyfile_sha256=caddy)
            coord.update(frontend_ui_root=ui['root'], frontend_release_root=ui['root'], frontend_Caddyfile_sha256=caddy,
                         frontend_source_commit=plan['source'], frontend_index_sha256=ui['members']['index.html']['sha256'],
                         frontend_asset_manifest_local=str(path/'plan.json'), frontend_asset_manifest_sha256=path.name)
        else:
            roles['frontend'] = plan['coord_before']['roles']['frontend']
            coord.update(plan['coord_before']['frontend'])


def owns_window(coord, seal):
    lease = coord.get('quality_release_lease')
    owner = 'quality-' + seal
    return lease and lease['seal'] == seal and all(coord[key] == owner for key in
                ('current_deployment_owner', 'root_operation', 'deployment_window', 'serial_deployment_window'))


def claim(lib, original, coord, seal, plan, mode, *, hold_for_record=False):
    owner = 'quality-' + seal
    lease = dict(seal=seal, mode=mode, flags={key: coord.get(key) for key in FLAGS})
    if hold_for_record:
        lease['hold_for_record'] = True
    coord.update(root_active=True, backend_controller_in_flight=bool(plan['targets']),
                 frontend_controller_in_flight=bool(plan['ui']), current_deployment_owner=owner,
                 root_operation=owner, deployment_window=owner, serial_deployment_window=owner,
                 quality_release_lease=lease)
    cas(lib.COORD, original, coord)
    return lease


def phase(lib, args, *, hold_for_record=False):
    path = args.candidate.resolve()
    raw = (path/'plan.json').read_bytes()
    seal = digest(raw)
    require(args.seal == seal == path.name, 'REVIEWED_PLAN_SEAL')
    plan = json.loads(raw)
    mode = args.action
    staged, staged_sha = None, '-'
    if mode not in ('stage', 'release-stage'):
        data = (path/'staged.json').read_bytes()
        staged_sha = digest(data)
        require(staged_sha == args.staged_sha, 'REVIEWED_STAGE_SEAL')
        staged = json.loads(data)
        require(staged['plan_sha256'] == seal and staged['roles'] == plan['targets'], 'LOCAL_STAGE_RECEIPT')
        if mode == 'apply':
            checked = json.loads((path/'preflight.json').read_bytes())
            require(checked['staged_sha256'] == staged_sha and set(checked['proofs']) == set(staged['roles']),
                    'PREFLIGHT_REQUIRED')
    original, coord = lib.coordination()
    lease = coord.get('quality_release_lease')
    if lease:
        require(owns_window(coord, seal) and
                (mode in ('rollback','readback-new','readback-old') or
                 (mode == 'release-stage' and lease['mode'] in ('stage','preflight')) or lease['mode'] == mode == 'stage'
                 or lease['mode'] == mode == 'preflight'), 'FOREIGN_OR_UNCERTAIN_CLAIM')
    else:
        lib.clear(coord)
        require(not mode.startswith('readback-') and mode != 'release-stage', 'READBACK_REQUIRES_HELD_WINDOW')
        coord_side(lib, coord, plan, staged, new=mode == 'rollback')
        lease = claim(lib, original, coord, seal, plan, mode, hold_for_record=hold_for_record)
    held = lib.COORD.read_bytes()
    require(json.loads(held) == coord, 'COORDINATION_LOST')
    try:
        result = remote(lib, path, plan, mode, seal, staged_sha)
        if mode == 'stage':
            require(result['roles'] == plan['targets'] and result['plan_sha256'] == seal, 'REMOTE_TARGETS')
            save(path/'staged.json', packed(result))
        if mode == 'rollback' or mode == 'apply' and not hold_for_record:
            result = remote(lib, path, plan, 'readback-new' if mode == 'apply' else 'readback-old', seal, staged_sha)
        if mode in ('apply','rollback','readback-new','readback-old'):
            new = mode in ('apply','readback-new')
            expected = staged['roles'] if new else {k: plan['before']['roles'][k] for k in staged['roles']}
            require({k:pin_role(v) for k,v in expected.items()} == {k:pin_role(v) for k,v in result['roles'].items()}
                    and result['https'] == 'alive', 'READBACK_RECEIPT')
            sync(coord, plan, staged, path, new)
        save(path/(mode+'.json'), packed(result))
    except Exception:
        if mode in ('stage', 'preflight') and lease['mode'] == mode:
            # These actions only materialize or probe a candidate; never race an outstanding SSH caller.
            # Keep the claim until a repeat of the same phase has acquired the remote flock.
            print('Window retained. Retry the same phase after checking its receipt.', file=sys.stderr)
        else:
            print('Window retained. Use sealed readback-new, readback-old or rollback.', file=sys.stderr)
        raise
    if mode in ('apply', 'readback-new') and (hold_for_record or lease.get('hold_for_record')):
        lease.update(mode='record', hold_for_record=True)
    else:
        coord.update(lease['flags'])
        del coord['quality_release_lease']
    cas(lib.COORD, held, coord)
    print(json.dumps(dict(phase=mode, plan=seal, staged_sha256=digest((path/'staged.json').read_bytes())
                          if (path/'staged.json').exists() else None,
                          targets=list(plan['targets']), static=len(plan['ui']))))


def check_readiness(lib, scripts, *, migration, reserve_bytes, not_before=None):
    original, _ = lib.coordination()
    live, _ = read_inventory(lib, scripts)
    binding = live['roles']['backup_dependency']
    program = ['import json,sys,types']
    for label in ('model', 'inventory', 'native', 'readiness'):
        body = ((HERE/'readiness.py').read_bytes() if label == 'readiness' else scripts[label + '.py'])
        program.append(f"module=types.ModuleType({label!r});sys.modules[{label!r}]=module")
        program.append(f"exec(compile({body!r},{(label + '.py')!r},'exec'),module.__dict__)")
    arguments = dict(binding=pin_role(binding), migration=migration, reserve_bytes=reserve_bytes, not_before=not_before)
    program.append(f"print(json.dumps(module.observe(**{arguments!r})))")
    result = lib.ssh([binding['venv'] + '/bin/python', '-I', '-B', '-'],
                     payload='\n'.join(program).encode(), timeout=180)
    require(result.returncode == 0, ssh_failure(result.returncode, result.stderr))
    require(lib.COORD.read_bytes() == original, 'COORD_DRIFT')
    # The storage guard may log a transient filesystem measurement retry.
    return json.loads(result.stdout.splitlines()[-1])


def rollout(lib, path, seal, store, inventory_path):
    from release_baselines import append_record, capture_readback

    path = path.resolve()
    raw = (path/'plan.json').read_bytes()
    require(digest(raw) == seal == path.name, 'REVIEWED_PLAN_SEAL')
    plan = json.loads(raw)
    require(plan.get('wave') in WAVES and not plan.get('account_schema_wave'), 'ROLLOUT_STANDARD_WAVE')
    applied = path/'apply.json'
    staged = path/'staged.json'
    _, coord = lib.coordination()
    lease = coord.get('quality_release_lease')
    mode = lease['mode'] if lease else None
    if lease:
        require(owns_window(coord, seal) and mode in ('stage', 'preflight', 'apply', 'record'),
                'FOREIGN_OR_UNCERTAIN_CLAIM')
    else:
        lib.clear(coord)

    def run(action):
        stage_sha = None if action == 'stage' else digest(staged.read_bytes())
        phase(lib, argparse.Namespace(action=action, candidate=path, seal=seal, staged_sha=stage_sha),
              hold_for_record=action in ('apply', 'readback-new'))

    if mode == 'apply':
        run('readback-new')
    readback = path/'readback-new.json'
    if not applied.exists() and readback.exists():
        save(applied, readback.read_bytes())
    if mode == 'record':
        require(applied.is_file(), 'APPLIED_RECEIPT_REQUIRED')
    if not applied.exists():
        if not staged.exists() or mode == 'stage':
            run('stage')
        run('preflight')
        run('apply')

    original, coord = lib.coordination()
    lease = coord.get('quality_release_lease')
    if lease is None:
        lib.clear(coord)
        receipt = json.loads(staged.read_bytes())
        require(receipt['plan_sha256'] == seal and receipt['roles'] == plan['targets'], 'LOCAL_STAGE_RECEIPT')
        coord_side(lib, coord, plan, receipt, new=True)
        lease = claim(lib, original, coord, seal, plan, 'record', hold_for_record=True)
        original = lib.COORD.read_bytes()
        require(json.loads(original) == coord, 'COORDINATION_LOST')
    require(owns_window(coord, seal) and lease['mode'] == 'record', 'RECORD_WINDOW_REQUIRED')
    if inventory_path.exists():
        with tempfile.TemporaryDirectory(dir=inventory_path.parent) as scratch:
            fresh = Path(scratch)/inventory_path.name
            capture_readback(path, fresh, store, recording_seal=seal)
            save(inventory_path, fresh.read_bytes())
    else:
        capture_readback(path, inventory_path, store, recording_seal=seal)
    require(lib.COORD.read_bytes() == original, 'COORD_DRIFT')
    record = append_record(path, json.loads(inventory_path.read_bytes()))
    coord.update(lease['flags'])
    del coord['quality_release_lease']
    cas(lib.COORD, original, coord)
    print(json.dumps(dict(phase='recorded', plan=seal, record=record)))


def nonnegative_bytes(value):
    amount = int(value)
    if amount < 0:
        raise argparse.ArgumentTypeError('expected non-negative bytes')
    return amount


def required_offset(value):
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError('expected an ISO 8601 timestamp with offset') from None
    if parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError('expected an ISO 8601 timestamp with offset')
    return parsed.isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', type=Path, default=Path('D:/Asset Manage'))
    actions = parser.add_subparsers(dest='action', required=True)
    prep = actions.add_parser('prepare')
    prep.add_argument('--base', required=True)
    prep.add_argument('--source', required=True)
    prep.add_argument('--out', required=True, type=Path)
    prep.add_argument('--wave', choices=WAVES, required=True)
    prep.add_argument('--inventory', type=Path, help='Use a previously captured inventory for offline construction')
    prep.add_argument('--mapping', type=Path, help='Reviewed per-source role/member mapping overrides')
    prep.add_argument('--node')
    prep.add_argument('--npm-cli')
    prep.add_argument('--wheels', type=Path, help='Complete hash-verified Linux CPython 3.13 PostgreSQL wheelhouse')
    prep.add_argument('--venv-preimage', type=Path, help='Previously captured original interpreter tree fingerprint')
    actions.add_parser('inspect-venv').add_argument('--path', default=ve.OLD)
    ready = actions.add_parser('readiness', help='Read capacity and optional migration recovery evidence')
    ready.add_argument('--migration', action='store_true')
    ready.add_argument('--reserve-bytes', type=nonnegative_bytes, default=0)
    ready.add_argument('--not-before', type=required_offset, help='Earliest acceptable migration snapshot')
    release = actions.add_parser('rollout', help='Publish and record a reviewed ordinary candidate')
    release.add_argument('candidate', type=Path)
    release.add_argument('seal')
    for action in ('stage','preflight','apply','rollback','readback-new','readback-old','release-stage'):
        cmd = actions.add_parser(action)
        cmd.add_argument('candidate', type=Path)
        cmd.add_argument('seal')
        if action not in ('stage', 'release-stage'):
            cmd.add_argument('staged_sha')
    args = parser.parse_args()
    lib, scripts = libraries(args.store)
    if args.action == 'inspect-venv':
        print(json.dumps(current_environment(lib, scripts, args.path)))
    elif args.action == 'prepare':
        prepare(lib, scripts, args)
    elif args.action == 'readiness':
        if args.not_before and not args.migration:
            ready.error('--not-before requires --migration')
        result = check_readiness(lib, scripts, migration=args.migration, reserve_bytes=args.reserve_bytes,
                                 not_before=args.not_before)
        print(json.dumps(result))
        if not result['ready']:
            raise SystemExit(1)
    else:
        with process_lock(lib.COORD.with_suffix('.quality-release.lock')), process_lock(args.candidate/'publisher.lock'):
            if args.action == 'rollout':
                rollout(lib, args.candidate, args.seal, args.store, args.candidate/'inventory-applied.json')
            else:
                phase(lib, args)


if __name__ == '__main__':
    main()
