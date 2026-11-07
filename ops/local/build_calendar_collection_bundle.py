"""Create an immutable LOCAL native calendar/schedule candidate from clean Git.

No host, source HTTP, SSH, service, database, crypto or deployment operation.
The predecessor seals remain exact; only backend/pam A/M overlays are allowed.
"""
from argparse import ArgumentParser
import ast
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

WORK = Path(__file__).resolve().parents[2]
BASE_SOURCE = 'ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99'
DEFAULT_PRIOR = Path('D:/Asset Manage/pam-calendar-auto-20261107/deploy/candidate-r10') / ('calendar-auto-' + BASE_SOURCE)
PRIOR_MANIFEST_SHA = '2b40c437dfc23c60fc94cf94b9bf82f327e2770b1e763be0c0f6555efb0fc46a'
OUTPUT_ROOT = Path('D:/Asset Manage/pam-calendar-schedule-capacity-20261107')
KIND = 'PAMCalendarBoundScheduleV16'
POLICY_FIELD = 'calendar_collection_policy'
POLICY_FILE = 'calendar-bound-collection-v2.json'
REQUIRED = frozenset(('jobs/calendar_collection_policy.py', 'jobs/collection_resources.py',
    'jobs/collection_pdf_admission.py', 'market/fee_monthly_policy.py', 'runtime.py',
    'observer_runtime.py', 'backup_runtime.py', 'intraday_runtime.py'))
ROLE_LOADERS = {
    'web': 'runtime.install: exact policy before resource/graph; config and read-only DB binding',
    'scheduler': 'runtime.install: exact policy before resource/graph; config and read-only DB binding',
    'backup_supervisor': 'backup_runtime bridge: exact policy/config before resource; feature.install DB proof',
    'backup_worker': 'backup_runtime manage: exact policy/config before resource; feature.install DB proof',
    'monitor': 'observer_runtime: exact policy/config and collection_scope DB chain before monitor',
    'storage_guard': 'observer_runtime guard: exact policy/config and read-only DB chain before guard',
    'intraday_reference': 'intraday_runtime delegates runtime.install before run_worker',
}


def digest(body):
    return sha256(body).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n').encode()


def info(body):
    return dict(size=len(body), sha256=digest(body))


def regular(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or any(p.is_symlink() for p in path.parents):
        raise ValueError('LOCAL_REGULAR_PATH_REQUIRED')
    return path.read_bytes()


def package_path(name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or '..' in path.parts or '\\' in name
            or ':' in name or path.as_posix() != name):
        raise ValueError('PACKAGE_PATH_REJECTED:' + name)
    return path


def output_path(path):
    path = Path(path)
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError('LOCAL_OUTPUT_SYMLINK_REJECTED')
    resolved = path.resolve()
    if OUTPUT_ROOT.resolve() not in resolved.parents:
        raise ValueError('LOCAL_OUTPUT_CHILD_REQUIRED')
    if resolved.exists():
        raise ValueError('CANDIDATE_CREATE_ONLY')
    return resolved


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, timeout=60)


def clean_head(source):
    if re.fullmatch('[0-9a-f]{40}', source) is None or git('rev-parse', 'HEAD').decode().strip() != source:
        raise ValueError('EXACT_REVIEWED_HEAD_REQUIRED')
    if git('status', '--porcelain', '--untracked-files=all', '--', 'backend/pam', 'frontend').strip():
        raise ValueError('PRODUCTION_WORKTREE_DIRTY')
    subprocess.run(['git', 'merge-base', '--is-ancestor', BASE_SOURCE, source], cwd=WORK, check=True, timeout=30)


def read_prior(prior):
    raw = regular(Path(prior) / 'manifest.json')
    if digest(raw) != PRIOR_MANIFEST_SHA:
        raise ValueError('PREDECESSOR_MANIFEST_CHANGED')
    manifest = json.loads(raw)
    if manifest['source_commit'] != BASE_SOURCE or manifest['kind'] != 'PAMTrialOfficialCalendarsV15':
        raise ValueError('PREDECESSOR_IDENTITY_CHANGED')
    bodies = {}
    for name, declared in manifest['files'].items():
        package_path(name)
        body = regular(Path(prior) / name)
        if info(body) != declared:
            raise ValueError('PREDECESSOR_BODY_CHANGED:' + name)
        bodies[name] = body
    return manifest, bodies


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError('NATIVE_ANCHOR_CHANGED:' + before[:80])
    return text.replace(before, after)


