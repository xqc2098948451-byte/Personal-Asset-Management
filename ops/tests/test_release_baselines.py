import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import release_baselines as ledger
from quality_release.model import digest, fingerprint, packed, prepare_role, ROLES


class ReleaseHistoryTest(unittest.TestCase):
    def test_two_sequential_releases_and_rollback_use_the_installed_preimage(self):
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            base = ledger.current(temp)
            def inventory():
                roles = {r: {'root': '/trial/releases/' + base.index['roles'][r]['release'],
                             'sha256': base.index['roles'][r]['manifest_sha256']} for r in ROLES}
                ui = {'root': '/trial/releases/' + base.ui['release'], 'members': base.ui['members']}
                return {'roles': roles, 'ui': ui, 'caddy': {'sha256': '9'*64}, 'protection': {}}
            def deploy(number):
                initial = inventory()
                old = initial['roles']['web']
                manifest = base.manifest('web')
                files = {n: base.contents[ledger.rb.fingerprint(p)] for n,p in manifest['files'].items()}
                name = 'api/display_snapshots.py'
                original = files[name]
                code = original + f'\n# synthetic revision {number}\n'.encode()
                key = 'patch/' + digest(code)
                release = f'{number:016x}'
                pin, _, _ = prepare_role('web',old,manifest,files,{name:(fingerprint(original),code)}, release)
                buf = io.BytesIO()
                with zipfile.ZipFile(buf,'w') as archive:
                    archive.writestr(key,code)
                plan = {'before':initial, 'targets':{'web':pin}, 'ui':{}, 'release':release, 'source':'b'*40,
                        'patches':{'web':[{'member':name,'old':fingerprint(original),'body':key}]},
                        'payload':{'bytes':fingerprint(buf.getvalue()),'members':{key:fingerprint(code)}}}
                seal = digest(packed(plan))
                path = temp/seal
                path.mkdir()
                (path/'plan.json').write_bytes(packed(plan))
                (path/'payload.zip').write_bytes(buf.getvalue())
                (path/'staged.json').write_bytes(packed({'plan_sha256':seal,'roles':{'web':pin},'ui':initial['ui']}))
                receipt = {'roles':{'web':pin},'https':'alive','caddy_sha256':'9'*64,'ui':initial['ui']}
                (path/'apply.json').write_bytes(packed(receipt))
                actual = {**initial, 'roles':{**initial['roles'], 'web':pin}}
                with self.assertRaisesRegex(ValueError,'LIVE_ROLE_web'):
                    ledger.record_release(base,path,initial)
                record = ledger.record_release(base,path,actual)
                ledger.import_record(base,record)
                self.assertEqual(base.contents[digest(code)],code)
                return path,initial,receipt
            deploy(1)
            intermediate = ledger.seals(base)
            path,previous,receipt = deploy(2)
            self.assertNotEqual(ledger.seals(base),intermediate)
            (path/'rollback.json').write_bytes(packed({**receipt,'roles':{'web':previous['roles']['web']}}))
            ledger.import_record(base,ledger.record_release(base,path,previous,rollback=True))
            self.assertEqual(ledger.seals(base),intermediate)

    def test_static_promote_then_rollback_restores_source_for_next_prepare(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = ledger.current(root)
            installed = base.ui.copy()
            original = {'root': '/trial/releases/' + installed['release'], 'members': installed['members']}
            html = b'<main>test</main>'
            members = dict(installed['members'], **{'index.html': fingerprint(html)})
            target = {'root': '/trial/releases/ui-test', 'members': members}
            roles = {name: {'root': '/trial/releases/' + data['release'], 'sha256': data['manifest_sha256']}
                     for name, data in base.index['roles'].items()}
            initial = {'roles': roles, 'ui': original, 'protection': {}, 'caddy': {'sha256': '9'*64}}
            final = {**initial, 'ui': target}
            body = io.BytesIO()
            with zipfile.ZipFile(body, 'w') as archive:
                archive.writestr('web/index.html', html)
            plan = {'source': 'a'*40, 'before': initial, 'targets': {}, 'ui': {'index.html': 'web/index.html'},
                    'coord_before': {'frontend': {'frontend_source_commit': installed['source_commit']}},
                    'payload': {'bytes': fingerprint(body.getvalue()), 'members': {'web/index.html': fingerprint(html)}}}
            seal = digest(packed(plan))
            candidate = root / seal
            candidate.mkdir()
            (candidate / 'plan.json').write_bytes(packed(plan))
            (candidate / 'payload.zip').write_bytes(body.getvalue())
            (candidate / 'staged.json').write_bytes(packed({'roles': {}, 'ui': target, 'plan_sha256': seal}))
            for reverse, live in ((False, final), (True, initial)):
                receipt = {'https': 'alive', 'caddy_sha256': '9'*64, 'ui': live['ui'], 'roles': {}}
                (candidate / ('rollback.json' if reverse else 'apply.json')).write_bytes(packed(receipt))
                ledger.import_record(base, ledger.record_release(base, candidate, live, rollback=reverse))
                expected = installed['source_commit'] if reverse else plan['source']
                self.assertEqual(base.ui['source_commit'], expected)
