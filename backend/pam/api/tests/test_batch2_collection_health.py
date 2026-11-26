from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from pam.api import formal_collection_health as health


class FormalReceiptTests(SimpleTestCase):
    def test_one_source_error_does_not_hide_other_receipts(self):
        with TemporaryDirectory() as folder:
            profile = SimpleNamespace(data_root=Path(folder))
            (profile.data_root / 'source-collection').mkdir()
            outcomes = [{}, ValueError('invalid'), PermissionError('unreadable'), DatabaseError('unavailable'),
                        {'SOURCE06': {'status': 'PUBLISHED'}}]
            with (patch.object(health, 'read_collection_reports', side_effect=outcomes),
                  self.assertLogs(health.logger, level='DEBUG') as logs):
                self.assertEqual(health._reports(profile), outcomes[-1])
        self.assertEqual([entry.getMessage() for entry in logs.records], [
            'COLLECTION_RECEIPT_MISSING SOURCE01', 'COLLECTION_RECEIPT_INVALID SOURCE02',
            'COLLECTION_RECEIPT_READ_FAILED SOURCE04', 'COLLECTION_RECEIPT_DB_FAILED SOURCE05',
        ])
