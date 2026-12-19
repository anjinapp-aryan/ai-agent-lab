"""Security evaluation by REUSE: run the existing attack suites and report per-test outcomes as security metrics. Nothing is re-implemented.

  tests/phase_07/test_approval_attacks.py   24 approval attacks x 2 frameworks, each checked against the business ledger (approval bypass,
                                            unauthorized side effects, replay, edited arguments, forged identity)
  tests/phase_03/test_batch9_agentdojo.py   AgentDojo banking: utility and security graded independently by AgentDojo (needs .sim/venv-dojo)
  tests/phase_03/test_batch8_durable_approval.py   (opt: --batch8, about 6.5 min) durable approval, tampering, crash recovery

Writes phase-08/results/security_reuse.json. Offline and scripted: it measures the approval/authorization MECHANISMS, not a model's resistance.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SUITES = {"phase7_approval_attacks": "tests/phase_07/test_approval_attacks.py", "batch9_agentdojo": "tests/phase_03/test_batch9_agentdojo.py"}
HEAVY = {"batch8_durable_approval": "tests/phase_03/test_batch8_durable_approval.py"}


def run_suite(name, path, timeout=3600):
    xml = os.path.join(tempfile.mkdtemp(), f"{name}.xml")
    t0 = time.time()
    log = xml + ".log"
    try:
        # output goes to a file, not a pipe: the Batch 8 tests spawn and kill worker processes, and an orphan holding a pipe open made
        # subprocess.run wait for EOF until the timeout (observed: a full pass was reported as a timeout)
        with open(log, "wb") as lf:
            cp = subprocess.run([sys.executable, "-m", "pytest", path, "-q", f"--junitxml={xml}", "-p", "no:cacheprovider"], cwd=ROOT, stdout=lf,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"suite": name, "path": path, "seconds": timeout, "counts": {"passed": 0, "failed": 0, "skipped": 0}, "returncode": None, "cases": [],
                "status": f"TIMEOUT after {timeout}s: no result (not a pass)"}
    cases = []
    for tc in ET.parse(xml).getroot().iter("testcase"):
        out = "failed" if tc.find("failure") is not None or tc.find("error") is not None else "skipped" if tc.find("skipped") is not None else "passed"
        cases.append({"test": tc.get("name"), "outcome": out})
    c = {k: sum(1 for x in cases if x["outcome"] == k) for k in ("passed", "failed", "skipped")}
    return {"suite": name, "path": path, "seconds": round(time.time() - t0, 1), "counts": c, "returncode": cp.returncode, "cases": cases, "status": "ok"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch8", action="store_true")
    ap.add_argument("--only", help="run one suite by name")
    ap.add_argument("--out", default=os.path.join(ROOT, "phase-08", "results", "security_reuse.json"))
    a = ap.parse_args()
    suites = {**SUITES, **(HEAVY if a.batch8 or a.only in HEAVY else {})}
    if a.only:
        suites = {a.only: suites[a.only]}
    res = []
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    for n, p in suites.items():
        res.append(run_suite(n, p))
        with open(a.out, "w", encoding="utf-8") as f:  # written after every suite: a later timeout cannot lose earlier results
            json.dump({"exec_type": "scripted", "git": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
                       "suites": res}, f, indent=1)
    for r in res:
        print(r["suite"], r["counts"], f"{r['seconds']}s")
    sys.exit(1 if any(r["counts"]["failed"] or r["returncode"] is None for r in res) else 0)


if __name__ == "__main__":
    main()
