"""Execution venue and the compliance Gate.

Trust boundaries
- Only the Gate issues Decisions (random single-use tokens in a private registry, each bound to account,
  account *version*, trading day and market-snapshot id, plus the exact fills).
- The Venue can ask the Gate whether a decision is genuine but cannot create one. It validates everything on
  copies, then consumes the token and commits through the Ledger under one lock (verify+spend+commit atomic).
- Proposer agents never receive the Venue, Gate or Ledger: only immutable snapshots / a QuoteBook.
Limit: this is an in-process design; a hostile Python agent could still introspect. Real isolation needs
process separation and asymmetric signatures.
"""
from __future__ import annotations
import secrets
import threading
from dataclasses import dataclass
from types import MappingProxyType
from typing import Dict, List, Sequence

from .clients import Client
from .compliance import eligible, evaluate, non_worsening
from .ledger import Account, Ledger, LedgerError
from .snapshots import CAP_FRAC, IMPACT_K, MarketSnapshot, QuoteBook, quote_price   # noqa: F401 (re-export)
from .universe import UNIVERSE

FRAG_FRAC = 0.03         # firm-wide boundary-exposure budget = 3% of base ADV (= 10% of 30% stressed ADV)
DAILY_TURNOVER = 0.15
ROLL30_TURNOVER = 0.60
MIN_ORDER = 10_000.0
TAGS = {"ONBOARD", "DEPLOY", "REBALANCE", "CURE", "DERISK", "WITHDRAW"}
EXEMPT = {"ONBOARD", "DEPLOY", "CURE", "WITHDRAW", "DERISK"}   # not churn: cash deployment / risk-reducing
BUY_ONLY = {"ONBOARD", "DEPLOY"}


@dataclass(frozen=True)
class Order:
    iid: str
    side: str      # BUY | SELL
    units: int


@dataclass(frozen=True)
class Fill:
    iid: str
    side: str
    units: int
    price: float
    value: int     # paise


@dataclass(frozen=True)
class Decision:
    cid: str
    day: int
    tag: str
    approved: bool
    reasons: tuple
    fills: tuple
    token: str = ""
    acct_version: int = 0
    snapshot_id: str = ""


class UnauthorizedExecution(Exception):
    pass


class Venue:
    """Executes Gate-issued decisions. Holds no signing capability; its state is private."""

    def __init__(self, ledger: Ledger | None = None):
        self._ledger = ledger or Ledger()
        self._snap: MarketSnapshot | None = None
        self._used: Dict[str, float] = {}
        self._last_day = -1
        self._verify = None
        self._spend = None
        self._lock = threading.RLock()

    # -- trusted wiring / day control (orchestrator only; agents never hold a Venue) --
    def bind_gate(self, verify, spend):
        if self._verify is not None:
            raise RuntimeError("venue already bound to a gate")
        self._verify, self._spend = verify, spend

    def start_day(self, snap: MarketSnapshot):
        with self._lock:
            if snap.day <= self._last_day:
                raise ValueError(f"trading day must increase (got {snap.day} after {self._last_day})")
            self._snap, self._used, self._last_day = snap, {}, snap.day

    # -- read access --
    @property
    def mkt(self) -> MarketSnapshot:
        return self._snap

    @property
    def used(self):
        return MappingProxyType(self._used)

    def quotes(self) -> QuoteBook:
        return QuoteBook(self._snap, MappingProxyType(dict(self._used)))

    def capacity(self, iid: str) -> float:
        return CAP_FRAC * self._snap.adv[iid] - self._used.get(iid, 0.0)

    def price(self, iid: str, side: str, units: int) -> float:
        return quote_price(self._snap, iid, side, units)

    # -- execution --
    def execute(self, d: Decision, acct: Account) -> None:
        with self._lock:                                         # verify + spend + commit are one atomic step
            if self._verify is None:
                raise UnauthorizedExecution("venue has no gate bound")
            if not d.approved or acct.cid != d.cid:
                raise UnauthorizedExecution(f"decision for {d.cid} cannot execute on {acct.cid}")
            if d.day != self._snap.day or d.snapshot_id != self._snap.snapshot_id:
                raise UnauthorizedExecution("stale decision: different trading day or market snapshot")
            if acct.version != d.acct_version:
                raise UnauthorizedExecution("account state changed since approval")
            if not self._verify(d):
                raise UnauthorizedExecution(f"{d.cid}: basket not authorised by Gate (or already spent)")
            cash, units, used, cost = acct.cash, dict(acct.units), dict(self._used), 0
            for f in d.fills:                                    # dry run on copies: all-or-nothing
                used[f.iid] = used.get(f.iid, 0.0) + f.units * self._snap.open[f.iid]
                if used[f.iid] > CAP_FRAC * self._snap.adv[f.iid] + 1e-6:
                    raise UnauthorizedExecution(f"{f.iid}: daily volume budget exceeded")
                if f.side == "SELL":
                    cash += f.value
                    units[f.iid] = units.get(f.iid, 0) - f.units
                else:
                    cash -= f.value
                    units[f.iid] = units.get(f.iid, 0) + f.units
                cost += int(round(abs(f.price - self._snap.open[f.iid]) * f.units * 100))
                if cash < 0 or units[f.iid] < 0:
                    raise UnauthorizedExecution("ledger invariant would be violated; nothing executed")
            try:
                self._ledger.commit_trade(
                    acct,
                    cash,
                    units,
                    cost,
                    d.day,
                    expected_version=d.acct_version,
                )
            except LedgerError as exc:
                raise UnauthorizedExecution(
                    "Account changed during execution; trade was not committed"
                ) from exc

            self._spend(d)
            self._used = used

