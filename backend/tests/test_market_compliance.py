import unittest
from helpers import _MKT, client
from pms.compliance import eligible, evaluate, non_worsening, Violation
from pms.market import Market
from pms.universe import EVENTS, UNIVERSE


class MarketTests(unittest.TestCase):
    def test_deterministic(self):
        a, b = Market(60, 3), Market(60, 3)
        self.assertEqual([d.close for d in a.series], [d.close for d in b.series])
        self.assertNotEqual(Market(60, 4).series[-1].close, a.series[-1].close)

    def test_intraday_moves_respect_provable_bound(self):
        for d in _MKT.series:
            for i, ins in UNIVERSE.items():
                self.assertLessEqual(abs(d.close[i] / d.open[i] - 1), ins.shock_bound())

    def test_events_change_ratings_and_watch_precedes(self):
        for (day, iid, newr, drop, lead) in EVENTS:
            self.assertEqual(_MKT.series[day].rating[iid], newr)
            self.assertNotEqual(_MKT.series[day - 1].rating[iid], newr)
            if lead:
                self.assertIn(iid, _MKT.series[day - 1].watch)
            else:
                self.assertNotIn(iid, _MKT.series[day - 1].watch)

    def test_adversarial_shocks_exceed_bound(self):
        m = Market(504, 7, "adversarial", 12.0)
        ratio = max(abs(m.series[t].close["NIFTY_ETF"] / m.series[t].open["NIFTY_ETF"] - 1)
                    / UNIVERSE["NIFTY_ETF"].shock_bound() for t in m.shock_days)
        self.assertGreater(ratio, 1.5)


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.m = _MKT.series[1]
        self.px, self.r = self.m.open, self.m.rating

    def test_eligibility(self):
        c = client(min_rating=3, exclusions=frozenset({"TOBACCO"}), max_risk_class=3)
        self.assertTrue(eligible(c, UNIVERSE["VEGA_AUTO"], self.r))
        self.assertFalse(eligible(c, UNIVERSE["PINNACLE_RETAIL"], self.r))      # BBB below min rating
        self.assertFalse(eligible(c, UNIVERSE["GRANITE_TOBACCO"], self.r))      # excluded + low rating
        self.assertFalse(eligible(c, UNIVERSE["NIFTY_ETF"], self.r))            # risk class 4 > 3
        self.assertTrue(eligible(c, UNIVERSE["GSEC10Y"], self.r))

    def test_stress_tightens_concentration(self):
        c = client()
        px = self.px["MERIDIAN_PWR"]
        units = {"MERIDIAN_PWR": int(0.119 * 1e7 / px)}
        cash = int((1e7 - units["MERIDIAN_PWR"] * px) * 100)
        self.assertEqual(evaluate(c, cash, units, self.px, self.r, False), [])
        stressed = evaluate(c, cash, units, self.px, self.r, True)
        self.assertEqual([v.rule for v in stressed], ["ISSUER_CONC"])

    def test_ineligible_and_cash_negative_and_liquidity(self):
        c = client(min_rating=3)
        units = {"PINNACLE_RETAIL": 1000}
        rules = {v.rule for v in evaluate(c, -5, units, self.px, self.r, False)}
        self.assertTrue({"INELIGIBLE", "CASH_NEG"} <= rules)
        # all risk assets, almost no liquidity
        units = {"NIFTY_ETF": 30000}
        rules = {v.rule for v in evaluate(c, 100, units, self.px, self.r, False)}
        self.assertIn("LIQUIDITY", rules)

    def test_planned_withdrawals_raise_liquidity_requirement(self):
        c = client(min_liquid=0.05)
        units = {"GSEC5Y": int(0.9e7 / self.px["GSEC5Y"])}
        cash = int((1e7 - units["GSEC5Y"] * self.px["GSEC5Y"]) * 100)
        self.assertNotIn("LIQUIDITY", {v.rule for v in evaluate(c, cash, units, self.px, self.r, False, 0.0)})
        self.assertIn("LIQUIDITY", {v.rule for v in evaluate(c, cash, units, self.px, self.r, False, 3e6)})

    def test_non_worsening(self):
        pre = [Violation("A", 0.10), Violation("B", 0.02)]
        self.assertTrue(non_worsening(pre, [Violation("A", 0.05)]))
        self.assertFalse(non_worsening(pre, [Violation("A", 0.20)]))
        self.assertFalse(non_worsening(pre, [Violation("C", 0.01)]))
        self.assertTrue(non_worsening(pre, []))


if __name__ == "__main__":
    unittest.main()
