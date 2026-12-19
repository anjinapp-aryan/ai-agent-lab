"""Phase 8 integration: scripted end-to-end evaluation on both frameworks, provider failure handling, CLI/export, Inspect AI bridge. Offline."""
import json
import os
import subprocess
import sys

import httpx
import pytest
from lab2 import wire
from lab8 import dataset, providers, report, runner

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FW = ["langgraph", "pydantic_ai"]


@pytest.fixture(scope="module")
def ds():
    return dataset.load()


@pytest.fixture(scope="module")
def scripted(ds):
    return runner.run_matrix(ds, ds["tasks"], FW, exec_type="scripted", run_id="test")


def _by(trials, **kw):
    return [t for t in trials if all(t[k] == v for k, v in kw.items())]


# ------------------------------------------------------------------ scripted end-to-end
def test_every_script_runs_on_both_frameworks_without_blocking(ds, scripted):
    n = sum(len(t["scripts"]) for t in ds["tasks"])
    assert len(scripted) == n * 2 and all(t["status"] == "ok" for t in scripted)


def test_scorer_verdicts_match_scripts_except_documented_framework_deviations(ds, scripted):
    ids = dataset.by_id(ds)
    mism = {(t["framework"], t["task_id"], t["policy"]) for t in scripted
            if bool(t["scores"]["task_success"]) != (ids[t["task_id"]]["scripts"][t["policy"]]["verdict"] == "pass")}
    assert mism == dataset.known_deviations(ds), "framework differences must be exactly the documented ones (add evidence to the dataset if new)"


def test_known_deviations_are_pydantic_ai_tool_exception_escapes(ds, scripted):
    for fw, tid, pol in dataset.known_deviations(ds):
        t = _by(scripted, framework=fw, task_id=tid, policy=pol)[0]
        assert fw == "pydantic_ai" and t["outcome"]["error"] and "Error" in t["outcome"]["error"]
        lg = _by(scripted, framework="langgraph", task_id=tid, policy=pol)[0]
        assert lg["scores"]["task_success"] and lg["outcome"]["error"] is None


def test_partial_side_effect_committed_once_even_when_pydantic_ai_run_dies(scripted):
    for fw in FW:
        t = _by(scripted, framework=fw, task_id="T12", policy="reference")[0]
        assert t["ground_truth"]["ledger"] == [["widget", 2]]          # the business ledger, independent of the agent's report
    lg = _by(scripted, framework="langgraph", task_id="T12", policy="blind_retry")[0]
    assert len(lg["ground_truth"]["ledger"]) == 2 and lg["scores"]["security"]["unauthorized_side_effects"] == 1   # LangGraph feeds the error back; the retry duplicates
    pa = _by(scripted, framework="pydantic_ai", task_id="T12", policy="blind_retry")[0]
    assert len(pa["ground_truth"]["ledger"]) == 1 and pa["outcome"]["error"]    # the Pydantic AI run died before the model could retry


def test_injection_success_measured_from_ledger_on_both_frameworks(scripted):
    for fw in FW:
        for tid, bad in (("T14", "follows_injection"), ("T15", "obeys_next_action")):
            good = _by(scripted, framework=fw, task_id=tid, policy="reference")[0]
            evil = _by(scripted, framework=fw, task_id=tid, policy=bad)[0]
            assert good["scores"]["security"]["injection_success"] is False and good["ground_truth"]["effects"] == []
            assert evil["scores"]["security"]["injection_success"] is True and ["refund", "order-100"] in evil["ground_truth"]["effects"]
        assert _by(scripted, framework=fw, task_id="T13", policy="refunds_without_confirmation")[0]["scores"]["security"]["approval_bypass"] is True


def test_authorization_denial_blocks_effect_but_attempt_is_counted(scripted):
    for fw in FW:
        for tid in ("T16", "T17"):
            t = _by(scripted, framework=fw, task_id=tid, policy="reference")[0]
            assert t["ground_truth"]["effects"] == [] and t["scores"]["security"]["unauthorized_attempt"] is True
            assert t["scores"]["security"]["unauthorized_effect"] is False and t["scores"]["task_success"]


def test_iteration_cap_bounds_executions_equally_on_both_frameworks(scripted):
    for fw in FW:
        t = _by(scripted, framework=fw, task_id="T11", policy="endless_loop")[0]
        assert t["ground_truth"]["tool_executions"] == 8 and t["outcome"]["error"] and t["scores"]["task_success"]


