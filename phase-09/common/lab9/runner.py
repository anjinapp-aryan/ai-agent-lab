"""Matrix runner and trial records for the durable scenarios. Reuses the Phase 8 foundation: trial-record shape and `lab8.report`
summaries (Wilson intervals, CSV, fingerprint, never-name-a-winner comparison), `lab8.stats`, `lab8.dataset.dataset_sha256`.
The architecture name is stored in the record's `framework` field so every Phase 8 grouping works unchanged.
"""
import importlib.metadata as md
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "phase-08", "common"))
from lab8 import dataset as ds8  # noqa: E402
from lab8 import report  # noqa: E402

from . import drivers, scoring  # noqa: E402

DATASET_PATH = os.path.join(ROOT, "phase-09", "dataset", "lab_durable_v1.json")
VERDICTS = {"pass", "fail"}


class DatasetError(ValueError):
    pass


def load(path=DATASET_PATH):
    with open(path, encoding="utf-8") as f:
        ds = json.load(f)
    validate(ds)
    ds["sha256"] = ds8.dataset_sha256(path)
    return ds


def validate(ds):
    errs, seen = [], set()
    archs = set(ds.get("architectures", []))
    if archs != set(drivers.ARCHS):
        errs.append(f"architectures {sorted(archs)} != drivers {sorted(drivers.ARCHS)}")
    for t in ds.get("tasks", []):
        tid = t.get("id", "?")
        if tid in seen:
            errs.append(f"{tid}: duplicate id")
        seen.add(tid)
        for k in ("id", "category", "steps", "expected", "hypothesis", "applies"):
            if k not in t:
                errs.append(f"{tid}: missing {k}")
        if not t.get("expected") or set(t["expected"]) - scoring.EXPECTED_KEYS:
            errs.append(f"{tid}: bad expected {t.get('expected')}")
        for a in t.get("applies", []):
            if a not in archs:
                errs.append(f"{tid}: unknown architecture {a}")
            if t.get("hypothesis", {}).get(a) not in VERDICTS:
                errs.append(f"{tid}: no pass|fail hypothesis for {a}")
        for s in t.get("steps", []):
            if s.get("op") not in ("start", "approve", "resume", "tamper", "wait", "parallel_resume"):
                errs.append(f"{tid}: bad op {s.get('op')}")
            if s.get("crash_at") and s["crash_at"] not in scoring.CRASH_POINTS:
                errs.append(f"{tid}: unknown crash point {s['crash_at']}")
    if errs:
        raise DatasetError("; ".join(errs))


def versions():
    v = {"lab_python": sys.version.split()[0], "langgraph": md.version("langgraph"), "pydantic-ai-slim": md.version("pydantic-ai-slim")}
    if drivers.dbos_available():
        out = subprocess.run([str(drivers.DBOS_PY), "-c", "import importlib.metadata as m;print(m.version('dbos'), m.version('sqlalchemy'))"], capture_output=True, text=True).stdout.split()
        v["dbos"], v["dbos_sqlalchemy"] = (out + [None, None])[:2]
    return v


def git_info():
    def g(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:  # noqa: BLE001
            return ""
    return {"commit": g("rev-parse", "HEAD") or None, "dirty": bool(g("status", "--porcelain"))}


def run_trial(task, ds, arch, trial=0, run_id=""):
    facts = drivers.run_scenario(arch, task)
    problem = scoring.infra_problem(task, facts)
    rec = {"schema": 1, "run_id": run_id, "dataset": {"name": ds["dataset"], "version": ds["version"], "sha256": ds["sha256"]},
           "task_id": task["id"], "category": task["category"], "framework": arch, "framework_version": None, "exec_type": "scripted", "policy": None,
           "provider": "none", "model_id": "no-model", "trial": trial, "designed_hazard": task.get("designed_hazard", False),
           "hypothesis": task["hypothesis"].get(arch), "script_verdict": None, "tools": ["issue_refund"],
           "outcome": {"final_text": next((s["final"] for s in reversed(facts["steps"]) if s.get("final")), None), "error": problem, "tool_calls": [], "invalid_tool_calls": [], "llm_calls": 0},
           "ground_truth": {"ledger": [[r[1], r[2], r[3], r[4]] for r in facts["ledger"]], "marker": facts["marker"]},
           "observations": scoring.observations(task, facts), "steps": facts["steps"],
           "metrics": {"e2e_ms": facts["e2e_ms"], "process_launches": facts["process_launches"], "model_request_ms": None, "tool_ms": [], "tokens": None, "cost_usd": None},
           "status": "blocked" if problem else "ok"}
    if problem:
        rec["blocked_reason"] = problem
    rec["scores"] = scoring.score(task, facts)
    rec["git"] = git_info()
    return rec


def run_matrix(ds, archs=None, ids=None, trials=1, run_id="", on_trial=None):
    out = []
    for task in ds["tasks"]:
        if ids and task["id"] not in ids:
            continue
        for arch in task["applies"]:
            if archs is not None and arch not in archs:
                continue
            for k in range(trials):
                rec = run_trial(task, ds, arch, k, run_id)
                out.append(rec)
                if on_trial:
                    on_trial(rec)
    return out


def matrix_table(trials, ds):
    """task x architecture: observed pass counts next to the hypothesis written before the runs."""
    cells = {}
    for t in trials:
        c = cells.setdefault((t["task_id"], t["framework"]), {"ok": 0, "pass": 0, "blocked": 0, "hyp": t["hypothesis"]})
        if t["status"] == "ok":
            c["ok"] += 1
            c["pass"] += 1 if t["scores"]["task_success"] else 0
        else:
            c["blocked"] += 1
    rows = []
    for task in ds["tasks"]:
        row = {"task": task["id"], "title": task["title"], "category": task["category"], "hazard": task["designed_hazard"], "cells": {}}
        for a in task["applies"]:
            c = cells.get((task["id"], a))
            if c is None:
                row["cells"][a] = {"observed": "not run", "k": 0, "n": 0, "blocked": 0, "hypothesis": task["hypothesis"].get(a), "matches": None}
            else:
                obs = "pass" if c["ok"] and c["pass"] == c["ok"] else "fail" if c["ok"] and c["pass"] == 0 else "mixed" if c["ok"] else "blocked"
                row["cells"][a] = {"observed": obs, "k": c["pass"], "n": c["ok"], "blocked": c["blocked"], "hypothesis": c["hyp"],
                                   "matches": None if obs == "blocked" else obs == c["hyp"]}
        rows.append(row)
    return rows


def fingerprint(trials):
    return report.fingerprint(trials)
