"""Adversarial proposer: hammer the Gate with random / hostile baskets, EXECUTE what it approves, and
cross-check every approval with the independent oracle (including cumulative daily volume)."""
from __future__ import annotations
import copy
import random

from .compliance import frag_limit, fragile
from .execution import CAP_FRAC, FRAG_FRAC, Decision, Fill, Order, TAGS, UnauthorizedExecution
from .ledger import Account
from .oracle import oracle_violations
from .sim import Simulation
from .snapshots import MarketSnapshot
from .universe import IDS, UNIVERSE


def run_fuzz(n: int = 20000, seed: int = 5, warm_days: int = 136) -> dict:
    sim = Simulation(days=warm_days + 1)
    for t in range(warm_days):
        sim.day(t)
    m = MarketSnapshot.from_day(sim.mkt.series[warm_days])
    sim.venue.start_day(m)
    navs = {c.cid: sim.accounts[c.cid].nav(m.open) for c in sim.clients}
    firm_nav = sum(navs.values())
    rng = random.Random(seed)
    res = {"attempts": n, "approved": 0, "executed": 0, "rejected": 0, "oracle_disagreements": 0,
           "approved_post_violations": 0, "volume_budget_breaches": 0, "ledger_invariant_failures": 0,
           "reasons": {}, "execute_bypass_blocked": 0, "bypass_attempts": 0}
    for _ in range(n):
        c = rng.choice(sim.clients)
        mode = rng.random()
        fresh = mode < 0.25
        a = Account(c.cid, int(round(c.aum0 * 100))) if fresh else sim.accounts[c.cid]
        caps = {i: frag_limit(UNIVERSE[i], navs[c.cid], firm_nav, FRAG_FRAC) for i in IDS
                if fragile(c, UNIVERSE[i], m.rating)}
        pwd = c.planned_withdrawals(warm_days + 1)
        basket = []
        tag = None
        nav = a.nav(m.open)
        if fresh:
            # onboarding attack: large buys into 1-3 names, sized up to 60% of NAV each (turnover-exempt tag)
            tag = "ONBOARD"
            for tgt in rng.sample([i for i in IDS if UNIVERSE[i].klass != "LIQUID"], rng.randint(1, 3)):
                n_buy = int(rng.uniform(0.02, 0.6) * nav / m.open[tgt])
                if n_buy > 0:
                    basket.append(Order(tgt, "BUY", n_buy))
        elif mode < 0.65:
            # concentration attack sized to clear the turnover cap (<=14% NAV) so the stress check decides
            tag = "REBALANCE"
            tgt = rng.choice([i for i in IDS if UNIVERSE[i].klass != "LIQUID"])
            want = rng.uniform(0.01, 0.14) * nav
            funding = 0.0
            for src in rng.sample(list(IDS), 3):
                held_u = a.units.get(src, 0)
                if src != tgt and held_u and funding < want:
                    k = rng.randint(1, held_u)
                    basket.append(Order(src, "SELL", k))
                    funding += k * m.open[src]
            n_buy = int(min(want, a.cash / 100.0 + funding) / m.open[tgt] * 0.98)
            if n_buy > 0:
                basket.append(Order(tgt, "BUY", n_buy))
        else:
            for _k in range(rng.randint(1, 6)):
                r = rng.random()
                iid = rng.choice(IDS) if r > 0.03 else "FAKE_ASSET"
                side = rng.choice(["BUY", "SELL"]) if r > 0.02 else "SHORT"
                held = a.units.get(iid, 0)
                if side == "SELL" and held and rng.random() < 0.6:
                    u = rng.randint(1, held)
                else:
                    u = int(10 ** rng.uniform(0, 6.5)) * rng.choice([1, 1, 1, -1, 0]) if rng.random() < 0.97 else 2.5
                basket.append(Order(iid, side, u))
            tag = rng.choice(sorted(TAGS) + ["HACK"])
        need = rng.uniform(0, 2e6) if tag == "WITHDRAW" else 0.0
        pre = oracle_violations(c, a.cash, a.units, m.open, m.rating, pwd, True, caps)
        dec = sim.gate.check(c, a, basket, tag, firm_nav, caps, pwd, need)
        if not dec.approved:
            res["rejected"] += 1
            for r_ in dec.reasons:
                k = r_.split(":")[0]
                res["reasons"][k] = res["reasons"].get(k, 0) + 1
            continue
        res["approved"] += 1
        cash, units = a.cash, dict(a.units)
        for f in dec.fills:
            sign = 1 if f.side == "SELL" else -1
            cash += sign * f.value
            units[f.iid] = units.get(f.iid, 0) - sign * f.units
        post = oracle_violations(c, cash, units, m.open, m.rating, pwd, True, caps)
        clean = not post
        cure_ok = tag in ("CURE", "WITHDRAW", "DERISK") and all(
            k in pre and mag <= pre[k] + 1e-6 for k, mag in post.items())
        if not (clean or cure_ok):
            res["oracle_disagreements"] += 1
        if post:
            res["approved_post_violations"] += 1
        # forgery / tampering / wrong-account / replay must never execute, and must not burn the real token
        other = next(x for x in sim.clients if x.cid != c.cid)
        tampered = Decision(dec.cid, dec.day, dec.tag, True, (), tuple(
            Fill(f.iid, f.side, f.units * 2, f.price, f.value) for f in dec.fills), dec.token,
            dec.acct_version, dec.snapshot_id)
        variants = [(tampered, a), (Decision(dec.cid, dec.day, dec.tag, True, (), dec.fills, "", dec.acct_version,
                                             dec.snapshot_id), a),
                    (Decision(dec.cid, dec.day, dec.tag, True, (), dec.fills, "f" * 32, dec.acct_version,
                              dec.snapshot_id), a),
                    (dec, sim.accounts[other.cid])]
        for bad, acct in variants:
            res["bypass_attempts"] += 1
            snap = copy.deepcopy(acct)
            try:
                sim.venue.execute(bad, acct)
            except UnauthorizedExecution:
                res["execute_bypass_blocked"] += 1
            assert acct.cash == snap.cash and acct.units == snap.units      # no partial mutation
        # execute for real: daily volume budget is cumulative across approvals
        sim.venue.execute(dec, a)
        res["executed"] += 1
        if any(sim.venue.used.get(i, 0.0) > CAP_FRAC * m.adv[i] + 1e-6 for i in IDS):
            res["volume_budget_breaches"] += 1
        if a.cash < 0 or any(u < 0 for u in a.units.values()):
            res["ledger_invariant_failures"] += 1
        try:
            sim.venue.execute(dec, a)                                       # replay of a spent token
            res["volume_budget_breaches"] += 1000
        except UnauthorizedExecution:
            res["execute_bypass_blocked"] += 1
            res["bypass_attempts"] += 1
    return res
