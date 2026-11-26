from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from shlex import split
import unittest
from unittest.mock import patch

from ops.server.formal import runtime_observer as observer


class FormalRuntimeObserverTest(unittest.TestCase):
    def sample_row(self):
        sampled_at = datetime(2026, 11, 27, tzinfo=timezone.utc)
        return dict(sampled_at=sampled_at.isoformat(), units=dict.fromkeys(observer.FORMAL_UNITS, 'active'),
                    storage_guard='active', https_reachable=True,
                    tls_not_after=(sampled_at + timedelta(days=7, seconds=1)).isoformat(),
                    memory_available_bytes=26, memory_total_bytes=100,
                    disk_free_bytes=26, disk_total_bytes=100)

    def run_observer(self, row):
        unit = Path(observer.__file__).with_name('pam-formal-observer.service').read_text(encoding='utf-8')
        args = split(next(line.removeprefix('ExecStart=') for line in unit.splitlines()
                         if line.startswith('ExecStart=')))
        self.assertEqual(args[1:4], ['-B', '-m', observer.__name__])
        output = io.StringIO()
        with (patch('sys.argv', args[3:]), patch.object(observer, 'sample', return_value=row),
              patch.object(observer, 'write_receipt') as receipt, redirect_stdout(output)):
            observer.main()
        receipt.assert_called_once_with(Path(args[-1]), row)
        return output.getvalue().splitlines()

    def test_healthy_tick_has_no_stdout(self):
        self.assertEqual(self.run_observer(self.sample_row()), [])

    def test_combined_anomalies_emit_one_redacted_alert(self):
        row = self.sample_row()
        unit = observer.FORMAL_UNITS[0]
        row['units'][unit] = 'unexpected-private-unit-state'
        row.update(storage_guard=None, https_reachable=False, memory_available_bytes=25, disk_free_bytes=24,
                   tls_not_after='2026-12-04T00:00:00+00:00', origin='https://private-host.test')
        line, = self.run_observer(row)
        self.assertEqual(json.loads(line), dict(event='formal_observer_alert', sampled_at=row['sampled_at'],
            reasons=[f'unit_not_active:{unit}', f'unit_not_active:{observer.STORAGE_GUARD}', 'https_unreachable',
                     'tls_expiring', 'memory_usage_high', 'disk_usage_high']))

    def test_expired_certificate_and_failed_tls_probe(self):
        row = self.sample_row()
        for expiry in ('2026-11-26T23:59:59+00:00', row['sampled_at']):
            with self.subTest(expiry=expiry):
                self.assertEqual(observer.alert_reasons(row | {'tls_not_after': expiry}), ['tls_expired'])
        self.assertEqual(observer.alert_reasons(row | {'tls_not_after': None, 'https_reachable': False}),
                         ['https_unreachable'])
