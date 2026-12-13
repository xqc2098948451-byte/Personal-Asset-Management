"""Rehearse the release boundary on synthetic files, with no host or service mutations."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

SRC = Path(__file__).resolve().parents[1] / 'server/quality_release'
sys.path.insert(0, str(SRC))
import environment
import guarded
import inventory
import model
import probe
import publish

# host's flock is Linux-only. Its configuration and phase functions can run on local fixtures.
if sys.platform == 'win32':
    import types
    with patch.dict(sys.modules, {'fcntl':types.ModuleType('fcntl')}):
        import host
else:
    import host


class QualityRelease(unittest.TestCase):
    def test_formal_backup_release_gate(self):
        import shutil
        import subprocess
        bash = shutil.which('bash')
        if sys.platform == 'win32':
            bash = r'C:\Program Files\Git\bin\bash.exe'
        if not bash or not Path(bash).exists():
            self.skipTest('Requires bash for the remote release fragment')
        script = (SRC.parents[1] / 'local/release_formal.ps1').read_text(encoding='utf8')
        gate = script[script.index('BACKUP_TIMER='):script.index('# Use the canonical directory')]
        self.assertLess(script.index('call_command("migrate"'), script.index('if plan:\n    Path(migrated).touch()'))
        self.assertLess(script.index('Path(migrated).touch()'), script.index(gate))
        stub = r'''
set -euo pipefail
REL=.
PY=simulate
MIGRATE_APPS=accounts
MIGRATED=missing
if [[ "$1" == 1 ]]; then MIGRATED=applied; fi
ENABLE_DAILY_BACKUP="$2"
state="$3"
reason="$4"
systemctl() { echo "$state"; }
simulate() {
    if [[ "$2" == - ]]; then python -B - "$3"; return; fi
    echo "$4" >> calls
    case "$4" in
        preflight)
            if [[ "$reason" == column || "$reason" == persistent || "$reason" == unrelated ]]; then
                printf '{"status":"PRECHECK_REFUSED","reason":"%s"}\n' "$failure"
                return 1
            fi
            echo '{"status":"PRECHECK_PASSED"}' ;;
        check-schema)
            if [[ "$reason" == schema ]]; then
                echo '{"status":"PRECHECK_REFUSED","reason":"FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED"}'
                return 1
            fi ;;
        refresh-schema)
            if [[ "$reason" != persistent ]]; then reason=ok; fi ;;
        *) exit 99 ;;
    esac
}
failure=FORMAL_SOURCE_COLUMN_PRIVILEGES_MISMATCH
if [[ "$reason" == unrelated ]]; then failure=FORMAL_SOURCE_CLUSTER_MISMATCH; fi
'''
        ready = ['preflight', 'check-schema']
        for applied, enable, state, reason, success, expected in [
            (0, 0, 'disabled', 'ok', True, []),
            (0, 1, 'disabled', 'ok', True, ready),
            (0, 0, 'enabled', 'ok', True, ready),
            (0, 0, 'enabled', 'column', False, ['preflight']),
            (0, 0, 'enabled-runtime', 'schema', False, ready),
            (1, 0, 'enabled', 'unrelated', False, ['preflight']),
            (1, 0, 'enabled', 'column', True, ['preflight', 'refresh-schema', *ready]),
            (1, 1, 'enabled', 'schema', True, [*ready, 'refresh-schema', *ready]),
            (1, 0, 'enabled', 'persistent', False, ['preflight', 'refresh-schema', 'preflight']),
        ]:
            with self.subTest(reason=reason, applied=applied), tempfile.TemporaryDirectory() as root:
                (Path(root) / 'applied').touch()
                calls = Path(root) / 'calls'
                calls.touch()
                result = subprocess.run([bash, '-c', stub+gate, 'test', str(applied), str(enable), state, reason],
                                        cwd=root, text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertEqual(calls.read_text().splitlines(), expected)

    def test_weekly_unit_reads_bound_bridge_runtime_and_preserves_other_fields(self):
        unit = b'[Service]\nRuntimeMaxSec=1900s\nTimeoutStopSec=30s\n'
        bridge = b'WEEKLY_UNIT_RUNTIME_MAX_SECONDS = 3960\n'

        self.assertEqual(host.weekly_restore_runtime(unit, b'legacy\n'), unit)
        self.assertEqual(host.weekly_restore_runtime(unit, bridge),
                         b'[Service]\nRuntimeMaxSec=3960s\nTimeoutStopSec=30s\n')
        with self.assertRaisesRegex(ValueError, 'WEEKLY_RUNTIME_UNIT'):
            host.weekly_restore_runtime(unit + b'RuntimeMaxSec=2000s\n', bridge)

    def test_only_reviewed_dividend_metadata_can_change_as_a_resource(self):
        name = 'market/data/dividend-benchmarks-v1.json'
        lib = Mock()
        lib.git.return_value = ('M\tbackend/pam/' + name).encode()
        self.assertEqual(publish.files_changed(lib, 'old', 'new'), {name: 'M'})
        repo = Path(__file__).resolve().parents[2]
        body = (repo / 'backend/pam' / name).read_bytes()
        model.validate_patch(name, body)
        for path, raw in ((name, b'{"test":true}'), ('market/data/fixtures.json', body),
                          ('market/migrations/0001.py', b'pass')):
            with self.subTest(path=path), self.assertRaises(ValueError):
                model.validate_patch(path, raw)

    def test_remote_error_shows_sealed_check_but_drops_arbitrary_messages(self):
        reason = b'ValueError: python_EXIT_1_NATIVE_RISK_ALREADY_IMPORTED.native_risk_overlay.py.17'
        self.assertEqual(publish.ssh_failure(1, reason), 'SSH_1_' + reason.split(b': ')[1].decode())
        self.assertEqual(publish.ssh_failure(1, b'ValueError: refused because user input has private content'), 'SSH_1')

    def test_display_launcher_starts_fresh_guarded_python_and_requires_native_receipt(self):
        from contextlib import redirect_stdout
        import io
        import subprocess
        import types
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'native.py').write_text("import os\ndef environment(): os.environ['TEST_READONLY']='yes'\n")
            (root/'snapshot_runtime.py').write_text(
                "import json,os,sys\nassert '_release_risk_bootstrap' not in sys.modules\n"
                "assert os.getenv('TEST_READONLY')=='yes' and sys.flags.isolated and sys.dont_write_bytecode\n"
                "assert sys.argv[1:]==['role-seal','probe']\n"
                "print(json.dumps(dict(mode='probe',applied=True,feature=True,approved_graph=True,routes=3)))\n")
            args = [str(root/'probe.py'),'display_snapshots',str(root),'role-seal',
                    json.dumps(dict(changes=[],venv_python=sys.executable))]
            sources = {'_release_risk_bootstrap': types.ModuleType('_release_risk_bootstrap'),
                       'django.db': types.SimpleNamespace(connections=Mock())}
            with patch.dict(sys.modules,sources), patch.object(sys,'argv',args), patch.object(probe,'check_binding'), \
                    patch.object(probe.native,'environment'), patch.object(probe,'__file__',str(root/'probe.py')), \
                    patch.object(probe.native,'program',return_value={'guards':2}) as program, \
                    patch.object(probe,'run',side_effect=subprocess.check_output), redirect_stdout(io.StringIO()) as out:
                probe.main()
                self.assertEqual(json.loads(out.getvalue())['snapshot_launcher']['routes'],3)
                program.assert_called_once_with('display_snapshots',root,'role-seal',[])
                with patch.object(probe,'run',return_value=b''):
                    with self.assertRaisesRegex(ValueError,'DISPLAY_NATIVE_PROBE'):
                        probe.display_launcher(root,'role-seal')

    def test_static_wave_never_scans_backend_migrations_or_dependency_locks(self):
        lib = Mock()
        lib.git.side_effect = AssertionError('unexpected backend Git diff')
        with patch.object(publish, 'files_changed', side_effect=AssertionError('backend migration scan')):
            self.assertEqual(publish.wave_sources(lib, 'static', 'base', 'source'), ({}, []))
        lib.git.assert_not_called()

    def test_static_drift_while_waiting_for_a_slot_prevents_switch(self):
        plan, staged = {'targets':{}}, {'configuration':{'Caddyfile':{}}}
        with patch.object(guarded, 'validate_prior', side_effect=[None, ValueError('UI_PREIMAGE')]), \
                patch.object(guarded, 'unit_proof'), patch.object(guarded, 'wait_slot'), \
                patch.object(guarded, 'install_configuration') as switch:
            with self.assertRaisesRegex(ValueError, 'UI_PREIMAGE'):
                guarded.apply(plan, staged, Mock())
            switch.assert_not_called()

    def test_runtime_origin_rejects_foreign_packages_python_and_outdated_git_lock(self):
        row = json.loads((SRC/'initial_environment.json').read_bytes())
        row['root'] += '-quality-' + 'a'*20
        row['locks'] = {name:'b'*64 for name in environment.LOCKS}
        prior = environment.runtime_signature(row)
        target = {name:'f'*64 for name in environment.LOCKS}
        environment.check_origin(row, prior, [row['locks'], target])
        environment.check_origin(row, prior, [target, row['locks']])
        with self.assertRaisesRegex(ValueError, 'GIT_RUNTIME_LOCK_PREIMAGE'):
            environment.check_origin(row, prior, [{name:'1'*64 for name in environment.LOCKS}, target])
        for drift in ({'distributions':{**row['distributions'], 'httpx':'9.1'}},
                      {'python':'3.13.17'}, {'installer_sha256':'d'*64}, {'locks': target}):
            with self.subTest(drift=tuple(drift)), self.assertRaisesRegex(ValueError, 'REGISTERED_RUNTIME_DRIFT'):
                environment.check_origin({**row, **drift}, prior, [])

    def test_versioned_builder_uses_active_runtime_and_identifies_python_changes(self):
        parent = json.loads((SRC/'initial_environment.json').read_bytes())
        parent['root'] += '-quality-' + 'a'*20
        spec = dict(wheels={'a.whl':{}}, lock_files={'requirements.lock':'x'})
        environment.bind_builder(spec, [parent])
        self.assertEqual(spec['builder']['root'], parent['root'])
        old_target = spec['root']
        upgraded = {**parent,'python':'3.13.17','base_executable_sha256':'1'*64}
        environment.bind_builder(spec, [upgraded])
        self.assertNotEqual(spec['root'], old_target)
        with self.assertRaisesRegex(ValueError, 'MIXED_INTERPRETER_BUILDERS'):
            environment.bind_builder(spec, [parent, upgraded])
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            spec['root'] = str(base/'venv-quality-00000000000000000001')
            with patch.object(environment, 'BASE', base), \
                    patch.object(environment, 'command', side_effect=RuntimeError('intercept creation')) as runner:
                with self.assertRaisesRegex(RuntimeError, 'intercept creation'):
                    environment.stage(spec, base, {}, 'localhost')
            self.assertEqual(Path(runner.call_args.args[0][0]), Path(upgraded['root'])/'bin/python')

    def test_registered_role_requires_coordinator_and_measured_witness_on_second_release(self):
        from types import SimpleNamespace
        row = json.loads((SRC/'initial_environment.json').read_bytes())
        row['root'] += '-quality-' + 'a'*20
        registered = environment.runtime_signature(row)
        registrations = {r:{'environment':registered} for r in model.SERVICE}
        coord = {'current_role_runtime':registrations.copy()}
        base = SimpleNamespace(index={'roles':registrations.copy()})
        live = {'roles':{r:{'venv':row['root']} for r in model.SERVICE}}
        args = SimpleNamespace(wave='service',wheels=True,venv_preimage=None,base='old',source='new')
        with patch.object(publish,'current_environment',return_value=row) as read, \
                patch.object(publish,'lock_state',return_value=registered['locks']):
            self.assertEqual(publish.runtime_parents(None, {}, args, base, live, coord), [row])
            read.assert_called_once_with(None, {}, row['root'])
            coord['current_role_runtime']['web'] = {}
            with self.assertRaisesRegex(ValueError, 'REGISTERED_ROLE_ENVIRONMENT_web'):
                publish.runtime_parents(None, {}, args, base, live, coord)

    def test_static_requires_complete_baseline_even_if_index_and_root_still_match(self):
        from copy import deepcopy
        members = {'index.html':model.fingerprint(b'old'), 'assets/legacy.js':model.fingerprint(b'app')}
        baseline = {'release':'ui-old','source_commit':'e'*40,'members':members}
        live = {'root':'/trial/releases/ui-old','members':deepcopy(members)}
        coord = {'frontend_index_sha256':members['index.html']['sha256'], 'frontend_source_commit':'e'*40}
        lib = Mock(ROOT='/trial')
        publish.static_parent(lib, baseline, live, coord)
        for name, value in [('assets/legacy.js', model.fingerprint(b'other')), ('assets/new.js',model.fingerprint(b'extra'))]:
            changed = deepcopy(live)
            changed['members'][name] = value
            with self.assertRaisesRegex(ValueError,'STATIC_BASELINE_PREIMAGE'):
                publish.static_parent(lib, baseline, changed, coord)
        with self.assertRaisesRegex(ValueError,'STATIC_BASELINE_PREIMAGE'):
            publish.static_parent(lib, baseline, live, {**coord,'frontend_index_sha256':'0'*64})

    def test_code_wave_clones_its_parent_preserves_unrelated_and_rejects_drift(self):
        old = {'root':'/a/site-1111111111111111-code', 'sha256':'a'*64}
        files = {'runtime.py':b"PIN='1111111111111111'\ndef verify(expected):pass\n",
                 'accounts/facts.py':b'x=1\n', 'other.py':b'unmodified=True\n'}
        manifest = {'files':{k:model.fingerprint(v) for k,v in files.items()}}
        changes = {'accounts/facts.py':(model.fingerprint(files['accounts/facts.py']), b'x=2\n'),
                   'accounts/dates.py':(None, b'day=4\n')}
        pin, built, raw = model.prepare_role('web', old, manifest, files, changes, '2'*16)
        self.assertEqual(built['other.py'], files['other.py'])
        self.assertIn(b'accounts/dates.py', built['runtime.py'])
        self.assertEqual(model.digest(raw), pin['sha256'])
        self.assertNotEqual(pin['root'], old['root'])
        with self.assertRaisesRegex(ValueError, 'PATCH_PREIMAGE'):
            model.prepare_role('web', old, manifest, files, {'other.py':(None,b'bad=1\n')}, '2'*16)

    def test_rebind_existing_versioned_backup_child_and_dependency(self):
        v1 = environment.OLD + '-quality-' + 'a'*20
        v2 = environment.OLD + '-quality-' + 'b'*20
        old = {'root':'/s/backup-1111111111111111-job', 'sha256':'2'*64, 'venv':v1}
        dep = {'root':'/s/dep1', 'sha256':'3'*64}
        new = {'root':'/s/dep2', 'sha256':'4'*64}
        files = {'backup_runtime.py':f"ROOT='1111111111111111'\nUP='{dep['root']}'\nPIN='{dep['sha256']}'\n".encode(),
                 'trial_backup_bridge.py':("P='runtime/" + v1.rsplit('/',1)[1] + "/bin/python'").encode()}
        manifest = {'files':{k:model.digest(v) for k,v in files.items()}, 'upstream_manifest_sha256':dep['sha256'],
                    'upstream_wrapper_sha256':'f'*64}
        _, built, raw = model.prepare_role('backup', old, manifest, files, {}, 'd'*16, (dep,new), v2)
        self.assertIn(b'/s/dep2', built['backup_runtime.py'])
        self.assertIn(v2.split('/')[-1].encode(), built['trial_backup_bridge.py'])
        self.assertEqual(json.loads(raw)['upstream_wrapper_sha256'], 'f'*64)
        self.assertTrue(all(isinstance(v,str) for v in json.loads(raw)['files'].values()))

    def test_static_carries_old_assets_and_rejects_hash_name_reuse(self):
        old = {'index.html':{'sha256':'a'}, 'assets/old.js':{'sha256':'b'}}
        current = {'index.html':{'sha256':'c'}, 'assets/new.js':{'sha256':'d'}}
        joined = model.static_bytes(old,current)
        self.assertEqual(joined['assets/old.js'],old['assets/old.js'])
        self.assertEqual(joined['index.html'],current['index.html'])
        with self.assertRaisesRegex(ValueError,'COLLISION'):
            model.static_bytes(old, {**current, 'assets/old.js':{'sha256':'e'}})

    def test_stage_preflight_static_runs_without_switch_and_apply_checks_both_seals(self):
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            stage = tmp/'quality-deadbeef00000001'
            stage.mkdir()
            plan = dict(release='deadbeef00000001', source='a'*40, targets={}, patches={},
                        before={'roles':{'scheduler':{}}}, ui={'index.html':'ui/index.html'})
            raw = model.packed(plan)
            (stage/'plan.json').write_bytes(raw)
            seal = model.digest(raw)
            receipt = dict(release=plan['release'],source=plan['source'],plan_sha256=seal,roles={},ui={'root':'ok'})
            with patch.object(host.inv,'CONFIG',tmp), patch.object(guarded,'STAGE',stage), \
                    patch.object(host.inv,'read',side_effect=lambda p,*a:p.read_bytes()), \
                    patch.object(guarded,'safety'), patch.object(guarded,'validate_prior'), \
                    patch.object(guarded,'unit_proof'), patch.object(guarded,'state_reader'), \
                    patch.object(guarded,'load_staged',return_value=receipt), patch.object(guarded,'apply') as switch:
                with self.assertRaisesRegex(ValueError,'PLAN_SEAL'):
                    host.run('apply','0'*64,'1'*64)
                proof = host.run('preflight',seal,'1'*64)
                self.assertEqual(proof,{'proofs':{}, 'staged_sha256':'1'*64})
                switch.assert_not_called()
                host.run('apply',seal,'1'*64)
                switch.assert_called_once()

    def test_static_local_claim_uncertain_apply_retained_then_readback(self):
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            plan = dict(release='1111111111111111',source='a'*40,targets={},patches={},ui={'index.html':'ui/index.html'},
                        before={'roles':{},'ui':{'root':'old'},'caddy':{'sha256':'before'}},
                        coord_before={'roles':{'frontend':{}},'frontend':{}})
            raw = model.packed(plan)
            path = tmp/model.digest(raw); path.mkdir()
            (path/'plan.json').write_bytes(raw)
            staged = dict(plan_sha256=path.name,roles={},ui={'root':'new','members':{'index.html':{'sha256':'index'}}},
                          configuration={'Caddyfile':{'after':'after'}})
            sr = model.packed(staged); (path/'staged.json').write_bytes(sr)
            (path/'preflight.json').write_bytes(model.packed({'staged_sha256':model.digest(sr),'proofs':{}}))
            coord = {k:None for k in publish.FLAGS}
            coord.update(deployment_window='RELEASED',serial_deployment_window='RELEASED',current_role_runtime={'frontend':{}})
            state = tmp/'coordination.json'; state.write_bytes(model.packed(coord))
            lib = Mock(COORD=state)
            lib.coordination.side_effect = lambda:(state.read_bytes(),json.loads(state.read_bytes()))
            args = Mock(candidate=path,seal=path.name,staged_sha=model.digest(sr),action='apply')
            with patch.object(publish,'coord_side'), patch.object(publish,'remote',side_effect=TimeoutError):
                with self.assertRaises(TimeoutError):
                    publish.phase(lib,args)
            self.assertEqual(json.loads(state.read_bytes())['quality_release_lease']['mode'],'apply')
            args.action='readback-new'
            with patch.object(publish,'remote',return_value={'roles':{},'https':'alive'}):
                publish.phase(lib,args)
            finished = json.loads(state.read_bytes())
            self.assertEqual(finished['frontend_ui_root'],'new')
            self.assertEqual(finished['serial_deployment_window'],'RELEASED')

            args.action = 'apply'
            with patch.object(publish, 'coord_side'), \
                    patch.object(publish, 'remote', return_value={'roles': {}, 'https': 'alive'}) as remote:
                publish.phase(lib, args, hold_for_record=True)
            self.assertEqual(remote.call_count, 1)
            pending = json.loads(state.read_bytes())
            self.assertTrue(publish.owns_window(pending, path.name))
            self.assertEqual(pending['quality_release_lease']['mode'], 'record')

    def test_rollout_resumes_uncertain_activation_by_readback_only(self):
        import release_baselines as ledger
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            plan = {'wave': 'static', 'targets': {}, 'ui': {'index.html': 'ui/index.html'}}
            raw = model.packed(plan)
            seal = model.digest(raw)
            candidate = root / seal
            candidate.mkdir()
            (candidate / 'plan.json').write_bytes(raw)
            (candidate / 'staged.json').write_bytes(b'staged')
            state = root / 'coordination.json'
            state.write_bytes(b'{}')
            lib = Mock(COORD=state)
            lib.coordination.side_effect = lambda: (state.read_bytes(), json.loads(state.read_bytes()))
            original, coord = lib.coordination()
            publish.claim(lib, original, coord, seal, plan, 'apply', hold_for_record=True)
            phases = []

            def phase(_lib, args, **options):
                phases.append(args.action)
                (candidate / 'readback-new.json').write_bytes(b'{"https":"alive"}')
                original, coord = lib.coordination()
                coord['quality_release_lease']['mode'] = 'record'
                publish.cas(state, original, coord)

            inventory_path = root / 'independent.json'
            with patch.object(publish, 'phase', side_effect=phase), \
                    patch.object(ledger, 'capture_readback',
                                 side_effect=lambda *args, **kwargs: inventory_path.write_bytes(b'{}')), \
                    patch.object(ledger, 'append_record', return_value='record'):
                publish.rollout(lib, candidate, seal, root, inventory_path)
            self.assertEqual(phases, ['readback-new'])
            self.assertEqual((candidate / 'apply.json').read_bytes(), b'{"https":"alive"}')
            self.assertNotIn('quality_release_lease', json.loads(state.read_bytes()))

    def test_rollout_carries_seals_through_each_phase_and_records_actual_inventory(self):
        import release_baselines as ledger
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            plan = {'wave': 'static', 'targets': {}, 'ui': {'index.html': 'ui/index.html'}}
            raw = model.packed(plan)
            seal = model.digest(raw)
            candidate = root / seal
            candidate.mkdir()
            (candidate / 'plan.json').write_bytes(raw)
            state = root / 'coordination.json'
            state.write_bytes(b'{}')
            lib = Mock(COORD=state)
            lib.coordination.side_effect = lambda: (state.read_bytes(), json.loads(state.read_bytes()))
            phases = []
            inventory_path = root / 'independent.json'
            staged = model.packed({'plan_sha256': seal, 'roles': {}})

            def phase(_lib, args, **options):
                phases.append((args.action, args.seal, args.staged_sha))
                self.assertFalse(inventory_path.exists())
                if args.action == 'stage':
                    (candidate / 'staged.json').write_bytes(staged)
                if args.action == 'apply':
                    (candidate / 'apply.json').write_bytes(b'{"https":"alive"}')
                    original, coord = lib.coordination()
                    self.assertTrue(options['hold_for_record'])
                    publish.claim(lib, original, coord, seal, plan, 'record', hold_for_record=True)

            def capture(_candidate, output, _store, *, recording_seal):
                self.assertEqual(recording_seal, seal)
                _, coord = lib.coordination()
                self.assertTrue(publish.owns_window(coord, seal))
                self.assertEqual(coord['quality_release_lease']['mode'], 'record')
                with self.assertRaisesRegex(ValueError, 'COMPETING_DEPLOYMENT'):
                    publish.build_support.clear(coord)
                output.write_bytes(b'{"live":true}')

            with patch.object(publish, 'phase', side_effect=phase), \
                    patch.object(publish, 'coord_side'), \
                    patch.object(ledger, 'capture_readback', side_effect=capture) as readback, \
                    patch.object(ledger, 'append_record', return_value='record') as record:
                publish.rollout(lib, candidate, seal, root, inventory_path)
                readback.assert_called_once_with(candidate, inventory_path, root, recording_seal=seal)
                record.assert_called_once_with(candidate, {'live': True})
                # A restart still reads a fresh inventory, without running
                # any phase against the live release a second time.
                publish.rollout(lib, candidate, seal, root, inventory_path)
                self.assertEqual(readback.call_count, 2)
                self.assertNotEqual(readback.call_args.args[1], inventory_path)
                self.assertEqual(record.call_count, 2)
            staged_sha = model.digest(staged)
            self.assertEqual(phases, [('stage', seal, None), ('preflight', seal, staged_sha),
                                      ('apply', seal, staged_sha)])
            self.assertNotIn('quality_release_lease', json.loads(state.read_bytes()))

    def test_cutover_rechecks_live_activity_after_slow_preimage_validation(self):
        with patch.object(guarded, 'validate_prior'), patch.object(guarded, 'unit_proof'), \
                patch.object(guarded, 'wait_slot', return_value={'generation': 10}), \
                patch.object(guarded, 'safe_slot', side_effect=ValueError('SYSTEMD_ACTIVITY')) as slot, \
                patch.object(guarded, 'install_configuration') as switch:
            state = Mock()
            with self.assertRaisesRegex(ValueError, 'SYSTEMD_ACTIVITY'):
                guarded.apply({}, {'configuration': {'Caddyfile': {}}}, state)
            slot.assert_called_once_with(state, drained=False)
            switch.assert_not_called()

    def test_stage_retry_reads_existing_receipt_without_recharging_capacity(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            raw = b'persisted stage'
            (root / 'staged.json').write_bytes(raw)
            with patch.object(guarded, 'STAGE', root), patch.object(guarded, 'validate_prior'), \
                    patch.object(guarded, 'unit_proof'), patch.object(inventory, 'read', side_effect=Path.read_bytes), \
                    patch.object(guarded, 'load_staged', return_value={'roles': {}}) as read, \
                    patch.object(host, 'reserve_capacity') as capacity:
                plan = {'targets': {}}
                self.assertEqual(host.stage(plan, 'plan'), {'roles': {}})
                read.assert_called_once_with(plan, 'plan', model.digest(raw))
                capacity.assert_not_called()

    def test_drained_scheduler_is_not_restarted_when_protection_appears(self):
        for reason in ('PROTECTION_ACTIVE', 'WORKER_ACTIVITY'):
            with self.subTest(reason=reason), patch.object(guarded, 'validate_prior'), \
                    patch.object(guarded, 'unit_proof'), patch.object(guarded, 'wait_slot',
                        side_effect=[{'generation': 10}, {'generation': 10}, ValueError(reason)]) as wait, \
                    patch.object(guarded, 'safe_slot', side_effect=ValueError(reason)), \
                    patch.object(guarded, 'create'), patch.object(guarded, 'ctl'), patch.object(guarded, 'wait_drained'), \
                    patch.object(guarded, 'start_scheduler') as start, \
                    patch.object(guarded, 'install_configuration') as switch:
                with self.assertRaisesRegex(ValueError, reason):
                    guarded.apply({}, {'configuration': {guarded.SCHEDULER: {}}}, Mock())
                switch.assert_not_called()
                start.assert_not_called()
                self.assertFalse(wait.call_args.kwargs['scheduler_change'])
                self.assertTrue(wait.call_args.kwargs['drained'])
                self.assertEqual(wait.call_args_list[0].kwargs['deadline'], wait.call_args_list[1].kwargs['deadline'])

    def test_capacity_checks_both_private_quota_and_disk_floor_with_the_reserve(self):
        import readiness
        limits = {'code_bytes': 20, 'private_bytes': 30, 'minimum_free_bytes': 10}
        measured = {'code_bytes': 1, 'private_bytes': 20, 'free_bytes': 21}
        self.assertTrue(readiness.capacity_result(measured, limits, 10)['ready'])
        self.assertFalse(readiness.capacity_result(measured, limits, 11)['ready'])
        self.assertFalse(readiness.capacity_result({**measured, 'free_bytes': 19}, limits, 10)['ready'])
        self.assertFalse(readiness.capacity_result({**measured, 'private_bytes': 30}, limits, 0)['ready'])

    def test_migration_preparation_requires_recovery_of_current_ciphers_and_snapshot(self):
        from datetime import datetime, timezone
        import readiness
        now = datetime(2026, 11, 24, tzinfo=timezone.utc)
        earlier = '2026-11-23T22:00:00+00:00'
        point = {'personal_backup_id': 'person', 'backup_id': 'market', 'snapshot_id': 'snapshot',
                 'source_snapshot_sha256': 's', 'personal_hash': 'p', 'market_hash': 'm',
                 'personal_cipher': {'cipher_sha256': '1'}, 'cipher': {'cipher_sha256': '2'},
                 'snapshot_at': earlier}
        proof = {'personal_backup_id': 'person', 'market_backup_id': 'market', 'snapshot_id': 'snapshot',
                 'source_snapshot_sha256': 's', 'personal_hash': 'p', 'market_hash': 'm',
                 'personal_cipher_sha256': '1', 'market_cipher_sha256': '2',
                 'checked_at': '2026-11-23T23:00:00+00:00'}
        status = {'daily_status': 'CURRENT', 'restore_status': 'VERIFIED',
                  'last_encrypted_restore_at': proof['checked_at']}
        self.assertTrue(readiness.current_pair(point, proof, status, now))
        self.assertFalse(readiness.current_pair(point, {**proof, 'market_cipher_sha256': 'other'}, status, now))
        self.assertFalse(readiness.current_pair(point, proof, {**status, 'daily_status': 'FAILED'}, now))
        self.assertFalse(readiness.current_pair(point, proof, status, datetime(2026, 11, 23, tzinfo=timezone.utc)))

    def test_unit_proof_accepts_loaded_oneshot_before_its_main_pid_exists(self):
        root = str(inventory.RELEASES) + '/monitor'
        role = {'root': root, 'sha256': 'a' * 64, 'venv': environment.OLD}
        state = {'ExecStart': environment.OLD + '/bin/python ' + root + '/observer_runtime.py --manifest-sha ' + role['sha256'],
                 'ActiveState': 'activating', 'MainPID': '0'}
        with patch.object(inventory, 'SIMPLE', {guarded.MONITOR: 'monitor'}), \
                patch.object(inventory, 'MAINTENANCE', ()), patch.object(inventory, 'TIMERS', ()), \
                patch.object(inventory, 'properties', return_value=state), \
                patch.object(inventory, 'ctl', return_value='active'):
            guarded.unit_proof({'before': {'roles': {'monitor': role}}}, {}, new=False)

    def test_scheduler_window_skips_process_and_database_probes_before_it_opens(self):
        from datetime import datetime
        outside = datetime.fromisoformat('2026-11-24T08:06:47+08:00')
        read_state = Mock()
        with patch.object(guarded, 'datetime') as clock, patch.object(guarded, 'safety'), \
                patch.object(guarded, 'inactive', return_value=False) as process:
            clock.now.return_value = outside
            with self.assertRaisesRegex(ValueError, 'BETWEEN_SLOTS'):
                guarded.safe_slot(read_state, scheduler_change=True)
            process.assert_not_called()
            read_state.assert_not_called()

    def test_substitutes_both_backup_unit_bindings_without_other_changes(self):
        a={'root':'/old/a','sha256':'1'*64}; b={'root':'/old/b','sha256':'2'*64}
        aa={'root':'/new/a','sha256':'3'*64}; bb={'root':'/new/b','sha256':'4'*64}
        raw = ("ExecStart=/old/a " + a['sha256'] + "\nExecStopPost=/old/b " + b['sha256'] +
               "\nMemoryMax=64M\n").encode()
        out=model.unit_bytes(raw, [(a,aa),(b,bb)])
        self.assertIn(b'ExecStopPost=/new/b',out)
        self.assertIn(b'MemoryMax=64M',out)
        self.assertEqual(model.unit_bytes(out,[(aa,a),(bb,b)]),raw)
        with self.assertRaisesRegex(ValueError,'UNIT_BINDINGS'):
            model.unit_bytes(out,[(a,aa)])

    def test_lock_requires_exact_distribution_and_wheel_digest(self):
        from zipfile import ZipFile
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)
            locks={}
            for name,loc in (('certifi','requirements.lock'),('psycopg_binary','requirements-postgresql.lock')):
                f=path/(name+'-1.0-py3-none-any.whl')
                with ZipFile(f,'w') as z: z.writestr('test',b'data')
                locks[loc]=(name+'==1.0 --hash=sha256:'+model.digest(f.read_bytes())+'\n').encode()
            spec=environment.wheel_spec(locks,path)
            self.assertEqual(len(spec['wheels']),2)
            environment.bind_builder(spec, [json.loads((SRC/'initial_environment.json').read_bytes())])
            self.assertTrue(spec['root'].startswith(environment.OLD+'-quality-'))
            f.write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError,'WHEEL_HASH'):
                environment.wheel_spec(locks,path)

    def test_python_binding_requires_one_versioned_interpreter(self):
        root=environment.OLD+'-quality-'+'f'*20
        self.assertEqual(inventory.python_root('path='+root+'/bin/python ; argv[]='+root+'/bin/python -I'),root)
        with self.assertRaisesRegex(ValueError,'PYTHON_BINDING'):
            inventory.python_root(environment.OLD+'/bin/python '+root+'/bin/python')


if __name__ == '__main__':
    unittest.main()
