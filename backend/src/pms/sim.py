"""Orchestrator: runs the two-year simulation for all accounts under the compliance gate."""
from __future__ import annotations
import hashlib
import json
import math
import statistics
import time
from typing import Dict, List, Tuple

from .agents import ConstructionAgent, RebalanceAgent, RiskAgent, SignalAgent
from .audit import AuditLog
from .clients import Client, make_clients
from .compliance import eligible, evaluate, fragile, frag_limit
from .execution import FRAG_FRAC, Gate, Order, Venue
from .ledger import Account, Ledger
from .snapshots import AccountView, MarketSnapshot
from .market import DayMarket, Market
from .universe import EVENTS, IDS, UNIVERSE

PRIORITY = {"CURE": 0, "DERISK": 1, "ONBOARD": 2, "DEPLOY": 2, "REBALANCE": 3}


class Simulation:
    def __init__(self, days: int = 504, seed: int = 7, n_clients: int = 50, scenario: str = "base",
                 shock_mult: float = 3.0):
        self.days, self.seed, self.scenario = days, seed, scenario
        self.mkt = Market(days, seed, scenario, shock_mult)
        self.clients = make_clients(n_clients, max(days, 504))
        self.accounts: Dict[str, Account] = {}
        for c in self.clients:
            a = Account(c.cid, int(round(c.aum0 * 100)))
            a.last_nav = c.aum0
            self.accounts[c.cid] = a
        self.audit = AuditLog()
        self.ledger = Ledger()
        self.venue = Venue(self.ledger)
        self.gate = Gate(self.venue)
        self.signal, self.construct, self.rebal = SignalAgent(), ConstructionAgent(), RebalanceAgent()
        self.stats = {"baskets": 0, "approved": 0, "rejected": 0, "repaired": 0, "escalated": 0,
                      "forced_sells": 0, "withdraw_shortfalls": 0, "unsuitable_executed": 0}
        self.by_tag: Dict[str, int] = {}
        self.breaches: List[dict] = []
        self.open_breach: Dict[Tuple[str, str], int] = {}
        self.cure_days: List[int] = []
        self.rets: Dict[str, List[float]] = {c.cid: [] for c in self.clients}
        self.audited = 0

    # ---------- helpers ----------
    def _decide(self, c, a, basket, tag, firm_nav, caps, pwd, need=0.0):
        dec = self.gate.check(c, a, basket, tag, firm_nav, caps, pwd, need)
        self.stats["baskets"] += 1
        self.audit.append("DECISION", {"cid": c.cid, "day": dec.day, "tag": tag, "ok": dec.approved,
                                       "why": list(dec.reasons),
                                       "orders": [[o.iid, o.side, o.units] for o in basket]})
        if dec.approved:
            self.venue.execute(dec, a)
            self.stats["approved"] += 1
            self.by_tag[tag] = self.by_tag.get(tag, 0) + 1
            nav = a.nav(self.venue.mkt.open)
            if tag not in ("ONBOARD", "DEPLOY", "CURE", "WITHDRAW", "DERISK"):
                a.turnover.append((dec.day, sum(f.units * self.venue.mkt.open[f.iid] for f in dec.fills) / nav))
            if tag == "CURE":
                self.stats["forced_sells"] += sum(1 for f in dec.fills if f.side == "SELL")
            m = self.venue.mkt
            for f in dec.fills:   # independent post-execution suitability audit of every executed buy
                ins = UNIVERSE[f.iid]
                if f.side == "BUY" and (ins.risk_class > c.max_risk_class or ins.sector in c.exclusions
                                        or (ins.tags & c.exclusions)
                                        or (ins.klass == "CORP" and m.rating[f.iid] > c.min_rating)):
                    self.stats["unsuitable_executed"] += 1
            self.audit.append("FILLS", {"cid": c.cid, "day": dec.day, "cash": a.cash,
                                        "fills": [[f.iid, f.side, f.units, f.value] for f in dec.fills]})
        else:
            self.stats["rejected"] += 1
        return dec.approved

    def _submit(self, c, a, basket, tag, firm_nav, caps, pwd, need=0.0) -> str:
        """Try the basket; on rejection degrade gracefully (sells only, then halved); never bypass.
        Returns NOOP (nothing to do), FULL (original basket executed), PARTIAL (degraded basket) or FAILED."""
        if not basket:
            return "NOOP"
        if self._decide(c, a, basket, tag, firm_nav, caps, pwd, need):
            return "FULL"
        sells = [o for o in basket if o.side == "SELL"]
        if tag == "DEPLOY":
            alts = [[Order(o.iid, o.side, o.units // 2) for o in basket if o.units // 2 > 0]]
        else:
            alts = [sells, [Order(o.iid, o.side, o.units // 2) for o in sells if o.units // 2 > 0]]
        for alt in alts:
            if alt and self._decide(c, a, alt, tag, firm_nav, caps, pwd, need):
                self.stats["repaired"] += 1
                return "PARTIAL"
        self.stats["escalated"] += 1
        self.audit.append("ESCALATE", {"cid": c.cid, "day": self.venue.mkt.day, "tag": tag})
        return "FAILED"

    @staticmethod
    def _risky_excess(view, m, targets) -> float:
        """How much more risky-asset weight (risk class >= 3) the account holds than its target."""
        nav = view.nav(m.open)
        cur = sum(u * m.open[i] for i, u in view.units.items() if u and UNIVERSE[i].risk_class >= 3) / nav
        return cur - sum(w for i, w in targets.items() if UNIVERSE[i].risk_class >= 3)

    def _finish(self, a: Account, tag: str, status: str, t: int, still_risky: bool = False):
        """State changes after a task. The de-risk flag clears only when the de-risk really completed."""
        if tag == "DERISK":
            if status == "FULL" or (status == "NOOP" and not still_risky):
                a.derisk_pending = False
            a.last_rebal_day = t
        elif tag == "REBALANCE":
            a.last_rebal_day = t

    def _flow(self, c, a, amt, planned, firm_nav, caps, pwd, m, eid) -> float:
        """External cash movement: record intent, post through the trusted Ledger (atomic, idempotent by id),
        then record completion."""
        if amt > 0:
            self.audit.append("FLOW_INTENT", {"id": eid, "cid": c.cid, "day": m.day, "paise": amt})
            self.ledger.post_flow(eid, a, amt, "CONTRIBUTION")
            self.audit.append("FLOW", {"id": eid, "cid": c.cid, "day": m.day, "paise": amt})
            return amt / 100.0
        need = -amt
        if a.cash < need:
            orders, short = [], (need - a.cash) / 100.0 * 1.002
            for i in ("LIQUIDFUND", "TBILL91"):
                u = a.units.get(i, 0)
                if u and short > 0:
                    n = min(u, max(int(math.ceil(short / m.open[i])), int(10_001 / m.open[i]) + 1))
                    orders.append(Order(i, "SELL", n))
                    short -= n * m.open[i]
            if orders:
                self._submit(c, a, orders, "WITHDRAW", firm_nav, caps, pwd, need=(need - a.cash) / 100.0 * 1.002)
        pay = min(need, a.cash)
        if pay < need:
            self.stats["withdraw_shortfalls"] += 1
        self.audit.append("FLOW_INTENT", {"id": eid, "cid": c.cid, "day": m.day, "paise": -pay})
        if pay > 0:
            self.ledger.post_flow(eid, a, -pay, "WITHDRAWAL")
        self.audit.append("FLOW", {"id": eid, "cid": c.cid, "day": m.day, "paise": -pay, "planned": planned})
        return -pay / 100.0

    # ---------- one trading day ----------
    def day(self, t: int):
        raw = self.mkt.series[t]                       # the simulated world (agents never see it)
        m = MarketSnapshot.from_day(raw)               # immutable open-of-day information
        v = self.venue
        v.start_day(m)
        for (ed, iid, newr, drop, lead) in EVENTS:
            if ed == t:
                self.audit.append("RATING", {"day": t, "iid": iid, "rating": newr})
        self.signal.update(t, self.mkt.eq_ret)
        # 1. external flows
        navs = {c.cid: self.accounts[c.cid].nav(m.open) for c in self.clients}
        firm_nav = sum(navs.values())
        flow = {c.cid: 0.0 for c in self.clients}
        capsmap: Dict[str, Dict[str, float]] = {}
        for c in self.clients:
            nav = navs[c.cid]
            capsmap[c.cid] = {i: frag_limit(UNIVERSE[i], nav, firm_nav, FRAG_FRAC) for i in IDS
                              if fragile(c, UNIVERSE[i], m.rating)}
        for c in self.clients:
            a = self.accounts[c.cid]
            for k, (amt, planned) in enumerate(c.flows.get(t, [])):
                flow[c.cid] += self._flow(c, a, amt, planned, firm_nav, capsmap[c.cid],
                                          c.planned_withdrawals(t + 1), m, f"{c.cid}:{t}:{k}")
        navs = {c.cid: self.accounts[c.cid].nav(m.open) for c in self.clients}
        firm_nav = sum(navs.values())
        for c in self.clients:
            capsmap[c.cid] = {i: frag_limit(UNIVERSE[i], navs[c.cid], firm_nav, FRAG_FRAC) for i in IDS
                              if fragile(c, UNIVERSE[i], m.rating)}
        # 2. classify tasks (continuous monitoring on stressed, open-price state)
        tasks: list = []
        for c in self.clients:
            a = self.accounts[c.cid]
            nav = navs[c.cid]
            pwd = c.planned_withdrawals(t + 1)
            targets = self.construct.targets(c, m, self.signal.scalar, a.derisk, nav, pwd, capsmap[c.cid])
            pre = evaluate(c, a.cash, a.units, m.open, m.rating, True, pwd, capsmap[c.cid])
            tag = None
            urgent = 1
            if t == 0 and a.last_trade_day < 0:
                tag = "ONBOARD"
            elif pre:
                tag = "CURE"
                urgent = 0 if any(x.rule == "INELIGIBLE" for x in pre) else 1   # forced sales get volume first
            elif a.derisk_pending:
                tag = "DERISK"
            elif a.cash / 100.0 > 0.02 * nav:
                tag = "DEPLOY"
            elif any(i in m.watch for i in a.units if a.units[i]):
                tag = "DERISK"          # trim watch-listed credits: risk-reducing, not churn
            elif t - a.last_rebal_day >= 10 and self.rebal.drift(AccountView.from_account(a), m, targets) > 0.05:
                tag = "REBALANCE"
            if tag:
                tasks.append((PRIORITY[tag], urgent, c.cid, tag, c, targets, pwd))
        # 3. forced cures first so they get the firm's volume budget; then de-risk, deploy, drift
        for _, _, _, tag, c, targets, pwd in sorted(tasks, key=lambda x: (x[0], x[1], x[2])):
            a = self.accounts[c.cid]
            caps = capsmap[c.cid]
            view = AccountView.from_account(a)           # agents plan from immutable views only
            basket = self.rebal.plan(c, view, m, targets, self.venue.quotes(), caps,
                                     "DEPLOY" if tag == "ONBOARD" else tag)
            status = self._submit(c, a, basket, tag, firm_nav, caps, pwd)
            still_risky = tag == "DERISK" and not basket and self._risky_excess(view, m, targets) > 0.03
            self._finish(a, tag, status, t, still_risky)
        # 4. close: end-of-day audit with actual (unstressed) hard limits
        for c in self.clients:
            a = self.accounts[c.cid]
            nav_c = a.nav(raw.close)
            a.twr, a.peak, a.derisk, newly = RiskAgent.assess(a.twr, a.peak, a.last_nav, a.derisk, c, nav_c,
                                                              flow[c.cid])
            a.last_nav = nav_c
            if newly:
                a.derisk_pending = True
            if not a.derisk:
                a.derisk_pending = False      # guard released the mode: nothing left to de-risk
            self.rets[c.cid].append(a.twr)
            viol = evaluate(c, a.cash, a.units, raw.close, m.rating, False, c.planned_withdrawals(t + 1))
            self.audited += 1
            now = {(x.rule, x.detail) for x in viol}
            for x in viol:
                key = (c.cid, x.rule, x.detail)
                if key not in self.open_breach:
                    self.open_breach[key] = t
                    self.breaches.append({"day": t, "cid": c.cid, "rule": x.rule, "mag": round(x.magnitude, 6),
                                          "detail": x.detail})
            for key in [k for k in self.open_breach if k[0] == c.cid and (k[1], k[2]) not in now]:
                self.cure_days.append(t - self.open_breach.pop(key))
        self.audit.append("EOD", {"day": t, "nav": round(sum(self.accounts[c.cid].nav(raw.close) for c in self.clients), 2),
                                  "breaches": len([b for b in self.breaches if b["day"] == t])})

    def run(self):
        t0 = time.perf_counter()
        for t in range(self.days):
            self.day(t)
        self.runtime = time.perf_counter() - t0
        return self.report()

    # ---------- reporting ----------
    def state_digest(self) -> str:
        blob = json.dumps({cid: [a.cash, sorted(a.units.items())] for cid, a in sorted(self.accounts.items())},
                          sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def account_metrics(self) -> List[dict]:
        out = []
        for c in self.clients:
            idx = [1.0] + self.rets[c.cid]
            r = [idx[i + 1] / idx[i] - 1 for i in range(len(idx) - 1)]
            n = len(r)
            ann = idx[-1] ** (252 / n) - 1                       # CAGR (reported separately)
            vol = statistics.pstdev(r) * math.sqrt(252) if n > 2 else 0.0
            peak, mdd = 1.0, 0.0
            for x in idx:
                peak = max(peak, x)
                mdd = max(mdd, 1 - x / peak)
            out.append({"cid": c.cid, "tolerance": c.tolerance, "aum0": c.aum0, "ann_return": ann, "vol": vol,
                        "sharpe": ((statistics.fmean(r) - 0.065 / 252) / statistics.pstdev(r) * math.sqrt(252))
                        if n > 2 and statistics.pstdev(r) > 1e-12 else 0.0, "max_dd": mdd,
                        "dd_limit": c.max_dd, "within_dd_limit": mdd <= c.max_dd,
                        "costs_bps_of_aum0": self.accounts[c.cid].costs_paise / 100.0 / c.aum0 * 1e4})
        return out

    def report(self) -> dict:
        am = self.account_metrics()
        nav = sum(a.nav(self.mkt.series[-1].close) for a in self.accounts.values())
        rules: Dict[str, int] = {}
        for b in self.breaches:
            rules[b["rule"]] = rules.get(b["rule"], 0) + 1
        units_ok = all(u >= 0 for a in self.accounts.values() for u in a.units.values())
        cash_ok = all(a.cash >= 0 for a in self.accounts.values())
        return {
            "scenario": self.scenario, "days": self.days, "accounts": len(self.clients),
            "runtime_s": round(self.runtime, 2),
            "compliance": {"account_days_audited": self.audited, "eod_hard_breaches": len(self.breaches),
                           "breaches_by_rule": rules,
                           "max_days_to_cure": max(self.cure_days) if self.cure_days else 0,
                           "unsuitable_trades_executed": self.stats["unsuitable_executed"],
                           "cash_never_negative": cash_ok, "no_negative_units": units_ok},
            "gate": {"baskets": self.stats["baskets"], "approved": self.stats["approved"],
                     "rejected": self.stats["rejected"], "repaired_after_reject": self.stats["repaired"],
                     "escalated_to_human": self.stats["escalated"], "forced_sells": self.stats["forced_sells"],
                     "withdrawal_shortfalls": self.stats["withdraw_shortfalls"],
                     "rejection_reasons": dict(sorted(self.gate.stats.items())), "executed_by_tag": self.by_tag},
            "performance": {"aum_start": round(sum(c.aum0 for c in self.clients)), "nav_end": round(nav),
                            "median_ann_return": round(statistics.median(x["ann_return"] for x in am), 4),
                            "median_sharpe": round(statistics.median(x["sharpe"] for x in am), 3),
                            "accounts_within_dd_limit": sum(x["within_dd_limit"] for x in am),
                            "median_costs_bps": round(statistics.median(x["costs_bps_of_aum0"] for x in am), 1),
                            "worst_max_dd": round(max(x["max_dd"] for x in am), 4)},
            "audit": {"entries": len(self.audit.entries), "head": self.audit.head},
            "state_digest": self.state_digest(),
        }
