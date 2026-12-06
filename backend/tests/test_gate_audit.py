import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from helpers import _MKT, check, client, setup, snap
from pms.audit import AuditLog, verify_chain, verify_with_manifest, write_manifest
from pms.cli import main as _cli_main


def cli_main(argv):
    with contextlib.redirect_stdout(io.StringIO()):
        return _cli_main(argv)

from pms.compliance import Violation, evaluate, non_worsening
from pms.execution import Decision, Fill, Order, UnauthorizedExecution, Venue
from pms.ledger import Account
from pms.snapshots import QuoteBook


class GateTests(unittest.TestCase):
    def setUp(self):
        self.c = client()
        self.m, self.v, self.g, self.a = setup()

    def reasons(self, basket, tag="DEPLOY", **kw):
        d = check(self.g, self.c, self.a, basket, tag, **kw)
        return d.approved, set(r.split(":")[0] for r in d.reasons)

    def test_valid_basket_approved_and_executes_exactly(self):
        d = check(self.g, self.c, self.a, [Order("NIFTY_ETF", "BUY", 8000), Order("GSEC5Y", "BUY", 5000)])
        self.assertTrue(d.approved)
        cash0 = self.a.cash
        self.v.execute(d, self.a)
        self.assertEqual(self.a.cash, cash0 - sum(f.value for f in d.fills))
        self.assertEqual(self.a.units["NIFTY_ETF"], 8000)
        self.assertGreaterEqual(self.a.cash, 0)

    def test_structural_rejections(self):
        self.assertEqual(self.reasons([]), (False, {"EMPTY_BASKET"}))
        self.assertEqual(self.reasons([Order("NOPE", "BUY", 10)])[1], {"UNKNOWN_INSTRUMENT"})
        self.assertEqual(self.reasons([Order("GSEC5Y", "BUY", -5)])[1], {"BAD_QTY"})
        self.assertEqual(self.reasons([Order("GSEC5Y", "BUY", 0)])[1], {"BAD_QTY"})
        self.assertEqual(self.reasons([Order("GSEC5Y", "BUY", 2.5)])[1], {"BAD_QTY"})
        self.assertEqual(self.reasons([Order("GSEC5Y", "SHORT", 5)])[1], {"BAD_SIDE"})
        self.assertEqual(self.reasons([Order("GSEC5Y", "BUY", 500), Order("GSEC5Y", "BUY", 500)])[1], {"DUPLICATE_ORDER"})
        self.assertEqual(self.reasons([Order("GSEC5Y", "BUY", 500)], tag="YOLO")[1], {"BAD_TAG"})

    def test_no_short_selling_and_no_negative_cash(self):
        self.assertIn("SHORT_SELL", self.reasons([Order("GSEC5Y", "SELL", 100)], "REBALANCE")[1])
        self.assertIn("CASH_NEG", self.reasons([Order("GSEC5Y", "BUY", 200000)])[1])

    def test_ineligible_and_watchlist_buys_blocked(self):
        self.c = client(min_rating=3, exclusions=frozenset({"TOBACCO"}))
        self.assertIn("INELIGIBLE_BUY", self.reasons([Order("GRANITE_TOBACCO", "BUY", 3000)])[1])
        self.assertIn("INELIGIBLE_BUY", self.reasons([Order("PINNACLE_RETAIL", "BUY", 3000)])[1])
        m = snap(215)                           # inside Pinnacle Retail's negative-watch window
        self.assertIn("PINNACLE_RETAIL", m.watch)
        self.v.start_day(m)
        self.c = client()
        self.assertIn("WATCHLIST_BUY", self.reasons([Order("PINNACLE_RETAIL", "BUY", 3000)])[1])

    def test_capacity_and_min_order(self):
        self.assertIn("BELOW_MIN_ORDER", self.reasons([Order("GSEC5Y", "BUY", 10)])[1])
        self.m, self.v, self.g, self.a = setup(cash_rs=1e11)
        cap_units = int(self.v.capacity("PINNACLE_RETAIL") / self.m.open["PINNACLE_RETAIL"])
        self.assertIn("CAPACITY", self.reasons([Order("PINNACLE_RETAIL", "BUY", cap_units * 2)])[1])

    def test_post_trade_stress_blocks_concentration(self):
        n = int(0.20 * 1e7 / self.m.open["MERIDIAN_PWR"])         # 20% in one issuer, cap 12%
        ok, why = self.reasons([Order("MERIDIAN_PWR", "BUY", n)])
        self.assertFalse(ok)
        self.assertTrue(any("POST_TRADE" in r for r in why))
        n = int(0.20 * 1e7 / self.m.open["NIFTY_ETF"] * 2)        # 40% equity, cap 30%
        self.assertFalse(self.reasons([Order("NIFTY_ETF", "BUY", n)])[0])

    def test_turnover_cap_applies_to_rebalance_not_deploy(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 30000)], "DEPLOY")
        self.v.execute(d, self.a)
        ok, why = self.reasons([Order("GSEC5Y", "SELL", 29000)], "REBALANCE")
        self.assertFalse(ok)
        self.assertIn("TURNOVER_DAILY", why)

    def test_cure_may_reduce_but_not_worsen_existing_violation(self):
        self.c = client(min_rating=3)                                  # BBB holding is ineligible
        self.m, self.v, self.g, self.a = setup(units={"PINNACLE_RETAIL": 5000}, cash_rs=1e7 - 5000 * snap(1).open["PINNACLE_RETAIL"])
        self.assertTrue(self.reasons([Order("PINNACLE_RETAIL", "SELL", 2000)], "CURE")[0])
        self.assertFalse(self.reasons([Order("PINNACLE_RETAIL", "SELL", 2000)], "REBALANCE")[0])


