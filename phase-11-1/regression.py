"""Offline regression in independent shards, with per-test outcomes, and a comparison of two runs.

  uv run python phase-11-1/regression.py shards [--jobs 6]   # -> results/regression_shards.json
  uv run python phase-11-1/regression.py serial              # one pytest process, same tests -> results/regression_serial.json (about 20 min)
  uv run python phase-11-1/regression.py compare             # same tests, same outcomes?

Every shard is its own pytest process over an explicit list of test ids; together they are exactly the collected suite (checked). Logs: .sim/p11_1/reg/.
"""
import collections
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT, LOGS = os.path.join(ROOT, "phase-11-1", "results"), os.path.join(ROOT, ".sim", "p11_1", "reg")
BATCH8, DURABLE = "tests/phase_03/test_batch8_durable_approval.py", "tests/phase_09/test_durable.py"
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYDANTIC_AI_NO_BANNER": "1"}
ENV.pop("LAB_LOCAL_MODELS", None)
PYTEST = [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider"]


def collect():
    r = subprocess.run([*PYTEST, "tests", "--collect-only"], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
    ids = [x.strip() for x in r.stdout.splitlines() if x.startswith("tests/") and "::" in x]
    said = int(re.search(r"(\d+) tests? collected", r.stdout)[1])
    if len(ids) != said:
        raise SystemExit(f"parsed {len(ids)} ids, pytest collected {said}")
    return ids


def make_shards(ids):
    files = collections.defaultdict(list)
    for i in ids:
        files[i.split("::")[0]].append(i)
    # Batch 8 runs each scenario group once per process in a module fixture, so its tests are split BY FIXTURE: splitting by test id would run every
    # group again in every shard. The durable tests share only a dataset loader.
    fixture = dict(re.findall(r"^def (test_\w+)\((\w+)", open(os.path.join(ROOT, BATCH8), encoding="utf-8").read(), re.M))
    groups = collections.defaultdict(list)
    for i in files.pop(BATCH8):
        groups[f"batch8.{fixture[re.split(r'::|\[', i)[1]]}"].append(i)
    d = files.pop(DURABLE)
    out = list(groups.items()) + [(f"durable.{k}", d[k::3]) for k in range(3)]
    out += [(f.replace("/", ".")[6:-3], [f]) for f in files]
    return out


def run(name, args):
    xml, t = os.path.join(LOGS, f"{name}.xml"), time.time()
    with open(os.path.join(LOGS, f"{name}.log"), "w", encoding="utf-8") as log:
        code = subprocess.run([*PYTEST, f"--junitxml={xml}", *args], cwd=ROOT, env=ENV, stdout=log, stderr=subprocess.STDOUT).returncode
    tests = collections.Counter()
    res = {}
    for c in ET.parse(xml).iter("testcase"):
        o = next((k for k in ("failure", "error", "skipped") if c.find(k) is not None), "passed")
        key = f"{c.get('classname')}::{c.get('name')}"
        tests[key] += 1
        res[key + (f"#{tests[key]}" if tests[key] > 1 else "")] = o
    print(f"{name:55} exit {code} {time.time() - t:6.0f}s {dict(collections.Counter(res.values()))}", flush=True)
    return {"name": name, "exit": code, "seconds": round(time.time() - t, 1), "tests": res}


if __name__ == "__main__":
    os.makedirs(LOGS, exist_ok=True)
    what = sys.argv[1]
    if what == "compare":
        a, b = (json.load(open(os.path.join(OUT, f"regression_{k}.json"), encoding="utf-8"))["tests"] for k in ("shards", "serial"))
        diff = {k: [a.get(k), b.get(k)] for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)}
        print(json.dumps({"shards": len(a), "serial": len(b), "different": diff}, indent=1))
        sys.exit(bool(diff))
    ids, t = collect(), time.time()
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 6
    shards = [("serial", ["tests"])] if what == "serial" else sorted(make_shards(ids), key=lambda s: not re.search("batch8|durable|batch6", s[0]))
    with ThreadPoolExecutor(jobs) as ex:
        rs = list(ex.map(lambda s: run(*s), shards))
    tests = {k: v for r in rs for k, v in r["tests"].items()}
    if len(tests) != len(ids):
        raise SystemExit(f"{len(tests)} outcomes for {len(ids)} collected tests")
    counts = dict(collections.Counter(tests.values()))
    json.dump({"kind": what, "jobs": jobs, "python": sys.version.split()[0], "platform": sys.platform, "wall_s": round(time.time() - t), "counts": counts, "shards": [{k: v for k, v in r.items() if k != "tests"} for r in rs], "tests": tests},
              open(os.path.join(OUT, f"regression_{what}.json"), "w", encoding="utf-8"), indent=1)
    print(len(tests), counts, f"{time.time() - t:.0f}s")
    sys.exit(any(r["exit"] for r in rs))
