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
import publish

# host's flock is Linux-only. Its configuration and phase functions can run on local fixtures.
if sys.platform == 'win32':
    import types
    with patch.dict(sys.modules, {'fcntl':types.ModuleType('fcntl')}):
        import host
else:
    import host


class QualityRelease(unittest.TestCase):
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
