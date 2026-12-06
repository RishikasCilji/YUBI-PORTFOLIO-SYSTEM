"""Read-only HTTP API for the Yubi portfolio simulation.

Uses only the Python standard library. The API never submits trades,
changes account balances, or writes to the ledger.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from pms.sim import Simulation
from pms.universe import UNIVERSE


HOST = "127.0.0.1"
PORT = 8000

# One completed simulation is shared by all API requests.
_simulation = None
_simulation_lock = threading.Lock()


def get_simulation():
    """Create and run the deterministic demo simulation once."""
    global _simulation

    if _simulation is None:
        with _simulation_lock:
            if _simulation is None:
                sim = Simulation(
                    days=504,
                    seed=7,
                    n_clients=50,
                    scenario="base",
                )
                sim.run()
                _simulation = sim

    return _simulation


def get_market_prices(sim):
    """Return the latest closing prices in rupees per instrument unit."""
    return sim.mkt.series[-1].close


def get_account_nav(account, prices):
    """Calculate account NAV using the account's own valuation method."""
    return float(account.nav(prices))


def get_portfolio_data(sim):
    """Build portfolio records and aggregate allocation from real holdings."""
    prices = get_market_prices(sim)
    portfolios = []
    aggregate = {}

    for cid, account in sim.accounts.items():
        cash_value = float(account.cash) / 100.0
        holdings = []
        nav = get_account_nav(account, prices)

        aggregate["CASH"] = aggregate.get("CASH", 0.0) + cash_value

        for instrument_id, units in account.units.items():
            units = float(units)

            if units == 0:
                continue

            instrument = UNIVERSE.get(instrument_id)
            price = float(prices[instrument_id])
            market_value = units * price
            asset_class = instrument.klass if instrument else "OTHER"

            aggregate[asset_class] = (
                aggregate.get(asset_class, 0.0) + market_value
            )

            holdings.append({
                "instrument_id": instrument_id,
                "instrument_name": (
                    instrument.issuer or instrument_id
                    if instrument else instrument_id
                ),
                "asset_class": asset_class,
                "units": units,
                "price": price,
                "market_value": round(market_value, 2),
                "weight": round(
                    market_value / nav * 100.0 if nav else 0.0, 4
                ),
                "rating": instrument.rating if instrument else None,
                "duration": instrument.duration if instrument else None,
            })

        holdings.sort(
            key=lambda item: item["market_value"],
            reverse=True,
        )

        portfolios.append({
            "client_id": cid,
            "nav": round(nav, 2),
            "cash": round(cash_value, 2),
            "holdings_count": len(holdings),
            "holdings": holdings,
            "version": account.version,
            "costs": round(float(account.costs_paise) / 100.0, 2),
            "turnover_events": len(account.turnover),
            "derisk_active": bool(account.derisk),
            "derisk_pending": bool(account.derisk_pending),
        })

    total_nav = sum(item["nav"] for item in portfolios)

    allocation = []
    for asset_class, value in sorted(
        aggregate.items(),
        key=lambda item: item[1],
        reverse=True,
    ):
        allocation.append({
            "asset_class": asset_class,
            "value": round(value, 2),
            "weight": round(
                value / total_nav * 100.0 if total_nav else 0.0, 4
            ),
        })

    portfolios.sort(key=lambda item: item["nav"], reverse=True)

    return portfolios, allocation, total_nav


def get_client_data(sim):
    """Return synthetic client mandates and their measured outcomes."""
    metrics = sim.account_metrics()
    metrics_by_cid = {
        item["cid"]: item
        for item in metrics
    }

    clients = []

    for client in sim.clients:
        metric = metrics_by_cid.get(client.cid, {})

        clients.append({
            "client_id": client.cid,
            "tolerance": client.tolerance,
            "initial_aum": round(float(client.aum0), 2),
            "max_risk_class": client.max_risk_class,
            "minimum_rating": client.min_rating,
            "max_issuer_weight": client.max_issuer,
            "sector_cap": client.sector_cap,
            "max_equity_weight": client.max_equity,
            "max_low_rating_weight": client.max_low,
            "minimum_liquid_weight": client.min_liquid,
            "max_duration": client.max_dur,
            "max_drawdown_limit": client.max_dd,
            "excluded_sectors": sorted(client.exclusions),
            "annualized_return": metric.get("ann_return"),
            "annualized_volatility": metric.get("vol"),
            "sharpe_ratio": metric.get("sharpe"),
            "max_drawdown": metric.get("max_dd"),
            "within_drawdown_limit": metric.get("within_dd_limit"),
            "costs_bps_of_initial_aum": metric.get("costs_bps_of_aum0"),
        })

    return clients


