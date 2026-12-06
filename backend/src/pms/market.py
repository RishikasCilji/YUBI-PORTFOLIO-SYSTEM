"""Seeded market simulator: regime-switching factor model with an overnight gap and an intraday move.

Normals are Irwin-Hall(12)-6 (only additions), so paths are bit-portable across platforms and
bounded in [-6, 6]; that bound is what makes the gate's stress test a *proof*, not an estimate.
"""
from __future__ import annotations
import math
import random
from datetime import date, timedelta
from typing import Dict, List, Set

from .universe import (EVENTS, IDS, INTRADAY, NORM_MAX, OVERNIGHT, SIG, STRESS_MULT, UNIVERSE)


class DayMarket:
    __slots__ = ("day", "date", "open", "close", "rating", "adv", "watch")

    def __init__(self, day, d, open_, close, rating, adv, watch):
        self.day, self.date, self.open, self.close = day, d, open_, close
        self.rating, self.adv, self.watch = rating, adv, watch


def _nrm(rng: random.Random) -> float:
    return sum(rng.random() for _ in range(12)) - 6.0


class Market:
    def __init__(self, days: int = 504, seed: int = 7, scenario: str = "base", shock_mult: float = 3.0):
        self.days = days
        self.scenario = scenario
        rng = random.Random(seed)
        px = {i: UNIVERSE[i].px0 for i in IDS}
        rating = {i: UNIVERSE[i].rating for i in IDS}
        adv_until: Dict[str, int] = {}
        stress = False
        d = date(2025, 1, 1)
        self.series: List[DayMarket] = []
        self.regimes: List[bool] = []
        self.eq_ret: List[float] = []
        shock_days = set(rng.sample(range(40, max(41, days - 10)), 4)) if scenario == "adversarial" else set()
        self.shock_days = shock_days
        for t in range(days):
            while d.weekday() >= 5:
                d += timedelta(days=1)
            stress = (rng.random() < 0.01) if not stress else (rng.random() >= 0.08)
            mult = STRESS_MULT if stress else 1.0
            on, intr = {}, {}
            for part, share in (("on", OVERNIGHT), ("in", INTRADAY)):
                zs = [_nrm(rng) for _ in range(4)]
                if part == "in" and t in shock_days:      # assumption-violating gap (adversarial only)
                    sgn = [1 if rng.random() < 0.5 else -1 for _ in range(4)]
                    zs = [shock_mult * NORM_MAX * s for s in sgn]
                zy, ze, zsp, zg = zs
                s = math.sqrt(share)
                dy = SIG["rate"] * mult * s * zy
                e = SIG["eq"] * mult * s * ze
                ds = SIG["spread"] * mult * s * (-0.6 * ze + 0.8 * zsp)
                g = SIG["gold"] * mult * s * zg
                out = {}
                for i in IDS:
                    ins = UNIVERSE[i]
                    r = (ins.yld + ins.mu) * share / 252.0
                    if ins.klass != "LIQUID":
                        r += (-ins.duration * dy - ins.spread_dur * ds + ins.eq_beta * e
                              + ins.gold_beta * g + ins.idio * s * _nrm(rng))
                    out[i] = r
                (on if part == "on" else intr).update(out)
            watch: Set[str] = set()
            for (ed, iid, newr, drop, lead) in EVENTS:
                if lead and ed - lead <= t < ed:
                    watch.add(iid)
                if ed == t:
                    rating[iid] = newr
                    on[iid] -= drop
                    adv_until[iid] = t + 10
            opens = {i: round(px[i] * (1 + on[i]), 4) for i in IDS}
            closes = {i: round(opens[i] * (1 + intr[i]), 4) for i in IDS}
            adv = {i: UNIVERSE[i].adv * (0.3 if adv_until.get(i, -1) >= t else 1.0) for i in IDS}
            self.series.append(DayMarket(t, d, opens, closes, dict(rating), adv, watch))
            self.regimes.append(stress)
            self.eq_ret.append(closes["NIFTY_ETF"] / px["NIFTY_ETF"] - 1)
            px = closes
            d += timedelta(days=1)
