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
