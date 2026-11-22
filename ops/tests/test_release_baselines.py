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
