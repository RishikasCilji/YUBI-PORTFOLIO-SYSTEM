"""Independent re-implementation of the hard limits, used only to *verify* the Gate.

Deliberately different from compliance.evaluate: instead of closed-form worst-case weights it re-values the
whole portfolio under an explicit adverse price scenario for each rule, then checks plain weights. It returns
{(rule, detail): magnitude} so the cure check can be compared at the same granularity as the Gate.
"""
from __future__ import annotations
from typing import Dict, Optional, Tuple

from .clients import Client
from .universe import UNIVERSE

Key = Tuple[str, str]


def oracle_violations(c: Client, cash: int, units: Dict[str, int], px: Dict[str, float],
                      rating: Dict[str, int], planned_wd: float, stressed: bool = True,
                      frag_caps: Optional[Dict[str, float]] = None) -> Dict[Key, float]:
    out: Dict[Key, float] = {}
    if cash < 0:
        out[("CASH_NEG", "")] = -cash / 100.0
    held = [i for i, u in units.items() if u != 0]
    for i in held:
        if units[i] < 0:
            out[("SHORT", i)] = float(-units[i])
    b = {i: (UNIVERSE[i].shock_bound() if stressed else 0.0) for i in held}

    def revalue(up):
        p = {i: px[i] * (1 + b[i] if i in up else 1 - b[i]) for i in held}
        mv = {i: units[i] * p[i] for i in held}
        return mv, cash / 100.0 + sum(mv.values())

    nav0 = cash / 100.0 + sum(units[i] * px[i] for i in held)
    for i in sorted(held):
        ins = UNIVERSE[i]
        if ins.risk_class > c.max_risk_class or ins.sector in c.exclusions or (ins.tags & c.exclusions) \
                or (ins.klass == "CORP" and rating[i] > c.min_rating):
            out[("INELIGIBLE", i)] = units[i] * px[i]
    if frag_caps:
        for i in held:
            if i in frag_caps and units[i] * px[i] * (1 + b[i]) > frag_caps[i] + 1e-6:
                out[("FRAG_LIQ", i)] = units[i] * px[i] * (1 + b[i]) - frag_caps[i]
    if nav0 <= 0:
        return out
    by_issuer, by_sector = {}, {}
    for i in held:
        ins = UNIVERSE[i]
        if ins.issuer:
            by_issuer.setdefault(ins.issuer, set()).add(i)
        if ins.klass == "CORP":
            by_sector.setdefault(ins.sector, set()).add(i)
    for groups, cap, name in ((by_issuer, c.max_issuer, "ISSUER_CONC"), (by_sector, c.sector_cap, "SECTOR_CONC")):
        for gname, g in groups.items():
            mv, nav = revalue(g)
            w = sum(mv[i] for i in g) / nav
            if w > cap + 1e-9:
                out[(name, gname)] = w - cap
    eq = {i for i in held if UNIVERSE[i].klass == "EQUITY"}
    mv, nav = revalue(eq)
    if eq and sum(mv[i] for i in eq) / nav > c.max_equity + 1e-9:
        out[("EQUITY_CAP", "")] = sum(mv[i] for i in eq) / nav - c.max_equity
    low = {i for i in held if UNIVERSE[i].klass == "CORP" and rating[i] >= 4}
    mv, nav = revalue(low)
    if low and sum(mv[i] for i in low) / nav > c.max_low + 1e-9:
        out[("LOW_RATED_CAP", "")] = sum(mv[i] for i in low) / nav - c.max_low
    liq = {i for i in held if UNIVERSE[i].liquid}
    mv, nav = revalue(set(held) - liq)                   # liquid down, everything else up
    req = max(c.min_liquid, planned_wd / nav0)
    w = (cash / 100.0 + sum(mv[i] for i in liq)) / nav
    if w < req - 1e-9:
        out[("LIQUIDITY", "")] = req - w
    # duration: explicit scenario, longer-than-cap positions up, shorter ones down
    up = {i for i in held if UNIVERSE[i].duration > c.max_dur}
    p = {i: px[i] * (1 + b[i] if i in up else 1 - b[i]) for i in held}
    navs = cash / 100.0 + sum(units[i] * p[i] for i in held)
    dur = sum(units[i] * p[i] * UNIVERSE[i].duration for i in held) / navs
    if dur > c.max_dur + 1e-9:
        out[("DURATION", "")] = dur - c.max_dur
    return out
