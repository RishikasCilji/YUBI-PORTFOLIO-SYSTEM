"""Regenerate every number quoted in SUBMISSION.md from the current code, saving raw outputs to evidence/.
Run: make evidence   (add --skip-mutation to reuse the last mutation report)."""
import json
import os
import platform
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
EV = os.path.join(ROOT, "evidence")
os.makedirs(EV, exist_ok=True)
env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))


def sh(cmd, out_name):
    t0 = time.time()
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    with open(os.path.join(EV, out_name), "w") as fh:
        fh.write(r.stdout + r.stderr)
    print(f"{out_name}: exit {r.returncode} in {time.time() - t0:.0f}s", flush=True)
    return r.returncode


rc = 0
rc |= sh([sys.executable, "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-v"], "test_log.txt")
rc |= sh([sys.executable, "-m", "pms.cli", "fuzz", "-n", "30000"], "fuzz.json")
shutil.rmtree(os.path.join(ROOT, "out"), ignore_errors=True)
rc |= sh([sys.executable, "-m", "pms.cli", "demo"], "demo_stdout.txt")
shutil.copy(os.path.join(ROOT, "out", "summary.json"), os.path.join(EV, "summary.json"))
shutil.copy(os.path.join(ROOT, "out", "anchors", "audit_base.manifest.json"), os.path.join(EV, "audit_base.manifest.json"))
rc |= sh([sys.executable, "-m", "pms.cli", "verify-audit", os.path.join(ROOT, "out", "audit_base.jsonl")], "audit_verify.txt")

from pms.sim import Simulation  # noqa: E402

lat = []
s = Simulation()
orig = s.gate.check


def timed(*a, **k):
    t0 = time.perf_counter()
    r = orig(*a, **k)
    lat.append((time.perf_counter() - t0) * 1e3)
    return r


s.gate.check = timed
rep = s.run()
lat.sort()
t0 = time.time()
big = Simulation(n_clients=500).run()
meta = {"python": platform.python_version(), "machine": platform.machine(), "cpu_count": os.cpu_count(),
        "gate_latency_ms": {"p50": round(lat[len(lat) // 2], 3), "p99": round(lat[int(0.99 * len(lat))], 3),
                            "n": len(lat)},
        "base_run_seconds": rep["runtime_s"],
        "scale_500": {"seconds": round(time.time() - t0, 1), "compliance": big["compliance"],
                      "gate": {k: big["gate"][k] for k in ("baskets", "approved", "rejected", "escalated_to_human",
                                                           "forced_sells", "withdrawal_shortfalls")},
                      "accounts_within_dd_limit": big["performance"]["accounts_within_dd_limit"]}}
with open(os.path.join(EV, "latency_and_scale.json"), "w") as fh:
    json.dump(meta, fh, indent=2)
print(json.dumps(meta, indent=1))
if "--skip-mutation" not in sys.argv:
    rc |= sh([sys.executable, "tools/mutation_check.py"], "mutation_stdout.txt")
sys.exit(1 if rc else 0)
