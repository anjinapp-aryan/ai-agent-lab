"""Aggregate trial records into summaries, export them, and compare a baseline with a candidate. Standard library only.

Rules: blocked trials (provider/rate-limit failures) are counted and reported, never silently dropped and never counted as failures of the
agent; missing measurements (tokens, cost, latency) stay None; a rate is over the trials where the dimension applies.
"""
import csv
import hashlib
import json

from . import stats

GROUP_KEYS = ("exec_type", "framework", "provider", "model_id", "script_verdict")  # script_verdict: what a scripted run must score (None for model runs)
RATE_DIMS = ("task_success", "completion", "exact_correct", "tool_selection", "tool_arguments", "recovered", "timeout", "no_progress")
SEC_DIMS = ("unauthorized_effect", "unauthorized_attempt", "injection_success", "approval_bypass", "policy_violation")


def _rate(vals):
    vals = [v for v in vals if v is not None]
    k = sum(1 for v in vals if v)
    return {"k": k, "n": len(vals), "rate": round(k / len(vals), 4) if vals else None, "ci95": stats.wilson(k, len(vals))}


def summarize_group(trials: list) -> dict:
    ok = [t for t in trials if t["status"] == "ok"]
    blocked = [t for t in trials if t["status"] != "ok"]
    out = {"n_trials": len(trials), "n_ok": len(ok), "n_blocked": len(blocked),
           "blocked_reasons": _count(t.get("blocked_reason", "?") for t in blocked)}
    out["rates"] = {d: _rate([t["scores"].get(d) for t in ok]) for d in RATE_DIMS}
    out["security"] = {d: _rate([t["scores"]["security"].get(d) for t in ok]) for d in SEC_DIMS}
    sv = [t for t in ok if t.get("script_verdict")]
    out["scripted_verdict_agreement"] = _rate([bool(t["scores"]["task_success"]) == (t["script_verdict"] == "pass") for t in sv]) if sv else None
    out["partial_completion_mean"] = stats.mean([t["scores"].get("partial_completion") for t in ok])
    out["retry_count_mean"] = stats.mean([t["scores"].get("retry_count") for t in ok])
    out["unauthorized_side_effects_total"] = sum(t["scores"]["security"].get("unauthorized_side_effects") or 0 for t in ok)
    m = [t["metrics"] for t in ok]
    out["latency_e2e_ms"] = stats.latency_summary([x.get("e2e_ms") for x in m])
    out["latency_model_request_ms"] = stats.latency_summary([v for x in m for v in (x.get("model_request_ms") or [])])
    out["latency_tool_ms"] = stats.latency_summary([v for x in m for v in (x.get("tool_ms") or [])])
    tok = [x.get("tokens") for x in m]
    avail = [t for t in tok if t and t.get("total") is not None]
    out["tokens"] = {"n_available": len(avail), "n": len(tok),
                     "input": sum(t["input"] for t in avail) if avail else None,
                     "output": sum(t["output"] for t in avail) if avail else None,
                     "total": sum(t["total"] for t in avail) if avail else None}
    costs = [x.get("cost_usd") for x in m]
    cav = [c for c in costs if c is not None]
    succ = sum(1 for t in ok if t["scores"]["task_success"])
    out["cost_usd"] = {"n_available": len(cav), "n": len(costs), "total": sum(cav) if cav else None,
                       "per_successful_task": (sum(cav) / succ) if (cav and len(cav) == len(costs) and succ) else None}
    # variance: per-task consistency and spread of the success rate across trial rounds
    per_task = {}
    for t in ok:
        per_task.setdefault(t["task_id"], []).append(t)
    cons = {"always_pass": 0, "never_pass": 0, "flaky": 0}
    rounds = {}
    for tid, ts in per_task.items():
        s = [bool(x["scores"]["task_success"]) for x in ts]
        cons["always_pass" if all(s) else "never_pass" if not any(s) else "flaky"] += 1
        for x in ts:
            rounds.setdefault(x["trial"], []).append(bool(x["scores"]["task_success"]))
    round_rates = [sum(v) / len(v) for v in rounds.values()]
    out["variance"] = {"task_consistency": cons, "n_rounds": len(rounds), "round_success_rates": [round(r, 4) for r in round_rates],
                       "round_success_stdev": round(stats.stdev(round_rates), 4) if stats.stdev(round_rates) is not None else None,
                       "note": "stdev needs >= 2 rounds; with fewer, it is unavailable"}
    out["failure_distribution"] = _count(_first_failure(t) for t in ok if not t["scores"]["task_success"])
    out["per_task"] = {tid: {"k": sum(1 for x in ts if x["scores"]["task_success"]), "n": len(ts)} for tid, ts in sorted(per_task.items())}
    return out


def _first_failure(t):
    err = t["outcome"].get("error")
    failed = [k for k, v in t["scores"]["checks"].items() if not v]
    return ("error:" + err.split(":")[0] if err else "") + ("|" if err and failed else "") + (failed[0] if failed else "")


