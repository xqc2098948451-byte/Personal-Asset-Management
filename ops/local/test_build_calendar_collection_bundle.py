"""Finite, offline checks for the create-only native bundle builder."""
import ast
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location('calendar_bundle', Path(__file__).with_name('build_calendar_collection_bundle.py'))
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class NativeBundleTests(unittest.TestCase):
    def test_runtime_installs_policy_before_resource_and_requires_file_and_setting(self):
        raw = builder.regular(builder.DEFAULT_PRIOR / 'runtime.py')
        text = builder.patch_runtime(raw).decode()
        ast.parse(text)
        self.assertLess(text.index('calendar_collection_policy.install_policy('), text.index('trial_resource_policy.install_policy('))
        self.assertIn("if not (prepared and graph_only):\n        calendar_collection_policy.load_from_config(ROOT/'config')", text)
        self.assertIn("calendar_collection_policy._value!=m['calendar_collection_policy']", text)
        self.assertIn('calendar_collection_policy.require_setting(db)', text)
        self.assertIn("'calendar_collection_policy'}", text)
        self.assertIn("('calendar-schedule-'+m['source_commit'])", text)

    def test_readers_bind_policy_before_resources(self):
        for name, owner in (('backup_runtime.py', 'feature'), ('observer_runtime.py', 'runtime')):
            text = builder.patch_reader(builder.regular(builder.DEFAULT_PRIOR / name), owner).decode()
            ast.parse(text)
            self.assertLess(text.index('calendar_collection_policy.install_policy('), text.index('trial_resource_policy.install_policy('))
            self.assertIn("calendar_collection_policy._value!=manifest['calendar_collection_policy']", text)
            self.assertIn(f"calendar_collection_policy.load_from_config({owner}.ROOT/'config')", text)

    def test_file_list_is_exact_and_ast_based(self):
        raw = b"FILES = frozenset(('old',))\nOTHER = 'FILES'\n"
        text = builder.patch_file_list(raw, {'one.py', 'two.json'}).decode()
        scope = {}
        exec(text, scope)
        self.assertEqual(scope['FILES'], {'one.py', 'two.json'})
        self.assertEqual(scope['OTHER'], 'FILES')

    def test_changed_native_anchor_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'NATIVE_ANCHOR_CHANGED'):
            builder.patch_runtime(b'FILES = frozenset()\n')

    def test_output_is_strict_descendant_and_create_only(self):
        with self.assertRaisesRegex(ValueError, 'LOCAL_OUTPUT_CHILD_REQUIRED'):
            builder.output_path(builder.OUTPUT_ROOT)
        with self.assertRaisesRegex(ValueError, 'LOCAL_OUTPUT_CHILD_REQUIRED'):
            builder.output_path(builder.OUTPUT_ROOT.parent / 'elsewhere')
        self.assertEqual(builder.output_path(builder.OUTPUT_ROOT / 'candidate-new').parent, builder.OUTPUT_ROOT.resolve())

    def test_prior_manifest_pin_and_body_hashes(self):
        manifest, bodies = builder.read_prior(builder.DEFAULT_PRIOR)
        self.assertEqual(manifest['source_commit'], builder.BASE_SOURCE)
        self.assertEqual(set(manifest['files']), set(bodies))

    def test_path_rejects_traversal_and_platform_escapes(self):
        for name in ('../x', '/x', 'a\\b', 'C:/x', 'a/../x'):
            with self.assertRaisesRegex(ValueError, 'PACKAGE_PATH_REJECTED'):
                builder.package_path(name)

    def test_offline_candidate_preserves_every_old_scope_and_writes_exact_hashes(self):
        old, _ = builder.read_prior(builder.DEFAULT_PRIOR)
        source = '1' * 40
        additions = {name: b'"""Offline fixture module."""\n' for name in builder.REQUIRED if '/' in name}
        diff = ''.join('A\tbackend/pam/' + name + '\n' for name in sorted(additions)).encode()

        def fake_git(*args):
            if args[0] == 'diff':
                return diff
            if args[0] == 'show':
                return additions[args[1].split(':backend/pam/', 1)[1]]
            self.fail('unexpected git call: ' + repr(args))

        policy = {'kind': 'offline-exact-policy', 'effective_from_utc': '2026-11-07T12:00:00+00:00'}
        with TemporaryDirectory() as temp, patch.object(builder, 'OUTPUT_ROOT', Path(temp)), \
                patch.object(builder, 'clean_head'), patch.object(builder, 'git', side_effect=fake_git), \
                patch.object(builder, 'policy_manifest', return_value=policy):
            output = Path(temp) / 'candidate'
            package = builder.build(source, policy['effective_from_utc'], output, builder.DEFAULT_PRIOR)
            release = Path(package['local_release'])
            manifest_raw = (release / 'manifest.json').read_bytes()
            manifest = json.loads(manifest_raw)
            self.assertEqual(builder.digest(manifest_raw), package['manifest_sha256'])
            for key in set(old) - {'kind', 'source_commit', 'files'}:
                self.assertEqual(manifest[key], old[key], key)
            self.assertGreaterEqual(set(manifest['files']), set(old['files']))
            for name, declared in manifest['files'].items():
                self.assertEqual(builder.info((release / name).read_bytes()), declared, name)
            self.assertEqual(json.loads(Path(package['local_policy_draft']).read_bytes()), policy)
            self.assertEqual(len(package['role_loaders']), 7)
            with self.assertRaisesRegex(ValueError, 'CANDIDATE_CREATE_ONLY'):
                builder.build(source, policy['effective_from_utc'], output, builder.DEFAULT_PRIOR)


if __name__ == '__main__':
    unittest.main()