def patch_runtime(body):
    text = body.decode()
    text = replace_once(text, "'dividend_fee_scope','calendar_scope'}", "'dividend_fee_scope','calendar_scope','calendar_collection_policy'}")
    text = replace_once(text, "m['kind']!='PAMTrialOfficialCalendarsV15'", "m['kind']!='" + KIND + "'")
    text = replace_once(text, "('calendar-auto-'+m['source_commit'])", "('calendar-schedule-'+m['source_commit'])")
    anchor = '    from pam.config import trial_resource_policy\n'
    block = "    from pam.jobs import calendar_collection_policy\n" \
        "    calendar_collection_policy.install_policy(m['calendar_collection_policy'])\n" \
        "    if not (prepared and graph_only):\n" \
        "        calendar_collection_policy.load_from_config(ROOT/'config')\n" \
        "        if calendar_collection_policy._value!=m['calendar_collection_policy']:raise ValueError('CALENDAR_COLLECTION_FILE_BINDING')\n"
    text = replace_once(text, anchor, block + anchor)
    # New policy config/setting is mandatory even for prepared non-graph install.
    anchor = '    import django\n'
    block = "    if not (prepared and graph_only):\n" \
        "        import sqlite3\n" \
        "        from contextlib import closing\n" \
        "        with closing(sqlite3.connect('file:'+str(ROOT/'data/sqlite/pam-test.sqlite3')+'?mode=ro',uri=True,timeout=2))as db:\n" \
        "            db.execute('PRAGMA query_only=ON')\n" \
        "            calendar_collection_policy.require_setting(db)\n"
    return replace_once(text, anchor, block + anchor).encode()


def patch_reader(body, owner):
    text = body.decode()
    anchor = '    from pam.jobs import collection_scope\n'
    block = "    from pam.jobs import calendar_collection_policy\n" \
        "    calendar_collection_policy.install_policy(manifest['calendar_collection_policy'])\n" \
        f"    calendar_collection_policy.load_from_config({owner}.ROOT/'config')\n" \
        "    if calendar_collection_policy._value!=manifest['calendar_collection_policy']:raise ValueError('CALENDAR_COLLECTION_FILE_BINDING')\n"
    text = replace_once(text, anchor, block + anchor)
    if owner == 'runtime':
        # Guard previously returned before the reader DB proof. Move its unchanged
        # dispatch below that proof so all observer modes bind the new setting.
        start = text.index("    if args.mode=='guard':\n")
        end = text.index('    from pam.market import fund_live_scope', start)
        guard = text[start:end]
        text = text[:start] + text[end:]
        anchor = "    if args.mode=='monitor':\n"
        text = replace_once(text, anchor, guard + anchor)
    return text.encode()


def patch_file_list(body, names):
    text = body.decode()
    matches = [node for node in ast.parse(text).body if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == 'FILES' for target in node.targets)]
    if len(matches) != 1:
        raise ValueError('EXACT_NATIVE_FILES_ASSIGNMENT_REQUIRED')
    node = matches[0]
    lines = text.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = ['FILES=frozenset(' + repr(tuple(sorted(names))) + ')\n']
    return ''.join(lines).encode()


