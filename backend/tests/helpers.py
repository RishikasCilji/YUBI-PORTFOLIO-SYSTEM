from pms.clients import Client
from pms.execution import Gate, Venue
from pms.ledger import Account
from pms.market import Market
from pms.snapshots import MarketSnapshot

_MKT = Market(504, 7)


def snap(day):
    return MarketSnapshot.from_day(_MKT.series[day])


def client(**kw):
    base = dict(cid="T", tolerance=3, aum0=1e7, max_risk_class=4, min_rating=4, max_issuer=0.12, sector_cap=0.25,
                max_equity=0.30, max_low=0.10, min_liquid=0.10, max_dur=6.0, max_dd=0.12, exclusions=frozenset())
    base.update(kw)
    return Client(**base)


def setup(day=1, cash_rs=1e7, units=None):
    m = snap(day)
    v = Venue()
    v.start_day(m)
    return m, v, Gate(v), Account("T", int(cash_rs * 100), dict(units or {}))


def check(gate, c, a, basket, tag="DEPLOY", caps=None, pwd=0.0, need=0.0):
    nav = a.nav(gate.venue.mkt.open)
    return gate.check(c, a, basket, tag, nav * 50, caps or {}, pwd, need)   # returns a Decision
