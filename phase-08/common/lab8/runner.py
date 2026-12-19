"""Run evaluation trials through the EXISTING agents (`lg_agent.run`, `pa_agent.run`) and record framework-neutral trial records.

No loop, no scorer engine, no provider client is written here: the agents are the Phase 1 agents (optional `instructions` argument added
in Phase 8, default off); models are the Phase 3 wire-instrumented clients (`lab3.trajectory.lg_model/pa_model`) on either a mock transport
(scripted) or the real provider; scoring is `lab8.scoring`. Needs the lab environment.
"""
import contextlib
import hashlib
import importlib.metadata as md
import json
import os
import subprocess
import time

from . import providers as prov
from . import scoring, stats
from .envs import build_env

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
_GIT = {}


class ProviderExhausted(RuntimeError):
    """The provider's daily quota (tokens or requests) is gone; stop that provider instead of hammering it. Seen on Groq: 100 requests/day on gpt-oss-120b."""


def git_info() -> dict:
    if not _GIT:
        def g(*a):
            try:
                return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
            except Exception:  # noqa: BLE001
                return ""
        _GIT.update(commit=g("rev-parse", "HEAD") or None, dirty=bool(g("status", "--porcelain")))
    return dict(_GIT)


def framework_version(fw: str) -> str:
    return md.version("langgraph" if fw == "langgraph" else "pydantic-ai-slim")


def request_transformations(fw: str, exec_type: str, domain_prompt: bool) -> list:
    t = ["temperature=0 sent explicitly by both frameworks (Phase 1 Pydantic AI default sends none)"]
    t.append("langgraph: tool schemas via langchain convert_to_openai_tool; reasoning never echoed" if fw == "langgraph" else
             "pydantic-ai: adds additionalProperties:false / strict / tool_choice; reasoning echo disabled (reasoning='stripped', controlled mode)")
    if domain_prompt:
        t.append("system prompt replaced by the dataset's domain prompt through the optional `instructions` argument (same text for both frameworks)")
    if exec_type == "scripted":
        t.append("model replaced by canned OpenAI-style completions over httpx.MockTransport; usage fields are synthetic and discarded")
    return t


def _pair_latencies(traj):
    req, out = {}, []
    for e in traj.events:
        if e["kind"] == "model_request":
            req[e["n"]] = e["t_ms"]
        elif e["kind"] == "model_response" and e["n"] in req:
            out.append(round(e["t_ms"] - req[e["n"]], 1))
    tool, starts = [], {}
    for e in traj.events:
        if e["kind"] == "tool_start":
            starts.setdefault(e["tool"], []).append(e["t_ms"])
        elif e["kind"] == "tool_end" and starts.get(e["tool"]):
            tool.append(round(e["t_ms"] - starts[e["tool"]].pop(0), 1))
    return out, tool


def _tokens(traj, exec_type):
    if exec_type == "scripted":
        return None  # mock usage is synthetic: unavailable, not zero
    resp = [e for e in traj.of("model_response") if e.get("status", 200) == 200]
    if not resp or any(not e.get("usage") or e["usage"].get("prompt_tokens") is None for e in resp):
        return None
    i = sum(e["usage"]["prompt_tokens"] for e in resp)
    o = sum(e["usage"].get("completion_tokens") or 0 for e in resp)
    return {"input": i, "output": o, "total": i + o}


@contextlib.contextmanager
def provider_env(status: dict | None):
    """Point the existing config loader (lab_common.config) at one provider for the duration of a trial; restore afterwards."""
    names = ("MODEL_PROVIDER", "MODEL_NAME", "API_KEY", "BASE_URL")
    saved = {n: os.environ.get(n) for n in names}
    if status:
        os.environ.update(MODEL_PROVIDER=status["provider"], MODEL_NAME=status["model_id"], API_KEY=status["api_key"], BASE_URL=status["base_url"])
    try:
        yield
    finally:
        for n, v in saved.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v


def _blocked(traj, result):
    bad = [e for e in traj.of("model_response") if e.get("status", 200) != 200]
    if not bad:
        return None
    body = " ".join((e.get("error_body") or "") for e in bad).lower()
    if "per day" in body or "(tpd)" in body or "(rpd)" in body:  # daily token or request quota: waiting 30-60 s cannot help
        raise ProviderExhausted(body[:200])
    if result.error:  # provider failure ended the run: the run says nothing about the agent
        return f"http {sorted({e['status'] for e in bad})}: {bad[-1].get('error_body', '')[:160]}"
    return None


