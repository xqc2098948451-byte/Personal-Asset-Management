"""Pure construction of immutable role candidates and exact preimage checks."""
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re


ROLES = ('backup_dependency', 'backup', 'backup_finish', 'monitor', 'web',
         'scheduler', 'display_snapshots', 'intraday_reference')
SERVICE = frozenset(('web', 'scheduler', 'display_snapshots', 'intraday_reference'))
BACKUP = frozenset(ROLES) - SERVICE
WAVES = {'service': SERVICE, 'backup': BACKUP, 'static': frozenset(), 'all': frozenset(ROLES)}
DIVIDEND_BENCHMARK_RESOURCE = 'market/data/dividend-benchmarks-v1.json'


def require(condition, code):
    if not condition:
        raise ValueError(code)


def digest(raw):
    return sha256(raw).hexdigest()


def packed(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, indent=2) + '\n').encode()


def fingerprint(raw):
    return {'sha256': digest(raw), 'size': len(raw)}


def validate_patch(name, raw):
    if name == DIVIDEND_BENCHMARK_RESOURCE:
        require(0 < len(raw) <= 24 * 1024, 'DIVIDEND_METADATA_SIZE')
        data = json.loads(raw)
        require(type(data) is dict and set(data) == {
            'schema_version', 'purpose', 'common_index', 'history_endpoint', 'mappings'}
            and data['schema_version'] == 1 and data['common_index'] == '000922'
            and type(data['mappings']) is dict and '000922' in data['mappings'],
            'DIVIDEND_METADATA_SHAPE')
        return
    require(name.endswith('.py') and '/migrations/' not in name, 'NON_CODE_PATCH')
    compile(raw, name, 'exec')


def member_name(name):
    path = PurePosixPath(name)
    require(not path.is_absolute() and '..' not in path.parts and
            re.fullmatch(r'[\w.-]+(?:/[\w.-]+)*', name, flags=re.ASCII) and
            path.as_posix() == name, 'MEMBER_PATH')
    return name


def pin_role(role):
    return {key: role[key] for key in ('root', 'sha256')}


def replace_one(raw, before, after):
    old = before.encode()
    require(raw.count(old) == 1, 'LOADER_ANCHOR')
    return raw.replace(old, after.encode())


def prepare_role(role, previous, manifest, files, changes, release, dependency=None, venv=None, *,
                 patch_validator=None):
    """Stage and offline rehearsal call the same operation on verified source bytes."""
    require(role in ROLES and re.fullmatch(r'[a-f0-9]{16}', release), 'ROLE_RELEASE')
    old_path = PurePosixPath(previous['root'])
    match = re.search(r'(?<=-)[a-f0-9]{16}(?=-)', old_path.name)
    require(match, 'ROLE_PARENT_NAME')
    token = digest(f'{release}/{role}'.encode())[:16]
    name = old_path.name[:match.start()] + token + old_path.name[match.end():]
    target = str(old_path.with_name(name))
    files = files.copy()
    require(set(files) == set(manifest['files']), 'PARENT_MEMBERS')
    for key, declared in manifest['files'].items():
        actual = fingerprint(files[member_name(key)])
        require(declared == (actual if isinstance(declared, dict) else actual['sha256']), 'PARENT_MEMBER')
    entry = 'backup_runtime.py' if role == 'backup' else 'runtime.py'
    loader = replace_one(files[entry], match.group(), token)
    additions = []
    validate = validate_patch if patch_validator is None else patch_validator
    for key, (expected, raw) in changes.items():
        member_name(key)
        require('/' in key or (key != entry and not key.endswith('runtime.py')), 'LOADER_PATCH')
        require(expected == (fingerprint(files[key]) if key in files else None), 'PATCH_PREIMAGE')
        require(key != DIVIDEND_BENCHMARK_RESOURCE or key in files, 'DIVIDEND_METADATA_PREIMAGE')
        validate(key, raw)
        if key not in files:
            additions.append(key)
        files[key] = raw
    if additions:
        require(role != 'backup', 'WRAPPER_ADDITION')
        anchor = '\ndef verify(expected):'
        extra = f'\nFILES = FILES | frozenset({tuple(sorted(additions))!r})\n'
        loader = replace_one(loader, anchor, extra + anchor)
    updated = manifest.copy()
    if dependency:
        require(role == 'backup', 'DEPENDENCY_ROLE')
        old, new = dependency
        require(updated['upstream_manifest_sha256'] == old['sha256'], 'DEPENDENCY_PREIMAGE')
        loader = replace_one(loader, old['root'], new['root'])
        loader = replace_one(loader, old['sha256'], new['sha256'])
        updated['upstream_manifest_sha256'] = new['sha256']
    if venv:
        require(re.fullmatch(r'/home/pamtest/pam-wu040/runtime/venv-quality-[0-9a-f]{20}', venv), 'VENV_NAME')
        prior_venv = previous.get('venv', '/home/pamtest/pam-wu040/runtime/venv')
        require(re.fullmatch(r'/home/pamtest/pam-wu040/runtime/venv(?:-quality-[a-f0-9]{20})?', prior_venv),
                'PRIOR_VENV_NAME')
        old_py = prior_venv.split('/pam-wu040/', 1)[1] + '/bin/python'
        new_py = venv.split('/pam-wu040/', 1)[1] + '/bin/python'
        # The intraday native guard regenerates its systemd service bytes. The maintenance
        # supervisor launches tmux/systemd-run workers out of process and has a fixed interpreter.
        if role == 'intraday_reference':
            files['intraday_runtime.py'] = replace_one(files['intraday_runtime.py'], old_py, new_py)
        if role == 'backup':
            files['trial_backup_bridge.py'] = replace_one(files['trial_backup_bridge.py'], old_py, new_py)
    files[entry] = loader
    compile(loader, entry, 'exec')
    updated['files'] = {n: fingerprint(v) if isinstance(manifest['files'].get(n, {}), dict)
                        else digest(v) for n, v in files.items()}
    body = packed(updated)
    return {'root': target, 'sha256': digest(body)}, files, body


def unit_bytes(raw, bindings):
    """All ExecStartPre/ExecStart/ExecStopPost bindings must move together."""
    for old, new in bindings:
        root, seal = old['root'].encode(), old['sha256'].encode()
        require(raw.count(root) > 0 and raw.count(root) == raw.count(seal), 'UNIT_BINDINGS')
        raw = raw.replace(root, new['root'].encode()).replace(seal, new['sha256'].encode())
    return raw


def static_bytes(old_members, new_members):
    require('index.html' in new_members, 'STATIC_INDEX')
    result = dict(new_members)
    for name, pin in old_members.items():
        if name == 'index.html':
            continue
        require(member_name(name).startswith('assets/'), 'STATIC_CARRY_PATH')
        require(name not in result or result[name] == pin, 'STATIC_HASHED_NAME_COLLISION')
        result[name] = pin
    require(len(result) <= 300, 'STATIC_MEMBER_COUNT')
    return result