class TagSemanticsTests(unittest.TestCase):
    """Every exemption must match its real purpose; each tag has a positive and negative tests."""

    def gate(self, **kw):
        self.c = kw.pop("c", client())
        self.m, self.v, self.g, self.a = setup(**kw)

    def why(self, basket, tag, **kw):
        d = check(self.g, self.c, self.a, basket, tag, **kw)
        return d.approved, set(r.split(":")[0] for r in d.reasons)

    def test_onboard(self):
        self.gate()
        self.assertTrue(self.why([Order("GSEC5Y", "BUY", 5000)], "ONBOARD")[0])
        self.assertIn("TAG_SIDE_VIOLATION", self.why([Order("GSEC5Y", "BUY", 5000), Order("GSEC10Y", "SELL", 1)], "ONBOARD")[1])
        self.a.last_trade_day = 0
        self.assertIn("ONBOARD_NOT_FIRST", self.why([Order("GSEC5Y", "BUY", 5000)], "ONBOARD")[1])

    def test_deploy(self):
        self.gate()
        self.assertTrue(self.why([Order("GSEC5Y", "BUY", 5000)], "DEPLOY")[0])
        self.assertIn("TAG_SIDE_VIOLATION", self.why([Order("GSEC5Y", "SELL", 1)], "DEPLOY")[1])
        self.gate(cash_rs=1e5, units={"GSEC5Y": int(1e7 / 101.5)})
        self.assertIn("DEPLOY_NO_IDLE_CASH", self.why([Order("GSEC5Y", "BUY", 100)], "DEPLOY")[1])

    def test_withdraw(self):
        self.gate(cash_rs=5e6, units={"LIQUIDFUND": 5000})
        liq = [Order("LIQUIDFUND", "SELL", 2000)]
        ok, why = self.why(liq, "WITHDRAW", need=2.0e6)
        self.assertTrue(ok, why)
        self.assertIn("WITHDRAW_NO_NEED", self.why(liq, "WITHDRAW", need=0.0)[1])
        self.assertIn("WITHDRAW_OVERSELL", self.why(liq, "WITHDRAW", need=1e5)[1])
        self.assertIn("TAG_SIDE_VIOLATION", self.why(liq + [Order("GSEC5Y", "BUY", 5000)], "WITHDRAW", need=2.0e6)[1])
        self.gate(cash_rs=5e6, units={"GSEC5Y": 20000})
        self.assertIn("WITHDRAW_NOT_LIQUID", self.why([Order("GSEC5Y", "SELL", 15000)], "WITHDRAW", need=1.5e6)[1])

    def test_cure(self):
        self.gate()
        self.assertIn("CURE_NO_VIOLATION", self.why([Order("GSEC5Y", "BUY", 5000)], "CURE")[1])
        self.gate(c=client(min_rating=3), cash_rs=1e7 - 5000 * snap(1).open["PINNACLE_RETAIL"],
                  units={"PINNACLE_RETAIL": 5000})
        self.assertTrue(self.why([Order("PINNACLE_RETAIL", "SELL", 5000)], "CURE")[0])

    def test_derisk(self):
        units = {"NIFTY_ETF": 8000}
        cash = 1e7 - 8000 * snap(1).open["NIFTY_ETF"]
        self.gate(cash_rs=cash, units=units)
        sell = [Order("NIFTY_ETF", "SELL", 4000), Order("LIQUIDFUND", "BUY", 1500)]
        self.assertIn("DERISK_NO_CONDITION", self.why(sell, "DERISK")[1])
        self.a.derisk = True
        ok, why = self.why(sell, "DERISK")
        self.assertTrue(ok, why)
        self.assertIn("DERISK_BUY", self.why([Order("NIFTY_ETF", "BUY", 2000)], "DERISK")[1])
        self.assertIn("DERISK_BUY", self.why([Order("VEGA_AUTO", "BUY", 3000)], "DERISK")[1])
        # selling only safe assets is not de-risking, even in de-risk mode
        self.gate(cash_rs=5e6, units={"GSEC5Y": 20000, "NIFTY_ETF": 4000})
        self.a.derisk = True
        self.assertIn("DERISK_NO_RISK_REDUCTION", self.why([Order("GSEC5Y", "SELL", 5000)], "DERISK")[1])
        self.assertTrue(self.why([Order("NIFTY_ETF", "SELL", 2000), Order("GSEC5Y", "BUY", 5000)], "DERISK")[0])


