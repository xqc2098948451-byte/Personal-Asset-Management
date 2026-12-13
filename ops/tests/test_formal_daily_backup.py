from datetime import datetime, timezone
import unittest


class DailyBackupTest(unittest.TestCase):
    def test_manual_run_uses_latest_due_beijing_slot(self):
        from ops.server.formal.backup_daily import scheduled_slot

        self.assertEqual(scheduled_slot(datetime(2026, 12, 1, 4, tzinfo=timezone.utc)).isoformat(),
                         '2026-12-01T06:05:00+08:00')
        self.assertEqual(scheduled_slot(datetime(2026, 11, 30, 22, tzinfo=timezone.utc)).isoformat(),
                         '2026-11-30T06:05:00+08:00')

    def test_acknowledgment_requires_current_digest_and_size(self):
        from ops.server.formal.backup_daily import independent_result

        daily = dict(status='VERIFIED', ciphertext_sha256='a' * 64, ciphertext_bytes=123)
        now = datetime(2026, 12, 1, 4, tzinfo=timezone.utc)
        for digest, size in [('b' * 64, 123), ('a' * 64, 124)]:
            with self.subTest(digest=digest, size=size), self.assertRaises(ValueError):
                independent_result(daily, digest, size, now)
        result = independent_result(daily, 'a' * 64, 123, now)
        self.assertEqual(result['status'], 'VERIFIED')
        self.assertEqual(result['retrieval_source'], 'independent-operator-disk')
        self.assertTrue(result['ciphertext_verified_at_each_transfer'])

    def test_schema_check_is_read_only_and_detects_catalog_drift(self):
        from unittest.mock import patch
        from ops.server.formal import backup_daily as daily
        pg = daily.backup_postgres
        with (patch.object(pg.policy, 'validate_environment'),
              patch.object(pg.policy, 'verify_source_identity') as verify,
              patch.object(daily, '_read_private', return_value='a'*64),
              patch.object(pg.policy, 'read_backup_password', return_value='fixture'),
              patch.object(pg, 'primary') as primary,
              patch.object(pg, 'schema_digest', side_effect=['a'*64, 'b'*64]),
              patch.object(pg, 'provision') as provision):
            daily.check_schema()
            primary.assert_called_once_with(pg.policy.BACKUP_ROLE, 'fixture')
            source = primary.return_value.__enter__.return_value
            self.assertIn('READ ONLY', source.execute.call_args_list[0].args[0])
            verify.assert_called_once()
            with self.assertRaisesRegex(ValueError, 'FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED'):
                daily.check_schema()
            provision.assert_not_called()

    def test_schema_refusal_has_structured_release_reason(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        from unittest.mock import patch
        from ops.server.formal import backup_daily as daily
        output = StringIO()
        reason = 'FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED'
        with (patch('sys.argv', ['backup_daily', 'check-schema']), redirect_stdout(output),
              patch.object(daily, 'check_schema', side_effect=ValueError(reason))):
            self.assertEqual(daily.main(), 1)
        self.assertEqual(json.loads(output.getvalue()), dict(status='PRECHECK_REFUSED', reason=reason))
