"""Proposer agents. None of them can touch an account: they only emit target weights or orders."""
from __future__ import annotations
import math
import statistics
from typing import Dict, List

from .clients import Client
from .compliance import eligible, fragile
from .compliance import BOUNDS
from .execution import MIN_ORDER, Order
from .snapshots import AccountView, MarketSnapshot, QuoteBook
from .universe import IDS, UNIVERSE

SAA = {
    1: {"LIQ": .20, "GOVT": .40, "HI": .40},
    2: {"LIQ": .15, "GOVT": .30, "HI": .30, "MID": .15, "GOLD": .05, "EQ": .05},
    3: {"LIQ": .10, "GOVT": .20, "HI": .20, "MID": .15, "LOW": .05, "EQ": .25, "GOLD": .05},
    4: {"LIQ": .08, "GOVT": .12, "HI": .15, "MID": .15, "LOW": .08, "EQ": .37, "GOLD": .05},
    5: {"LIQ": .05, "GOVT": .08, "HI": .10, "MID": .12, "LOW": .10, "EQ": .50, "GOLD": .05},
}
CASH_TARGET = 0.005


class SignalAgent:
    """Monthly volatility-targeting risk scalar from public history only (no look-ahead)."""

    def __init__(self):
        self.scalar = 1.0

    def update(self, t: int, eq_rets: List[float]) -> float:
        if t >= 21 and t % 21 == 0:
            w = eq_rets[max(0, t - 60):t]
            vol = statistics.pstdev(w) * math.sqrt(252) if len(w) > 5 else 0.15
            mom = math.prod(1 + r for r in w) - 1
            s = min(1.1, max(0.6, 0.15 / max(vol, 1e-6))) - (0.1 if mom < -0.05 else 0.0)
            self.scalar = round(min(1.1, max(0.5, s)), 1)
        return self.scalar


class RiskAgent:
    """Drawdown guard on the time-weighted return index. Pure: returns a recommendation; the trusted
    orchestrator applies it. It is a *reactive* de-risking trigger, not an execution-time guarantee."""

    @staticmethod
    def assess(twr: float, peak: float, last_nav: float, derisk: bool, c: Client, nav_close: float,
               flow: float):
        base = last_nav + flow
        if base > 0:
            twr *= nav_close / base
        peak = max(peak, twr)
        dd = 1 - twr / peak
        newly = False
        if not derisk and dd >= 0.6 * c.max_dd:
            derisk, newly = True, True
        elif derisk and dd <= 0.3 * c.max_dd:
            derisk = False
        return twr, peak, derisk, newly


def _waterfill(total: float, caps: Dict[str, float]):
    """Equal split with per-name caps; returns (weights, spill)."""
    w = {k: 0.0 for k in caps}
    left, free = total, set(caps)
    while left > 1e-12 and free:
        share = left / len(free)
        done = set()
        for k in free:
            add = min(share, caps[k] - w[k])
            w[k] += add
            left -= add
            if caps[k] - w[k] <= 1e-12:
                done.add(k)
        if not done:
            break
        free -= done
    return w, max(left, 0.0)


