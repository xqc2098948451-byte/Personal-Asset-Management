"""Rehearse the release boundary on synthetic files, with no host or service mutations."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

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
    def upload_candidate(self, root, members, *, ui, patch_source='accounts/facts.py', wheel=None,
                         wheel_name='example-1.0-py3-none-any.whl'):
        scripts = {name: (SRC/name).read_bytes() for name in publish.SCRIPTS}
        patches = [{'source': patch_source, 'member': patch_source, 'body': name,
                    'new': model.fingerprint(body)} for name, body in members.items() if name.startswith('patch/')]
        payload = publish.build_support.zip_bytes(members)
        plan = dict(release='a'*16, scripts={name:model.fingerprint(body) for name, body in scripts.items()},
                    targets={}, before={}, ui=ui, patches={'web':patches} if patches else {},
                    payload={'bytes':model.fingerprint(payload),
                             'members':{name:model.fingerprint(body) for name, body in members.items()}})
        archive = root/'dependency.whl'
        if wheel:
            with ZipFile(archive, 'w') as zipped:
                for name, body in wheel.items():
                    zipped.writestr(name, body)
            plan['venv'] = {'wheels':{wheel_name:model.fingerprint(archive.read_bytes())},
                            'expanded':sum(map(len, wheel.values()))}
        raw = model.packed(plan)
        seal = model.digest(raw)
        candidate = root/seal
        candidate.mkdir()
        for name, body in {**scripts, 'plan.json':raw, 'payload.zip':payload}.items():
            (candidate/name).write_bytes(body)
        if wheel:
            (candidate/'wheels').mkdir()
            archive.rename(candidate/'wheels'/wheel_name)
        return candidate, seal

    def test_stage_stops_before_window_or_ssh_for_out_of_scope_artifacts(self):
        index = 'ui/index.html'
        asset = 'ui/assets/index-BQ.js'
        patch_code = b'x = 1\n'
        patch_member = 'patch/' + model.digest(patch_code)
        cases = [
            ('test module', {patch_member:patch_code}, {}, 'accounts/test_facts.py', None, 'test_facts.py'),
            ('browser test bundle', {index:b'html', 'ui/assets/holding.spec.js':b'export {};'},
             {'index.html':index, 'assets/holding.spec.js':'ui/assets/holding.spec.js'},
             'accounts/facts.py', None, 'holding.spec.js'),
            ('browser test runner config', {index:b'html', 'ui/assets/playwright.config.js':b'export {};'},
             {'index.html':index, 'assets/playwright.config.js':'ui/assets/playwright.config.js'},
             'accounts/facts.py', None, 'playwright.config.js'),
            ('test data', {index:b'html', 'ui/assets/fixtures/gold.json':b'{}'},
             {'index.html':index, 'assets/fixtures/gold.json':'ui/assets/fixtures/gold.json'},
             'accounts/facts.py', None, 'fixtures/gold.json'),
            ('history rehearsal', {index:b'html', 'ui/assets/history-rehearsal-20261113.json':b'{}'},
             {'index.html':index, 'assets/history-rehearsal-20261113.json':'ui/assets/history-rehearsal-20261113.json'},
             'accounts/facts.py', None, 'history-rehearsal'),
            ('unreferenced member', {index:b'html', asset:b'export {};'}, {'index.html':index},
             'accounts/facts.py', None, 'RELEASE_PAYLOAD_SCOPE'),
            ('dependency tests', {patch_member:patch_code}, {}, 'accounts/facts.py',
             {'example/tests/test_core.py':b'assert False'}, 'example/tests/test_core.py'),
            ('nested archive in a dependency', {patch_member:patch_code}, {}, 'accounts/facts.py',
             {'example/data/replay.zip':b'data'}, 'example/data/replay.zip'),
            ('SQLite data with a misleading suffix',
             {index:b'html', 'ui/assets/state.json':b'SQLite format 3\x00'},
             {'index.html':index, 'assets/state.json':'ui/assets/state.json'},
             'accounts/facts.py', None, 'state.json'),
            ('compressed data with a misleading suffix', {patch_member:patch_code}, {}, 'accounts/facts.py',
             {'example/state.json':b'\x1f\x8b\x08\x00'}, 'example/state.json'),
        ]
        for kind, members, ui, source, wheel, reason in cases:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as work:
                candidate, seal = self.upload_candidate(Path(work), members, ui=ui, patch_source=source, wheel=wheel)
                lib = Mock()
                lib.coordination.side_effect = AssertionError('touched deployment window before validating package')
                with self.assertRaisesRegex(ValueError, reason):
                    publish.phase(lib, SimpleNamespace(candidate=candidate, seal=seal, action='stage'))
                lib.ssh.assert_not_called()

    def test_verify_artifacts_accepts_runtime_code_assets_and_wheel_offline(self):
        code = b'def record(): return 1\n'
        members = {'patch/' + model.digest(code):code, 'ui/index.html':b'<html/>',
                   'ui/assets/history-report.js':b'export {};'}
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path, seal = self.upload_candidate(
                root, members, ui={'index.html':'ui/index.html', 'assets/history-report.js':'ui/assets/history-report.js'},
                patch_source='config/trial_evidence.py',
                wheel={'example/__init__.py':b'VERSION = 1\n', 'example/zoneinfo/Etc/GMT+1':b'TZif',
                       'example-1.0.dist-info/RECORD':b''},
                wheel_name='example-1.0+runtime-py3-none-any.whl',
            )
            proof = subprocess.run(
                [sys.executable, '-B', str(SRC/'publish.py'), '--store', str(root/'absent'),
                 'verify-artifacts', str(path), seal], capture_output=True, text=True
            )
            self.assertEqual(proof.returncode, 0, proof.stderr)
            self.assertEqual(json.loads(proof.stdout), {'plan':seal, 'payload_members':3, 'wheels':1})

    def test_artifact_check_accepts_a_dependency_only_wave(self):
        with tempfile.TemporaryDirectory() as work:
            candidate, seal = self.upload_candidate(
                Path(work), {}, ui={}, wheel={'example/__init__.py':b'VERSION = 1\n'},
            )
            args = SimpleNamespace(candidate=candidate, seal=seal)
            path, raw, _, plan = publish.reviewed_plan(args)
            upload = json.loads(publish.upload_bytes(path, plan, raw, 'stage'))
            self.assertEqual(list(upload['_wheels']), ['example-1.0-py3-none-any.whl'])

    def test_release_stage_can_reconcile_an_old_candidate_without_reuploading_its_artifacts(self):
        with tempfile.TemporaryDirectory() as work:
            candidate, seal = self.upload_candidate(
                Path(work), {'ui/index.html':b'html'}, ui={'index.html':'ui/index.html'},
                wheel={'example/tests/test_core.py':b'assert False'},
            )
            args = SimpleNamespace(candidate=candidate, seal=seal, action='release-stage')
            path, raw, _, plan = publish.reviewed_plan(args)
            files = json.loads(publish.upload_bytes(path, plan, raw, 'release-stage'))
            self.assertEqual(set(files), {'plan.json', 'model.py', 'environment.py', 'inventory.py', 'guarded.py'})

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
