import unittest
from unittest.mock import patch

import round3_6 as r
import round3_6_report as report


class BulletsAndGap(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(len(set(r.jobs())), 60*len(r.IDS))
        for tier, count in [('Balanced', 57), ('Aggressive', 36)]:
            grid = list(r.designs(tier))
            self.assertEqual(len(set(v for v, _, _ in grid)), count)
            for v, months, params in grid:
                if v.startswith('E'):
                    self.assertAlmostEqual(sum(params['targets']), 1.)
                    for target, low in zip(params['targets'], params['lower']):
                        self.assertAlmostEqual(target-low, .05)
                else:
                    self.assertEqual(months, 6)
                    if tier == 'Aggressive':
                        self.assertEqual(params['tact_cash_floor'], 0.)

    def test_budget_tracks_marked_minimum(self):
        b = r.Budget()
        for cash in (8, 2, 5):
            b.append(dict(cash=cash, positions=[5, 2, 1], receivable=0))
        self.assertEqual(b.minimum, .2)

    def test_s2_and_baseline(self):
        for tier, expected in [('Balanced', {6: 10400, 8: 600, 9: 0}),
                               ('Aggressive', {4: 20200, 5: 15300, 6: 10400})]:
            grid = [d for d in r.designs(tier) if d[0].startswith('E')]
            with patch.object(r, 'designs', return_value=grid):
                rows = r.group((tier, 'Medium', '100_500', r.LOCAL[0], 1))
            self.assertEqual(len(rows), len(grid)*3)
            for row in rows:
                if row['case'] == 'S2':
                    amount = expected[row['reserve_months']]
                    self.assertAlmostEqual(row['unpaid_cny'], amount)
                    self.assertAlmostEqual(row['gap'], amount/40000)
                if row['case'] == 'base':
                    self.assertTrue(0 <= row['min_cash_ratio'] <= 1)

    def test_paired_median_and_both_windows(self):
        index = {}
        for window in r.CORE:
            for i in r.IDS:
                key = ('Balanced', 'Short', '100_300', window, i, 'E50M6')
                index[*key, 'base'] = dict(annual_twr=.05, max_drawdown=.1*i,
                    queue_completion_days=None, min_cash_ratio=.05, depleted_sessions=1, sessions=10)
                if window in r.LOCAL:
                    index[*key, 'joint'] = dict(max_drawdown=.1*i + (.02 if i == 1 else .009))
        args = (index, 'Balanced', 'Short', '100_300', 'E50M6')
        result = report.score(*args)
        self.assertTrue(result['passes'])
        self.assertEqual(result['delta_annual_twr'], 0)
        self.assertIsNone(result['queue_completion_days'])
        for key, row in index.items():
            if key[3] == r.LOCAL[1] and key[-1] == 'joint':
                row['max_drawdown'] += .002
        self.assertFalse(report.score(*args)['passes'])

    def test_incomplete_matrix(self):
        with self.assertRaises(ValueError):
            report.validate([])