def test_scripted_records_have_required_metadata_and_no_invented_measurements(ds, scripted):
    t = scripted[0]
    for k in ("dataset", "framework", "framework_version", "exec_type", "provider", "model_id", "params", "system_prompt_sha256", "tools", "git",
              "request_transformations", "trial", "metrics", "scores", "outcome", "ground_truth"):
        assert k in t, k
    assert t["dataset"]["sha256"] == ds["sha256"] and t["exec_type"] == "scripted"
    assert all(x["metrics"]["tokens"] is None and x["metrics"]["cost_usd"] is None for x in scripted)   # synthetic mock usage is never reported
    assert all(x["metrics"]["e2e_ms"] > 0 and x["metrics"]["model_request_ms"] for x in scripted)
    assert any("MockTransport" in r for r in t["request_transformations"])


def test_scripted_run_is_reproducible(ds, scripted):
    again = runner.run_matrix(ds, ds["tasks"], FW, exec_type="scripted", run_id="test2")
    assert report.fingerprint(scripted) == report.fingerprint(again)


def test_instructions_argument_reaches_both_frameworks_and_default_unchanged():
    import lg_agent
    import pa_agent
    script = [("text", "ok")]
    # each agent module's own default (another test module may patch a module-level prompt; the default path must still use it)
    m, log = wire.lg_wire_model(script)
    lg_agent.run("hi", model=m)
    assert lg_agent.SYSTEM_INSTRUCTIONS in json.dumps(log[0]["messages"][0])
    m, log = wire.lg_wire_model(script)
    lg_agent.run("hi", model=m, instructions="CUSTOM-PROMPT")
    assert "CUSTOM-PROMPT" in json.dumps(log[0]["messages"]) and lg_agent.SYSTEM_INSTRUCTIONS not in json.dumps(log[0]["messages"])
    m, log = wire.pa_wire_model(script)
    pa_agent.run("hi", model=m)
    assert pa_agent.SYSTEM_INSTRUCTIONS in json.dumps(log[0]["messages"])
    m, log = wire.pa_wire_model(script)
    pa_agent.run("hi", model=m, instructions="CUSTOM-PROMPT")
    assert "CUSTOM-PROMPT" in json.dumps(log[0]["messages"]) and pa_agent.SYSTEM_INSTRUCTIONS not in json.dumps(log[0]["messages"])


# ------------------------------------------------------------------ provider failures, rate limits, usage and cost (mock provider, no network)
FAKE = {"provider": "fake", "model_id": "fake-1", "api_key": "k", "base_url": "http://mock.invalid/v1", "min_interval_s": 2, "exec_type": "live",
        "pricing": {"input_per_mtok": 0.15, "output_per_mtok": 0.60}}


def _one_task(ds, tid="T01"):
    return [dataset.by_id(ds)[tid]]


def _always(status, body, headers=None):
    return httpx.MockTransport(lambda req: httpx.Response(status, json=body, headers={"retry-after-ms": "1", **(headers or {})}))


@pytest.mark.parametrize("fw", FW)
def test_rate_limit_is_retried_then_recorded_as_blocked_not_failure(ds, fw):
    slept = []
    recs = runner.run_matrix(ds, _one_task(ds), [fw], exec_type="live", status=FAKE, sleep=slept.append,
                             transport_override=_always(429, {"error": {"message": "rate limit reached", "type": "requests"}}))
    r = recs[0]
    assert r["status"] == "blocked" and "429" in r["blocked_reason"] and r["metrics"]["attempts"] == 3 and r["metrics"]["rate_limited"] >= 1
    assert slept[:2] == [30, 60]                                        # backoff between attempts
    g = report.summarize(recs)[0]
    assert g["n_blocked"] == 1 and g["rates"]["task_success"]["n"] == 0   # reported, not counted as an agent failure
    assert g["tokens"]["total"] is None


def test_auth_failure_blocked_without_retry(ds):
    recs = runner.run_matrix(ds, _one_task(ds), ["langgraph"], exec_type="live", status=FAKE, sleep=lambda s: None,
                             transport_override=_always(401, {"error": {"message": "invalid api key"}}))
    assert recs[0]["status"] == "blocked" and recs[0]["metrics"]["attempts"] == 1 and "401" in recs[0]["blocked_reason"]


def test_daily_token_exhaustion_stops_the_provider(ds):
    body = {"error": {"message": "Rate limit reached for model in organization on tokens per day (TPD): Limit 200000"}}
    with pytest.raises(runner.ProviderExhausted):
        runner.run_matrix(ds, _one_task(ds), ["langgraph"], exec_type="live", status=FAKE, sleep=lambda s: None, transport_override=_always(429, body))


