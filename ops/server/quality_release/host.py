"""Serial Linux-side stages. Executed only from a SHA-256 sealed private candidate."""
import fcntl
import base64
import json
import os
import re
from pathlib import Path
import sys

import guarded as g
import inventory as inv
import environment as ve
from model import ROLES, digest, fingerprint, packed, prepare_role, require, static_bytes, unit_bytes


def reserve_capacity(plan):
    profile = plan['before']['roles']['monitor']
    code = """import json,os,sys
from pathlib import Path
root,role=map(Path,sys.argv[1:])
os.environ.update(PAM_DATABASE_BACKEND='postgresql',PAM_PG_LOCAL_SOCKET='1')
sys.path.insert(0,str(root/'releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800/backend'))
from pam import config,jobs,core,market
for pkg in (config,jobs,core,market):pkg.__path__.insert(0,str(role/pkg.__name__.split('.')[-1]))
from pam.config.storage_guard import measure_capacity
from pam.config.trial_resource_policy import POSTGRESQL_PRIVATE_BYTES
print(json.dumps(dict(measure_capacity(root), private_limit=POSTGRESQL_PRIVATE_BYTES)))
"""
    measured = json.loads(inv.run([str(g.PYTHON), '-I', '-B', '-c', code, str(inv.ROOT), profile['root']],
                                  timeout=60).splitlines()[-1])
    code_bytes = sum(sum(pin['size'] for pin in plan['before']['roles'][role]['members'].values())
                     for role in plan['targets'])
    ui_bytes = sum(plan['payload']['members'][key]['size'] for key in plan['ui'].values())
    if plan['ui']:
        ui_bytes += sum(v['size'] for v in plan['before']['ui']['members'].values())
    spec = plan.get('venv')
    if spec and not Path(spec['root']).exists():
        code_bytes += 2 * spec['expanded'] + sum(p['size'] for p in spec['wheels'].values())
    need = code_bytes + ui_bytes + 32 * 1024**2
    require(measured['code_bytes'] + need < 8 * 1024**3 and
            measured['private_bytes'] + 8 * 1024**2 < measured['private_limit'] and
            measured['free_bytes'] - need > 10 * 1024**3, 'TRIAL_STAGE_CAPACITY')


def candidate_roles(plan, data):
    result = {}
    for role in ROLES:
        if role not in plan['patches']:
            continue
        prev = plan['before']['roles'][role]
        root, manifest, members = inv.check_binding(prev)
        changes = {c['member']: (c['old'], data[c['body']]) for c in plan['patches'][role]}
        dep = None
        if role == 'backup' and 'backup_dependency' in result:
            dep = (plan['before']['roles']['backup_dependency'], result['backup_dependency'])
        pin, files, body = prepare_role(role, prev, manifest, {n: inv.read(root / n) for n in members},
                                        changes, plan['release'], dep, plan['venv']['root'] if plan.get('venv') else None)
        require(pin == plan['targets'][role], 'OFFLINE_CANDIDATE_DRIFT')
        target = Path(pin['root'])
        for n, raw in [*files.items(), ('manifest.json', body)]:
            location = target / n
            require(not any(x.is_symlink() for x in (location, *location.parents)), 'STAGE_PATH')
            location.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            g.create(location, raw)
        inv.check_binding(pin)
        result[role] = pin
    return result


def candidate_ui(plan, data):
    before = plan['before']['ui']
    if not plan['ui']:
        return before
    files = {n: fingerprint(data[key]) for n, key in plan['ui'].items()}
    files = static_bytes(before['members'], files)
    root = inv.RELEASES / ('ui-quality-' + plan['release'])
    for name, pin in files.items():
        path = root / name
        require(not any(p.is_symlink() for p in (path, *path.parents)), 'STATIC_PATH')
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        raw = data[plan['ui'][name]] if name in plan['ui'] else inv.read(Path(before['root']) / name)
        require(fingerprint(raw) == pin, 'STATIC_MEMBER_DRIFT')
        g.create(path, raw)
    return {'root': str(root), 'members': files}


def weekly_restore_runtime(unit, bridge):
    field = rb'^WEEKLY_UNIT_RUNTIME_MAX_SECONDS = ([1-9][0-9]{0,3})$'
    values = re.findall(field, bridge, flags=re.MULTILINE)
    if b'WEEKLY_UNIT_RUNTIME_MAX_SECONDS' not in bridge:
        return unit
    require(len(values) == 1, 'WEEKLY_RUNTIME_CAP')
    updated, count = re.subn(rb'^RuntimeMaxSec=[1-9][0-9]*s$', b'RuntimeMaxSec=' + values[0] + b's',
                             unit, flags=re.MULTILINE)
    require(count == 1, 'WEEKLY_RUNTIME_UNIT')
    return updated


