"""Pure compliance rules. `evaluate` is the single source of truth for hard limits.

Stressed evaluation bounds every position's next-intraday move by its provable shock bound and
takes the worst case for each constrained group (group up, everything else down), so a state that
passes stressed evaluation at the open cannot breach at the close.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List

from .clients import Client
from .universe import UNIVERSE, Instrument

EPS = 1e-9
BOUNDS = {i: ins.shock_bound() for i, ins in UNIVERSE.items()}


@dataclass(frozen=True)
class Violation:
    rule: str
    magnitude: float
    detail: str = ""


def eligible(c: Client, ins: Instrument, rating: Dict[str, int]) -> bool:
    if ins.risk_class > c.max_risk_class:
        return False
    if ins.klass == "CORP" and rating[ins.id] > c.min_rating:
        return False
    if ins.sector in c.exclusions or (ins.tags & c.exclusions):
        return False
    return True


def fragile(c: Client, ins: Instrument, rating: Dict[str, int]) -> bool:
    """One notch from a forced sale: either becoming ineligible (rating == client's floor) or migrating
    into the capped low-rated bucket (single-A -> BBB). Such holdings must fit the firm's liquidation budget."""
    return ins.klass == "CORP" and rating[ins.id] in (c.min_rating, 3)


def frag_limit(ins: Instrument, nav: float, firm_nav: float, frac: float) -> float:
    """Client's pro-rata share of the firm-wide liquidation budget for a fragile bond (INR)."""
    return frac * ins.adv * (nav / firm_nav if firm_nav > 0 else 0.0)


def evaluate(c: Client, cash: int, units: Dict[str, int], px: Dict[str, float], rating: Dict[str, int],
             stressed: bool, planned_wd: float = 0.0, frag_caps: Dict[str, float] | None = None
             ) -> List[Violation]:
    V = {i: u * px[i] for i, u in units.items() if u}
    B = {i: (BOUNDS[i] if stressed else 0.0) for i in V}
    cashv = cash / 100.0
    nav = cashv + sum(V.values())
    out: List[Violation] = []
    if cash < 0:
        out.append(Violation("CASH_NEG", -cash / 100.0))
    if nav <= 0:
        return out

    def worst_up(ids):
        s = set(ids)
        num = sum(V[i] * (1 + B[i]) for i in s)
        if num <= 0:
            return 0.0
        return num / (num + sum(V[j] * (1 - B[j]) for j in V if j not in s) + cashv)

    # R1 eligibility (state-level, no stress): value held in instruments the client may not hold
    for i in sorted(V):
        if not eligible(c, UNIVERSE[i], rating):
            out.append(Violation("INELIGIBLE", V[i], i))
    groups: Dict[str, Dict[str, List[str]]] = {"ISSUER": {}, "SECTOR": {}}
    for i in V:
        ins = UNIVERSE[i]
        if ins.issuer:
            groups["ISSUER"].setdefault(ins.issuer, []).append(i)
        if ins.klass == "CORP":
            groups["SECTOR"].setdefault(ins.sector, []).append(i)
    for key, cap in (("ISSUER", c.max_issuer), ("SECTOR", c.sector_cap)):
        for name, ids in groups[key].items():
            w = worst_up(ids)
            if w > cap + EPS:
                out.append(Violation(key + "_CONC", w - cap, name))
    w = worst_up([i for i in V if UNIVERSE[i].klass == "EQUITY"])
    if w > c.max_equity + EPS:
        out.append(Violation("EQUITY_CAP", w - c.max_equity))
    low = [i for i in V if UNIVERSE[i].klass == "CORP" and rating[i] >= 4]
    w = worst_up(low)
    if w > c.max_low + EPS:
        out.append(Violation("LOW_RATED_CAP", w - c.max_low))
    # R6 liquidity: worst case = liquid assets down, everything else up
    liq = {i for i in V if UNIVERSE[i].liquid}
    num = cashv + sum(V[i] * (1 - B[i]) for i in liq)
    den = num + sum(V[j] * (1 + B[j]) for j in V if j not in liq)
    req = max(c.min_liquid, planned_wd / nav)
    if den > 0 and num / den < req - EPS:
        out.append(Violation("LIQUIDITY", req - num / den))
    # R7 duration, exact worst case: maximise sum V(1+s)(d-cap) over s in [-b, b] (denominator is positive),
    # i.e. shock up every position longer than the cap and down every one shorter; cash has d=0, no shock.
    cap = c.max_dur
    worst = -cashv * cap + sum(V[i] * ((UNIVERSE[i].duration - cap)
                                       + B[i] * abs(UNIVERSE[i].duration - cap)) for i in V)
    if worst / nav > EPS:
        out.append(Violation("DURATION", worst / nav))
    if frag_caps:
        for i, v in V.items():
            lim = frag_caps.get(i)
            sv = v * (1 + B[i])                      # stressed value: the position may rise before the close
            if lim is not None and sv > lim + 1e-6:
                out.append(Violation("FRAG_LIQ", sv - lim, i))
    return out


def magnitudes(vs: List[Violation]) -> Dict[tuple, float]:
    """Keyed by (rule, detail): issuer A's breach can never be swapped for issuer B's."""
    m: Dict[tuple, float] = {}
    for v in vs:
        key = (v.rule, v.detail)
        m[key] = m.get(key, 0.0) + v.magnitude
    return m


def non_worsening(pre: List[Violation], post: List[Violation]) -> bool:
    """Cure exception: a basket may leave violations only if none got worse and none are new."""
    a, b = magnitudes(pre), magnitudes(post)
    return all(r in a and mag <= a[r] + 1e-6 for r, mag in b.items())