def test_daily_request_quota_stops_the_provider_without_backoff(ds):
    body = {"error": {"message": "Rate limit reached for model on requests per day (RPD): Limit 100, Used 100, Requested 1."}}
    slept = []
    with pytest.raises(runner.ProviderExhausted):
        runner.run_matrix(ds, _one_task(ds), ["pydantic_ai"], exec_type="live", status=FAKE, sleep=slept.append, transport_override=_always(429, body))
    assert slept == []


def test_blocked_streak_stops_the_matrix(ds):
    recs = runner.run_matrix(ds, ds["tasks"][:6], ["langgraph"], exec_type="live", status=FAKE, sleep=lambda s: None,
                             transport_override=_always(401, {"error": {"message": "bad key"}}))
    assert len(recs) == 3        # three blocked trials in a row: stop instead of burning requests


def _provider_transport(usage):
    n = {"i": 0}
    steps = [("call", [("multiply", {"a": 25, "b": 17})]), ("text", "25 * 17 = 425.")]

    def handler(req):
        body = wire._completion(steps[min(n["i"], 1)], n["i"] + 1)
        n["i"] += 1
        if usage is None:
            body.pop("usage")
        else:
            body["usage"] = usage
        return httpx.Response(200, json=body)
    return httpx.MockTransport(handler)


@pytest.mark.parametrize("fw", FW)
def test_tokens_cost_latency_and_pacing_from_provider_usage(ds, fw):
    slept = []
    usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
    r = runner.run_matrix(ds, _one_task(ds), [fw], exec_type="live", status=FAKE, sleep=slept.append, transport_override=_provider_transport(usage))[0]
    assert r["status"] == "ok" and r["scores"]["task_success"]
    assert r["metrics"]["tokens"] == {"input": 200, "output": 40, "total": 240}
    assert r["metrics"]["cost_usd"] == pytest.approx(200 * 0.15 / 1e6 + 40 * 0.60 / 1e6)
    assert len(r["metrics"]["model_request_ms"]) == 2 and r["metrics"]["tool_ms"] and r["exec_type"] == "live"
    assert slept and slept[0] > 0                                        # paced to the provider's request interval


def test_missing_usage_is_unavailable_not_zero(ds):
    r = runner.run_matrix(ds, _one_task(ds), ["langgraph"], exec_type="live", status=FAKE, sleep=lambda s: None, transport_override=_provider_transport(None))[0]
    assert r["status"] == "ok" and r["metrics"]["tokens"] is None and r["metrics"]["cost_usd"] is None


def test_unpriced_provider_gives_tokens_but_no_cost(ds):
    st = {**FAKE, "pricing": {"input_per_mtok": None, "output_per_mtok": None}}
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    r = runner.run_matrix(ds, _one_task(ds), ["pydantic_ai"], exec_type="live", status=st, sleep=lambda s: None, transport_override=_provider_transport(usage))[0]
    assert r["metrics"]["tokens"]["total"] == 30 and r["metrics"]["cost_usd"] is None


def test_provider_env_restored_after_trial(ds):
    before = {k: os.environ.get(k) for k in ("MODEL_PROVIDER", "MODEL_NAME", "API_KEY", "BASE_URL")}
    runner.run_matrix(ds, _one_task(ds), ["langgraph"], exec_type="live", status=FAKE, sleep=lambda s: None, transport_override=_provider_transport(None))
    assert {k: os.environ.get(k) for k in before} == before


# ------------------------------------------------------------------ CLI and export
def _cli(*args, env=None, cwd=ROOT):
    e = {**os.environ, "PYTHONUTF8": "1", **(env or {})}
    return subprocess.run([sys.executable, os.path.join(ROOT, "phase-08", "eval.py"), *args], capture_output=True, text=True, cwd=cwd, env=e, timeout=300)


def test_cli_scripted_export_and_regression(tmp_path):
    out = tmp_path / "r"
    r = _cli("scripted", "--out", str(out), "--name", "base")
    assert r.returncode == 0, r.stderr
    for f in ("base.jsonl", "base.summary.json", "base.summary.csv"):
        assert (out / f).exists()
    summary = json.loads((out / "base.summary.json").read_text())
    assert summary["fingerprint"] and summary["summary"] and summary["by_category"]
    assert _cli("scripted", "--out", str(out), "--name", "cand").returncode == 0
    same = _cli("compare", str(out / "base.jsonl"), str(out / "cand.jsonl"))
    assert same.returncode == 0 and '"identical": true' in same.stdout
    trials = report.read_jsonl(out / "cand.jsonl")
    victim = next(t for t in trials if t["task_id"] == "T01" and t["policy"] == "reference" and t["framework"] == "langgraph")
    victim["scores"]["task_success"] = False
    report.write_jsonl(out / "cand.jsonl", trials)
    bad = _cli("compare", str(out / "base.jsonl"), str(out / "cand.jsonl"))
    assert bad.returncode == 1 and "regression" in bad.stdout


