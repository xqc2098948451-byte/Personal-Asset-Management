"""Git, frontend build, coordination read and SSH transport for the trial publisher."""
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from model import digest, fingerprint, require

REPO = Path(__file__).resolve().parents[3]
BASE = None
COORD = None
ROOT = '/home/pamtest/pam-wu040'
PYTHON = ROOT + '/runtime/venv/bin/python'
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=8',
       os.environ.get('PAM_TRIAL_SSH_ALIAS', 'tencent-pam')]
ACTIVE_FLAGS = ('root_active', 'backend_controller_in_flight', 'frontend_controller_in_flight', 'current_deployment_owner')


def git(*argv, timeout=45):
    checked = subprocess.run(['git', *argv], capture_output=True, cwd=REPO, timeout=timeout, check=True)
    return checked.stdout


def ssh(command, *, payload=None, timeout=35):
    return subprocess.run([*SSH, shlex.join(command)], input=payload, capture_output=True, timeout=timeout)


def coordination():
    raw = COORD.read_bytes()
    return raw, json.loads(raw)


def clear(coord):
    require(coord['serial_deployment_window'] == 'RELEASED' and coord['deployment_window'] == 'RELEASED' and
            not any(coord.get(k) for k in ACTIVE_FLAGS), 'COMPETING_DEPLOYMENT')


def role_pins(live, coord):
    runtimes = coord['current_role_runtime']
    for role, binding in live['roles'].items():
        known = runtimes[role]
        require((binding['root'], binding['sha256']) == (known['release_root'], known['manifest_sha256']),
                f'COORDINATION_ROLE_{role}')
    require(live['ui']['root'] == runtimes['frontend']['release_root'] == coord['frontend_release_root'] and
            live['caddy']['sha256'] == runtimes['frontend']['Caddyfile_sha256'], 'COORDINATION_UI')


def blob(commit, name):
    object_id = git('rev-parse', '--verify', f'{commit}:{name}').decode().strip()
    require(re.fullmatch('[a-f0-9]{40}', object_id), 'GIT_BLOB_ID')
    return object_id, git('cat-file', 'blob', object_id)


def node_versions(node, npm_cli, scratch):
    node_version = subprocess.check_output([node, '--version'], cwd=scratch, text=True).strip()
    npm_version = subprocess.check_output([node, npm_cli, '--version'], cwd=scratch, text=True).strip()
    require(node_version.startswith('v24.') and npm_version == '11.19.0', 'FRONTEND_TOOLCHAIN')
    return dict(node=node_version, npm=npm_version)


def frontend(source, known_source, scratch, node, npm_cli):
    if not git('diff', '--name-only', BASE, source, '--', 'frontend'):
        return {}, {}, None
    require(node and npm_cli, 'NODE24_AND_NPM11_19_REQUIRED')
    git('merge-base', '--is-ancestor', known_source, source)
    fixtures = ('backend/pam/market/data/all-confirmed-funds-v1.json',
                'backend/tests/fixtures/gold-fund-pool-v1.json')
    files = git('archive', '--format=zip', source, 'frontend', *fixtures)
    with ZipFile(io.BytesIO(files)) as archive:
        archive.extractall(scratch)
    project = scratch / 'frontend'
    versions = node_versions(node, npm_cli, project)
    # Use npm's pinned CLI directly and its normal lockfile integrity checks.
    env = dict(os.environ)
    env['PATH'] = str(Path(node).resolve().parent) + os.pathsep + env['PATH']
    for argv in (('ci', '--no-audit', '--no-fund', '--prefer-offline'), ('run', 'build')):
        result = subprocess.run([node, npm_cli, *argv], cwd=project, env=env, capture_output=True, timeout=360)
        (scratch / f'npm-{argv[0]}.stdout').write_bytes(result.stdout)
        (scratch / f'npm-{argv[0]}.stderr').write_bytes(result.stderr)
        require(result.returncode == 0, f'FRONTEND_{argv[0].upper()}_{result.returncode}')
    output = project / 'dist'
    data, static = {}, {}
    for path in sorted(output.rglob('*')):
        if path.is_file():
            name = path.relative_to(output).as_posix()
            require(name == 'index.html' or name.startswith('assets/'), 'STATIC_SCOPE')
            static[name] = 'ui/' + name
            data[static[name]] = path.read_bytes()
    require('index.html' in static and set(static) != {'index.html'}, 'STATIC_BUILD_INCOMPLETE')
    metadata = dict(commit=source, tree=git('rev-parse', source + ':frontend').decode().strip(),
                    previous_commit=known_source,
                    changed_paths=git('diff', '--name-only', known_source, source, '--', 'frontend').decode().splitlines(),
                    lock_sha256=digest((project / 'package-lock.json').read_bytes()), versions=versions,
                    build_fixtures={name: fingerprint((scratch / name).read_bytes()) for name in fixtures})
    return data, static, metadata


def zip_bytes(data):
    with io.BytesIO() as out:
        from zipfile import ZipInfo
        with ZipFile(out, 'w', compression=ZIP_DEFLATED) as archive:
            for name, body in sorted(data.items()):
                require(len(body) <= 16 * 1024**2, 'PAYLOAD_LIMIT')
                info = ZipInfo(name)
                info.compress_type = ZIP_DEFLATED
                archive.writestr(info, body)
        return out.getvalue()
