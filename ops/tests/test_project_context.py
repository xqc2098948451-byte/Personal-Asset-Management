"""Standalone, offline checks for the AI context maintenance tool."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[1] / 'project_context.py'


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(TOOL.is_file(), 'project context generator/checker has not been implemented')
        spec = importlib.util.spec_from_file_location('context_tool', TOOL)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git('init', '-q')
        self.write('backend/pyproject.toml', '[project]\nrequires-python = ">=3.13,<3.14"\ndependencies = ["Django==5.2.18"]\n')
        self.write('frontend/package.json', json.dumps({'engines': {'node': '>=24 <25'}, 'dependencies': {'vue': '3.5.43'}}))
        self.write('backend/pam/accounts/migrations/0001_initial.py', '# migration\n')
        self.write('backend/pam/accounts/cash.py', 'VALUE = 1\n')
        self.write('docs/context/finance.yaml', json.dumps({'schema_version': 1, 'kind': 'finance', 'rules': [{'id': 'cash', 'status': 'IMPLEMENTED', 'summary': 'available balance', 'refs': ['backend/pam/accounts/cash.py']}]}))
        self.write('docs/status.md', '# Evidence at a known date\n')
        self.doc = {
            'schema_version': 1,
            'project': {'name': 'fixture', 'purpose': 'read a small index first'},
            'authority': {'summary': 'navigation only, not authorization', 'refs': ['docs/status.md']},
            'reading_order': ['PROJECT_CONTEXT.yaml', 'docs/context/finance.yaml'],
            'modules': [{'id': 'cash', 'revision': 1, 'summary': 'explicit cash events',
                         'source_paths': ['backend/pam/accounts/'], 'refs': ['backend/pam/accounts/cash.py'],
                         'status': {'implementation': 'IMPLEMENTED', 'deployment': 'UNKNOWN', 'verification': 'UNKNOWN'}}],
            'decisions': [{'id': 'net-assets', 'summary': 'assets minus outstanding principal', 'refs': ['docs/status.md']}],
            'delivery': {'as_of': '2026-11-08', 'summary': 'recorded evidence, not live health', 'refs': ['docs/status.md']},
            'open_work': [{'id': 'liabilities', 'status': 'DESIGNED', 'summary': 'implement next', 'refs': ['docs/status.md']}],
            'maintenance': {'owner': 'author of the related change', 'commands': ['python ops/project_context.py check']},
            'generated': {},
        }
        self.doc['generated'] = self.tool.generate(self.root, self.doc)
        self.save()

    def write(self, relative, value):
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value.encode('utf-8'))

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True, text=True).stdout.strip()

    def save(self):
        self.write('PROJECT_CONTEXT.yaml', json.dumps(self.doc, ensure_ascii=False, indent=2) + '\n')

    def commit(self):
        self.git('add', '.')
        self.git('-c', 'user.name=Context Test', '-c', 'user.email=context@example.invalid', 'commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def test_valid_context_and_check_is_read_only(self):
        before = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob('*') if p.is_file() and '.git' not in p.parts}
        self.assertEqual(self.tool.check(self.root, self.doc), [])
        after = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob('*') if p.is_file() and '.git' not in p.parts}
        self.assertEqual(before, after)

    def test_generate_keeps_human_semantics(self):
        before = deepcopy(self.doc)
        self.tool.generate(self.root, self.doc)
        self.assertEqual(self.doc, before)
        self.assertEqual(self.doc['generated']['python'], '>=3.13,<3.14')
        self.assertEqual(self.doc['generated']['migrations']['accounts'], '0001_initial')

    def test_changed_source_is_stale(self):
        self.write('backend/pam/accounts/cash.py', 'VALUE = 2\n')
        self.assertTrue(any('GENERATED_STALE' in e for e in self.tool.check(self.root, self.doc)))

    def test_crlf_does_not_make_context_stale(self):
        self.write('backend/pam/accounts/cash.py', 'VALUE = 1\r\n')
        self.assertEqual(self.tool.check(self.root, self.doc), [])

    def test_new_untracked_source_is_included(self):
        self.write('backend/pam/accounts/new.py', 'NEW = True\n')
        self.assertTrue(any('GENERATED_STALE' in e for e in self.tool.check(self.root, self.doc)))

    def test_missing_reference_fails(self):
        self.doc['modules'][0]['refs'] = ['backend/pam/accounts/missing.py']
        self.assertTrue(any('REFERENCE_MISSING' in e for e in self.tool.check(self.root, self.doc)))

    def test_path_escape_is_rejected(self):
        self.doc['modules'][0]['refs'] = ['../outside']
        self.assertTrue(any('REFERENCE_UNSAFE' in e for e in self.tool.check(self.root, self.doc)))

    def test_unknown_status_is_rejected(self):
        self.doc['modules'][0]['status']['implementation'] = 'PROBABLY_DONE'
        self.assertTrue(any('STATUS_INVALID' in e for e in self.tool.check(self.root, self.doc)))

    def test_claimed_verification_requires_evidence(self):
        self.doc['modules'][0]['status']['verification'] = 'VERIFIED'
        self.assertTrue(any('EVIDENCE_REQUIRED' in e for e in self.tool.check(self.root, self.doc)))

    def test_duplicate_keys_are_rejected(self):
        self.write('duplicate.yaml', '{"schema_version":1,"schema_version":2}')
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_KEY'):
            self.tool.load_document(self.root / 'duplicate.yaml')

    def test_index_warning_uses_actual_utf8_bytes(self):
        import sys
        path = self.root / 'PROJECT_CONTEXT.yaml'
        raw = path.read_bytes()
        threshold = (9 * self.tool.MAX_BYTES + 9) // 10
        for size in (threshold-1, threshold, self.tool.MAX_BYTES, self.tool.MAX_BYTES+1):
            with self.subTest(size=size):
                path.write_bytes(raw.ljust(size))
                result = subprocess.run([sys.executable, str(TOOL), 'check', '--root', str(self.root)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, int(size > self.tool.MAX_BYTES))
                self.assertEqual('WARNING: PROJECT_CONTEXT.yaml' in result.stderr,
                                 threshold <= size <= self.tool.MAX_BYTES)

    def test_size_budget_is_enforced(self):
        self.write('large.yaml', ' ' * (24 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, 'SIZE_BUDGET'):
            self.tool.load_document(self.root / 'large.yaml')

    def test_bad_schema_is_reported_without_traceback(self):
        self.assertTrue(any('SCHEMA' in e for e in self.tool.check(self.root, {'schema_version': True})))

    def test_base_requires_semantic_revision_even_after_generate(self):
        base = self.commit()
        self.write('backend/pam/accounts/cash.py', 'VALUE = 2\n')
        self.doc['generated'] = self.tool.generate(self.root, self.doc)
        self.save()
        self.assertTrue(any('MODULE_NOT_REVIEWED:cash' in e for e in self.tool.check(self.root, self.doc, base)))

    def test_base_accepts_explicit_module_review(self):
        base = self.commit()
        self.write('backend/pam/accounts/cash.py', 'VALUE = 2\n')
        self.doc['modules'][0]['revision'] = 2
        self.doc['modules'][0]['summary'] = 'updated cash facts reviewed'
        self.doc['generated'] = self.tool.generate(self.root, self.doc)
        self.save()
        self.assertEqual(self.tool.check(self.root, self.doc, base), [])

    def test_missing_base_fails_closed(self):
        self.assertTrue(any('BASE_UNAVAILABLE' in e for e in self.tool.check(self.root, self.doc, 'not-a-revision')))

    def test_finance_reference_is_checked(self):
        self.write('docs/context/finance.yaml', json.dumps({'schema_version': 1, 'kind': 'finance', 'rules': [{'id': 'bad', 'status': 'DESIGNED', 'summary': 'missing code', 'refs': ['does-not-exist.py']}]}))
        self.assertTrue(any('REFERENCE_MISSING' in e for e in self.tool.check(self.root, self.doc)))

    def test_cli_failure_does_not_write(self):
        self.write('backend/pam/accounts/cash.py', 'VALUE = 2\n')
        before = (self.root / 'PROJECT_CONTEXT.yaml').read_bytes()
        result = subprocess.run(['python', str(TOOL), 'check', '--root', str(self.root)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('GENERATED_STALE', result.stdout)
        self.assertEqual((self.root / 'PROJECT_CONTEXT.yaml').read_bytes(), before)

    def test_removal_or_rename_cannot_bypass_base_review(self):
        base = self.commit()
        self.write('backend/pam/accounts/cash.py', 'VALUE = 2\n')
        original = deepcopy(self.doc)
        for action in ('remove', 'rename'):
            with self.subTest(action=action):
                self.doc = deepcopy(original)
                if action == 'remove':
                    self.doc['modules'] = []
                else:
                    self.doc['modules'][0]['id'] = 'renamed-cash'
                self.doc['generated'] = self.tool.generate(self.root, self.doc)
                self.save()
                self.assertTrue(any('MODULE_REMOVED:cash' in e for e in self.tool.check(self.root, self.doc, base)))

    def test_scope_shrinking_still_requires_old_scope_review(self):
        base = self.commit()
        self.write('backend/pam/accounts/cash.py', 'VALUE = 2\n')
        self.doc['modules'][0]['source_paths'] = ['backend/pam/accounts/migrations/']
        self.doc['generated'] = self.tool.generate(self.root, self.doc)
        self.save()
        self.assertTrue(any('MODULE_NOT_REVIEWED:cash' in e for e in self.tool.check(self.root, self.doc, base)))

    def test_module_retirement_requires_explicit_record(self):
        base = self.commit()
        self.doc['modules'] = []
        self.doc['retired_modules'] = [{'id': 'cash', 'summary': 'fixture retired after documented review', 'refs': ['docs/status.md']}]
        self.doc['generated'] = self.tool.generate(self.root, self.doc)
        self.save()
        self.assertEqual(self.tool.check(self.root, self.doc, base), [])

    def test_required_semantics_have_types_and_evidence(self):
        original = deepcopy(self.doc)
        for field, value in (('delivery', {'as_of': '2026-11-08'}), ('decisions', 'broken'), ('maintenance', {'owner': 'test'}), ('reading_order', [])):
            with self.subTest(field=field):
                self.doc = deepcopy(original)
                self.doc[field] = value
                self.doc['generated'] = self.tool.generate(self.root, self.doc)
                self.assertTrue(self.tool.check(self.root, self.doc))

    def test_finance_detail_is_validated_outside_reading_order(self):
        self.doc['reading_order'] = ['PROJECT_CONTEXT.yaml']
        self.doc['modules'][0]['refs'].append('docs/context/finance.yaml')
        self.write('docs/context/finance.yaml', json.dumps({'schema_version': 1, 'kind': 'finance', 'rules': [{'id': 'bad', 'status': 'BOGUS', 'summary': 'invalid', 'refs': ['../outside']}]}))
        self.doc['generated'] = self.tool.generate(self.root, self.doc)
        errors = self.tool.check(self.root, self.doc)
        self.assertTrue(any('finance rule' in e for e in errors))
        self.assertTrue(any('REFERENCE_UNSAFE' in e for e in errors))


if __name__ == '__main__':
    unittest.main()
