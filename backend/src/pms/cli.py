"""CLI. `python -m pms.cli demo` runs the whole evaluation (~30 s)."""
from __future__ import annotations
import argparse
import csv
import json
import os
import platform

from .audit import verify_chain, verify_with_manifest, write_manifest
from .fuzz import run_fuzz
from .sim import Simulation


def _write_outputs(sim: Simulation, rep: dict, out: str, tag: str):
    os.makedirs(out, exist_ok=True)
    log = os.path.join(out, f"audit_{tag}.jsonl")
    sim.audit.write(log)
    write_manifest(log, os.path.join(out, "anchors", f"audit_{tag}.manifest.json"), sim.audit.head,
                   len(sim.audit.entries))
    am = sim.account_metrics()
    with open(os.path.join(out, f"accounts_{tag}.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, list(am[0]))
        w.writeheader()
        w.writerows(am)
    with open(os.path.join(out, f"breaches_{tag}.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, ["day", "cid", "rule", "mag", "detail"])
        w.writeheader()
        w.writerows(sim.breaches)
    with open(os.path.join(out, f"report_{tag}.json"), "w") as fh:
        json.dump(rep, fh, indent=2)


def cmd_run(a):
    sim = Simulation(days=a.days, seed=a.seed, scenario=a.scenario, shock_mult=a.shock_mult)
    rep = sim.run()
    _write_outputs(sim, rep, a.out, a.scenario)
    print(json.dumps(rep, indent=2))


def cmd_fuzz(a):
    print(json.dumps(run_fuzz(a.n), indent=2))


def cmd_verify(a):
    """Verification REQUIRES an anchor (manifest, or --head/--entries): a chain alone cannot see truncation."""
    if a.head or a.entries is not None:
        ok, n, info = verify_chain(a.path, a.head, a.entries)
    else:
        manifest = a.manifest or os.path.join(os.path.dirname(a.path) or ".", "anchors",
                                              os.path.basename(a.path).replace(".jsonl", ".manifest.json"))
        if not os.path.exists(manifest):
            print(json.dumps({"chain_valid": False, "detail": f"no manifest at {manifest}; refusing to verify "
                              "without an anchor (use --allow-unanchored for a chain-only check)"}))
            if not a.allow_unanchored:
                raise SystemExit(2)
            ok, n, info = verify_chain(a.path)
        else:
            ok, n, info = verify_with_manifest(a.path, manifest)
    print(json.dumps({"chain_valid": ok, "entries": n, "detail": info}))
    raise SystemExit(0 if ok else 1)


def cmd_demo(a):
    summary = {"environment": {"python": platform.python_version(), "machine": platform.machine()}}
    base = Simulation(seed=a.seed)
    rb = base.run()
    _write_outputs(base, rb, a.out, "base")
    again = Simulation(seed=a.seed).run()
    summary["base"] = rb
    summary["determinism"] = {"state_digest_identical_across_runs": rb["state_digest"] == again["state_digest"],
                              "audit_head_identical": rb["audit"]["head"] == again["audit"]["head"]}
    path = os.path.join(a.out, "audit_base.jsonl")
    head, entries = rb["audit"]["head"], rb["audit"]["entries"]
    manifest = os.path.join(a.out, "anchors", "audit_base.manifest.json")
    ok, n, _ = verify_with_manifest(path, manifest)
    with open(path) as fh:
        lines = fh.read().splitlines()
    trunc = os.path.join(a.out, "audit_base.truncated.jsonl")
    with open(trunc, "w") as fh:
        fh.write("\n".join(lines[:-5]) + "\n")
    summary["audit_chain"] = {
        "valid_with_anchor": ok, "entries": n,
        "truncated_copy_passes_chain_alone": verify_chain(trunc)[0],
        "truncated_copy_detected_with_anchor": not verify_chain(trunc, head, entries)[0]}
    os.remove(trunc)
    for tag, mult in (("adversarial_2.5x_bound", 6.0), ("extreme_5x_bound", 12.0)):
        s = Simulation(seed=a.seed, scenario="adversarial", shock_mult=mult)
        r = s.run()
        _write_outputs(s, r, a.out, tag)
        summary[tag] = {"eod_hard_breaches": r["compliance"]["eod_hard_breaches"],
                        "breaches_by_rule": r["compliance"]["breaches_by_rule"],
                        "max_days_to_cure": r["compliance"]["max_days_to_cure"],
                        "unsuitable_trades_executed": r["compliance"]["unsuitable_trades_executed"],
                        "escalated_to_human": r["gate"]["escalated_to_human"]}
    summary["fuzz"] = run_fuzz(a.fuzz_n)
    with open(os.path.join(a.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    c, g, p = rb["compliance"], rb["gate"], rb["performance"]
    print(json.dumps(summary, indent=2))
    print("\n=== HEADLINE ===")
    print(f"{rb['accounts']} accounts x {rb['days']} days: {c['account_days_audited']} account-days audited, "
          f"{c['eod_hard_breaches']} hard breaches, {c['unsuitable_trades_executed']} unsuitable trades")
    print(f"gate: {g['approved']} approved / {g['rejected']} rejected, {g['forced_sells']} forced sells, "
          f"fuzz disagreements: {summary['fuzz']['oracle_disagreements']}")
    print(f"median return {p['median_ann_return']:.2%}, median Sharpe {p['median_sharpe']}, "
          f"accounts within drawdown limit {p['accounts_within_dd_limit']}/{rb['accounts']}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="pms")
    sub = p.add_subparsers(required=True)
    r = sub.add_parser("run")
    r.add_argument("--scenario", default="base", choices=["base", "adversarial"])
    r.add_argument("--shock-mult", type=float, default=6.0)
    r.add_argument("--days", type=int, default=504)
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--out", default="out")
    r.set_defaults(fn=cmd_run)
    f = sub.add_parser("fuzz")
    f.add_argument("-n", type=int, default=30000)
    f.set_defaults(fn=cmd_fuzz)
    v = sub.add_parser("verify-audit")
    v.add_argument("path")
    v.add_argument("--manifest", default=None, help="manifest stored separately from the log")
    v.add_argument("--head", default=None, help="externally anchored head hash (alternative to a manifest)")
    v.add_argument("--entries", type=int, default=None, help="externally anchored entry count")
    v.add_argument("--allow-unanchored", action="store_true", help="chain-only check (cannot detect truncation)")
    v.set_defaults(fn=cmd_verify)
    d = sub.add_parser("demo")
    d.add_argument("--seed", type=int, default=7)
    d.add_argument("--out", default="out")
    d.add_argument("--fuzz-n", type=int, default=30000)
    d.set_defaults(fn=cmd_demo)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