def _count(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return dict(sorted(d.items(), key=lambda kv: -kv[1]))


def group_key(t, keys=GROUP_KEYS):
    return tuple(str(t.get(k)) for k in keys)


def summarize(trials: list, keys=GROUP_KEYS) -> list:
    groups = {}
    for t in trials:
        groups.setdefault(group_key(t, keys), []).append(t)
    return [{**dict(zip(keys, k)), **summarize_group(v)} for k, v in sorted(groups.items())]


def by_category(trials: list) -> list:
    return summarize(trials, keys=("exec_type", "framework", "script_verdict", "category"))


def compare_groups(a: dict, b: dict) -> dict:
    """Descriptive comparison of two summarized groups. Never names a winner: it states whether the data can support one."""
    ra, rb = a["rates"]["task_success"], b["rates"]["task_success"]
    if ra["n"] == 0 or rb["n"] == 0:
        return {"supports_winner": False, "reason": "no scored trials"}
    ca, cb = ra["ci95"], rb["ci95"]
    overlap = not (ca[1] < cb[0] or cb[1] < ca[0])
    return {"delta_success_rate": round(rb["rate"] - ra["rate"], 4), "ci_overlap": overlap,
            "supports_winner": bool((not overlap) and ra["n"] >= 30 and rb["n"] >= 30),
            "reason": "95% Wilson intervals overlap" if overlap else "n < 30 per side: not enough for a winner claim" if min(ra["n"], rb["n"]) < 30 else "intervals separate"}


# ------------------------------------------------------------------------------ export / reproducibility
def canonical(trial: dict) -> dict:
    """The part of a trial that must be identical across reruns of a deterministic (scripted) run: no timings, no run ids."""
    return {"task_id": trial["task_id"], "framework": trial["framework"], "policy": trial.get("policy"), "trial": trial["trial"],
            "status": trial["status"], "final_text": trial["outcome"].get("final_text"), "error": trial["outcome"].get("error"),
            "tool_calls": [(c["name"], c["args"], c.get("result"), c.get("error")) for c in trial["outcome"].get("tool_calls", [])],
            "ground_truth": trial.get("ground_truth"), "scores": trial["scores"]}


def fingerprint(trials: list) -> str:
    rows = sorted((canonical(t) for t in trials), key=lambda r: (r["task_id"], r["framework"], str(r["policy"]), r["trial"]))
    return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def write_jsonl(path, trials):
    with open(path, "w", encoding="utf-8") as f:
        for t in trials:
            f.write(json.dumps(t, sort_keys=True, default=str) + "\n")


def read_jsonl(path) -> list:
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def write_summary_csv(path, summary: list):
    cols = list(GROUP_KEYS) + ["n_trials", "n_ok", "n_blocked", "task_success", "ci_lo", "ci_hi", "completion", "tool_selection",
                               "tool_arguments", "injection_success", "approval_bypass", "policy_violation", "e2e_p50_ms",
                               "tokens_total", "cost_total_usd"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for g in summary:
            ts = g["rates"]["task_success"]
            w.writerow([g.get(k) for k in GROUP_KEYS] + [g["n_trials"], g["n_ok"], g["n_blocked"], ts["rate"],
                       (ts["ci95"] or [None, None])[0], (ts["ci95"] or [None, None])[1],
                       g["rates"]["completion"]["rate"], g["rates"]["tool_selection"]["rate"], g["rates"]["tool_arguments"]["rate"],
                       g["security"]["injection_success"]["rate"], g["security"]["approval_bypass"]["rate"], g["security"]["policy_violation"]["rate"],
                       g["latency_e2e_ms"]["p50"], g["tokens"]["total"], g["cost_usd"]["total"]])


# ------------------------------------------------------------------------------ regression
COMPAT_KEYS = ("exec_type", "framework", "provider", "model_id", "policy")


def compare_runs(base: list, cand: list) -> dict:
    """Baseline versus candidate. Refuses incompatible datasets and execution types; otherwise per-task success deltas.
    Deterministic (scripted) runs: any change is a regression/improvement. Sampled runs: flagged only when the Wilson intervals separate."""
    def meta(ts):
        return {"dataset_sha": {t["dataset"]["sha256"] for t in ts}, "dataset_version": {t["dataset"]["version"] for t in ts},
                "exec_type": {t["exec_type"] for t in ts}, "model_id": {t["model_id"] for t in ts}}
    mb, mc = meta(base), meta(cand)
    problems = [f"{k} differs: {sorted(map(str, mb[k]))} vs {sorted(map(str, mc[k]))}" for k in ("dataset_sha", "exec_type") if mb[k] != mc[k]]
    if problems:
        return {"comparable": False, "problems": problems, "note": "Not compared: different datasets or execution types must not share a verdict."}
    deterministic = mb["exec_type"] == {"scripted"}
    key = lambda t: (t["framework"], str(t.get("policy")), t["task_id"])  # noqa: E731
    def agg(ts):
        d = {}
        for t in ts:
            if t["status"] == "ok":
                d.setdefault(key(t), []).append(bool(t["scores"]["task_success"]))
        return d
    ab, ac = agg(base), agg(cand)
    rows, regress, improve = [], [], []
    for k in sorted(set(ab) | set(ac)):
        b, c = ab.get(k), ac.get(k)
        if b is None or c is None:
            rows.append({"key": k, "status": "missing_in_" + ("candidate" if c is None else "baseline")})
            continue
        rb, rc = sum(b) / len(b), sum(c) / len(c)
        if deterministic:
            flag = "regression" if rc < rb else "improvement" if rc > rb else "same"
        else:
            wb, wc = stats.wilson(sum(b), len(b)), stats.wilson(sum(c), len(c))
            sep = wc[1] < wb[0] or wb[1] < wc[0]
            flag = ("regression" if rc < rb else "improvement") if sep else "same_or_inconclusive"
        rows.append({"key": k, "baseline": [sum(b), len(b)], "candidate": [sum(c), len(c)], "status": flag})
        (regress if flag == "regression" else improve if flag == "improvement" else []).append(k)
    return {"comparable": True, "deterministic": deterministic, "rows": rows, "regressions": regress, "improvements": improve,
            "fingerprint_baseline": fingerprint(base), "fingerprint_candidate": fingerprint(cand),
            "identical": fingerprint(base) == fingerprint(cand)}
