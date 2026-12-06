"""Investable universe, factor-volatility constants and per-instrument worst-case shock bounds."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Dict, Tuple

# Daily factor vols (1 sigma, calm regime). Stress regime multiplies by STRESS_MULT.
SIG = {"rate": 0.0004, "spread": 0.0002, "eq": 0.009, "gold": 0.007}
STRESS_MULT = 2.2
OVERNIGHT, INTRADAY = 0.4, 0.6      # variance split between close->open gap and open->close
NORM_MAX = 6.0                      # Irwin-Hall(12)-6 is bounded in [-6, 6]
RATING_NAME = {0: "SOV", 1: "AAA", 2: "AA", 3: "A", 4: "BBB", 5: "BB"}


@dataclass(frozen=True)
class Instrument:
    id: str
    klass: str            # LIQUID | GOVT | CORP | EQUITY | GOLD
    issuer: str           # "" for sovereign / funds
    sector: str
    rating: int           # initial numeric rating (0 = sovereign / unrated fund)
    duration: float
    spread_dur: float
    eq_beta: float
    gold_beta: float
    idio: float           # idiosyncratic daily vol
    yld: float            # annual carry
    mu: float             # annual expected drift (equity/gold)
    risk_class: int       # 1 (safest) .. 5
    adv: float            # average daily volume, INR
    half_spread: float
    px0: float
    liquid: bool = False
    tags: frozenset = frozenset()

    def shock_bound(self) -> float:
        """Provable cap on |intraday return| under the simulator's bounded noise."""
        k = math.sqrt(INTRADAY) * NORM_MAX
        fac = (self.duration * SIG["rate"] + self.spread_dur * SIG["spread"] * 1.4
               + self.eq_beta * SIG["eq"] + self.gold_beta * SIG["gold"])
        return k * (STRESS_MULT * fac + self.idio) + 0.0005


def _i(id, klass, issuer, sector, rating, dur, sdur, eqb, gb, idio, yld, mu, rc, adv, hs, px0,
       liquid=False, tags=()):
    return Instrument(id, klass, issuer, sector, rating, dur, sdur, eqb, gb, idio, yld, mu, rc,
                      adv, hs, px0, liquid, frozenset(tags))


def build_universe() -> Dict[str, Instrument]:
    u = [
        _i("LIQUIDFUND", "LIQUID", "", "", 0, 0.0, 0, 0, 0, 0.0, 0.065, 0, 1, 1e11, 0.0000, 1000.0, True),
        _i("TBILL91", "GOVT", "", "", 0, 0.25, 0, 0, 0, 0.0001, 0.066, 0, 1, 2e10, 0.0001, 98.5, True),
        _i("GSEC5Y", "GOVT", "", "", 0, 4.2, 0, 0, 0, 0.0002, 0.069, 0, 1, 1.5e10, 0.0002, 101.0),
        _i("GSEC10Y", "GOVT", "", "", 0, 7.5, 0, 0, 0, 0.0003, 0.071, 0, 1, 1.5e10, 0.0003, 102.0),
        _i("SDL7Y", "GOVT", "", "", 0, 5.6, 0, 0, 0, 0.0003, 0.074, 0, 1, 3e9, 0.0006, 100.5),
        _i("MERIDIAN_PWR", "CORP", "Meridian Power", "POWER", 1, 4.0, 3.0, 0, 0, 0.0004, 0.077, 0, 2, 3e9, 0.0008, 100.0),
        _i("SUNDARAM_FIN", "CORP", "Sundaram Rural Fin", "FIN", 1, 3.2, 2.6, 0, 0, 0.0004, 0.078, 0, 2, 3e9, 0.0008, 100.0),
        _i("KAVERI_INFRA", "CORP", "Kaveri Infra", "INFRA", 1, 5.0, 3.8, 0, 0, 0.0005, 0.078, 0, 2, 3e9, 0.0009, 100.0),
        _i("ORION_CAP", "CORP", "Orion Capital", "FIN", 2, 3.5, 3.0, 0, 0, 0.0006, 0.085, 0, 2, 2e9, 0.0012, 100.0),
        _i("NILGIRI_STEEL", "CORP", "Nilgiri Steel", "METALS", 2, 4.5, 3.6, 0, 0, 0.0007, 0.086, 0, 2, 2e9, 0.0013, 100.0),
        _i("LOTUS_TELECOM", "CORP", "Lotus Telecom", "TELECOM", 2, 3.0, 2.5, 0, 0, 0.0007, 0.087, 0, 2, 2e9, 0.0013, 100.0),
        _i("VEGA_AUTO", "CORP", "Vega Auto", "AUTO", 3, 3.4, 3.2, 0, 0, 0.0009, 0.096, 0, 3, 1.5e9, 0.0018, 100.0),
        _i("ZENITH_PHARMA", "CORP", "Zenith Pharma", "PHARMA", 3, 3.8, 3.5, 0, 0, 0.0009, 0.097, 0, 3, 1.5e9, 0.0018, 100.0),
        _i("CORAL_REALTY", "CORP", "Coral Realty", "REALTY", 3, 2.8, 3.0, 0, 0, 0.0011, 0.100, 0, 3, 1.5e9, 0.0022, 100.0),
        _i("HELIOS_FOSSIL", "CORP", "Helios Fossil Energy", "ENERGY", 4, 3.5, 3.6, 0, 0, 0.0013, 0.112, 0, 4, 1.2e9, 0.0030, 100.0, tags=("FOSSIL",)),
        _i("GRANITE_TOBACCO", "CORP", "Granite Leaf Tobacco", "CONSUMER", 4, 3.0, 3.2, 0, 0, 0.0013, 0.110, 0, 4, 1.2e9, 0.0030, 100.0, tags=("TOBACCO",)),
        _i("PINNACLE_RETAIL", "CORP", "Pinnacle Retail", "RETAIL", 4, 3.2, 3.4, 0, 0, 0.0014, 0.114, 0, 4, 1.2e9, 0.0032, 100.0),
        _i("NIFTY_ETF", "EQUITY", "", "EQUITY", 0, 0, 0, 1.0, 0, 0.0020, 0.0, 0.11, 4, 8e9, 0.0003, 250.0),
        _i("MIDCAP_ETF", "EQUITY", "", "EQUITY", 0, 0, 0, 1.25, 0, 0.0035, 0.0, 0.13, 5, 3e9, 0.0006, 150.0),
        _i("GOLD_ETF", "GOLD", "", "GOLD", 0, 0, 0, 0, 1.0, 0.0010, 0.0, 0.06, 3, 4e9, 0.0004, 60.0),
    ]
    return {x.id: x for x in u}


UNIVERSE = build_universe()
IDS: Tuple[str, ...] = tuple(UNIVERSE)

# Scheduled rating actions: (day, instrument, new_rating, price_drop, watch_lead_days or 0 = surprise)
EVENTS = [
    (120, "ZENITH_PHARMA", 4, 0.035, 0),
    (240, "PINNACLE_RETAIL", 5, 0.080, 30),
    (330, "HELIOS_FOSSIL", 5, 0.090, 0),
    (400, "ORION_CAP", 3, 0.025, 0),
    (450, "CORAL_REALTY", 4, 0.030, 20),
]
