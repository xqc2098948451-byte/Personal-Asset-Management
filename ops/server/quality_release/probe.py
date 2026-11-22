"""Run each candidate's native preflight and prove its patched Python import origins."""
import json
import os
from pathlib import Path
import sys

import native
from inventory import UNITS, check_binding, require, run


def display_launcher(root, seal):
    # snapshot_runtime installs the sealed risk overlay itself. Give it the same fresh
    # module graph it receives from systemd, with the native read-only connection guard.
    startup = ("import runpy,sys;sys.path.insert(0,sys.argv.pop(1));import native;"
               "native.environment();sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0],run_name='__main__')")
    raw = run([sys.executable, '-I', '-B', '-c', startup, str(Path(__file__).absolute().parent),
               str(root/'snapshot_runtime.py'), seal, 'probe'], timeout=150)
    proof = json.loads(raw.splitlines()[-1]) if raw.strip() else {}
    require(proof.get('mode') == 'probe' and proof.get('applied') is True and proof.get('feature') is True
            and proof.get('approved_graph') is True and isinstance(proof.get('routes'), int) and proof['routes'] > 0,
            'DISPLAY_NATIVE_PROBE')
    return proof


def main():
    role, location, seal, args = sys.argv[1:]
    root = Path(location)
    args = json.loads(args)
    check_binding({'root': location, 'sha256': seal})
    native.environment()
    changes = args['changes']
    if args.get('venv_python'):
        require(sys.executable == args['venv_python'], 'PROBE_INTERPRETER')
    if role in ('monitor', 'backup_finish'):
        result = native.observer(role, root, seal, changes, drained=False)
    elif role == 'backup':
        # The wrapper always loads its own trial_v2 from the root, while its replay graph comes from dependency.
        inherited = [c for c in args['inherited'] if c['source'] not in
                     ('backup/trial_v2.py', 'config/trial_backup_bridge.py')]
        own = [c for c in changes if c['source'] != 'config/trial_backup_bridge.py']
        result = native.backup(root, seal, own, args['dependency'], inherited)
        if args.get('venv_python') or any(c['source'] == 'config/trial_backup_bridge.py' for c in changes):
            # The bridge is loaded under a private alias only by the 'bridge' native action.
            # Run that real dispatch with the final mutating action replaced by its origin proof.
            wrapper = native.module('_quality_bridge_probe', root / 'backup_runtime.py')
            observed = []
            def inspect(prior, argv, remaining):
                load = prior.load_file
                def check(name, path):
                    require(name == '_pam_original_backup_bridge', 'BRIDGE_ALIAS')
                    bridge = load(name, path)
                    require(Path(bridge.__file__).resolve() == root / 'trial_backup_bridge.py', 'BRIDGE_ORIGIN')
                    def verify_commands():
                        from uuid import UUID
                        mode = sys.argv[sys.argv.index('--mode') + 1]
                        child = bridge.child_argv(mode, str(UUID(int=1)), os.getpid())
                        worker = bridge.worker_argv(mode)
                        require(sys.executable in child and sys.executable in worker and
                                str(root/'backup_runtime.py') in child and str(root/'backup_runtime.py') in worker,
                                'BACKUP_CHILD_INTERPRETER')
                        observed.append(mode)
                    bridge.main = verify_commands
                    return bridge
                prior.load_file = check
                for mode in ('daily', 'weekly'):
                    prior.bridge(argv.manifest_sha, ['--mode', mode])
            sys.argv = [str(root / 'backup_runtime.py'), '--manifest-sha', seal, 'manage']
            wrapper.main(probe=inspect)
            require(observed == ['daily', 'weekly'], 'BRIDGE_PROBE')
    else:
        result = native.program(role, root, seal, changes)
        if role == 'display_snapshots':
            from django.db import connections
            connections.close_all()
            result['snapshot_launcher'] = display_launcher(root, seal)
        if role == 'intraday_reference':
            loader = native.module('_quality_intraday', root / 'intraday_runtime.py')
            expected = loader.unit_bodies(root, seal)
            g = Path(__file__).absolute().parent
            for name, text in expected.items():
                staged = g / 'after' / name
                require((staged if staged.exists() else UNITS/name).read_bytes() == text.encode(), 'INTRADAY_UNIT')
    print(json.dumps({'role': role, **result}, sort_keys=True))


if __name__ == '__main__':
    main()
