"""Trust-boundary tests: immutability of agent inputs, ledger-only writes, flows, de-risk state, withdrawals."""
import dataclasses
import os
import re
import unittest
from helpers import _MKT, client, snap
from pms.agents import ConstructionAgent, RebalanceAgent, RiskAgent
from pms.clients import make_clients
from pms.execution import Order
from pms.ledger import Account, Ledger, LedgerError
from pms.sim import Simulation
from pms.snapshots import AccountView, MarketSnapshot

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "pms")


class LedgerOnlyWritesTests(unittest.TestCase):
    def test_no_module_except_ledger_writes_balances(self):
        """Static architecture invariant: cash / holdings / costs are assigned only inside ledger.py."""
        pats = [re.compile(r"\.(cash|costs_paise|flows_net_paise)\s*(\+|-)?=(?!=)"),
                re.compile(r"\.units\s*(\[[^\]]*\])?\s*(\+|-)?=(?!=)")]
        offenders = []
        for fn in sorted(os.listdir(SRC)):
            if not fn.endswith(".py") or fn == "ledger.py":
                continue
            with open(os.path.join(SRC, fn)) as fh:
                for n, line in enumerate(fh, 1):
                    code = line.split("#")[0]
                    if any(p.search(code) for p in pats):
                        offenders.append(f"{fn}:{n}: {line.strip()}")
        self.assertEqual(offenders, [])

    def test_flow_posting_is_idempotent_atomic_and_validated(self):
        led, a = Ledger(), Account("T", 1000)
        self.assertTrue(led.post_flow("e1", a, 500, "CONTRIBUTION"))
        self.assertFalse(led.post_flow("e1", a, 500, "CONTRIBUTION"))        # same id: no double posting
        self.assertEqual((a.cash, a.version), (1500, 1))
        with self.assertRaises(LedgerError):
            led.post_flow("e2", a, -10 ** 9, "WITHDRAWAL")                   # overdraft
        with self.assertRaises(LedgerError):
            led.post_flow("e3", a, -5, "CONTRIBUTION")                       # sign/kind mismatch
        with self.assertRaises(LedgerError):
            led.post_flow("e4", a, 5, "BONUS")
        self.assertEqual((a.cash, a.version), (1500, 1))                     # failures changed nothing
        self.assertTrue(led.post_flow("e5", a, -1500, "WITHDRAWAL"))
        self.assertEqual(a.cash, 0)

    def test_commit_trade_rejects_invariant_violations(self):
        led, a = Ledger(), Account("T", 1000, {"X": 5})
        with self.assertRaises(LedgerError):
            led.commit_trade(a, -1, {"X": 5}, 0, 1)
        with self.assertRaises(LedgerError):
            led.commit_trade(a, 10, {"X": -1}, 0, 1)
        self.assertEqual((a.cash, a.units, a.version), (1000, {"X": 5}, 0))


class ImmutableInputsTests(unittest.TestCase):
    def test_agent_inputs_are_immutable(self):
        c = client()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            c.max_issuer = 1.0
        real = make_clients()[0]
        with self.assertRaises(TypeError):
            real.flows[5] = ()
        s = snap(1)
        with self.assertRaises(TypeError):
            s.open["GSEC5Y"] = 1.0
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s.day = 9
        v = AccountView.from_account(Account("T", 100, {"GSEC5Y": 3}))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            v.cash = 10 ** 9
        with self.assertRaises(TypeError):
            v.units["GSEC5Y"] = 10 ** 9

    def test_snapshot_exposes_no_closing_prices(self):
        self.assertFalse(hasattr(snap(1), "close"))

    def test_agents_are_pure(self):
        c, s = client(), snap(1)
        a = Account("T", int(1e9))
        view = AccountView.from_account(a)
        quotes_a = None
        sim = Simulation(days=2)
        sim.venue.start_day(s)
        q = sim.venue.quotes()
        t1 = ConstructionAgent().targets(c, s, 1.0, False, 1e7, 0.0, {})
        t2 = ConstructionAgent().targets(c, s, 1.0, False, 1e7, 0.0, {})
        self.assertEqual(t1, t2)
        o1 = RebalanceAgent().plan(c, view, s, t1, q, {}, "DEPLOY")
        o2 = RebalanceAgent().plan(c, view, s, t1, q, {}, "DEPLOY")
        self.assertEqual(o1, o2)
        self.assertEqual((a.cash, a.units, a.version), (int(1e9), {}, 0))      # nothing mutated
        args = (1.05, 1.1, 1e7, False, c, 9.5e6, 0.0)
        self.assertEqual(RiskAgent.assess(*args), RiskAgent.assess(*args))


