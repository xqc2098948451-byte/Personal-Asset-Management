import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import release_baselines as ledger
from quality_release.model import digest, fingerprint, packed, prepare_role, ROLES


class ReleaseHistoryTest(unittest.TestCase):
    def test_account_schema_receipt_accepts_only_the_audited_migration_bytes(self):
        schema = {'account_schema': '0019', 'applied': 93, 'guards': 691, 'disk_sha256': 'a'*64}
        plan = {'account_schema_wave': '0019-to-0021', 'targets': dict.fromkeys(ROLES)}
        staged = {'schema_before': schema}
        receipt = {'schema': dict(schema, account_schema='0021', applied=95)}
        validate = ledger.account_schema_validator(plan, staged, receipt)
        path = 'accounts/migrations/0020_financial_date_correction.py'
        repo = Path(__file__).resolve().parents[2]
        raw = (repo/'backend/pam'/path).read_bytes().replace(b'\r\n', b'\n')
        validate(path, raw)
        with self.assertRaisesRegex(ValueError, 'ACCOUNT_SCHEMA_PATCH_PIN'):
            validate(path, raw + b' ')
        with self.assertRaisesRegex(ValueError, 'NON_CODE_PATCH'):
            validate('accounts/migrations/0022_extra.py', b'pass')
        with self.assertRaisesRegex(ValueError, 'ACCOUNT_SCHEMA_READBACK'):
            ledger.account_schema_validator(plan, staged, {'schema': schema})
        self.assertIsNone(ledger.account_schema_validator({}, {}, {}))

    def test_two_sequential_releases_and_rollback_use_the_installed_preimage(self):
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            base = ledger.current(temp)
            def inventory():
                roles = {r: {'root': '/trial/releases/' + base.index['roles'][r]['release'],
                             'sha256': base.index['roles'][r]['manifest_sha256']} for r in ROLES}
                ui = {'root': '/trial/releases/' + base.ui['release'], 'members': base.ui['members']}
                return {'roles': roles, 'ui': ui, 'caddy': {'sha256': '9'*64}, 'protection': {}}
            original_venv = '/home/pamtest/pam-wu040/runtime/venv'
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
                venv = original_venv + '-quality-' + '3'*20 if number == 2 else None
                old['venv'] = original_venv
                pin, _, _ = prepare_role('web',old,manifest,files,{name:(fingerprint(original),code)}, release,venv=venv)
                buf = io.BytesIO()
                with zipfile.ZipFile(buf,'w') as archive:
                    archive.writestr(key,code)
                plan = {'before':initial, 'targets':{'web':pin}, 'ui':{}, 'release':release, 'source':'b'*40,
                        'patches':{'web':[{'member':name,'old':fingerprint(original),'body':key}]},
                        'payload':{'bytes':fingerprint(buf.getvalue()),'members':{key:fingerprint(code)}}}
                if venv:
                    plan.update(venv={'root':venv}, coord_before={'roles':{'web':{}}})
                seal = digest(packed(plan))
                path = temp/seal
                path.mkdir()
                (path/'plan.json').write_bytes(packed(plan))
                (path/'payload.zip').write_bytes(buf.getvalue())
                signature = {'root':venv,'tree_sha256':'1'*64}
                staged = {'plan_sha256':seal,'roles':{'web':pin},'ui':initial['ui'], 'environment':{'signature':signature}}
                (path/'staged.json').write_bytes(packed(staged))
                receipt = {'roles':{'web':pin},'https':'alive','caddy_sha256':'9'*64,'ui':initial['ui']}
                (path/'apply.json').write_bytes(packed(receipt))
                actual = {**initial, 'roles':{**initial['roles'], 'web':pin}}
                if venv:
                    actual['roles']['web'] = {**pin, 'venv':venv}
                    actual['environments'] = {venv:signature}
                    old_sig = {'root':original_venv,'tree_sha256':'2'*64}
                    initial.update(initial_environment=old_sig,environments={original_venv:old_sig})
                    with self.assertRaisesRegex(ValueError,'VENV_READBACK'):
                        ledger.record_release(base,path,{**actual,'environments':{venv:old_sig}})
                with self.assertRaisesRegex(ValueError,'LIVE_ROLE_web'):
                    ledger.record_release(base,path,initial)
                with patch.object(ledger, 'prepare_role', wraps=prepare_role) as rebuild:
                    record = ledger.record_release(base,path,actual)
                self.assertEqual(rebuild.call_args.args[1]['venv'], original_venv)
                ledger.import_record(base,record)
                self.assertEqual(base.contents[digest(code)],code)
                return path,initial,receipt
            deploy(1)
            intermediate = ledger.seals(base)
            path,previous,receipt = deploy(2)
            self.assertNotEqual(ledger.seals(base),intermediate)
            self.assertEqual(base.index['roles']['web']['environment']['tree_sha256'],'1'*64)
            (path/'rollback.json').write_bytes(packed({**receipt,'roles':{'web':previous['roles']['web']}}))
            ledger.import_record(base,ledger.record_release(base,path,previous,rollback=True))
            self.assertEqual(ledger.seals(base),intermediate)
            self.assertNotIn('environment',base.index['roles']['web'])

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
            git = ledger.rb.git

            def isolated_git(*args, **kwargs):
                if args == ('rev-parse', '--path-format=absolute', '--git-path', 'pam-release-ledger.lock'):
                    return os.fsencode(root / 'pam-release-ledger.lock')
                return git(*args, **kwargs)

            for reverse, live in ((False, final), (True, initial)):
                receipt = {'https': 'alive', 'caddy_sha256': '9'*64, 'ui': live['ui'], 'roles': {}}
                (candidate / ('rollback.json' if reverse else 'apply.json')).write_bytes(packed(receipt))
                ledger.import_record(base, ledger.record_release(base, candidate, live, rollback=reverse))
                expected = installed['source_commit'] if reverse else plan['source']
                self.assertEqual(base.ui['source_commit'], expected)
                with patch.object(ledger, 'HISTORY', root / 'history'), patch.object(ledger.rb, 'git', isolated_git):
                    first = ledger.append_record(candidate, live, rollback=reverse)
                    self.assertEqual(ledger.append_record(candidate, live, rollback=reverse), first)
                    wrong_host = {**live, 'caddy': {'sha256': '0' * 64}}
                    with self.assertRaisesRegex(ValueError, 'LIVE_READBACK'):
                        ledger.append_record(candidate, wrong_host, rollback=reverse)
                    self.assertEqual(len(list(ledger.HISTORY.glob('*.json.xz'))), 2 if reverse else 1)
