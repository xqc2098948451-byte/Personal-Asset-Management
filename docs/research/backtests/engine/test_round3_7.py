import unittest
from collections import Counter
from dataclasses import replace

import round3_7 as r
import round3_7_report as report
from simulator import simulate


class StrategicRanges(unittest.TestCase):
    def setUp(self):
        self.design = next(r.designs())
        self.s = replace(r.settings_for('100_300'), reserve_months=8)

    def test_grid(self):
        designs = set(r.designs())
        self.assertEqual(Counter(d[0] for d in designs),
                         dict(Conservative=90, Balanced=60, Aggressive=180))
        self.assertEqual(len(set(r.jobs())), 4950)
        for d in designs:
            p = r.policy_for(d, .05)
            self.assertAlmostEqual(sum(p.targets), 1)
            self.assertAlmostEqual(sum(p.equity_weights), 1)
            self.assertEqual(p.alpha, 0)
            for target, low in zip(p.targets, p.lower):
                self.assertAlmostEqual(target-low, .05)

    def test_reference_100_0_and_stress(self):
        w = r.LOCAL[0]
        cases = r.group((self.design, '100_300', w))
        self.assertEqual(len(cases), 16)
        for row in cases:
            if row['capped'] or row['tact_split']:
                continue
            path = r.paths(w, r.PROFILES['Short'])[row['case']]
            s, expenses = self.s, None
            if row['case'] == 'S2':
                s = replace(s, income_stop=r.STOP, short_haircut=.02)
                day = next(d for d, _ in path if (d.year, d.month) == r.STOP[2])
                expenses = {day: 10000}
            ref = simulate(path, r.policy_for(self.design, 0.), s, diagnostics=True, expenses=expenses)
            for name in ('annual_twr', 'max_drawdown', 'queue_completion_days', 'final_cny'):
                self.assertAlmostEqual(row[name], ref[name], places=6)

    def test_reserve_separate_and_alert_reentry(self):
        p = r.policy_for(self.design, .05)
        series = ([(None, f, (x,)*5) for f, x in [(1, 1), (1.02, .5), (1, 1.1), (1, .5)]], 1.)
        a = r.ledger(series, p, self.s, False, False, (-15, -20))
        self.assertAlmostEqual(a['parked_cny'], (500000-40000)*.05*1.02)
        self.assertEqual(a['alert_15'], 2)
        self.assertEqual(a['alert_20'], 2)
        self.assertIsNone(a['queue_completion_days'])

    def test_s2(self):
        for months, unpaid in [(6, 10400), (7, 5500), (8, 600), (9, 0), (10, 0)]:
            s = replace(self.s, reserve_months=months)
            liquid, short, arrears = 10000, (months-2)*5000, 0.
            for m in r.STOP:
                liquid, short, external, funds, gap = r.flows(m, liquid, short, s, True)
                self.assertEqual(funds, 0)
                arrears += gap
            self.assertAlmostEqual(arrears, unpaid)

    def test_cap_cost_and_queue(self):
        p = r.policy_for(self.design, .05)
        s = replace(self.s, bucket_limits=(100000, 100000))
        series = ([(None, 1, (1,)*5), (None, 1, (2, 2, 1, 1, 1))], 1.)
        a, b = [r.ledger(series, p, s, cap, False, ()) for cap in (True, False)]
        self.assertAlmostEqual(a['us_max'], .75)
        self.assertGreater(b['us_max'], .75)
        self.assertEqual(a['switches'], 1)
        self.assertGreater(a['switch_cost_cny'], 0)
        self.assertAlmostEqual(b['final_cny']-a['final_cny'], a['switch_cost_cny'])
        self.assertEqual(a['queue_completion_days'], 1)

    def test_paired_gate_and_selection(self):
        idx = {}
        for limit, w in report.BASE:
            for case in ('base', 'joint', 'fx', 'S2'):
                idx[limit, w, .05, True, case] = dict(
                    annual_twr=.04, max_drawdown=.1, unpaid_cny=0, gap=0, us_max=.7,
                    queue_completion_days=100, switches=0, switch_cost_cny=0,
                    alert_15=1, alert_18=2, alert_20=0)
        key = ('Conservative', 20, '30/40/30', 'Short', 9)
        shock = idx['100_500', r.LOCAL[1], .05, True, 'joint']
        shock['max_drawdown'] = .11
        good = report.score(key, idx)
        self.assertTrue(good['passes'])
        shock['max_drawdown'] = .11001
        bad = report.score(key, idx)
        self.assertFalse(bad['passes'])
        eligible, best, alert = report.choose([bad, good, dict(good, gap=.015, annual_twr=.1)])
        self.assertEqual(eligible, [good])
        self.assertEqual(alert, -15)
        with self.assertRaises(ValueError):
            report.analyze([])
