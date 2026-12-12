import unittest
from datetime import date

from round3_3 import Crisis, PROFILES, SHOCK, jobs, sensitivity, stressed
from round3_3_report import tenor


class Round33Tests(unittest.TestCase):
    def test_design(self):
        cases = list(jobs())
        self.assertEqual(len(set(cases)), 129)
        self.assertEqual([sum(j[0] == p for j in cases) for p in ('A','B','GFC')], [108,18,3])

    def test_tenor_and_shock(self):
        data = [(d, [1.]*5, 1., 1., 1.) for d in (date(2022,1,3), SHOCK, date(2022,1,5))]
        for weights, target in zip(PROFILES.values(), (2.075, 2.775, 3.825)):
            nodes = tenor(weights)
            self.assertAlmostEqual(sum(nodes.values()), 1)
            self.assertAlmostEqual(sum(w*y for w,y in zip(nodes.values(), (.5,3,5,7,10))), target)
            self.assertAlmostEqual(sensitivity(weights)['rate_duration'], target)
            loss = target*.015 + (target-.5*weights[0])*.01
            nav = [p[3] for _,p in stressed(data, weights, True)]
            self.assertEqual(nav[0], 1.)
            self.assertAlmostEqual(nav[1], 1-loss)
            self.assertAlmostEqual(nav[2], nav[1])

    def test_crisis_flows(self):
        c = Crisis(10)
        for day, worth in [('2007-12-31',100), ('2008-01-02',90), ('2008-01-03',99),
                           ('2008-02-01',109), ('2009-01-02',50)]:
            c.append(dict(day=day, worth=worth))
        self.assertAlmostEqual(c.dd, .2)
        self.assertAlmostEqual(c.nav, .88)
