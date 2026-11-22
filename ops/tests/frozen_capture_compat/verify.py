"""Exercise four November 22 frozen captures and two newer policy-version controls.

Run with the backend test interpreter. Only synthetic inputs and private temporary
directories are used. Both original and restored data must match the writer's complete
publication fingerprint for the candidate. The old role reproduces four known differences.
"""
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / 'ops/server'))
from role_baseline import Baseline
sys.path.insert(0, str(REPO / 'ops/server/quality_release'))
import build_support
from publish import build_roles, files_changed, placement

WRITER = 'c5ce28daebe0a3fd3b12195c7d369a77b7f41974'
SOURCE_BASE = '20ba6fb0da0d12da666168ae08d63fa93d5efa1e'
CANDIDATE = '24f14ace044b9ad737e704bdadd34a4c24498388'
READER = '2da11f3d63b90f598028b5513944b7059e8063c5a1e514fd7d5e7e7913fda2f6'
APPS = {'accounts', 'api', 'authentication', 'backup', 'calculation', 'config',
        'core', 'history', 'jobs', 'market', 'risk', 'strategy'}
EXPECTED = {
    'cash': {'replay_error': 'Input reference is absent from explicit context.',
             'errors': ['PERSONAL cashflow calculation closure differs.', 'Cashflow event context references differ']},
    'plan': {'rebalance_equal': False, 'financial_equal': True, 'publication_equal': False,
             'restored_publication_equal': False, 'export': 'READY', 'restore': 'PASS'},
    'coverage': {'rebalance_equal': True, 'financial_equal': False, 'publication_equal': False,
                 'restored_publication_equal': False, 'export': 'READY', 'restore': 'PASS'},
    'zero': {'replay_error': 'Reliable invested value requires market observation date.',
             'restored_replay_error': 'Reliable invested value requires market observation date.',
             'export': 'READY', 'restore': 'PASS'},
}
PASS = dict(rebalance_equal=True, financial_equal=True, publication_equal=True, restored_publication_equal=True,
            export='READY', restore='PASS')


def prepare(root):
    baseline = Baseline()
    dependency = baseline.index['roles']['backup_dependency']
    if dependency['manifest_sha256'] != READER:
        raise ValueError('The sealed backup dependency differs from this historical check.')
    base = baseline.index['base']['release'] + '/backend/'
    overlay = dependency['release'] + '/'
    for prefix in (base, overlay):
        for member, raw in baseline.tree.items():
            if not member.startswith(prefix):
                continue
            name = member[len(prefix):]
            if prefix == overlay:
                if name.partition('/')[0] not in APPS:
                    continue
                name = 'pam/' + name
            target = root / 'reader' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    for name, commit in (('writer', WRITER), ('writer-v2', CANDIDATE)):
        archive = subprocess.check_output(['git', '-C', str(REPO), 'archive', '--format=zip', commit, '--', 'backend'])
        with ZipFile(BytesIO(archive)) as source:
            source.extractall(root / name)
        tests = root / name / 'backend/tests'
        shutil.copyfile(HERE / 'writer_cases.py', tests / 'integration/test_frozen_capture_compat.py')
        shutil.copyfile(HERE / 'result_digest.py', tests / 'result_digest.py')
    # Use the production publisher's per-role merge against the exact old role.
    live = {'roles': {role: dict(root=build_support.ROOT + '/releases/' + item['release'],
                                 sha256=item['manifest_sha256']) for role, item in baseline.index['roles'].items()}}
    changes = files_changed(build_support, SOURCE_BASE, CANDIDATE)
    placements = {name: placement(name) for name in changes}
    _, data, patches = build_roles(build_support, baseline, live, changes, placements, 'backup',
                                   SOURCE_BASE, CANDIDATE, CANDIDATE[:16])
    shutil.copytree(root / 'reader', root / 'candidate')
    for change in patches['backup_dependency']:
        target = root / 'candidate/pam' / change['member']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data[change['body']])


def main():
    with tempfile.TemporaryDirectory(prefix='pam-frozen-capture-') as scratch:
        root = Path(scratch)
        prepare(root)
        env = dict(os.environ, PROBE_RESULTS=str(root), PAM_ENVIRONMENT='test',
                   PAM_DB_PATH=str(root / 'bootstrap.sqlite3'), DJANGO_SETTINGS_MODULE='pam.config.settings')
        env.pop('PAM_AUTH_DB_PATH', None)
        env.pop('PYTHONPATH', None)
        for writer, version in (('writer', '0'), ('writer-v2', '1')):
            subprocess.run([sys.executable, '-m', 'pytest', '-q', 'tests/integration/test_frozen_capture_compat.py'],
                           cwd=root / writer / 'backend', env=dict(env, PROBE_V2=version), check=True)
        for case in (*EXPECTED, 'cash-v2', 'coverage-v2'):
            source = root / (case + '.db')
            readers = [('reader', EXPECTED[case])] if case in EXPECTED else []
            for reader, expected in [*readers, ('candidate', PASS)]:
                # Each run owns a copy for its backup/restore receipts.
                target = root / (case + '-' + reader + '.db')
                shutil.copyfile(source, target)
                raw = subprocess.check_output([sys.executable, str(HERE / 'reader.py'), case, reader],
                                              cwd=root, env=env)
                result = json.loads(raw)
                print(case, reader, json.dumps(result, sort_keys=True), flush=True)
                if result != expected:
                    raise ValueError(f'{case} {reader}: reader outcome differs')


if __name__ == '__main__':
    main()
