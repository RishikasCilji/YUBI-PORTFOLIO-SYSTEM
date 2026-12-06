import unittest
from collections import defaultdict
from helpers import client
from pms.compliance import eligible
from pms.fuzz import run_fuzz
from pms.sim import Simulation
from pms.universe import UNIVERSE


def replay(sim):
    """Rebuild every account purely from the audit log; must equal the live ledger exactly."""
    cash = {c.cid: int(round(c.aum0 * 100)) for c in sim.clients}
    units = defaultdict(lambda: defaultdict(int))
    for e in sim.audit.entries:
        p = e["payload"]
        if e["kind"] == "FLOW":
            cash[p["cid"]] += p["paise"]
        elif e["kind"] == "FILLS":
            for iid, side, u, val in p["fills"]:
                sgn = 1 if side == "SELL" else -1
                cash[p["cid"]] += sgn * val
                units[p["cid"]][iid] -= sgn * u
                assert cash[p["cid"]] >= 0 and units[p["cid"]][iid] >= 0
    return cash, units


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = Simulation()
        cls.rep = cls.sim.run()

    def test_zero_breaches_zero_unsuitable_full_horizon(self):
        c = self.rep["compliance"]
        self.assertEqual(c["account_days_audited"], 50 * 504)
        self.assertEqual(c["eod_hard_breaches"], 0)
        self.assertEqual(c["unsuitable_trades_executed"], 0)
        self.assertTrue(c["cash_never_negative"] and c["no_negative_units"])
        self.assertEqual(self.rep["gate"]["escalated_to_human"], 0)

    def test_rating_events_force_sales_of_newly_ineligible_bonds(self):
        self.assertGreater(self.rep["gate"]["forced_sells"], 0)
        m = self.sim.mkt.series[-1]
        for c in self.sim.clients:
            for iid, u in self.sim.accounts[c.cid].units.items():
                if u:
                    self.assertTrue(eligible(c, UNIVERSE[iid], m.rating), (c.cid, iid))

    def test_ledger_replays_exactly_from_audit_log(self):
        cash, units = replay(self.sim)
        for c in self.sim.clients:
            a = self.sim.accounts[c.cid]
            self.assertEqual(cash[c.cid], a.cash)
            self.assertEqual({k: v for k, v in units[c.cid].items() if v}, {k: v for k, v in a.units.items() if v})

    def test_deterministic_across_runs(self):
        again = Simulation().run()
        self.assertEqual(again["state_digest"], self.rep["state_digest"])
        self.assertEqual(again["audit"]["head"], self.rep["audit"]["head"])

    def test_drawdown_limits_observed_in_simulation(self):
        self.assertEqual(self.rep["performance"]["accounts_within_dd_limit"], 50)

    def test_every_executed_fill_has_an_approved_decision(self):
        approved = sum(1 for e in self.sim.audit.entries if e["kind"] == "DECISION" and e["payload"]["ok"])
        fills = sum(1 for e in self.sim.audit.entries if e["kind"] == "FILLS")
        self.assertEqual(approved, fills)

    def test_planned_withdrawals_always_fully_funded(self):
        self.assertEqual(self.rep["gate"]["withdrawal_shortfalls"], 0)


class StressTests(unittest.TestCase):
    def test_beyond_assumption_shocks_are_detected_and_cured_fast(self):
        s = Simulation(scenario="adversarial", shock_mult=12.0)
        r = s.run()
        self.assertGreater(r["compliance"]["eod_hard_breaches"], 0)           # we are honest: breaches appear
        self.assertLessEqual(r["compliance"]["max_days_to_cure"], 2)
        self.assertEqual(r["compliance"]["unsuitable_trades_executed"], 0)
        self.assertTrue(r["compliance"]["cash_never_negative"])
        rules = set(r["compliance"]["breaches_by_rule"])
        self.assertIn("EQUITY_CAP", rules)
        self.assertTrue(rules <= {"EQUITY_CAP", "LIQUIDITY"}, rules)        # only passive, market-driven rules

    def test_moderately_beyond_assumption_still_clean(self):
        r = Simulation(scenario="adversarial", shock_mult=6.0).run()
        self.assertEqual(r["compliance"]["eod_hard_breaches"], 0)


class FuzzTests(unittest.TestCase):
    def test_gate_survives_adversarial_proposer(self):
        r = run_fuzz(6000, seed=99)
        self.assertEqual(r["oracle_disagreements"], 0)
        self.assertEqual(r["approved_post_violations"], 0)
        self.assertGreater(r["approved"], 100)
        self.assertEqual(r["executed"], r["approved"])
        self.assertGreater(r["reasons"].get("POST_TRADE_VIOLATION", 0), 100)
        self.assertEqual(r["volume_budget_breaches"], 0)               # cumulative daily volume respected
        self.assertEqual(r["ledger_invariant_failures"], 0)
        self.assertEqual(r["execute_bypass_blocked"], r["bypass_attempts"])


if __name__ == "__main__":
    unittest.main()
