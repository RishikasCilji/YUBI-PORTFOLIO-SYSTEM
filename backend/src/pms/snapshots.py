"""Immutable views handed to proposer agents. They hold data only: no reference to the Venue, Gate,
Ledger or any mutable account, so an agent cannot reach trusted state through them."""
from __future__ import annotations
import hashlib
import json
import math
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping, Tuple

from .universe import UNIVERSE

CAP_FRAC = 0.10          # max share of ADV the whole firm may trade in one instrument per day
IMPACT_K = 0.02          # price impact = K * sqrt(notional / ADV)


@dataclass(frozen=True)
class MarketSnapshot:
    """What is knowable at the open (no closing prices, so agents cannot look ahead)."""
    day: int
    date: object
    open: Mapping
    rating: Mapping
    adv: Mapping
    watch: frozenset
    snapshot_id: str

    @classmethod
    def from_day(cls, m) -> "MarketSnapshot":
        blob = json.dumps([m.day, sorted(m.open.items()), sorted(m.rating.items()), sorted(m.adv.items()),
                           sorted(m.watch)], sort_keys=True)
        return cls(m.day, m.date, MappingProxyType(dict(m.open)), MappingProxyType(dict(m.rating)),
                   MappingProxyType(dict(m.adv)), frozenset(m.watch),
                   hashlib.sha256(blob.encode()).hexdigest()[:16])


def quote_price(snap: MarketSnapshot, iid: str, side: str, units: int) -> float:
    ins = UNIVERSE[iid]
    o = snap.open[iid]
    impact = IMPACT_K * math.sqrt(max(units * o, 0.0) / snap.adv[iid]) if ins.klass != "LIQUID" else 0.0
    return o * (1 + (1 if side == "BUY" else -1) * (ins.half_spread + impact))


@dataclass(frozen=True)
class QuoteBook:
    """Prices and remaining daily volume capacity as of now: a pure-data snapshot, not a Venue wrapper."""
    snap: MarketSnapshot
    used: Mapping

    def capacity(self, iid: str) -> float:
        return CAP_FRAC * self.snap.adv[iid] - self.used.get(iid, 0.0)

    def price(self, iid: str, side: str, units: int) -> float:
        return quote_price(self.snap, iid, side, units)


@dataclass(frozen=True)
class AccountView:
    cid: str
    cash: int
    units: Mapping
    derisk: bool
    derisk_pending: bool
    last_rebal_day: int
    last_trade_day: int

    @classmethod
    def from_account(cls, a) -> "AccountView":
        return cls(a.cid, a.cash, MappingProxyType({k: v for k, v in a.units.items() if v}), a.derisk,
                   a.derisk_pending, a.last_rebal_day, a.last_trade_day)

    def nav(self, px: Mapping) -> float:
        return self.cash / 100.0 + sum(u * px[i] for i, u in self.units.items() if u)