class ConstructionAgent:
    def targets(self, c: Client, mkt: MarketSnapshot, scalar: float, derisk: bool, nav: float,
                planned_wd: float, frag_caps: Dict[str, float]) -> Dict[str, float]:
        r = mkt.rating
        ok = {i for i in IDS if eligible(c, UNIVERSE[i], r) and i not in mkt.watch}
        w = dict(SAA[c.tolerance])
        for k in ("LIQ", "GOVT", "HI", "MID", "LOW", "EQ", "GOLD"):
            w.setdefault(k, 0.0)
        s = 0.5 if derisk else scalar
        risk = w["EQ"] + w["LOW"]
        shift = risk * (1 - s)
        w["EQ"] *= s
        w["LOW"] *= s
        w["LIQ"] += 0.3 * shift
        w["GOVT"] = max(0.02, w["GOVT"] + 0.7 * shift)
        for k, cap in (("EQ", 0.8 * c.max_equity), ("LOW", 0.8 * c.max_low)):
            if w[k] > cap:
                w["GOVT"] += w[k] - cap
                w[k] = cap
        floor = max(c.min_liquid * 1.6, planned_wd / max(nav, 1.0) * 1.3 + c.min_liquid * 1.2)
        need = floor - w["LIQ"]
        if need > 0:
            take = min(need, w["GOVT"] * 0.8)
            w["GOVT"] -= take
            w["LIQ"] += take
            need -= take
            if need > 0:
                others = [k for k in ("HI", "MID", "LOW", "EQ", "GOLD") if w[k] > 0]
                tot = sum(w[k] for k in others)
                for k in others:
                    d = min(w[k], need * w[k] / tot) if tot else 0
                    w[k] -= d
                    w["LIQ"] += d
        buckets = {
            "LIQ": [i for i in ("LIQUIDFUND", "TBILL91") if i in ok],
            "GOVT": [i for i in ("GSEC5Y", "GSEC10Y", "SDL7Y") if i in ok],
            "HI": [i for i in ok if UNIVERSE[i].klass == "CORP" and r[i] in (1, 2)],
            "MID": [i for i in ok if UNIVERSE[i].klass == "CORP" and r[i] == 3],
            "LOW": [i for i in ok if UNIVERSE[i].klass == "CORP" and r[i] == 4],
            "EQ": [i for i in ok if UNIVERSE[i].klass == "EQUITY"],
            "GOLD": [i for i in ok if UNIVERSE[i].klass == "GOLD"],
        }
        wi: Dict[str, float] = {}
        spill = 0.0
        for k in ("LIQ", "GOVT", "HI", "MID", "LOW", "EQ", "GOLD"):
            ids = buckets[k]
            if w[k] <= 0:
                continue
            if not ids:
                spill += w[k]
                continue
            caps = {}
            for i in ids:
                cap = 1.0
                if UNIVERSE[i].klass == "CORP":
                    cap = 0.7 * c.max_issuer
                    if i in frag_caps:
                        cap = min(cap, 0.8 * frag_caps[i] / max(nav, 1.0))
                if UNIVERSE[i].klass == "EQUITY":
                    cap = 0.8 * c.max_equity
                caps[i] = cap
            part, sp = _waterfill(w[k], caps)
            wi.update(part)
            spill += sp
        # sector caps (corporate): scale down and spill
        sect: Dict[str, List[str]] = {}
        for i in wi:
            if UNIVERSE[i].klass == "CORP" and wi[i] > 0:
                sect.setdefault(UNIVERSE[i].sector, []).append(i)
        for ids in sect.values():
            tot = sum(wi[i] for i in ids)
            lim = 0.8 * c.sector_cap
            if tot > lim:
                f = lim / tot
                for i in ids:
                    spill += wi[i] * (1 - f)
                    wi[i] *= f
        eq_tot = sum(v for i, v in wi.items() if UNIVERSE[i].klass == "EQUITY")
        if eq_tot > 0.8 * c.max_equity:
            f = 0.8 * c.max_equity / eq_tot
            for i in list(wi):
                if UNIVERSE[i].klass == "EQUITY":
                    spill += wi[i] * (1 - f)
                    wi[i] *= f
        # spill to government bonds / liquid
        gov = [i for i in ("GSEC5Y", "SDL7Y") if i in ok] or ["TBILL91"]
        for i in gov:
            wi[i] = wi.get(i, 0.0) + spill / len(gov)
        # duration cap
        def dur():
            return sum(v * UNIVERSE[i].duration for i, v in wi.items())
        for src in ("GSEC10Y", "SDL7Y", "GSEC5Y", "KAVERI_INFRA", "NILGIRI_STEEL"):
            excess = dur() - 0.9 * c.max_dur
            if excess <= 0:
                break
            if wi.get(src, 0) > 0:
                mv = min(wi[src], excess / max(UNIVERSE[src].duration - 0.25, 0.1))
                wi[src] -= mv
                wi["TBILL91"] = wi.get("TBILL91", 0.0) + mv
        tot = sum(wi.values())
        if tot < 1:
            wi["LIQUIDFUND"] = wi.get("LIQUIDFUND", 0.0) + (1 - tot - CASH_TARGET)
        else:
            f = (1 - CASH_TARGET) / tot
            wi = {i: v * f for i, v in wi.items()}
        return {i: v for i, v in wi.items() if v > 1e-9}