class Gate:
    """Sole issuer of Decisions."""

    def __init__(self, venue: Venue):
        self.venue = venue
        self.stats: Dict[str, int] = {}
        self._issued: Dict[str, tuple] = {}
        self._spent: set = set()
        self._lock = threading.RLock()
        venue.bind_gate(self._verify, self._mark_spent)

    def _verify(self, d: Decision) -> bool:
        with self._lock:
            rec = self._issued.get(d.token)
            return bool(d.token) and rec == (d.cid, d.day, d.tag, d.fills, d.acct_version, d.snapshot_id) \
                and d.token not in self._spent

    def _mark_spent(self, d: Decision) -> None:
        with self._lock:
            self._spent.add(d.token)

    def _reject(self, c, day, tag, reasons):
        for r in reasons:
            self.stats[r.split(":")[0]] = self.stats.get(r.split(":")[0], 0) + 1
        return Decision(c.cid, day, tag, False, tuple(reasons), ())

    def check(self, c: Client, a: Account, basket: Sequence[Order], tag: str, firm_nav: float,
              frag_caps: Dict[str, float], planned_wd: float, need_rs: float = 0.0) -> Decision:
        mkt, v = self.venue.mkt, self.venue
        day = mkt.day
        if tag not in TAGS:
            return self._reject(c, day, tag, ["BAD_TAG"])
        if not basket:
            return self._reject(c, day, tag, ["EMPTY_BASKET"])
        seen, bad = set(), []
        for o in basket:
            if o.iid not in UNIVERSE:
                bad.append("UNKNOWN_INSTRUMENT")
            elif o.side not in ("BUY", "SELL"):
                bad.append("BAD_SIDE")
            elif not isinstance(o.units, int) or isinstance(o.units, bool) or o.units <= 0:
                bad.append("BAD_QTY")
            elif o.iid in seen:
                bad.append("DUPLICATE_ORDER")
            seen.add(o.iid)
        if bad:
            return self._reject(c, day, tag, sorted(set(bad)))
        nav = a.nav(mkt.open)
        pre = evaluate(c, a.cash, a.units, mkt.open, mkt.rating, True, planned_wd, frag_caps)
        reasons: List[str] = []
        sides = {o.side for o in basket}
        # ---- tag semantics: every exemption must match its real purpose ----
        if tag in BUY_ONLY and "SELL" in sides:
            reasons.append("TAG_SIDE_VIOLATION")
        if tag == "ONBOARD" and a.last_trade_day >= 0:
            reasons.append("ONBOARD_NOT_FIRST")
        if tag == "DEPLOY" and a.cash / 100.0 < 0.01 * nav:
            reasons.append("DEPLOY_NO_IDLE_CASH")
        if tag == "CURE" and not pre:
            reasons.append("CURE_NO_VIOLATION")
        if tag == "WITHDRAW":
            if "BUY" in sides:
                reasons.append("TAG_SIDE_VIOLATION")
            if need_rs <= 0:
                reasons.append("WITHDRAW_NO_NEED")
            if any(not UNIVERSE[o.iid].liquid for o in basket):
                reasons.append("WITHDRAW_NOT_LIQUID")
        if tag == "DERISK":
            holds_watch = any(u and i in mkt.watch for i, u in a.units.items())
            if not (a.derisk or a.derisk_pending or holds_watch):
                reasons.append("DERISK_NO_CONDITION")
            if any(o.side == "BUY" and UNIVERSE[o.iid].risk_class >= 3 for o in basket):
                reasons.append("DERISK_BUY")
            if not any(o.side == "SELL" and UNIVERSE[o.iid].risk_class >= 3 for o in basket):
                reasons.append("DERISK_NO_RISK_REDUCTION")     # must actually sell something risky
        units, cash = dict(a.units), a.cash
        fills: List[Fill] = []
        traded = proceeds = 0.0
        ordered = sorted([o for o in basket if o.side == "SELL"], key=lambda o: o.iid) + \
            sorted([o for o in basket if o.side == "BUY"], key=lambda o: o.iid)
        for o in ordered:
            ins = UNIVERSE[o.iid]
            notional = o.units * mkt.open[o.iid]
            if o.side == "SELL":
                if o.units > units.get(o.iid, 0):
                    reasons.append("SHORT_SELL")
                    continue
                if notional < MIN_ORDER and o.units != units.get(o.iid, 0):
                    reasons.append("BELOW_MIN_ORDER")
            else:
                if not eligible(c, ins, mkt.rating):
                    reasons.append("INELIGIBLE_BUY")
                if o.iid in mkt.watch:
                    reasons.append("WATCHLIST_BUY")
                if a.derisk and ins.risk_class >= 3:
                    reasons.append("DERISK_BUY")
                if notional < MIN_ORDER:
                    reasons.append("BELOW_MIN_ORDER")
            if notional > v.capacity(o.iid) + 1e-6:
                reasons.append("CAPACITY")
            price = v.price(o.iid, o.side, o.units)
            val = int(round(o.units * price * 100))
            if o.side == "SELL":
                cash += val
                proceeds += val / 100.0
                units[o.iid] = units.get(o.iid, 0) - o.units
            else:
                cash -= val
                units[o.iid] = units.get(o.iid, 0) + o.units
                if cash < 0:
                    reasons.append("CASH_NEG")
            fills.append(Fill(o.iid, o.side, o.units, price, val))
            traded += notional
        if tag == "WITHDRAW" and proceeds > need_rs + 2 * MIN_ORDER:
            reasons.append("WITHDRAW_OVERSELL")
        if tag not in EXEMPT and nav > 0:
            frac = traded / nav
            if frac > DAILY_TURNOVER:
                reasons.append("TURNOVER_DAILY")
            if sum(f for d, f in a.turnover if d > day - 30) + frac > ROLL30_TURNOVER:
                reasons.append("TURNOVER_30D")
        if not reasons:
            post = evaluate(c, cash, units, mkt.open, mkt.rating, True, planned_wd, frag_caps)
            if post and not (tag in ("CURE", "WITHDRAW", "DERISK") and pre and non_worsening(pre, post)):
                reasons.append("POST_TRADE_VIOLATION:" + ",".join(sorted({x.rule for x in post})))
        if reasons:
            return self._reject(c, day, tag, sorted(set(reasons)))
        tok = secrets.token_hex(16)
        fills_t = tuple(fills)
        with self._lock:
            self._issued[tok] = (c.cid, day, tag, fills_t, a.version, mkt.snapshot_id)
        return Decision(c.cid, day, tag, True, (), fills_t, tok, a.version, mkt.snapshot_id)