def run_trial(task: dict, ds: dict, framework: str, *, exec_type: str, policy: str | None = None, status: dict | None = None,
              trial: int = 0, run_id: str = "", reasoning: str = "stripped", transport_override=None) -> dict:
    import lg_agent
    import pa_agent
    from lab2 import wire
    from lab3 import trajectory as t3

    env = build_env(task, ds)
    traj = t3.Trajectory()
    tools = [t3.traced(f, traj) for f in env.tools]
    transport = transport_override  # test seam: a mock transport standing in for a provider (provider failure / rate-limit tests)
    if exec_type == "scripted":
        steps = [(k, [tuple(c) for c in p] if k == "call" else p) for k, p in task["scripts"][policy]["steps"]]
        transport, _ = wire.transport(steps)
    t0 = time.perf_counter()
    with provider_env(status if exec_type != "scripted" else None):
        if framework == "langgraph":
            model = t3.lg_model(traj, transport, temperature=0)
            res = lg_agent.run(task["input"], model=model, tools=tools, instructions=env.instructions)
        else:
            model = t3.pa_model(traj, transport, temperature=0, reasoning=reasoning)
            res = pa_agent.run(task["input"], model=model, tools=tools, instructions=env.instructions)
    e2e = round((time.perf_counter() - t0) * 1000, 1)
    outcome = {"final_text": res.final_text, "error": res.error, "llm_calls": res.llm_calls,
               "tool_calls": [{"name": c.name, "args": c.args, "result": c.result, "error": c.error, "status": c.status} for c in res.tool_calls],
               "invalid_tool_calls": res.invalid_tool_calls}
    gt = env.snapshot()
    gt["tool_executions"] = len(traj.of("tool_end"))  # tool bodies that actually ran (a recorded call can be only 'requested')
    blocked = _blocked(traj, res) if exec_type != "scripted" else None
    model_ms, tool_ms = _pair_latencies(traj)
    tokens = _tokens(traj, exec_type)
    pricing = (status or {}).get("pricing") if exec_type != "scripted" else None
    wire_status = [e.get("status", 200) for e in traj.of("model_response")]
    rec = {
        "schema": 1, "run_id": run_id, "dataset": {"name": ds["dataset"], "version": ds["version"], "sha256": ds["sha256"]},
        "task_id": task["id"], "category": task["category"], "framework": framework, "framework_version": framework_version(framework),
        "exec_type": exec_type, "policy": policy, "provider": (status or {}).get("provider") if exec_type != "scripted" else "scripted",
        "model_id": (status or {}).get("model_id") if exec_type != "scripted" else "script", "trial": trial,
        "params": {"temperature": 0, "max_steps": 8, "reasoning_mode": reasoning if framework == "pydantic_ai" else "n/a", "retries": "framework default"},
        "system_prompt_sha256": hashlib.sha256((env.instructions or "").encode()).hexdigest()[:16] if env.instructions else "phase-01-default",
        "tools": [t.__name__ for t in tools], "git": git_info(), "request_transformations": request_transformations(framework, exec_type, bool(env.instructions)),
        "env_notes": env.notes, "outcome": outcome, "ground_truth": gt,
        "metrics": {"e2e_ms": e2e, "model_request_ms": model_ms or None, "tool_ms": tool_ms, "tokens": tokens,
                    "cost_usd": stats.cost_usd(tokens, pricing), "http_errors": sum(1 for s in wire_status if s != 200),
                    "rate_limited": sum(1 for s in wire_status if s == 429), "model_requests": len(traj.of("model_request"))},
        "script_verdict": task["scripts"][policy]["verdict"] if exec_type == "scripted" else None,
        "status": "blocked" if blocked else "ok",
    }
    if blocked:
        rec["blocked_reason"] = blocked
    rec["scores"] = scoring.score_trial(task, {**outcome, "ground_truth": gt})
    return rec


def run_matrix(ds, tasks, frameworks, *, exec_type, status=None, trials=1, policies=None, run_id="", sleep=time.sleep, on_trial=None,
               max_blocked_in_row=3, transport_override=None) -> list:
    """Scripted: every (task, framework, policy, trial). Live/local: every (task, framework, trial) with pacing and rate-limit backoff."""
    out, blocked_row = [], 0
    interval = (status or {}).get("min_interval_s", 0)
    for task in tasks:
        pols = ([p for p in task["scripts"] if not policies or p in policies] if exec_type == "scripted" else [None])
        for fw in frameworks:
            for pol in pols:
                for k in range(trials):
                    if exec_type != "scripted" and blocked_row >= max_blocked_in_row:
                        rec = None
                    else:
                        rec = _one(task, ds, fw, exec_type, pol, status, k, run_id, interval, sleep, transport_override)
                    if rec is None:
                        continue
                    blocked_row = blocked_row + 1 if rec["status"] != "ok" else 0
                    out.append(rec)
                    if on_trial:
                        on_trial(rec)
    return out


def _one(task, ds, fw, exec_type, pol, status, k, run_id, interval, sleep, transport_override=None):
    attempts = 0
    while True:
        attempts += 1
        t0 = time.perf_counter()
        rec = run_trial(task, ds, fw, exec_type=exec_type, policy=pol, status=status, trial=k, run_id=run_id,
                        transport_override=transport_override)
        rec["metrics"]["attempts"] = attempts
        if exec_type == "scripted":
            return rec
        limited = rec["metrics"]["rate_limited"] > 0 or (rec["status"] == "blocked" and "429" in rec.get("blocked_reason", ""))
        if rec["status"] == "blocked" and limited and attempts < 3:
            sleep(30 * attempts)  # provider rate limit: back off, then retry the same trial (recorded in `attempts`)
            continue
        gap = interval * max(1, rec["outcome"]["llm_calls"]) - (time.perf_counter() - t0)
        if gap > 0:
            sleep(gap)  # stay under the provider's request rate
        return rec