class RebalanceAgent:
    def drift(self, a: AccountView, mkt: MarketSnapshot, targets: Dict[str, float]) -> float:
        nav = a.nav(mkt.open)
        if nav <= 0:
            return 0.0
        cur = {i: u * mkt.open[i] / nav for i, u in a.units.items() if u}
        keys = set(cur) | set(targets)
        d = sum(abs(cur.get(i, 0.0) - targets.get(i, 0.0)) for i in keys) + abs(a.cash / 100 / nav - CASH_TARGET)
        return d / 2

    def plan(self, c: Client, a: AccountView, mkt: MarketSnapshot, targets: Dict[str, float], venue: QuoteBook,
             frag_caps: Dict[str, float], tag: str) -> List[Order]:
        px = mkt.open
        nav = a.nav(px)
        thr = max(0.004 * nav, MIN_ORDER)
        sells: List[Order] = []
        proceeds = 0.0
        if tag != "DEPLOY":
            for i in sorted(a.units):
                u = a.units[i]
                if not u:
                    continue
                v = u * px[i]
                ins = UNIVERSE[i]
                ok = eligible(c, ins, mkt.rating)
                tgt = targets.get(i, 0.0) * nav if ok else 0.0
                if v - tgt <= thr and not (not ok):
                    continue
                n = u if tgt == 0 else min(u, int((v - tgt) / px[i]))
                n = min(n, int(venue.capacity(i) / px[i] * 0.999))
                if n > 0 and (n * px[i] >= MIN_ORDER or n == u):
                    sells.append(Order(i, "SELL", n))
                    proceeds += n * venue.price(i, "SELL", n)
        if tag == "DERISK":                      # a de-risk basket sells risky assets into safe ones, nothing else
            sells = [o for o in sells if UNIVERSE[o.iid].risk_class >= 3]
            if not sells:
                return []
            proceeds = sum(o.units * venue.price(o.iid, "SELL", o.units) for o in sells)
        avail = a.cash / 100.0 + proceeds * 0.998 - CASH_TARGET * nav
        buys: List[Order] = []
        want: Dict[str, int] = {}
        sold = {o.iid: o.units for o in sells}
        for i, wt in sorted(targets.items()):
            ins = UNIVERSE[i]
            if (a.derisk or tag == "DERISK") and ins.risk_class >= 3:
                continue
            if i in mkt.watch or not eligible(c, ins, mkt.rating) or i in sold:
                continue
            cur = a.units.get(i, 0) * px[i]
            gap = wt * nav - cur
            if gap <= thr:
                continue
            if i in frag_caps:                       # stressed value must still fit the cap
                gap = min(gap, frag_caps[i] / (1 + BOUNDS[i]) * 0.99 - cur)
            n = int(min(gap, venue.capacity(i) * 0.999) / px[i])
            if n > 0 and n * px[i] >= MIN_ORDER:
                want[i] = n
        cost = sum(n * venue.price(i, "BUY", n) for i, n in want.items())
        if cost > max(avail, 0):
            f = max(avail, 0) / cost if cost else 0
            want = {i: int(n * f) for i, n in want.items()}
            want = {i: n for i, n in want.items() if n * px[i] >= MIN_ORDER}
            cost = sum(n * venue.price(i, "BUY", n) for i, n in want.items())
        rest = avail - cost
        if rest > thr and "LIQUIDFUND" not in sold and "LIQUIDFUND" not in want:
            n = int(min(rest * 0.998, venue.capacity("LIQUIDFUND")) / px["LIQUIDFUND"])
            if n * px["LIQUIDFUND"] >= MIN_ORDER:
                want["LIQUIDFUND"] = n
        buys = [Order(i, "BUY", n) for i, n in sorted(want.items()) if n > 0]
        orders = sells + buys
        if tag == "REBALANCE":
            traded = sum(o.units * px[o.iid] for o in orders)
            if traded > 0.14 * nav:
                f = 0.14 * nav / traded
                scaled = []
                for o in orders:
                    n = int(o.units * f)
                    if n > 0 and n * px[o.iid] >= MIN_ORDER:
                        scaled.append(Order(o.iid, o.side, n))
                orders = scaled
        # final cash clamp: buys may never exceed cash + (surviving) sell proceeds
        sells_f = [o for o in orders if o.side == "SELL"]
        buys_f = [o for o in orders if o.side == "BUY"]
        avail_f = a.cash / 100.0 + 0.998 * sum(o.units * venue.price(o.iid, "SELL", o.units) for o in sells_f) \
            - CASH_TARGET * nav
        cost_f = sum(o.units * venue.price(o.iid, "BUY", o.units) for o in buys_f)
        if cost_f > max(avail_f, 0.0):
            f = max(avail_f, 0.0) / cost_f
            buys_f = [Order(o.iid, "BUY", int(o.units * f)) for o in buys_f]
            buys_f = [o for o in buys_f if o.units > 0 and o.units * px[o.iid] >= MIN_ORDER]
        return sells_f + buys_f