def policy_manifest(source, effective_from):
    """Evaluate inert policy metadata from the exact Git tree, never dirty files."""
    archive = git('archive', '--format=tar', source, 'backend/pam')
    with TemporaryDirectory(prefix='pam-calendar-policy-') as temp:
        root = Path(temp)
        with tarfile.open(fileobj=BytesIO(archive), mode='r:') as stream:
            for member in stream:
                path = package_path(member.name.rstrip('/'))
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError('SOURCE_ARCHIVE_REGULAR_ONLY')
                target = root / str(path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(stream.extractfile(member).read())
        code = '''import importlib,json,sys
def deny(event,args):
    if event.startswith('socket.') or event in ('sqlite3.connect','subprocess.Popen','os.system'):
        raise RuntimeError('LOCAL_METADATA_SIDE_EFFECT_DENIED')
sys.addaudithook(deny)
sys.path.insert(0,sys.argv[1])
policy=importlib.import_module('pam.jobs.calendar_collection_policy')
print(json.dumps(policy.expected_manifest(sys.argv[2]),sort_keys=True))
'''
        raw = subprocess.check_output([sys.executable, '-I', '-B', '-c', code,
            str(root / 'backend'), effective_from], cwd=root, timeout=30)
    return json.loads(raw)


def build(source, effective_from, output, prior):
    output = output_path(output)
    clean_head(source)
    old, bodies = read_prior(prior)
    manifest = deepcopy(old)
    changes = []
    for line in git('diff', '--name-status', '--no-renames', BASE_SOURCE, source, '--', 'backend/pam').decode().splitlines():
        status, path = line.split('\t')
        name = path.removeprefix('backend/pam/')
        package_path(name)
        if status not in ('A', 'M'):
            raise ValueError('OVERLAY_DELETION_OR_RENAME_REJECTED')
        if status == 'M' and name in bodies and bodies[name] != git('show', BASE_SOURCE + ':' + path):
            raise ValueError('PREDECESSOR_NATIVE_BODY_DIFFERS_FROM_GIT:' + name)
        bodies[name] = git('show', source + ':' + path)
        changes.append(dict(status=status, path=path, package_path=name, **info(bodies[name])))
    if not REQUIRED <= bodies.keys():
        raise ValueError('CALENDAR_COLLECTION_PRODUCTION_FILES_MISSING')
    policy = policy_manifest(source, effective_from)
    bodies['runtime.py'] = patch_runtime(bodies['runtime.py'])
    bodies['observer_runtime.py'] = patch_reader(bodies['observer_runtime.py'], 'runtime')
    bodies['backup_runtime.py'] = patch_reader(bodies['backup_runtime.py'], 'feature')
    # Any wrapper with a literal FILES assignment receives the complete exact set.
    for name in ('runtime.py', 'observer_runtime.py', 'backup_runtime.py', 'intraday_runtime.py'):
        tree = ast.parse(bodies[name])
        if any(isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'FILES'
                for target in node.targets) for node in tree.body):
            bodies[name] = patch_file_list(bodies[name], bodies)
    for name, body in bodies.items():
        if len(body) > 1048576:
            raise ValueError('NATIVE_FILE_BOUND')
        if name.endswith('.py'):
            ast.parse(body, filename=name)
    manifest.update(kind=KIND, source_commit=source, calendar_collection_policy=policy,
        files={name: info(body) for name, body in sorted(bodies.items())})
    changed_keys = {'kind', 'source_commit', 'files', POLICY_FIELD}
    if any(manifest[key] != old[key] for key in old if key not in changed_keys):
        raise ValueError('PREDECESSOR_SCOPE_CHANGED')
    manifest_raw = canonical(manifest)
    target = output / ('calendar-schedule-' + source)
    configs = output / ('calendar-collection-policy-draft-' + source)
    policy_raw = canonical(policy)
    actual = [dict(path=name, **info(body)) for name, body in sorted(bodies.items())
        if name not in old['files'] or info(body) != old['files'][name]]
    package = dict(state='LOCAL_CANDIDATE_BUILT_NOT_STAGED', source_commit=source,
        predecessor_source_commit=BASE_SOURCE, predecessor_manifest_sha256=PRIOR_MANIFEST_SHA,
        kind=KIND, manifest_sha256=digest(manifest_raw), native_files=len(bodies),
        local_release=str(target), local_policy_draft=str(configs / POLICY_FILE),
        policy_file={POLICY_FILE: info(policy_raw)}, calendar_collection_policy=policy,
        repository_overlay=changes, actual_changed_files=actual,
        preserved_manifest_keys=sorted(set(old) - changed_keys),
        role_count=7, role_loaders=ROLE_LOADERS,
        additional_observer_modes=['backup-finish', 'probe'],
        prepared_graph_only='policy installed from manifest before resource/graph; config and DB intentionally omitted',
        backup_metadata=dict(contract='PERSONAL includes all jobs_systemsetting rows',
            preserved='old scopes, both monthly fee progress settings and calendar-bound-collection-v2 setting',
            real_backup_executed=False, real_restore_executed=False),
        source_http=0, host_operations=0, crypto=False, migration_executed=False,
        controller_created=False, stage_created=False)
    clean_head(source)
    output = output_path(output)
    output.mkdir(parents=True)
    for directory, contents in ((target, {**bodies, 'manifest.json': manifest_raw}),
            (configs, {POLICY_FILE: policy_raw})):
        directory.mkdir()
        for name, body in contents.items():
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(body)
            if regular(path) != body:
                raise ValueError('LOCAL_READBACK_MISMATCH')
    with (output / 'package.json').open('xb') as stream:
        stream.write(canonical(package))
    return package


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--effective-from', required=True)
    parser.add_argument('--output', '--output-dir', dest='output', type=Path, required=True)
    parser.add_argument('--prior', type=Path, default=DEFAULT_PRIOR)
    args = parser.parse_args()
    result = build(args.source, args.effective_from, args.output, args.prior)
    print(json.dumps({key: result[key] for key in ('state', 'source_commit', 'manifest_sha256', 'local_release', 'local_policy_draft')}))


if __name__ == '__main__':
    main()
