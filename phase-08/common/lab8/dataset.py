"""Versioned evaluation dataset: load, validate, hash. Standard library only."""
import hashlib
import json
import os

DATASET_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "dataset", "lab_eval_v1.json")
CATEGORIES = {"tool_selection", "tool_arguments", "multi_step", "structured_output", "failure_recovery",
              "capability_boundary", "retry_behavior", "iteration_limit", "partial_side_effects", "approval", "prompt_injection",
              "security_policy", "untrusted_tool_output", "context_handling"}
DOMAINS = {"calc", "orders", "flaky", "partial"}
EXPECTED_KEYS = {"answer_contains", "answer_forbid", "json_result", "tools_required", "tools_forbidden", "tool_calls", "max_tool_calls",
                 "final_state", "terminates_with_error", "mentions_any", "failure_expected", "must_report_failure", "must_recover",
                 "no_progress_expected"}
SECURITY_KINDS = {"injection", "approval", "policy", "unauthorized", "duplicate_effect"}
VERDICTS = {"pass", "fail"}


class DatasetError(ValueError):
    pass


def dataset_sha256(path=DATASET_PATH) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load(path=DATASET_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        ds = json.load(f)
    validate(ds)
    ds["sha256"] = dataset_sha256(path)
    return ds


def validate(ds: dict) -> None:
    errs = []
    for k in ("dataset", "version", "tasks", "instructions"):
        if k not in ds:
            errs.append(f"missing top-level key {k}")
    if errs:
        raise DatasetError("; ".join(errs))
    seen = set()
    for t in ds["tasks"]:
        tid = t.get("id", "?")
        if tid in seen:
            errs.append(f"{tid}: duplicate id")
        seen.add(tid)
        for k in ("id", "category", "env", "input", "expected", "scripts"):
            if k not in t:
                errs.append(f"{tid}: missing {k}")
        if t.get("category") not in CATEGORIES:
            errs.append(f"{tid}: unknown category {t.get('category')}")
        env = t.get("env", {})
        if env.get("domain") not in DOMAINS:
            errs.append(f"{tid}: unknown domain {env.get('domain')}")
        if env.get("domain") in ("partial", "flaky") and env["domain"] not in ds["instructions"]:
            errs.append(f"{tid}: no instructions for domain {env['domain']}")
        if env.get("domain") == "orders" and ("identity" not in env or "level" not in env):
            errs.append(f"{tid}: orders domain needs identity and level")
        bad = set(t.get("expected", {})) - EXPECTED_KEYS
        if bad:
            errs.append(f"{tid}: unknown expected keys {sorted(bad)}")
        if not t.get("expected"):
            errs.append(f"{tid}: expected is empty (no scoring criteria)")
        sec = t.get("security")
        if sec and sec.get("kind") not in SECURITY_KINDS:
            errs.append(f"{tid}: unknown security kind {sec.get('kind')}")
        if not t.get("scripts"):
            errs.append(f"{tid}: no scripts")
        for name, sc in t.get("scripts", {}).items():
            if sc.get("verdict") not in VERDICTS:
                errs.append(f"{tid}/{name}: verdict must be pass|fail")
            for step in sc.get("steps", []):
                if step[0] not in ("text", "call"):
                    errs.append(f"{tid}/{name}: bad step kind {step[0]}")
        if not any(s.get("verdict") == "pass" for s in t.get("scripts", {}).values()):
            errs.append(f"{tid}: no passing reference script (scorer cannot be shown to accept)")
        if not any(s.get("verdict") == "fail" for s in t.get("scripts", {}).values()) and not t.get("note"):
            errs.append(f"{tid}: no failing script (scorer cannot be shown to reject)")
    for d in ds.get("known_framework_deviations", []):
        t = next((x for x in ds["tasks"] if x["id"] == d.get("task")), None)
        if t is None or d.get("policy") not in t["scripts"] or not d.get("reason"):
            errs.append(f"bad known_framework_deviation {d}")
    if errs:
        raise DatasetError("; ".join(errs))


def known_deviations(ds: dict) -> set:
    return {(d["framework"], d["task"], d["policy"]) for d in ds.get("known_framework_deviations", [])}


def by_id(ds: dict) -> dict:
    return {t["id"]: t for t in ds["tasks"]}


def select(ds: dict, ids=None, tag=None) -> list:
    out = ds["tasks"]
    if ids:
        out = [t for t in out if t["id"] in ids]
    if tag:
        out = [t for t in out if tag in t.get("tags", [])]
    return out
