from datetime import date, timedelta
from decimal import Decimal as D
from unittest import TestCase
from pam.calculation.bonds.presentation import summarize, BANDS


class BondPresentationTests(TestCase):
    def test_exact_boundaries_and_zero_bands(self):
        today = date(2026, 1, 1)
        rows = [dict(key=str(i), value=D(100), face=D(100), duration=D(2), dv01=D('.02'),
            maturity=today + timedelta(days=days)) for i, days in enumerate((365, 366, 1095, 1096, 1826, 2556, 3651))]
        result = summarize(rows, today)
        for (_, actual), count in zip(result['bands'], (1, 2, 1, 1, 1, 1)):
            self.assertAlmostEqual(actual, D(count)/7, places=25)
        self.assertEqual(len(result['bands']), len(BANDS))

    def test_contributions_use_full_portfolio_and_actual_dv01(self):
        rows = [dict(key='a', value=D(300), face=D(300), duration=D(1), dv01=D('.03'), maturity=date(2027, 1, 1)),
                dict(key='b', value=D(100), face=D(100), duration=D(5), dv01=D('.05'), maturity=date(2030, 1, 1))]
        result = summarize(rows, date(2026, 1, 1))
        self.assertEqual(result['positions']['a'], dict(duration_contribution=D('.75'), risk_share=D('.375')))
        self.assertEqual(result['positions']['b'], dict(duration_contribution=D('1.25'), risk_share=D('.625')))
        self.assertEqual(sum(v for _, v in result['bands']), 1)

    def test_missing_nonzero_position_does_not_become_partial_portfolio(self):
        row = dict(key='a', value=D(100), face=D(100), duration=None, dv01=D('.02'), maturity=None)
        result = summarize([row], date(2026, 1, 1))
        self.assertTrue(all(v is None for _, v in result['bands']))
        self.assertIsNone(result['positions']['a']['duration_contribution'])
        self.assertEqual(result['positions']['a']['risk_share'], 1)

    def test_zero_exposure_does_not_require_contract_and_empty_has_no_proportion(self):
        result = summarize([dict(key='zero', value=D(0), face=D(0), duration=None, dv01=None, maturity=None)], date(2026, 1, 1))
        self.assertTrue(all(v is None for _, v in result['bands']))
        self.assertIsNone(result['positions']['zero']['risk_share'])
