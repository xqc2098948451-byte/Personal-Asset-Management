"""Advance the reproducible software baseline only from a verified release readback."""
import argparse
import base64
import hashlib
import json
import lzma
import os
import tempfile
from pathlib import Path, PurePosixPath
import re
import zipfile

import role_baseline as rb
from quality_release.model import ROLES, fingerprint, packed, pin_role, prepare_role, require, validate_patch

HISTORY = rb.DATA / 'history'
HEX = r'[0-9a-f]{64}'


def seals(base):
    return {role: [item['release'], item['manifest_sha256']] for role, item in base.index['roles'].items()} | {
        'ui': [base.ui['release'], rb.digest(packed(base.ui['members']))]}


def import_record(base, record):
    require(record['version'] == 1 and record['before'] == seals(base), 'RELEASE_HISTORY_PARENT')
    available = dict(base.contents)
    for key, value in record['blobs'].items():
        raw = base64.b64decode(value, validate=True)
        available[key] = rb.checked(raw, key, 'release blob')
    used = set()
    def raw(pin):
        key = rb.fingerprint(pin)
        used.add(key)
        return rb.checked(available[key], pin, key)

    for role, data in record['roles'].items():
        require(role in ROLES and re.fullmatch(HEX, data['sha256']), 'RELEASE_ROLE')
        root = data['root']
        require(PurePosixPath(root).name == root and root != base.index['roles'][role]['release'], 'RELEASE_ROOT')
        manifest_bytes = raw(data['sha256'])
        manifest = json.loads(manifest_bytes)
        for name, pin in manifest['files'].items():
            base.tree[root + '/' + rb.safe_path(name)] = raw(pin)
        base.tree[root + '/manifest.json'] = manifest_bytes
        base.manifests[role] = manifest
        base.index['roles'][role].update(release=root, manifest_sha256=data['sha256'])
        if 'environment' in data:
            if data['environment'] is None:
                base.index['roles'][role].pop('environment', None)
            else:
                base.index['roles'][role]['environment'] = data['environment']
    if record['ui']:
        ui = record['ui']
        require(PurePosixPath(ui['release']).name == ui['release'] and 'index.html' in ui['members'], 'UI_ROOT')
        for name, pin in ui['members'].items():
            require(name == 'index.html' or rb.safe_path(name).startswith('assets/'), 'UI_MEMBER')
            base.tree[ui['release'] + '/' + name] = raw(pin)
        html = raw(ui['members']['index.html']).decode()
        current = {'index.html', *re.findall(r'(?:src|href)="/(assets/[\w.-]+)"', html)}
        require(current <= ui['members'].keys(), 'UI_ENTRY')
        require(re.fullmatch(r'[0-9a-f]{40}', ui['source_commit']), 'UI_SOURCE_COMMIT')
        base.ui = {**ui, 'current': sorted(current)}
    require(set(record['blobs']) <= used, 'UNREFERENCED_RELEASE_BLOB')
    base.contents.update(available)
    require(seals(base) == record['after'], 'RELEASE_HISTORY_OUTPUT')


def current(directory=HISTORY, *, through=None):
    base = rb.Baseline()
    # Initial RC and retained UI assets can be reused by later releases as well.
    base.contents.update({rb.digest(value): value for value in base.tree.values()})
    for number, path in enumerate(sorted(directory.glob('*.json.xz'))[:through], 1):
        require(re.fullmatch(f'{number:05d}-[0-9a-f]{{64}}[.]json[.]xz', path.name), 'RELEASE_HISTORY_ORDER')
        body = lzma.decompress(path.read_bytes())
        require(rb.digest(body) == path.name.split('-')[1].split('.')[0], 'RELEASE_HISTORY_HASH')
        import_record(base, json.loads(body))
    return base


def relative_role(pin):
    root = PurePosixPath(pin['root'])
    require(root.is_absolute() and root.parent.name == 'releases', 'ROLE_RELEASE_DIRECTORY')
    return {'root': root.name, 'sha256': pin['sha256']}


# Only the reviewed 0019 to 0021 wave can add these migrations and replace this guard resource.
ACCOUNT_SCHEMA_PATCHES = {
    'accounts/migrations/0020_financial_date_correction.py':
        ('d33dab7284d4aa462a17e489dcb958f58754efa7d3868233126371ee34b4c851', 3208),
    'accounts/migrations/0021_asset_removal.py':
        ('d84a1b78fb0be351b35c846372abcdba1567245be4be201008f7ac0110a51430', 3545),
    'core/data/postgresql_sqlite_guards_v1.json':
        ('37db128c155d3bdedcd3b77f85296eac43635328a4e7502eae383ec6c4619fe1', 298138),
}


