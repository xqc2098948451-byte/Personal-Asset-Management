import csv
import unittest
from decimal import Decimal

import round3_8 as a
from round3_8_report import report


class Calibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = a.compute()

    def test_frozen_paths(self):
        source = a.r.ROOT/'runs/20261212-184551-round3_7-strategic-ranges-us-cap/raw.csv'
        designs = {(tier, str(e), '/'.join(map(str, mix)), profile, str(m))
                   for tier, e, mix, profile, m in a.DESIGNS}
        def key(row):
            return tuple(row[k] for k in ('tier', 'window', 'limit', 'case'))
        with source.open(encoding='utf8') as f:
            prior = {key(row): float(row['annual_twr']) for row in csv.DictReader(f)
                     if row['capped'] == 'True' and row['tact_split'] == '0.05'
                     and tuple(row[k] for k in a.r.KEY) in designs}
        self.assertEqual(len(prior), 99)
        self.assertEqual(len(self.data['rows']), 99)
        for row in self.data['rows']:
            self.assertAlmostEqual(row['annual_twr'], prior.pop(key(row)), places=12)
            self.assertLessEqual(row['us_max'], .75)
            self.assertLess(row['duration_P50'], row['strategic_duration_P50'])
        self.assertFalse(prior)

    def test_benchmark_and_bands(self):
        for info in self.data['metrics'].values():
            b = info['benchmark']
            self.assertAlmostEqual(b['duration_years'], b['target_years'], places=5)
            for group in ('curve', 'tenor'):
                self.assertEqual(sum(Decimal(str(w)) for w in b[group].values()), 1)
            self.assertAlmostEqual(b['ytm'], a.dot(b['curve'].values(), b['by_curve'].values()))
            self.assertLess(info['after_initial_queue']['days'], info['days'])
            p = info['parameters']
            self.assertLessEqual(p['bond.duration.lower'], p['bond.duration.target'])
            self.assertLessEqual(p['bond.duration.target'], p['bond.duration.upper'])
            for key in a.DRIFTS:
                self.assertGreaterEqual(100*p[key+'_tolerance']+1e-9, info['stats'][key]['P99'])
            self.assertLessEqual(info['stats']['high_bp']['P99'], 10000*p['bond.ytm.upper_tolerance'])
            self.assertGreaterEqual(info['stats']['low_bp']['P1'], -10000*p['bond.ytm.lower_tolerance'])

    def test_direction_and_percentiles(self):
        x = list(a.drift((10, 20, 20, 40, 10), (60, 30, 10, 30, 40, 30)))
        self.assertEqual(x, [5, 0, 0, 5, 0, 0, 5, 0, 0, 0, 0, 5])
        self.assertEqual(a.stats([100, 0])['P95'], 95)

    def test_quarterly_reset_and_drift(self):
        window = a.r.LOCAL[0]
        rows = a.series(window)
        weights = a.sleeves(window, 'Long', 'fx')
        self.assertTrue(any(abs(w[0]-.35) > .001 for w in weights))
        for i, (d, *_) in enumerate(rows):
            if not i or (d.month-1)//3 != (rows[i-1][0].month-1)//3:
                self.assertAlmostEqual(a.dot(weights[i], a.RATE), 3.825)

    def test_tables(self):
        lines = report(self.data['metrics']).splitlines()
        self.assertEqual(sum(line.startswith('|allocation.') for line in lines), 18)
        for line in lines:
            if line.startswith(('|allocation.', '|equity.')):
                self.assertEqual(line.count('|'), 8)
