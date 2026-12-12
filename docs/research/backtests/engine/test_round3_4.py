import unittest
from unittest.mock import patch

import round3_4 as r
from round3 import SHOCK
from round3_4_report import choose, score


class Round34Tests(unittest.TestCase):
    def test_matrix(self):
        jobs = list(r.jobs())
        self.assertEqual(len(jobs), 450)
        self.assertEqual(len(set(jobs)), 450)
        self.assertEqual(sum(j[1] in r.LOCAL for j in jobs), 180)
        self.assertEqual(sum(j[-1].startswith('Prod_') for j in jobs), 45)
        self.assertEqual(r.PROD, {
            'Conservative': ((.4, .45, .15), (.65, .1, .25), 8),
            'Balanced': ((.6, .25, .15), (.5, .1, .4), 6),
            'Aggressive': ((.75, .15, .1), (.35, .1, .55), 6)})
        self.assertEqual(r.MIXES['Mix_UserHigh'], (.5, .25, .25))

    def test_paired_halton(self):
        self.assertEqual([r.radical(i, 2) for i in range(1, 5)], [.5, .25, .75, .125])
        self.assertAlmostEqual(r.radical(5, 3), 7/9)
        for tier in r.TARGETS:
            samples = r.samples(tier)
            self.assertEqual(list(samples), list(range(1, 37)))
            self.assertEqual(len(set(samples.values())), 36)
            for i, p in samples.items():
                lo, hi = r.PRESETS[tier][3]
                self.assertAlmostEqual((p.tact_split*100-lo)/(hi-lo), r.radical(31032+i, 2))
                self.assertIsNone(p.tp)
                self.assertEqual(p.backflow, 0.)

    def test_paths(self):
        rows = r.paths(r.LOCAL[0], r.PROFILES['Long'])
        self.assertIs(rows['S2'], rows['base'])
        i = next(i for i, (d, _) in enumerate(rows['base']) if d >= SHOCK)
        for case in ('joint', 'fx'):
            self.assertEqual(rows[case][:i], rows['base'][:i])
            self.assertLess(rows[case][i][1][3], rows['base'][i][1][3])
        for j, factor in [(0, .85), (1, .85), (2, 1), (4, 1)]:
            self.assertAlmostEqual(rows['fx'][i][1][j], factor*rows['base'][i][1][j])

    def test_real_stress_pair(self):
        for profile, gap in [('Medium', 10400), ('Prod_Conservative', 600)]:
            p = r.samples('Conservative')[1]
            with patch.object(r, 'samples', return_value={1:p}):
                g = r.group(('Conservative', r.LOCAL[1], 300, 'Mix_UserHigh', profile))
            pair = g['pairs'][0]
            self.assertAlmostEqual(pair['S2']['unpaid_cny'], gap)
            for name in ('joint', 'fx', 'S2'):
                for field in r.FIELDS:
                    self.assertEqual(pair[name+'-base'][field], pair[name][field]-pair['base'][field])

    def test_both_windows_and_ranking(self):
        def row(window, dd):
            summary = {'base': {'annual_twr': {'P50': .05}, 'max_drawdown': {'P50': .12}},
                       'joint-base': {'max_drawdown': {'P50': dd}},
                       'fx-base': {'max_drawdown': {'P50': .02}}, 'cleared': 36}
            return dict(window=window, mix='Mix_UserHigh', profile='Medium', summary=summary,
                        pairs=[{'S2': {'unpaid_cny': 10400}}])
        a, b = r.LOCAL
        ok = score([row(a, .01), row(b, 0)])
        bad = score([row(a, 0), row(b, .010001)])
        self.assertIsNone(choose([bad]))
        self.assertEqual(choose([bad, dict(ok, cleared=71, cagr=.08), ok]), ok)
        self.assertEqual(choose([ok, dict(ok, cagr=.06)])['cagr'], .06)