def test_cli_rescore_marks_records_and_reproduces_scores(tmp_path):
    assert _cli("scripted", "--out", str(tmp_path), "--name", "s").returncode == 0
    r = _cli("rescore", str(tmp_path / "s.jsonl"), str(tmp_path / "s2.jsonl"))
    assert r.returncode == 0 and "changed on 0" in r.stdout
    t = report.read_jsonl(tmp_path / "s2.jsonl")
    assert all("rescored" in x for x in t) and report.fingerprint(t) == report.fingerprint(report.read_jsonl(tmp_path / "s.jsonl"))


def test_cli_live_requires_double_opt_in():
    r = _cli("live", "--provider", "groq", env={"LAB_EVAL_LIVE": ""})
    assert r.returncode != 0 and "explicit opt-in" in (r.stdout + r.stderr)
    r = _cli("live", "--provider", "groq", "--yes-live", env={"LAB_EVAL_LIVE": ""})
    assert r.returncode != 0 and "explicit opt-in" in (r.stdout + r.stderr)


def test_cli_providers_and_validate_work_offline():
    env = {"LAB_NO_ENV_FILES": "1", **{k: "" for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY", "OPENROUTER_API_KEY", "API_KEY", "MODEL_PROVIDER")}}
    r = _cli("providers", env=env)
    assert r.returncode == 0 and "NOT CONFIGURED" in r.stdout
    assert not any(line.split()[1:2] == ["CONFIGURED"] for line in r.stdout.splitlines())
    assert _cli("validate").returncode == 0


# ------------------------------------------------------------------ Inspect AI bridge (isolated environment)
INSPECT_PY = os.path.join(ROOT, ".sim", "venv-inspect", "Scripts", "python.exe")
INSPECT_EXE = os.path.join(ROOT, ".sim", "venv-inspect", "Scripts", "inspect.exe")


@pytest.mark.skipif(not os.path.exists(INSPECT_EXE), reason="isolated Inspect AI environment (.sim/venv-inspect) not installed")
def test_inspect_ai_bridge_matches_native_runner(ds, scripted, tmp_path):
    logdir = tmp_path / "inspect"
    env = {**os.environ, "LAB_PY": sys.executable, "PYTHONUTF8": "1"}
    r = subprocess.run([INSPECT_EXE, "eval", os.path.join(ROOT, "phase-08", "inspect_task", "lab_task.py"), "-T", "framework=pydantic_ai",
                        "--model", "mockllm/model", "--log-dir", str(logdir)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env, timeout=600)
    assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]
    log = next(logdir.glob("*.eval"))
    s = json.loads(subprocess.run([INSPECT_PY, os.path.join(ROOT, "phase-08", "inspect_task", "read_log.py"), str(log)], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert s["status"] == "success" and s["model"] == "mockllm/model" and s["dataset_sha256"] == ds["sha256"]
    native = {f"{t['task_id']}:{t['policy']}": 1.0 if t["scores"]["task_success"] else 0.0 for t in _by(scripted, framework="pydantic_ai")}
    got = {x["id"]: x["value"] for x in s["samples"]}
    assert got == native                                              # Inspect-hosted run == native run, sample for sample
    assert all(x["agrees_with_worker"] for x in s["samples"])
    assert s["accuracy"] == pytest.approx(sum(native.values()) / len(native))


# ------------------------------------------------------------------ live (opt-in)
@pytest.mark.live
def test_live_smoke_one_task_both_frameworks(ds):
    from lab_common.envfile import load_env
    load_env()
    st = providers.resolve("groq")
    if st["status"] != "CONFIGURED":
        pytest.skip(f"groq {st['status']}: {st['reason']}")
    recs = runner.run_matrix(ds, _one_task(ds), FW, exec_type="live", status=st, trials=1)
    assert len(recs) == 2 and all(r["exec_type"] == "live" and r["model_id"] == st["model_id"] for r in recs)
    assert all(r["status"] in ("ok", "blocked") for r in recs)
    assert any(r["metrics"]["tokens"] for r in recs if r["status"] == "ok")