def account_schema_validator(plan, staged, receipt):
    if 'account_schema_wave' not in plan:
        return None
    require(plan['account_schema_wave'] == '0019-to-0021' and set(plan['targets']) == set(ROLES),
            'ACCOUNT_SCHEMA_SCOPE')
    before = staged.get('schema_before', {})
    require(re.fullmatch(HEX, before.get('disk_sha256', '')) and
            before == dict(account_schema='0019', applied=93, guards=691, disk_sha256=before['disk_sha256']) and
            receipt.get('schema') == dict(before, account_schema='0021', applied=95),
            'ACCOUNT_SCHEMA_READBACK')

    def validate(name, raw):
        pin = ACCOUNT_SCHEMA_PATCHES.get(name)
        if pin is None:
            return validate_patch(name, raw)
        require((rb.digest(raw), len(raw)) == pin, 'ACCOUNT_SCHEMA_PATCH_PIN_' + name)

    return validate


def record_release(base, candidate, inventory, rollback=False):
    plan_bytes = (candidate / 'plan.json').read_bytes()
    seal = rb.digest(plan_bytes)
    require(seal == candidate.name, 'PLAN_DIRECTORY_SEAL')
    plan = json.loads(plan_bytes)
    staged = json.loads((candidate / 'staged.json').read_bytes())
    receipt = json.loads((candidate / ('rollback.json' if rollback else 'apply.json')).read_bytes())
    schema_validator = account_schema_validator(plan, staged, receipt)
    require(staged['plan_sha256'] == seal and staged['roles'] == plan['targets'], 'STAGE_PLAN')
    require(receipt['https'] == 'alive' and receipt['caddy_sha256'] == inventory['caddy']['sha256']
            and receipt['ui'] == inventory['ui'] and not any(inventory['protection'].values()), 'LIVE_READBACK')
    prior = seals(base)
    roles, extra = {}, {}
    def save(raw):
        key = rb.digest(raw)
        if key not in base.contents:
            extra.setdefault(key, base64.b64encode(raw).decode('ascii'))
    payload = rb.checked((candidate / 'payload.zip').read_bytes(), plan['payload']['bytes'], 'release payload')
    from io import BytesIO
    with zipfile.ZipFile(BytesIO(payload)) as files:
        def member(key):
            return rb.checked(files.read(key), plan['payload']['members'][key], key)
        for role in ROLES:
            old = pin_role(plan['before']['roles'][role])
            new = plan['targets'].get(role, old)
            before, after = (new, old) if rollback else (old, new)
            pin = relative_role(before)
            require(prior[role] == [pin['root'], pin['sha256']] and pin_role(inventory['roles'][role]) == after,
                    'LIVE_ROLE_' + role)
            if role not in plan['targets']:
                continue
            require(pin_role(receipt['roles'][role]) == after, 'RECEIPT_ROLE_' + role)
            if not rollback:
                manifest = base.manifest(role)
                changes = {row['member']: (row['old'], member(row['body'])) for row in plan['patches'][role]}
                sources = {name: base.contents[rb.fingerprint(p)] for name,p in manifest['files'].items()}
                dep = (plan['before']['roles']['backup_dependency'], plan['targets']['backup_dependency']
                       ) if role == 'backup' and 'backup_dependency' in plan['targets'] else None
                venv = (plan.get('venv') or {}).get('root')
                got, software, body = prepare_role(role, plan['before']['roles'][role], manifest, sources, changes,
                                                   plan['release'], dep, venv, patch_validator=schema_validator)
                require(got == new, 'REBUILT_ROLE_' + role)
                for item in software.values():
                    save(item)
                save(body)
            roles[role] = relative_role(after)
            if plan.get('venv'):
                previous = plan['coord_before']['roles'][role].get('environment')
                installed = staged['environment']['signature']
                registered = base.index['roles'][role].get('environment')
                require(registered == (installed if rollback else previous), 'VENV_LEDGER_PARENT_' + role)
                updated = previous if rollback else installed
                effective = updated or inventory.get('initial_environment')
                actual_root = inventory['roles'][role]['venv']
                require(effective and effective['root'] == actual_root and
                        inventory['environments'].get(actual_root) == effective, 'VENV_READBACK_' + role)
                roles[role]['environment'] = updated
        old_ui, new_ui = plan['before']['ui'], staged['ui']
        before_ui, after_ui = (new_ui, old_ui) if rollback else (old_ui, new_ui)
        require(base.ui['release'] == PurePosixPath(before_ui['root']).name and base.ui['members'] == before_ui['members']
                and after_ui == inventory['ui'], 'LIVE_UI')
        ui = None
        if before_ui != after_ui:
            previous_source = plan['coord_before']['frontend']['frontend_source_commit']
            expected_parent = plan['source'] if rollback else previous_source
            require(base.ui['source_commit'] == expected_parent, 'UI_HISTORY_SOURCE_PARENT')
            ui = {'release': PurePosixPath(after_ui['root']).name, 'members': after_ui['members'],
                  'source_commit': previous_source if rollback else plan['source']}
            if not rollback:
                for name, key in plan['ui'].items():
                    save(rb.checked(member(key), ui['members'][name], name))
    after_seals = prior | {role: [d['root'], d['sha256']] for role,d in roles.items()}
    if ui:
        after_seals['ui'] = [ui['release'], rb.digest(packed(ui['members']))]
    return dict(version=1, operation='rollback' if rollback else 'apply', plan_sha256=seal, source=plan['source'],
                before=prior, after=after_seals, roles=roles, ui=ui, blobs=extra)


