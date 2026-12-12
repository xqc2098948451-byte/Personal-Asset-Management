import unittest
from dataclasses import replace
from unittest.mock import patch

import round3_4
import round3_5 as r
from round3_5_report import analyze
from simulator import simulate
from test_simulator import P, S, path


class BucketCaps(unittest.TestCase):
    policy = replace(P, tp=None, tact_split=0, equity_weights=(.5, .5, 0))
    settings = replace(S, initial=1200, daily_limit=400, buy_fees=(0,)*5)

    def test_invalid(self):
        for caps in ((), (100,), (1, 2, 3), (-1, 300), (100, -1), (100, float('nan')),
                     (float('inf'), 100), ('100', 300), 100):
            with self.subTest(caps=caps), self.assertRaises(ValueError):
                simulate(path([100]), self.policy, replace(self.settings, bucket_limits=caps))

    def test_independent_fifo_and_shared_default(self):
        rows = path([100]*7)
        for caps, used, cleared in [
                (None, [400, 400, 400, 0, 0, 0, 0], 3),
                ((100, 300), [400, 400, 100, 100, 100, 100, 0], 6),
                ((0, 300), [300, 300, 0, 0, 0, 0, 0], None)]:
            with self.subTest(caps=caps):
                log = []
                s = replace(self.settings, bucket_limits=caps)
                result = simulate(rows, self.policy, s, log, diagnostics=True)
                self.assertEqual([x['used'] for x in log], used)
                self.assertEqual(result['queue_completion_days'], cleared)
                self.assertEqual(result['queue_calendar_days'], cleared)
                if caps:
                    self.assertEqual(log[0]['earmark'][:2], [600-caps[0], 300])

    def test_strategy_and_tactical_share_only_their_own_bucket(self):
        rows = path([100, 80, 80])
        for _, prices in rows:
            prices[1] = prices[0]
        p = replace(self.policy, tact_split=.5, equity_weights=(1, 0, 0))
        for lag in (0, 1):
            with self.subTest(lag=lag):
                s = replace(self.settings, initial=10000, bucket_limits=(100, 300), lag=lag,
                            quota_schedule=((rows[0][0], (0,)),))
                log = []
                simulate(rows, p, s, log)
                self.assertEqual(log[1+lag]['strategic_used'], 100)
                self.assertEqual(log[1+lag]['used'], 400)
                self.assertEqual(log[1+lag]['positions'][:2], [0, 300])
                if lag:
                    self.assertEqual(log[1]['used'], 100)

    def test_next_close_reserves_independent_amounts(self):
        rows = path([100, 80, 80])
        for _, prices in rows:
            prices[1] = prices[0]
        p = replace(self.policy, tact_split=1)
        log = []
        simulate(rows, p, replace(self.settings, lag=1, bucket_limits=(100, 300)), log)
        self.assertEqual(log[2]['positions'][:2], [100, 300])
        self.assertEqual(log[2]['used'], 400)


class Round35Tests(unittest.TestCase):
    def test_matrix(self):
        jobs = list(r.jobs())
        self.assertEqual(len(jobs), len(set(jobs)))
        self.assertEqual(len(jobs), 720)
        self.assertEqual(sum(j[1] in r.LOCAL for j in jobs), 288)
        self.assertEqual(sum(j[-1] == 'Prod_'+j[0] for j in jobs), 45)
        self.assertEqual(r.LIMITS, {'100_300': (100, 300), '100_500': (100, 500),
                                    '300_1000': (300, 1000)})
        for key, caps in r.LIMITS.items():
            self.assertEqual(r.settings_for(key).bucket_limits, caps)
        self.assertEqual(r.MIXES, {**round3_4.MIXES, 'Mix_NdxTilted': (.25, .35, .40),
                                   'Mix_NdxHeavy': (.30, .40, .30)})
        self.assertIs(r.samples, round3_4.samples)
        with self.assertRaises(ValueError):
            analyze([])

    def test_real_pairs(self):
        tier = 'Conservative'
        for mix, profile, gap in [('Mix_NdxHeavy', 'Medium', 10400),
                                  ('Mix_UserHigh', 'Prod_Conservative', 600)]:
            with patch.object(r, 'samples', return_value={1:r.samples(tier)[1]}):
                g = r.group((tier, r.LOCAL[0], '100_500', mix, profile))
            pair = g['pairs'][0]
            self.assertAlmostEqual(pair['S2']['unpaid_cny'], gap)
            for case in ('joint', 'fx', 'S2'):
                for field in r.FIELDS:
                    delta = pair[case][field]-pair['base'][field]
                    self.assertEqual(g['summary'][case+'-base'][field]['P50'], delta)
