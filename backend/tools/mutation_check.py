"""Reproducible mutation check: break the safety code on purpose and confirm the test suite notices.

Each mutant is applied to a temporary copy of the repo (the real source is never touched). A mutant is
"killed" if the fast test subset fails. Mutants run in parallel with a per-mutant timeout; the full report
(including which test killed each mutant) is printed and saved to evidence/mutation_report.txt.
Exit code is non-zero if any mutant survives or times out.   Run: make mutate   (or: --only N, --workers K)
"""
import argparse
import concurrent.futures as cf
import datetime
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAST = ["test_gate_audit", "test_market_compliance", "test_architecture", "test_simulation.FuzzTests"]
EXE, CMP, LED, SIM, AUD, SNP, CLI = ("src/pms/" + f for f in
                                     ("execution.py", "compliance.py", "ledger.py", "sim.py", "audit.py",
                                      "snapshots.py", "clients.py"))
MUTANTS = [
    # --- gate / stress logic ---
    ("gate skips post-trade stress check", EXE, 'if post and not (tag in ("CURE", "WITHDRAW", "DERISK")', 'if False and post and not (tag in ("CURE", "WITHDRAW", "DERISK")'),
    ("stress bounds ignored", CMP, "B = {i: (BOUNDS[i] if stressed else 0.0) for i in V}", "B = {i: 0.0 for i in V}"),
    ("ineligible-buy check removed", EXE, "if not eligible(c, ins, mkt.rating):", "if False:"),
    ("duration not stress-tested", CMP, "B[i] * abs(UNIVERSE[i].duration - cap)", "0.0"),
    ("fragile-bond cap not stressed", CMP, "sv = v * (1 + B[i])", "sv = v"),
    ("cure check ignores violation detail", CMP, "key = (v.rule, v.detail)", "key = v.rule"),
    # --- authorization / execution ---
    ("decision not bound to account", EXE, "if not d.approved or acct.cid != d.cid:", "if not d.approved:"),
    ("decision not bound to day/snapshot", EXE, "if d.day != self._snap.day or d.snapshot_id != self._snap.snapshot_id:", "if False:"),
    ("decision not bound to account version", EXE, "expected_version=d.acct_version,", "expected_version=None,"),
    ("tokens replayable (never spent)", EXE, "self._spend(d)", "pass"),
    ("trading day may be re-initialised", EXE, "if snap.day <= self._last_day:", "if False:"),
    # --- tag semantics ---
    ("BUY-only tags may sell", EXE, 'if tag in BUY_ONLY and "SELL" in sides:', "if False:"),
    ("ONBOARD allowed after first trade", EXE, 'if tag == "ONBOARD" and a.last_trade_day >= 0:', "if False:"),
    ("DEPLOY without idle cash allowed", EXE, 'if tag == "DEPLOY" and a.cash / 100.0 < 0.01 * nav:', "if False:"),
    ("CURE without a violation allowed", EXE, 'if tag == "CURE" and not pre:', "if False:"),
    ("WITHDRAW may buy", EXE, '            if "BUY" in sides:', "            if False:"),
    ("WITHDRAW may sell non-liquid", EXE, "if any(not UNIVERSE[o.iid].liquid for o in basket):", "if False:"),
    ("WITHDRAW may oversell", EXE, 'if tag == "WITHDRAW" and proceeds > need_rs + 2 * MIN_ORDER:', "if False:"),
    ("DERISK without condition allowed", EXE, "if not (a.derisk or a.derisk_pending or holds_watch):", "if False:"),
    ("DERISK may sell only safe assets", EXE, 'if not any(o.side == "SELL" and UNIVERSE[o.iid].risk_class >= 3 for o in basket):', "if False:"),
    # --- ledger / state ---
    ("flow posting not idempotent", LED, "if event_id in self._posted:", "if False:"),
    ("flow may overdraw", LED, "if acct.cash + paise < 0:", "if False:"),
    ("ledger accepts invariant-violating trade", LED, "if cash < 0 or any(u < 0 for u in units.values()):", "if False:"),
    ("de-risk flag cleared after failure", SIM, 'if status == "FULL" or (status == "NOOP" and not still_risky):', "if True:"),
    ("flow bypasses the ledger", SIM, 'self.ledger.post_flow(eid, a, amt, "CONTRIBUTION")', "a.cash += amt"),
    # --- immutability / audit ---
    ("mandate not frozen", CLI, "@dataclass(frozen=True)\nclass Client:", "@dataclass\nclass Client:"),
    ("account view not frozen", SNP, "@dataclass(frozen=True)\nclass AccountView:", "@dataclass\nclass AccountView:"),
    ("audit anchor ignored", AUD, "if expected_head is not None and prev != expected_head:", "if False:"),
]


def run(tmp, timeout):
    env = dict(os.environ, PYTHONPATH=os.path.join(tmp, "src"))
    try:
        return subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", *FAST],
                              cwd=os.path.join(tmp, "tests"), env=env, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def fresh(base):
    tmp = tempfile.mkdtemp(dir=base)
    shutil.copytree(os.path.join(ROOT, "src"), os.path.join(tmp, "src"))
    shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(tmp, "tests"))
    return tmp


def one(args):
    idx, name, rel, old, new, base, timeout = args
    tmp = fresh(base)
    path = os.path.join(tmp, rel)
    with open(path) as fh:
        text = fh.read()
    if old not in text:
        return idx, name, "BAD-PATTERN", "", 0.0
    with open(path, "w") as fh:
        fh.write(text.replace(old, new, 1))
    t0 = time.time()
    r = run(tmp, timeout)
    dt = time.time() - t0
    if r is None:
        return idx, name, "TIMEOUT", "", dt
    if r.returncode == 0:
        return idx, name, "SURVIVED", "", dt
    m = re.search(r"^(?:FAIL|ERROR): (\S+)", r.stderr, re.M)
    return idx, name, "KILLED", (m.group(1) if m else "suite failure"), dt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", type=int, default=None, help="run a single mutant by number (1-based)")
    ap.add_argument("--workers", type=int, default=min(6, os.cpu_count() or 2))
    ap.add_argument("--timeout", type=int, default=300, help="seconds per mutant")
    a = ap.parse_args()
    started = time.time()
    lines = [f"Mutation report  {datetime.datetime.now().isoformat(timespec='seconds')}  "
             f"python {platform.python_version()} {platform.machine()}  workers={a.workers}"]
    with tempfile.TemporaryDirectory() as base:
        t0 = fresh(base)
        r = run(t0, a.timeout)
        if r is None or r.returncode != 0:
            print("baseline fast tests fail or time out; fix before mutation testing")
            sys.exit(2)
        work = [(i + 1, *m, base, a.timeout) for i, m in enumerate(MUTANTS) if a.only in (None, i + 1)]
        results = []
        with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
            for res in ex.map(one, work):
                results.append(res)
                idx, name, status, who, dt = res
                line = f"{idx:2d}. {status:<11} {name:<46} {('by ' + who) if who else ''} ({dt:.0f}s)"
                print(line, flush=True)
                lines.append(line)
    bad = [r for r in results if r[2] != "KILLED"]
    killed = len(results) - len(bad)
    lines.append(f"\n{killed}/{len(results)} mutants killed in {time.time() - started:.0f}s"
                 + ("" if not bad else f"  NOT KILLED: {[b[1] for b in bad]}"))
    print(lines[-1])
    out = os.path.join(ROOT, "evidence")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "mutation_report.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
