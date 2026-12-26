"""The Phase 11.1 regression runner with its records kept in this phase's own folder, so earlier evidence is not overwritten.

  uv run python -u phase-11-2/regression.py [--jobs 5] [--name final]      # -> phase-11-2/results/regression_<name>.json, logs in .sim/p11_2/reg/
"""
import argparse
import collections
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "phase-11-1"))
import importlib.util  # noqa: E402

_s = importlib.util.spec_from_file_location("regression_11_1", os.path.join(ROOT, "phase-11-1", "regression.py"))
R = importlib.util.module_from_spec(_s)
_s.loader.exec_module(R)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--name", default="shards")
    a = ap.parse_args()
    R.LOGS = os.path.join(ROOT, ".sim", "p11_2", "reg", a.name)
    os.makedirs(R.LOGS, exist_ok=True)
    ids, t = R.collect(), time.time()
    shards = sorted(R.make_shards(ids), key=lambda s: not re.search("batch8|durable|batch6", s[0]))
    with ThreadPoolExecutor(a.jobs) as ex:
        rs = list(ex.map(lambda s: R.run(*s), shards))
    tests = {k: v for r in rs for k, v in r["tests"].items()}
    if len(tests) != len(ids):
        raise SystemExit(f"{len(tests)} outcomes for {len(ids)} collected tests")
    counts = dict(collections.Counter(tests.values()))
    with open(os.path.join(ROOT, "phase-11-2", "results", f"regression_{a.name}.json"), "w", encoding="utf-8") as f:
        json.dump({"jobs": a.jobs, "python": sys.version.split()[0], "platform": sys.platform, "wall_s": round(time.time() - t), "counts": counts,
                   "shards": [{k: v for k, v in r.items() if k != "tests"} for r in rs], "tests": tests}, f, indent=1)
    print(len(tests), counts, f"{time.time() - t:.0f}s")
    sys.exit(any(r["exit"] for r in rs))