class DeriskStateTests(unittest.TestCase):
    def setUp(self):
        self.sim = Simulation(days=4)
        self.sim.venue.start_day(MarketSnapshot.from_day(self.sim.mkt.series[0]))
        self.c = self.sim.clients[0]
        self.a = self.sim.accounts[self.c.cid]
        self.basket = [Order("GSEC5Y", "SELL", 100)]

    def run_submit(self, outcomes):
        it = iter(outcomes)
        self.sim._decide = lambda *a, **k: next(it)
        return self.sim._submit(self.c, self.a, self.basket, "DERISK", 1e9, {}, 0.0)

    def test_statuses(self):
        self.assertEqual(self.run_submit([False, False, False]), "FAILED")
        self.assertEqual(self.run_submit([False, True]), "PARTIAL")
        self.assertEqual(self.run_submit([True]), "FULL")
        self.assertEqual(self.sim._submit(self.c, self.a, [], "DERISK", 1e9, {}, 0.0), "NOOP")

    def test_pending_flag_survives_failure_and_partial_clears_only_on_full(self):
        for status, expect_pending in (("FAILED", True), ("PARTIAL", True), ("FULL", False)):
            self.a.derisk_pending = True
            self.sim._finish(self.a, "DERISK", status, 3)
            self.assertEqual(self.a.derisk_pending, expect_pending, status)
        self.a.derisk_pending = True
        self.sim._finish(self.a, "DERISK", "NOOP", 3, still_risky=True)
        self.assertTrue(self.a.derisk_pending)                                  # nothing done, still risky
        self.sim._finish(self.a, "DERISK", "NOOP", 3, still_risky=False)
        self.assertFalse(self.a.derisk_pending)                                 # genuinely nothing to do

    def test_end_to_end_failed_then_successful_derisk(self):
        sim = Simulation(days=4)
        sim.day(0)
        c = next(x for x in sim.clients if x.tolerance >= 4)
        a = sim.accounts[c.cid]
        a.derisk = a.derisk_pending = True
        a.twr, a.peak = 0.88, 1.0              # a genuine 12% drawdown (>= 60% of this mandate's limit)
        real = sim._decide
        sim._decide = lambda c_, a_, basket, tag, *r, **k: False if tag == "DERISK" else real(c_, a_, basket, tag, *r, **k)
        sim.day(1)
        self.assertTrue(a.derisk_pending)                                       # rejected: flag retained
        sim._decide = real
        risky = lambda: sum(u * _MKT.series[2].open[i] for i, u in a.units.items()
                            if u and i in ("NIFTY_ETF", "MIDCAP_ETF"))
        before = risky()
        sim.day(2)
        self.assertFalse(a.derisk_pending)                                      # completed: flag cleared
        self.assertLess(risky(), before)


class WithdrawalTests(unittest.TestCase):
    def setUp(self):
        self.sim = Simulation(days=4)
        self.snap = MarketSnapshot.from_day(self.sim.mkt.series[0])
        self.sim.venue.start_day(self.snap)
        self.c = self.sim.clients[0]
        self.a = self.sim.accounts[self.c.cid]
        self.n_audit = len(self.sim.audit.entries)

    def flow(self, amt, eid="w1"):
        return self.sim._flow(self.c, self.a, amt, False, 1e9, {}, 0.0, self.snap, eid)

    def last_flow(self):
        return [e for e in self.sim.audit.entries[self.n_audit:] if e["kind"] == "FLOW"][-1]["payload"]

    def test_withdrawal_funded_by_selling_liquid_fund(self):
        self.a.cash, self.a.units = 100, {"LIQUIDFUND": 5000}          # test setup only
        paid = self.flow(-2_000_000 * 100)
        self.assertAlmostEqual(paid, -2_000_000.0)
        self.assertGreaterEqual(self.a.cash, 0)
        self.assertLess(self.a.units["LIQUIDFUND"], 5000)
        self.assertEqual(self.last_flow()["paise"], -2_000_000 * 100)

    def test_insufficient_liquidity_pays_only_what_exists_and_never_overdraws(self):
        self.a.cash, self.a.units = 50_000, {"NIFTY_ETF": 4000}        # only non-liquid assets
        self.flow(-500_000 * 100)
        self.assertEqual(self.a.cash, 0)
        self.assertEqual(self.sim.stats["withdraw_shortfalls"], 1)
        self.assertEqual(self.a.units["NIFTY_ETF"], 4000)               # equity is never dumped to pay out
        self.assertEqual(self.last_flow()["paise"], -50_000)

    def test_failed_liquidation_pays_partial_and_stays_consistent(self):
        self.a.cash, self.a.units = 300_000, {"LIQUIDFUND": 5000}
        self.sim._decide = lambda *a, **k: False                       # the Gate rejects the liquidation
        paid = self.flow(-2_000_000 * 100)
        self.assertEqual(self.a.cash, 0)
        self.assertEqual(self.a.units["LIQUIDFUND"], 5000)
        self.assertAlmostEqual(paid, -3000.0)
        self.assertEqual(self.sim.stats["withdraw_shortfalls"], 1)
        self.assertEqual(self.sim.stats["escalated"], 1)

    def test_replayed_flow_id_cannot_double_post(self):
        self.a.cash = 10 ** 9
        before = self.a.cash
        self.sim.ledger.post_flow("dup", self.a, -100, "WITHDRAWAL")
        self.assertFalse(self.sim.ledger.post_flow("dup", self.a, -100, "WITHDRAWAL"))
        self.assertEqual(self.a.cash, before - 100)


if __name__ == "__main__":
    unittest.main()
