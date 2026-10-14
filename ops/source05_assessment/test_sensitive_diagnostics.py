"""Offline synthetic fixtures only; no upstream content or network requests."""
import json
import random
import re
import unittest
from unittest.mock import patch

import sensitive_diagnostics as probe


KEYWORDS = (
    'account', 'acct', 'cookie', 'token', 'session', 'password', 'passwd',
    'secret', 'auth', 'credential', 'customer', 'client', 'user', 'login',
    'identitycard', 'mobile', 'telephone', 'email', 'privatekey',
)
OLD_KEY = re.compile('(?i)' + '|'.join(KEYWORDS))
OLD_VALUE = re.compile(
    r'(?i)\bBearer\s+\S+|\bBasic\s+[A-Za-z0-9+/=]+|'
    r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|'
    r'(?:account|password|cookie|token|session|authorization)\s*[:=]|'
    r'\b\d{16,19}\b|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+'
)


def legacy_sensitive(value):
    if type(value) is dict:
        return any(OLD_KEY.search(k) or legacy_sensitive(v) for k, v in value.items())
    if type(value) is list:
        return any(legacy_sensitive(v) for v in value)
    return type(value) is str and bool(OLD_VALUE.search(value))


def inspect(value):
    return probe.diagnose_complete(json.dumps(value).encode(), 'application/json', complete=True)