def configs(plan, roles, ui):
    old, new = {}, {}
    mapping = {u: (r,) for u, r in inv.SIMPLE.items()}
    mapping.update({u: ('backup', 'backup_finish') for u in inv.MAINTENANCE})
    for name, sources in mapping.items():
        bindings = [(plan['before']['roles'][r], roles[r]) for r in sources if r in roles]
        if bindings:
            raw = inv.read(inv.UNITS / name)
            require(digest(raw) == plan['before']['units'][name]['sha256'], 'UNIT_PREIMAGE')
            old[name], new[name] = raw, unit_bytes(raw, bindings)
            if name == 'pam-trial-restore-check.service' and 'backup' in roles:
                bridge = inv.read(Path(roles['backup']['root']) / 'trial_backup_bridge.py')
                new[name] = weekly_restore_runtime(new[name], bridge)
            if plan.get('venv'):
                wanted = (plan['venv']['root'] + '/bin/python').encode()
                # Rewrite interpreters only on the lines whose entry root moved in this wave.
                lines = new[name].splitlines(keepends=True)
                for i,line in enumerate(lines):
                    for previous,pin in bindings:
                        if pin['root'].encode() not in line:
                            continue
                        prior = (previous.get('venv', ve.OLD) + '/bin/python').encode()
                        require(line.count(prior) == 1, 'UNIT_PYTHON_PREIMAGE_' + name)
                        lines[i] = line.replace(prior, wanted)
                new[name] = b''.join(lines)
    if plan['ui']:
        raw = inv.read(inv.CONFIG / 'Caddyfile')
        require(digest(raw) == plan['before']['caddy']['sha256'], 'CADDY_PREIMAGE')
        prior = plan['before']['ui']['root'].encode()
        require(raw.count(prior) > 0, 'CADDY_ROOT')
        old['Caddyfile'], new['Caddyfile'] = raw, raw.replace(prior, ui['root'].encode())
    return old, new


def prove(plan, receipt):
    proofs = {}
    for role, pin in receipt['roles'].items():
        args = {'changes': plan['patches'][role]}
        if role == 'backup':
            args['dependency'] = receipt['roles'].get('backup_dependency', plan['before']['roles']['backup_dependency'])
            args['inherited'] = plan['patches'].get('backup_dependency', [])
        root = plan['venv']['root'] if plan.get('venv') else plan['before']['roles'][role].get('venv',ve.OLD)
        python = root + '/bin/python'
        args['venv_python'] = python if plan.get('venv') else None
        output = inv.run([python, '-I', '-B', '-c', g.PROBE_SCRIPT, str(g.STAGE/'probe.py'),
                          role, pin['root'], pin['sha256'], json.dumps(args)], timeout=240)
        result = json.loads(output.splitlines()[-1])
        require(result['role'] == role, 'NATIVE_PROBE_' + role)
        proofs[role] = result
    return proofs


def stage(plan, seal):
    g.validate_prior(plan)
    g.unit_proof(plan, {}, new=False)
    if (g.STAGE / 'staged.json').exists():
        stored = inv.read(g.STAGE / 'staged.json')
        receipt = g.load_staged(plan, seal, digest(stored))
        if plan.get('venv'):
            observed = ve.witness(Path(plan['venv']['root']))
            require(ve.runtime_signature(observed) == receipt['environment']['signature'], 'NEW_VENV_DRIFT')
        return receipt
    environment = {}
    if plan.get('venv'):
        spec = plan['venv']
        wheels = getattr(sys, '_quality_wheels', {})
        require(set(wheels) == set(spec['wheels']), 'WHEEL_SET')
        from urllib.parse import urlsplit
        reserve_capacity(plan)
        store = Path(spec['root']).with_name(Path(spec['root']).name + '-wheels')
        require(store.parent == ve.BASE and not store.is_symlink(), 'WHEEL_STORE')
        store.mkdir(mode=0o700, exist_ok=True)
        for name, pin in spec['wheels'].items():
            require(re.fullmatch(r'[A-Za-z0-9_.+-]+\.whl', name), 'WHEEL_NAME')
            raw = base64.b64decode(wheels.pop(name), validate=True)
            require(fingerprint(raw) == pin, 'REMOTE_WHEEL_SEAL')
            path = store/name
            if path.exists():
                require(fingerprint(inv.read(path, 64*1024**2)) == pin, 'REUSED_WHEEL_SEAL')
            else:
                g.create(path, raw)
        require({p.name for p in store.iterdir()} == set(spec['wheels']), 'WHEEL_STORE_CONTENTS')
        ve.stage(spec, store, environment, urlsplit(g.public_origin()).hostname)
    else:
        reserve_capacity(plan)
    data = g.payload(plan)
    roles = candidate_roles(plan, data)
    ui = candidate_ui(plan, data)
    before, after = configs(plan, roles, ui)
    receipt = dict(release=plan['release'], source=plan['source'], plan_sha256=seal, roles=roles,
                   ui=ui, environment=environment, configuration=g.save_configuration(plan, before, after, ui))
    receipt['proofs'] = prove(plan, receipt)
    g.validate_prior(plan)
    g.create(g.STAGE / 'staged.json', packed(receipt))
    return receipt


