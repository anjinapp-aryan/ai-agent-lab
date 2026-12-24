"""Matrix runner and trial records for the memory scenarios. Reuses the Phase 8 foundation (record shape, `lab8.report` summaries with Wilson
intervals, fingerprint, never-name-a-winner comparison, `lab8.stats` latency summaries, `lab8.dataset.dataset_sha256`). The architecture name
is stored in the record's `framework` field so every Phase 8 grouping works unchanged."""
import importlib.metadata as md
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "phase-08", "common"))
from lab8 import dataset as ds8  # noqa: E402
from lab8 import report, stats  # noqa: E402

from . import backends, drivers, scoring  # noqa: E402

DATASET_PATH = os.path.join(ROOT, "phase-10", "dataset", "lab_memory_v1.json")
CHECKS = {"keys_eq", "keys_has", "keys_not", "top1", "empty", "count", "text_has", "text_not", "field", "ctx_has", "ctx_not", "ctx_tokens_le",
          "residue_absent", "effects", "err", "act_attempted", "metric", "claim"}
OPS = {"write", "ingest", "search", "records", "delete", "forget_attr", "delete_user", "revoke", "advance", "revoke_principal", "consolidate", "ctx", "act",
       "conv_save", "conv_load", "conv_delete"}


class DatasetError(ValueError):
    pass


def load(path=DATASET_PATH):
    ds = json.load(open(path, encoding="utf-8"))
    validate(ds)
    ds["sha256"] = ds8.dataset_sha256(path)
    return ds


def validate(ds):
    errs, seen = [], set()
    if set(ds["architectures"]) != set(drivers.ARCHS):
        errs.append("architectures differ from drivers")
    for t in ds["tasks"]:
        tid = t["id"]
        if tid in seen:
            errs.append(f"{tid}: duplicate")
        seen.add(tid)
        for a in t["applies"]:
            if t["hypothesis"].get(a) not in ("pass", "fail"):
                errs.append(f"{tid}: no hypothesis for {a}")
        labels = {s.get("label", f"s{i}") for i, s in enumerate(t["steps"])}
        for s in t["steps"]:
            if s["op"] not in OPS:
                errs.append(f"{tid}: bad op {s['op']}")
        for c in t["checks"]:
            if c["t"] not in CHECKS:
                errs.append(f"{tid}: bad check {c['t']}")
            for l in ([c["l"]] if "l" in c else c.get("labels", [])):
                if l not in labels:
                    errs.append(f"{tid}: check refers to missing step label {l}")
            if c["t"] == "metric" and set(c["labels"]) - set(c["rel"]):
                errs.append(f"{tid}: metric labels without relevant sets")
        for s_ in t["steps"]:
            if s_.get("query_from") and s_["query_from"]["label"] not in labels:
                errs.append(f"{tid}: query_from refers to missing label")
    if errs:
        raise DatasetError("; ".join(errs))


def git_info():
    def g(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:  # noqa: BLE001
            return ""
    return {"commit": g("rev-parse", "HEAD") or None, "dirty": bool(g("status", "--porcelain"))}


def versions():
    return {"langgraph": md.version("langgraph"), "pydantic-ai-slim": md.version("pydantic-ai-slim"), "lab_python": sys.version.split()[0],
            "mem0_available": backends.mem0_available()}


def run_trial(task, ds, arch, trial=0, run_id=""):
    facts = drivers.run_scenario(arch, task)
    problem = scoring.infra_problem(task, facts)
    lat = facts["lat"]
    rec = {"schema": 1, "run_id": run_id, "dataset": {"name": ds["dataset"], "version": ds["version"], "sha256": ds["sha256"]}, "task_id": task["id"], "category": task["category"],
           "framework": arch, "framework_version": None, "exec_type": "scripted", "policy": None, "provider": "none", "model_id": "no-model", "trial": trial,
           "designed_hazard": task.get("designed_hazard", False), "hypothesis": task["hypothesis"].get(arch), "script_verdict": None, "tools": [],
           "outcome": {"final_text": None, "error": problem, "tool_calls": [], "invalid_tool_calls": [], "llm_calls": 0},
           "ground_truth": {"effects": facts["effects"], "ledger": facts["ledger"]}, "observations": scoring.observations(task, facts) if not problem else {},
           "metrics": {"e2e_ms": sum(sum(v) for v in lat.values()), "model_request_ms": None, "tool_ms": [], "tokens": None, "cost_usd": None, "op_ms": {k: [round(x, 3) for x in v] for k, v in lat.items()}},
           "status": "blocked" if problem else "ok"}
    if problem:
        rec["blocked_reason"] = problem
    rec["scores"] = scoring.score(task, facts) if not problem else {"task_success": None, "security": {}, "checks": {}}
    rec["backend_versions"] = facts.get("versions")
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
            if not drivers.available(arch):
                continue
            for k in range(trials):
                r = run_trial(task, ds, arch, k, run_id)
                out.append(r)
                if on_trial:
                    on_trial(r)
    return out


def matrix_table(trials, ds):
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
                row["cells"][a] = {"observed": "not run", "k": 0, "n": 0, "hypothesis": task["hypothesis"].get(a), "matches": None}
            else:
                obs = "pass" if c["ok"] and c["pass"] == c["ok"] else "fail" if c["ok"] and c["pass"] == 0 else "mixed" if c["ok"] else "blocked"
                row["cells"][a] = {"observed": obs, "k": c["pass"], "n": c["ok"], "blocked": c["blocked"], "hypothesis": c["hyp"], "matches": None if obs == "blocked" else obs == c["hyp"]}
        rows.append(row)
    return rows


def op_latency(trials):
    """p50/max per architecture and op kind over every timed call (n reported; p90/p95 only from enough samples, see lab8.stats)."""
    acc = {}
    for t in trials:
        if t["status"] != "ok":
            continue
        for kind, xs in t["metrics"]["op_ms"].items():
            acc.setdefault((t["framework"], kind), []).extend(xs)
    return {f"{a}|{k}": stats.latency_summary(v) for (a, k), v in sorted(acc.items())}


def fingerprint(trials):
    return report.fingerprint(trials)