class DiagnosticsTests(unittest.TestCase):
    def assert_closed(self, result):
        self.assertFalse(result['body_admission'])
        self.assertEqual(result['source_status'], 'NOT_PASS')
        self.assertEqual(result['body_retention'], 'NOT_RETAINED')

    def test_each_legacy_key_class(self):
        for number, keyword in enumerate(KEYWORDS, 1):
            with self.subTest(number=number):
                result = inspect({'synthetic_' + keyword.upper() + '_field': None})
                self.assert_closed(result)
                self.assertTrue(result['sensitive'])
                self.assertEqual(result['first_trigger']['rule_id'], f'K{number:02}')
                self.assertEqual(result['first_trigger']['category'], 'FIELD_NAME_HEURISTIC')
                self.assertEqual(result['first_trigger']['associated_value_type'], 'NULL')

    def test_each_legacy_value_class(self):
        cases = [
            ('Bearer SYNTHETIC_ONLY', 'V01'), ('Basic U1lOVEhFVElD', 'V02'),
            ('synthetic@example.invalid', 'V03'), ('password = synthetic', 'V04'),
            ('1234567890123456', 'V05'), ('eyJSYNTHETIC.ONLY.DUMMY', 'V06'),
        ]
        for value, rule in cases:
            with self.subTest(rule=rule):
                result = inspect({'fixture': value})
                self.assertTrue(result['sensitive'])
                self.assertEqual(result['first_trigger']['rule_id'], rule)
                self.assert_closed(result)

    def test_all_assignment_alternatives_remain_rejected(self):
        for word in ('account', 'password', 'cookie', 'token', 'session', 'authorization'):
            self.assertEqual(inspect({'fixture': word + ': synthetic'})['first_trigger']['rule_id'], 'V04')

    def test_first_match_is_leftmost_not_first_pattern_family(self):
        result = inspect({'fixture': '1234567890123456 then synthetic@example.invalid'})
        self.assertEqual(result['first_trigger']['rule_id'], 'V05')

    def test_key_precedes_its_value_and_earlier_sibling_precedes_later_key(self):
        result = inspect({'fixture': 'Bearer SYNTHETIC', 'user': None})
        self.assertEqual(result['first_trigger']['rule_id'], 'V01')
        result = inspect({'user': 'Bearer SYNTHETIC'})
        self.assertEqual(result['first_trigger']['rule_id'], 'K13')

    def test_benign_examples_do_not_trigger_and_never_admit(self):
        for value in ({}, {'fixture': [None, True, 123, 1.23, '09:30:00', '123456', '农业银行']},
                      {'fixture': '123456789012345'}, {'fixture': '12345678901234567890'}):
            result = inspect(value)
            self.assertFalse(result['sensitive'])
            self.assertIsNone(result['first_trigger'])
            self.assert_closed(result)

    def test_synthetic_benign_collisions_are_preserved_not_corrected(self):
        # These fixtures establish heuristic behavior only, not a real-response false positive.
        for value in ({'author': None}, {'fixture': '1.1234567890123456'}):
            self.assertTrue(inspect(value)['sensitive'])

    def test_only_strings_are_value_scanned(self):
        for body in (b'{"fixture":1234567890123456}', b'{"fixture":1.1234567890123456}'):
            result = probe.diagnose_complete(body, 'application/json', complete=True)
            self.assertFalse(result['sensitive'])

    def test_output_contains_no_input_field_path_value_or_key(self):
        field = 'SYNTHETIC_privatekey_UNIQUE'
        value = 'Bearer SYNTHETIC_VALUE_UNIQUE'
        with patch.object(probe.secrets, 'token_bytes', return_value=b'K' * 32):
            result = inspect({'unique_outer': [{field: value}]})
        output = json.dumps(result)
        for forbidden in (field, value, 'unique_outer', 'SYNTHETIC', 'K' * 32):
            self.assertNotIn(forbidden, output)
        trigger = result['first_trigger']
        self.assertRegex(trigger['path_hmac_sha256'], r'^[0-9a-f]{64}$')
        self.assertEqual(trigger['depth'], 3)
        self.assertEqual(trigger['occurrence_count'], 1)

    def test_hmac_is_random_per_call_and_not_plain_hash(self):
        first = inspect({'user': None})['first_trigger']['path_hmac_sha256']
        second = inspect({'user': None})['first_trigger']['path_hmac_sha256']
        self.assertNotEqual(first, second)

    def test_normalized_array_path_is_stable_only_under_same_test_key(self):
        with patch.object(probe.secrets, 'token_bytes', return_value=b'Q' * 32):
            first = inspect({'fixture': [{'user': None}]})['first_trigger']['path_hmac_sha256']
            second = inspect({'fixture': [{}, {'user': None}]})['first_trigger']['path_hmac_sha256']
            distinct = inspect({'fixture': {'user': None}})['first_trigger']['path_hmac_sha256']
        self.assertEqual(first, second)
        self.assertNotEqual(first, distinct)

    def test_invalid_input_has_closed_reason_without_exception_content(self):
        cases = [b'{"privatekey":"SECRET",}', b'{"fixture":NaN}', b'{"fixture":Infinity}',
                 b'{"fixture":1,"fixture":2}', b'[]', b'\xff',
                 b'{"fixture":1e9999999999999999999999}', b'{"fixture":1e-9999999999999999999999}']
        for body in cases:
            with self.subTest(body_length=len(body)):
                result = probe.diagnose_complete(body, 'application/json', complete=True)
                self.assertEqual(result['reason'], 'JSON_INVALID')
                self.assertIsNone(result['sensitive'])
                self.assertNotIn('SECRET', json.dumps(result))
                self.assert_closed(result)

    def test_size_completion_depth_and_mime_fail_closed(self):
        cases = [(b'{}', 'application/json', False, 'TRUNCATED'),
                 (b' ' * (2 * 1024 * 1024 + 1), 'application/json', True, 'SIZE_LIMIT'),
                 (b'{}', 'text/json', True, 'MIME_REJECTED'),
                 (b'{}', 'application/json; charset=gbk', True, 'MIME_REJECTED'),
                 (b'{}', 'application/json; other=x', True, 'MIME_REJECTED'),
                 (b'{"fixture":' + b'[' * 32 + b'0' + b']' * 32 + b'}', 'application/json', True, 'JSON_INVALID')]
        for body, mime, complete, reason in cases:
            result = probe.diagnose_complete(body, mime, complete=complete)
            self.assertEqual(result['reason'], reason)
            self.assertIsNone(result['sensitive'])
            self.assert_closed(result)

    def test_equivalence_with_original_detector_on_bounded_synthetic_corpus(self):
        rng = random.Random(20261014)
        parts = list(KEYWORDS) + ['fixture', 'safe', 'author', '1234567890123456',
                                 'Bearer SYNTHETIC', 'synthetic@example.invalid', '普通文本', '']
        for _ in range(1200):
            value = {rng.choice(parts): [rng.choice(parts), {rng.choice(parts): rng.choice(parts)}]}
            self.assertEqual(inspect(value)['sensitive'], bool(legacy_sensitive(value)))

    def test_exact_type_contract_does_not_stringify_untrusted_objects(self):
        for args in ((bytearray(b'{}'), 'application/json', True), (b'{}', None, True),
                     (b'{}', 'application/json', 1)):
            with self.assertRaisesRegex(TypeError, '^Exact bounded bytes, MIME and completion state are required$'):
                probe.diagnose_complete(args[0], args[1], complete=args[2])

    def test_long_subject_fails_closed_before_regex(self):
        for value in ({'fixture': 'A' * 4096}, {'A' * 4096: None}):
            result = inspect(value)
            self.assertEqual(result['reason'], 'SCAN_BUDGET_EXCEEDED')
            self.assertIsNone(result['sensitive'])
            self.assertIsNone(result['first_trigger'])
            self.assert_closed(result)

    def test_aggregate_subject_work_fails_closed(self):
        result = inspect({'fixture': ['A' * 1024] * 10})
        self.assertEqual(result['reason'], 'SCAN_BUDGET_EXCEEDED')
        self.assertIsNone(result['sensitive'])
        self.assert_closed(result)

    def test_early_trigger_is_not_hidden_by_unvisited_long_tail(self):
        result = inspect({'user': None, 'fixture': 'A' * 65536})
        self.assertEqual(result['first_trigger']['rule_id'], 'K13')
        self.assertTrue(result['sensitive'])

    def test_sensitive_near_subject_boundary_remains_rejected(self):
        result = inspect({'fixture': 'A' * 1900 + ' Bearer SYNTHETIC'})
        self.assertEqual(result['first_trigger']['rule_id'], 'V01')
        self.assertTrue(result['sensitive'])


if __name__ == '__main__':
    unittest.main()