class AuthorizationRegressionTests(unittest.TestCase):
    """Regressions: signing authority, account/day/state/snapshot binding, atomicity, concurrency."""

    def setUp(self):
        self.c = client()
        self.m, self.v, self.g, self.a = setup()

    def test_venue_cannot_issue_decisions_and_agents_get_pure_data(self):
        self.assertFalse(hasattr(Venue, "sign"))
        self.assertFalse(any("secret" in k.lower() or "key" in k.lower() for k in vars(self.v)))
        book = self.v.quotes()
        self.assertIsInstance(book, QuoteBook)
        self.assertFalse(any(isinstance(x, (Venue, type(self.g))) for x in vars(book).values()))
        self.assertFalse(hasattr(book, "execute"))

    def test_hand_built_decision_never_executes(self):
        f = (Fill("PINNACLE_RETAIL", "BUY", 1000, self.m.open["PINNACLE_RETAIL"],
                  int(1000 * self.m.open["PINNACLE_RETAIL"] * 100)),)
        for tok in ("", "0" * 32, "deadbeef"):
            with self.assertRaises(UnauthorizedExecution):
                self.v.execute(Decision("T", self.m.day, "DEPLOY", True, (), f, tok, self.a.version,
                                        self.m.snapshot_id), self.a)
        self.assertEqual(self.a.units, {})

    def test_decision_bound_to_account(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        other = Account("OTHER", 10 ** 11)
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, other)
        self.assertEqual(other.units, {})
        self.v.execute(d, self.a)                      # the owner can still execute (token was not burnt)
        self.assertEqual(self.a.units["GSEC5Y"], 5000)

    def test_decision_bound_to_trading_day(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        self.v.start_day(snap(self.m.day + 1))
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, self.a)
        self.assertEqual(self.a.units, {})

    def test_decision_bound_to_account_state_version(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        self.v._ledger.post_flow("dep-1", self.a, 100_000, "CONTRIBUTION")   # state changes after approval
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, self.a)
        self.assertEqual(self.a.units, {})

    def test_decision_bound_to_market_snapshot(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        other = copy.copy(self.m)
        object.__setattr__(other, "snapshot_id", "0" * 16)                  # same day, different prices
        self.v._snap = other
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, self.a)

    def test_trading_day_must_increase(self):
        with self.assertRaises(ValueError):
            self.v.start_day(snap(self.m.day))                              # re-initialising the same day
        with self.assertRaises(ValueError):
            self.v.start_day(snap(self.m.day - 1))

    def test_tampered_replayed_and_rejected_decisions_never_execute(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        forged = Decision(d.cid, d.day, d.tag, True, (), tuple(
            Fill(f.iid, f.side, f.units * 100, f.price, f.value) for f in d.fills), d.token, d.acct_version,
            d.snapshot_id)
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(forged, self.a)
        pre_trade = copy.deepcopy(self.a)                            # same cid AND same version as at approval
        self.v.execute(d, self.a)
        with self.assertRaises(UnauthorizedExecution):               # only the spent-token check can stop this
            self.v.execute(d, pre_trade)
        self.assertEqual(pre_trade.units, {})
        rej = check(self.g, self.c, self.a, [Order("GSEC5Y", "SELL", 10 ** 9)], "REBALANCE")
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(rej, self.a)


    def test_ledger_rejects_stale_version_at_commit(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        self.assertTrue(d.approved)

        original_cash = self.a.cash
        original_units = dict(self.a.units)

        # Simulate a contribution arriving after approval.
        self.v._ledger.post_flow(
            "race-deposit",
            self.a,
            100_000,
            "CONTRIBUTION",
        )

        cash_after_deposit = self.a.cash
        version_after_deposit = self.a.version

        # The approved decision contains the older account version.
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, self.a)

        # The contribution must remain intact.
        self.assertEqual(self.a.cash, cash_after_deposit)
        self.assertEqual(self.a.units, original_units)
        self.assertEqual(self.a.version, version_after_deposit)
        self.assertEqual(self.a.cash, original_cash + 100_000)


    def test_concurrent_flow_between_validation_and_ledger_commit(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000)])
        self.assertTrue(d.approved)

        original_cash = self.a.cash
        original_units = dict(self.a.units)

        original_commit = self.v._ledger.commit_trade

        # Inject a contribution after Venue validation, immediately
        # before the original ledger commit is called.
        def commit_with_interleaved_flow(
            acct, cash, units, cost, day, expected_version=None
        ):
            self.v._ledger.post_flow(
                "interleaved-deposit",
                acct,
                100_000,
                "CONTRIBUTION",
            )
            return original_commit(
                acct,
                cash,
                units,
                cost,
                day,
                expected_version=expected_version,
            )

        self.v._ledger.commit_trade = commit_with_interleaved_flow

        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, self.a)

        # The contribution must survive and the stale trade must not commit.
        self.assertEqual(self.a.cash, original_cash + 100_000)
        self.assertEqual(self.a.units, original_units)
        self.assertEqual(self.a.version, d.acct_version + 1)

    def test_execution_is_atomic(self):
        d = check(self.g, self.c, self.a, [Order("GSEC5Y", "BUY", 5000), Order("GSEC10Y", "BUY", 5000)])
        self.assertTrue(d.approved)
        self.a.cash = 100                              # cash vanishes between approval and execution
        before = (self.a.cash, dict(self.a.units), dict(self.v.used))
        with self.assertRaises(UnauthorizedExecution):
            self.v.execute(d, self.a)
        self.assertEqual((self.a.cash, self.a.units, dict(self.v.used)), before)

    def test_venue_enforces_daily_volume_budget_itself(self):
        a = Account("T", 10 ** 14)
        cap_units = int(self.v.capacity("GSEC5Y") / self.m.open["GSEC5Y"])
        cl = client(max_dur=99)
        d1 = check(self.g, cl, a, [Order("GSEC5Y", "BUY", cap_units)], "ONBOARD")
        self.assertTrue(d1.approved)
        self.v.execute(d1, a)
        d2 = check(self.g, cl, a, [Order("GSEC5Y", "BUY", 100000)], "DEPLOY")
        self.assertIn("CAPACITY", d2.reasons)

    def test_concurrent_execution_of_one_decision_happens_exactly_once(self):
        import threading
        for _ in range(25):
            m, v, g, a = setup()
            d = check(g, self.c, a, [Order("GSEC5Y", "BUY", 5000)])
            out, barrier = [], threading.Barrier(4)

            def run():
                barrier.wait()
                try:
                    v.execute(d, a)
                    out.append("ok")
                except UnauthorizedExecution:
                    out.append("blocked")
            ts = [threading.Thread(target=run) for _ in range(4)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual(sorted(out), ["blocked"] * 3 + ["ok"])
            self.assertEqual(a.units["GSEC5Y"], 5000)             # applied once, not four times
            self.assertGreaterEqual(a.cash, 0)


class CureAndStressRegressionTests(unittest.TestCase):
    def setUp(self):
        self.m = _MKT.series[1]

    def test_cure_cannot_swap_one_violation_for_another(self):
        pre = [Violation("ISSUER_CONC", 0.10, "Issuer A")]
        self.assertFalse(non_worsening(pre, [Violation("ISSUER_CONC", 0.10, "Issuer B")]))
        self.assertTrue(non_worsening(pre, [Violation("ISSUER_CONC", 0.04, "Issuer A")]))

    def test_ineligible_reported_per_instrument(self):
        c = client(min_rating=3)
        units = {"PINNACLE_RETAIL": 100, "HELIOS_FOSSIL": 100}
        det = {v.detail for v in evaluate(c, 10 ** 9, units, self.m.open, self.m.rating, False)
               if v.rule == "INELIGIBLE"}
        self.assertEqual(det, {"PINNACLE_RETAIL", "HELIOS_FOSSIL"})

    def test_duration_is_stress_tested(self):
        c = client(max_dur=4.0)
        px, r = self.m.open, self.m.rating
        nav = 1e7
        best = None
        for u in range(int(0.93 * nav / px["GSEC5Y"]), int(0.96 * nav / px["GSEC5Y"])):
            cash = int(round((nav - u * px["GSEC5Y"]) * 100))
            dur = u * px["GSEC5Y"] * 4.2 / nav
            if dur <= 4.0 and (best is None or dur > best[0]):
                best = (dur, u, cash)
        dur, u, cash = best
        self.assertGreater(dur, 3.995)
        units = {"GSEC5Y": u}
        self.assertEqual([v for v in evaluate(c, cash, units, px, r, False) if v.rule == "DURATION"], [])
        self.assertEqual(len([v for v in evaluate(c, cash, units, px, r, True) if v.rule == "DURATION"]), 1)
        m, v, g, a = setup(cash_rs=nav)
        d = check(g, c, a, [Order("GSEC5Y", "BUY", u)], "ONBOARD")
        self.assertFalse(d.approved)
        self.assertTrue(any("DURATION" in x for x in d.reasons))

    def test_fragile_bond_cap_is_stressed_not_just_current_value(self):
        c = client()
        px, r = self.m.open, self.m.rating
        lim = 1_000_000.0
        units = {"ZENITH_PHARMA": int(0.995 * lim / px["ZENITH_PHARMA"])}          # just under the cap today
        cash = int(1e9)
        caps = {"ZENITH_PHARMA": lim}
        self.assertEqual([x for x in evaluate(c, cash, units, px, r, False, 0.0, caps) if x.rule == "FRAG_LIQ"], [])
        self.assertEqual(len([x for x in evaluate(c, cash, units, px, r, True, 0.0, caps) if x.rule == "FRAG_LIQ"]), 1)


class AuditTests(unittest.TestCase):
    def make(self, d, n=10):
        log = AuditLog()
        for i in range(n):
            log.append("X", {"i": i})
        p = os.path.join(d, "a.jsonl")
        log.write(p)
        man = os.path.join(d, "anchors", "a.manifest.json")      # stored separately from the log
        write_manifest(p, man, log.head, len(log.entries))
        return log, p, man

    @staticmethod
    def lines(p):
        with open(p) as fh:
            return fh.read().splitlines()

    @staticmethod
    def put(p, lines):
        with open(p, "w") as fh:
            fh.write("\n".join(lines) + "\n")

    def test_intact_log_verifies_against_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            log, p, man = self.make(d)
            self.assertEqual(verify_with_manifest(p, man), (True, 10, log.head))

    def test_edit_deletion_reordering_truncation_rewrite_all_detected(self):
        with tempfile.TemporaryDirectory() as d:
            log, p, man = self.make(d)
            orig = self.lines(p)
            # edit
            e = json.loads(orig[4])
            e["payload"]["i"] = 999
            self.put(p, orig[:4] + [json.dumps(e, sort_keys=True, separators=(",", ":"))] + orig[5:])
            self.assertFalse(verify_with_manifest(p, man)[0])
            # deletion in the middle
            self.put(p, orig[:2] + orig[3:])
            self.assertFalse(verify_with_manifest(p, man)[0])
            # reordering
            self.put(p, orig[:3] + [orig[4], orig[3]] + orig[5:])
            self.assertFalse(verify_with_manifest(p, man)[0])
            # tail truncation: the chain alone cannot see it, the manifest can
            self.put(p, orig[:-3])
            self.assertTrue(verify_chain(p)[0])
            self.assertFalse(verify_with_manifest(p, man)[0])
            # complete rewrite with a perfectly valid chain
            forged = AuditLog()
            for i in range(10):
                forged.append("X", {"i": i + 1000})
            forged.write(p)
            self.assertTrue(verify_chain(p)[0])
            self.assertFalse(verify_with_manifest(p, man)[0])

    def test_head_and_entry_count_anchors_detect_truncation_directly(self):
        with tempfile.TemporaryDirectory() as d:
            log, p, man = self.make(d)
            self.put(p, self.lines(p)[:-3])
            self.assertTrue(verify_chain(p)[0])                          # chain alone is fooled
            self.assertFalse(verify_chain(p, expected_head=log.head)[0])
            self.assertFalse(verify_chain(p, expected_entries=10)[0])
            with self.assertRaises(SystemExit) as cm:                    # same via the CLI flags
                cli_main(["verify-audit", p, "--head", log.head])
            self.assertEqual(cm.exception.code, 1)

    def test_cli_refuses_to_verify_without_an_anchor(self):
        with tempfile.TemporaryDirectory() as d:
            log, p, man = self.make(d)
            os.remove(man)
            with self.assertRaises(SystemExit) as cm:
                cli_main(["verify-audit", p])
            self.assertEqual(cm.exception.code, 2)
            write_manifest(p, os.path.join(d, "anchors", "a.manifest.json"), log.head, 10)
            with self.assertRaises(SystemExit) as cm:
                cli_main(["verify-audit", p])
            self.assertEqual(cm.exception.code, 0)
            self.put(p, self.lines(p)[:-2])
            with self.assertRaises(SystemExit) as cm:
                cli_main(["verify-audit", p])
            self.assertEqual(cm.exception.code, 1)

    def test_streaming_append_matches_in_memory_log(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.jsonl")
            log = AuditLog(path=p, fsync=False)
            for i in range(5):
                log.append("X", {"i": i})
            log.close()
            self.assertEqual(verify_chain(p, log.head, 5), (True, 5, log.head))


if __name__ == "__main__":
    unittest.main()
