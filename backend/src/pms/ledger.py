"""The trusted ledger: the ONLY module that writes cash, holdings or cost fields.

Cash in paise, holdings in whole units. Every write goes through `Ledger.commit_trade` (called by the Venue
for Gate-approved fills) or `Ledger.post_flow` (external deposits/withdrawals): atomic under a lock, with a
version bump so decisions can bind to the exact state they evaluated. `tests` assert statically that no other
module assigns these fields.
"""
from __future__ import annotations
import threading
from dataclasses import dataclass, field
from typing import Dict, List


class LedgerError(Exception):
    pass


@dataclass
class Account:
    cid: str
    cash: int                                   # paise; invariant: never negative
    units: Dict[str, int] = field(default_factory=dict)
    version: int = 0                            # bumped by every ledger write
    twr: float = 1.0                            # time-weighted return index (orchestrator bookkeeping)
    peak: float = 1.0
    last_nav: float = 0.0
    turnover: List[tuple] = field(default_factory=list)   # (day, non-exempt turnover fraction)
    last_trade_day: int = -999
    last_rebal_day: int = -999
    derisk: bool = False
    derisk_pending: bool = False
    costs_paise: int = 0
    flows_net_paise: int = 0

    def nav(self, px) -> float:
        return self.cash / 100.0 + sum(u * px[i] for i, u in self.units.items() if u)


class Ledger:
    def __init__(self):
        self._lock = threading.RLock()
        self._posted: set = set()

    def post_flow(self, event_id: str, acct: Account, paise: int, kind: str) -> bool:
        """Idempotent external cash movement. Returns False if this event id was already posted."""
        with self._lock:
            if event_id in self._posted:
                return False
            if kind not in ("CONTRIBUTION", "WITHDRAWAL"):
                raise LedgerError(f"unknown flow kind {kind}")
            if (kind == "CONTRIBUTION") != (paise >= 0) and paise != 0:
                raise LedgerError("flow sign does not match kind")
            if acct.cash + paise < 0:
                raise LedgerError("flow would overdraw the account")
            acct.cash += paise
            acct.flows_net_paise += paise
            acct.version += 1
            self._posted.add(event_id)
            return True

    def commit_trade(
        self,
        acct: Account,
        cash: int,
        units: Dict[str, int],
        cost: int,
        day: int,
        expected_version: int | None = None,
    ) -> None:
        with self._lock:
            if expected_version is not None and acct.version != expected_version:
                raise LedgerError("account changed during execution")

            if cash < 0 or any(u < 0 for u in units.values()):
                raise LedgerError("trade would violate ledger invariants")

            acct.cash = cash
            acct.units = units
            acct.costs_paise += cost
            acct.last_trade_day = day
            acct.version += 1