def check_other_config(plan, staged):
    # A lost process may have replaced only one unit before daemon-reload. Inspect each disk
    # preimage independently; a complete logical-role inventory requires both maintenance units.
    for role in ROLES:
        inv.check_binding(plan['before']['roles'][role])
    for key, before in plan['before']['units'].items():
        props = inv.properties(key, 'FragmentPath', 'DropInPaths', 'UnitFileState')
        require(Path(props['FragmentPath']) == inv.UNITS/key and props['UnitFileState'] == before['enabled'],
                'FOREIGN_UNIT_LOCATION')
        paths = [Path(p) for p in props['DropInPaths'].split()]
        drops = {p.relative_to(inv.UNITS).as_posix():inv.file_identity(p) for p in paths}
        item = inv.file_identity(inv.UNITS / key)
        require(drops == before['dropins'] and item['mode'] == before['mode'] and
                item['sha256'] in (before['sha256'], staged['configuration'].get(key, {}).get('after')), 'FOREIGN_UNIT')
    require(all(inv.file_identity(inv.CONFIG / name) == identity
                for name, identity in plan['before']['profiles'].items()), 'FOREIGN_PROFILE')
    caddy = inv.file_identity(inv.CONFIG/'Caddyfile')
    require(caddy['mode'] == plan['before']['caddy']['mode'] and caddy['sha256'] in
            (plan['before']['caddy']['sha256'], staged['configuration'].get('Caddyfile', {}).get('after')),
            'FOREIGN_CADDY')
    for root in (plan['before']['ui'], staged['ui']):
        directory = Path(root['root'])
        names = {p.relative_to(directory).as_posix() for p in directory.rglob('*') if not p.is_dir()}
        require(names == set(root['members']) and all(fingerprint(inv.read(directory / name)) == pin
                for name, pin in root['members'].items()), 'FOREIGN_STATIC_CONTENT')


def run(mode, seal, staged_sha):
    raw = inv.read(g.STAGE / 'plan.json', 2 * 1024**2)
    require(digest(raw) == seal, 'PLAN_SEAL')
    plan = json.loads(raw)
    require(g.STAGE == inv.CONFIG / ('quality-' + plan['release']) and
            set(plan['patches']) == set(plan['targets']) <= set(ROLES), 'PLAN_BOUNDARY')
    # These generic operations use the qualified parent-pinning and scheduler fencing implementation.
    g.safety()
    ve.check_parents(plan.get('runtime_parents', []))
    if mode == 'stage':
        return stage(plan, seal)
    if mode == 'release-stage':
        g.validate_prior(plan)
        g.unit_proof(plan, {}, new=False)
        return {'state': 'ORIGINAL_IN_SERVICE', 'https': g.http(plan['before']['ui'])}
    staged = g.load_staged(plan, seal, staged_sha)
    if plan.get('venv'):
        if mode != 'rollback' and mode != 'readback-old':
            observed = ve.witness(Path(plan['venv']['root']))
            require(ve.runtime_signature(observed) == staged['environment']['signature'], 'NEW_VENV_DRIFT')
    state = g.state_reader(plan['before']['roles']['scheduler'])
    if mode in ('preflight', 'apply'):
        g.validate_prior(plan)
        g.unit_proof(plan, {}, new=False)
        proofs = prove(plan, staged)
        require(set(proofs) == set(plan['patches']), 'MISSING_PREFLIGHT')
        if mode == 'preflight':
            return {'proofs': proofs, 'staged_sha256': staged_sha}
        result = g.apply(plan, staged, state)
    elif mode in ('readback-old', 'readback-new'):
        return g.verify_current(plan, staged, state, new=mode == 'readback-new')
    else:
        require(mode == 'rollback', 'ACTION')
        check_other_config(plan, staged)
        change = g.SCHEDULER in staged['configuration']
        current = inv.properties(g.SCHEDULER, 'ActiveState')['ActiveState'] == 'active'
        generations = [json.loads(inv.read(p))['generation'] for p in g.STAGE.glob('attempt-generation-*.json')]
        require(not change or generations, 'NO_ACTIVATION_GENERATION')
        result = g.rollback(plan, staged, state, change, change and not current, change and current,
                            max(generations, default=None))
    return result


def main():
    mode, seal, staged_sha = sys.argv[1:]
    os.umask(0o077)
    inv.read(g.LOCK)
    with g.LOCK.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = run(mode, seal, staged_sha)
        print(json.dumps({'phase': mode, 'plan': seal, 'result': result}, sort_keys=True))


if __name__ == '__main__':
    main()