def capture_readback(candidate, output, store, *, recording_seal=None):
    # Repeat inventory over an independent authenticated host connection.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'quality_release'))
    import publish
    import environment
    lib, scripts = publish.libraries(store)
    live, _ = publish.read_inventory(lib, scripts, recording_seal=recording_seal)
    plan = json.loads((candidate / 'plan.json').read_bytes())
    if plan.get('venv'):
        seed = json.loads((publish.HERE / 'initial_environment.json').read_bytes())
        live['initial_environment'] = environment.runtime_signature(seed)
        live['environments'] = {}
        for path in sorted({live['roles'][role]['venv'] for role in plan['targets']}):
            observed = publish.current_environment(lib, scripts, path)
            if path == environment.OLD:
                observed['locks'] = seed['locks']
            live['environments'][path] = environment.runtime_signature(observed)
    with output.open('xb') as out:
        out.write(packed(live))


def append_record(candidate, inventory, *, rollback=False):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'quality_release'))
    from publish import process_lock
    lock = rb.git('rev-parse', '--path-format=absolute', '--git-path', 'pam-release-ledger.lock').strip()
    with process_lock(Path(os.fsdecode(lock))):
        return _append_record(candidate, inventory, rollback)


def _append_record(candidate, inventory, rollback):
    paths = sorted(HISTORY.glob('*.json.xz'))
    base = current(HISTORY)
    if paths:
        latest = json.loads(lzma.decompress(paths[-1].read_bytes()))
        if latest['plan_sha256'] == candidate.name and latest['operation'] == ('rollback' if rollback else 'apply'):
            prior = current(HISTORY, through=len(paths) - 1)
            require(record_release(prior, candidate, inventory, rollback) == latest, 'RECORDED_READBACK_DRIFT')
            return paths[-1].name
    record = record_release(base, candidate, inventory, rollback)
    import_record(base, record)
    body = packed(record)
    HISTORY.mkdir(exist_ok=True)
    target = HISTORY / f'{len(paths) + 1:05d}-{rb.digest(body)}.json.xz'
    fd, temp = tempfile.mkstemp(dir=HISTORY)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(lzma.compress(body))
            out.flush()
            os.fsync(out.fileno())
        os.link(temp, target)
    finally:
        os.unlink(temp)
    return target.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('verify').add_argument('--tree', type=Path)
    commands.add_parser('restore').add_argument('output', type=Path)
    capture = commands.add_parser('capture-readback')
    capture.add_argument('candidate', type=Path)
    capture.add_argument('output', type=Path)
    capture.add_argument('--store', type=Path, default=Path('D:/Asset Manage'))
    add = commands.add_parser('record')
    add.add_argument('candidate', type=Path)
    add.add_argument('inventory', type=Path, help='Fresh inventory after apply or rollback')
    add.add_argument('--rollback', action='store_true')
    args = parser.parse_args()
    if args.command == 'capture-readback':
        capture_readback(args.candidate, args.output, args.store)
        return
    if args.command == 'record':
        append_record(args.candidate, json.loads(args.inventory.read_bytes()), rollback=args.rollback)
    base = current()
    if args.command == 'restore' or (args.command == 'verify' and args.tree):
        private = base.index['links']['backup_proof']['root']
        if args.command == 'restore':
            rb.output_files(args.output, base.tree, private, base.ui['release'])
        else:
            rb.verify_tree(args.tree, base.tree, private, base.ui['release'])
    print(json.dumps(seals(base), indent=2))


if __name__ == '__main__':
    main()