def get_overview(sim):
    report = sim.report()
    portfolios, allocation, calculated_nav = get_portfolio_data(sim)

    performance = report.get("performance", {})
    compliance = report.get("compliance", {})
    gate = report.get("gate", {})

    return {
        "scenario": report["scenario"],
        "simulation_days": report["days"],
        "account_count": report["accounts"],
        "runtime_seconds": report["runtime_s"],
        "aum_start": performance.get("aum_start"),
        "nav_end": performance.get("nav_end", calculated_nav),
        "calculated_nav": round(calculated_nav, 2),
        "performance": performance,
        "compliance": compliance,
        "gate": gate,
        "allocation": allocation,
        "audit": report.get("audit", {}),
        "state_digest": report.get("state_digest"),
        "data_scope": (
            "Deterministic synthetic simulation data. "
            "No real bank accounts or investments are connected."
        ),
    }


def get_risk_data(sim):
    report = sim.report()

    return {
        "compliance": report.get("compliance", {}),
        "gate": report.get("gate", {}),
        "performance": report.get("performance", {}),
        "breaches": list(sim.breaches),
        "account_metrics": sim.account_metrics(),
        "open_breach_count": len(sim.open_breach),
        "audited_account_days": sim.audited,
    }


def get_agent_data(sim):
    """Describe the actual orchestration components accurately."""
    return {
        "simulation_status": "completed",
        "components": [
            {
                "name": "SignalAgent",
                "type": "portfolio_management_agent",
                "role": (
                    "Updates market signals and volatility-targeting "
                    "information from simulated market history."
                ),
                "status": "completed",
            },
            {
                "name": "ConstructionAgent",
                "type": "portfolio_management_agent",
                "role": (
                    "Constructs portfolio targets subject to mandate, "
                    "eligibility, and portfolio constraints."
                ),
                "status": "completed",
            },
            {
                "name": "RebalanceAgent",
                "type": "portfolio_management_agent",
                "role": (
                    "Evaluates portfolio drift and creates rebalance plans."
                ),
                "status": "completed",
            },
            {
                "name": "DeterministicComplianceGate",
                "type": "compliance_control",
                "role": (
                    "Validates proposed baskets against deterministic "
                    "policy and execution invariants."
                ),
                "status": "completed",
            },
        ],
        "note": (
            "These are components of a completed deterministic simulation, "
            "not independently hosted live AI services."
        ),
    }


def get_audit_data(sim):
    entries = list(sim.audit.entries)
    report_audit = sim.report().get("audit", {})

    return {
        "storage": "in_memory_for_this_simulation_run",
        "chain_head": sim.audit.head,
        "entry_count": len(entries),
        "recent_entries": entries[-25:],
        "note": (
            "The API exposes the in-memory audit chain for this run. "
            "It does not claim persistent storage or external manifest "
            "verification."
        ),
        "simulation_audit_summary": report_audit,
    }


class APIHandler(BaseHTTPRequestHandler):
    server_version = "YubiPMS-ReadOnlyAPI/1.0"

    def send_json(self, data, status=200):
        payload = json.dumps(
            data,
            default=str,
            allow_nan=False,
        ).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(
            "Access-Control-Allow-Methods",
            "GET, OPTIONS",
        )
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type",
        )
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/api/health":
            self.send_json({
                "status": "ok",
                "service": "Yubi Portfolio Simulation API",
                "version": "1.0.0",
                "simulation_loaded": _simulation is not None,
                "read_only": True,
            })
            return

        routes = {
            "/api/overview": get_overview,
            "/api/clients": get_client_data,
            "/api/portfolios": get_portfolio_data,
            "/api/risk": get_risk_data,
            "/api/agents": get_agent_data,
            "/api/audit": get_audit_data,
        }

        handler = routes.get(path)

        if handler is None:
            self.send_json({
                "error": "Not found",
                "available_endpoints": [
                    "/api/health",
                    *routes.keys(),
                ],
            }, status=404)
            return

        try:
            sim = get_simulation()
            result = handler(sim)

            # The portfolio handler returns a tuple of related values.
            if path == "/api/portfolios":
                portfolios, allocation, total_nav = result
                result = {
                    "portfolios": portfolios,
                    "allocation": allocation,
                    "total_nav": round(total_nav, 2),
                    "count": len(portfolios),
                }

            self.send_json(result)

        except Exception as exc:
            self.send_json({
                "error": "API request failed",
                "detail": str(exc),
            }, status=500)

    def log_message(self, format, *args):
        print("[API] " + format % args)


def main():
    server = ThreadingHTTPServer((HOST, PORT), APIHandler)

    print(f"Yubi read-only API running at http://{HOST}:{PORT}")
    print("Health check: http://127.0.0.1:8000/api/health")
    print("The simulation runs once, on the first data request.")
    print("Press CTRL+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping API server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
