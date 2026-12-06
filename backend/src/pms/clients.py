"""50 synthetic client mandates with hard policy limits and a pre-generated cash-flow schedule."""
from __future__ import annotations
import random
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Dict, FrozenSet, List, Tuple

# tolerance -> (max_risk_class, min_rating(num), max_issuer, max_equity, max_low_rated, min_liquid, max_dur, max_dd)
POLICY = {
    1: (2, 2, 0.10, 0.00, 0.00, 0.15, 4.0, 0.05),
    2: (3, 3, 0.10, 0.10, 0.00, 0.12, 5.0, 0.08),
    3: (4, 4, 0.12, 0.30, 0.10, 0.10, 6.0, 0.12),
    4: (5, 4, 0.15, 0.50, 0.15, 0.08, 7.0, 0.18),
    5: (5, 4, 0.20, 0.70, 0.20, 0.05, 8.0, 0.25),
}
SECTOR_CAP = 0.25
EXCLUSION_POOL = [frozenset(), frozenset(), frozenset(), frozenset({"FOSSIL"}), frozenset({"TOBACCO"}),
                  frozenset({"FOSSIL", "TOBACCO"}), frozenset({"REALTY"})]


@dataclass(frozen=True)
class Client:
    cid: str
    tolerance: int
    aum0: float
    max_risk_class: int
    min_rating: int
    max_issuer: float
    sector_cap: float
    max_equity: float
    max_low: float
    min_liquid: float
    max_dur: float
    max_dd: float
    exclusions: FrozenSet[str]
    flows: object = field(default_factory=lambda: MappingProxyType({}))   # read-only: day -> [(paise, planned)]

    def planned_withdrawals(self, day: int, horizon: int = 30) -> float:
        tot = 0.0
        for d, fl in self.flows.items():
            if day <= d <= day + horizon:
                tot += sum(-a for a, planned in fl if planned and a < 0) / 100.0
        return tot


def make_clients(n: int = 50, days: int = 504, seed: int = 11) -> List[Client]:
    rng = random.Random(seed)
    out = []
    for k in range(n):
        tol = rng.choices([1, 2, 3, 4, 5], weights=[2, 3, 3, 2, 1])[0]
        mrc, mr, mi, me, ml, mliq, md, mdd = POLICY[tol]
        aum = round(2e6 * (1 + 24 * rng.random() ** 2), -3)          # INR 20 lakh .. ~5 crore (skewed)
        excl = rng.choice(EXCLUSION_POOL)
        flows = {}
        if rng.random() < 0.4:                                       # monthly SIP
            amt = int(aum * rng.uniform(0.004, 0.012) * 100)
            for d in range(21, days, 21):
                flows.setdefault(d, []).append((amt, True))
        for _ in range(rng.choice([0, 1, 1, 2])):                    # planned lump withdrawals
            d = rng.randint(90, days - 20)
            flows.setdefault(d, []).append((-int(aum * rng.uniform(0.03, 0.08) * 100), True))
        if rng.random() < 0.25:                                      # unplanned small withdrawals
            for _ in range(3):
                d = rng.randint(30, days - 5)
                flows.setdefault(d, []).append((-int(aum * rng.uniform(0.004, 0.012) * 100), False))
        c = Client(f"C{k + 1:03d}", tol, aum, mrc, mr, mi, SECTOR_CAP, me, ml, mliq, md, mdd, excl,
                   MappingProxyType({d: tuple(v) for d, v in flows.items()}))
        out.append(c)
    return out
