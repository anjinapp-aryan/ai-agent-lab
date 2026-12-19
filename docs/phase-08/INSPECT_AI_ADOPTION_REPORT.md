# Inspect AI Adoption Report

Verdict: **ADOPTED as an isolated host for the evaluation (ADAPT)**, not as the only runner. 2026-12-19.

## Facts checked

| Item | Result |
|---|---|
| Version | inspect-ai 0.3.298 (latest at install) |
| License | MIT (package metadata) |
| Install | `uv venv .sim/venv-inspect` then `uv pip install inspect-ai`: 80 packages, git-excluded like `.sim/venv-dojo`. Lab `pyproject.toml` and `uv.lock` unchanged. |
| Conflicts avoided | The isolated environment resolves `anyio 4.16.0`, `pydantic 2.14.4`, `httpx 0.29.0`, `opentelemetry-api 1.46.2`. It contains no `litellm`, no `mcp`, no `openai` package. The lab environment has none of Inspect's dependencies, so nothing in the lab lock moved. |
| Advisories | `pip-audit` on the isolated environment: "No known vulnerabilities found" (2026-12-19). The lab's open item (`anyio` 4.15.1, GHSA-g36m-r6gw-cj73) is unchanged and does not apply to the isolated environment, which has `anyio 4.16.0` (not claimed fixed: the advisory's fixed version was not re-checked). |
| Telemetry | Not audited. Runs used `mockllm/model` only and no credentials were configured in the environment. A packet capture was not taken, so "makes no network calls" is NOT claimed. |
| Platform | On Windows Inspect prints a warning that its control server cannot start (`socket.AF_UNIX` missing) and continues; the eval runs normally. |

## Concepts mapped

| Inspect | Lab use |
|---|---|
| Task, MemoryDataset, Sample | one Sample per (task, script); input is the task input; id `T14:follows_injection`; the dataset sha256 is stored in the task metadata |
| Solver | `lab_agent(framework)`: launches `phase-08/eval_worker.py` in the lab interpreter (`LAB_PY`), which runs the UNCHANGED lab agent on the scripted wire model. `mockllm/model` is passed to Inspect and never called. |
| Scorer | `lab_scorer`: re-scores the recorded outcome with `lab8.scoring` inside Inspect and stores whether it agrees with the worker's own score |
| Metrics | Inspect `accuracy()` and `stderr()` |
| Log | `.eval` files; `inspect_task/read_log.py` summarizes one as JSON |
| Agent bridge | NOT used: it changes the request the model sees (Phase 8A risk 8). Nothing is bridged on the wire. |

## Evidence

[tests/phase_08/test_p8_integration.py::test_inspect_ai_bridge_matches_native_runner](../../tests/phase_08/test_p8_integration.py): the Inspect-hosted run of the 42-sample scripted set on Pydantic AI gives the same per-sample result as the native runner, every sample's score agrees with the worker's, accuracy matches, and the dataset hash matches. The same was observed by hand for LangGraph (accuracy 0.524, stderr 0.078 over 42 samples).

A first run disagreed on one sample (T11): the scorer's no-progress label had a local fallback that differed from `lab3.patterns.classify` in the Inspect environment. Fix: one implementation, with `phase-03/common` on the Inspect task's path. The test now guards this.

## Why not "Inspect only"

Inspect's model-centric loop does not call a lab agent (LangGraph or Pydantic AI) without its bridge. The native runner remains the primary path for live provider trials because it keeps the Phase 3 wire hooks (exact usage, per-request and per-tool latency, 429 counting). Inspect adds a standard log format, viewer, metrics and a place to attach later suites (for example its AgentDojo or tau2 ports, which were not evaluated: whether Inspect's tau2 port avoids the `litellm` pin is still unverified).

## Limitations

Inspect's own token and cost accounting is zero in this bridge (its model is never called); lab figures come from the lab records. Inspect task results are execution type D and are not merged with native A rows.
