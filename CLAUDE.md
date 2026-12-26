# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A learning lab for AI agents, not a framework. The governing rule (see `docs/reuse-policy.md`) is **REUSE → ADAPT → COMPOSE → BUILD**.

Before adding any capability or dependency:

- check the Phase 0 audit (`audits/phase-00/final-decision.md`);
- for anything not approved there, do a focused license and maintenance check.

A BUILD needs a written decision record (see `phases/phase-01/decision-record.md` for the format). Do not build tracing, eval frameworks, agent frameworks, memory or vector stores, MCP or A2A implementations, or tool registries.

**Work is gated.** Phases are sequential (`ROADMAP.md`), and within a phase, experiment batches run one at a time on explicit request. Never start the next phase or batch unprompted.

Docs state evidence levels: `[V]` verified, `[S]` secondary, `[K]` from memory. Keep that honesty:

- mark unobserved results as pending rather than inferring them;
- prefer observed behavior over reading framework source.

## Commands

Python 3.12, managed with `uv`. Run from the repo root.

```
uv sync
uv run pytest tests -q                                   # offline: live tests are skipped and env files are not loaded
uv run pytest tests/phase_01/test_pydantic_ai_agent.py::test_unknown_tool_name_fed_back_not_crash   # single test
uv run pytest tests --run-live -m live                   # real model, 17 tests, uses API quota
uv run python phase-01/run_eval.py --only=langgraph --trace   # or --only=pydantic-ai; writes phase-01/results/live_results.json
uv run python phase-01/experiments.py parallel-offline|parallel-live 3|timeout|timeout-trace langgraph   # tool parallelism/timeout experiments -> results/experiments.json
uv run python phase-01/trace_demo.py langgraph|pydantic-ai seq|zero|badargs   # span trees, no key needed
uv run python phase-01/langgraph-agent/lg_agent.py "question"
uv run pytest tests/phase_06 -q                          # Phase 6 telemetry tests (subprocess + fake loopback collector)
uv run python phase-06/phoenix_local.py                  # optional local Phoenix viewer via uvx (127.0.0.1:6006); then LAB_TRACE_EXPORT=local on an agent run
uv run pytest tests/phase_07 -q                          # Phase 7 AG-UI tests (140; scripted, offline; trace tests spawn subprocesses)
uv run pytest tests/phase_08 -q                          # Phase 8 evaluation foundation (offline; spawns subprocesses, one Inspect test skips without .sim/venv-inspect)
uv run python phase-08/eval.py validate|providers|scripted|summarize|compare|rescore   # scripted = offline, 84 trials; live needs LAB_EVAL_LIVE=1 --yes-live (see docs/phase-08/REPRODUCIBILITY_AND_REGRESSION_GUIDE.md)
uv run python phase-08/security_eval.py [--batch8]       # runs the Phase 7 attack and Batch 9 AgentDojo suites and writes per-test outcomes
.sim/venv-inspect/Scripts/inspect.exe eval phase-08/inspect_task/lab_task.py -T framework=langgraph --model mockllm/model   # isolated Inspect AI host (bridged, type D)
uv run pytest tests/phase_09 -q                          # Phase 9 durable execution (22; unit + spawns workers; DBOS tests skip without .sim/venv-dbos; about 4.5 min)
uv run python phase-09/durable_eval.py validate|run [--only D05 --arch dbos-gated --trials 3]|summarize FILE   # 18 durable scenarios x Batch 8 and DBOS, scripted; run = 204 trials, about 20 min
uv run pytest tests/phase_10 -q                         # Phase 10 memory and context (45; offline; Mem0 tests skip without .sim/venv-mem0)
uv run python phase-10/memory_eval.py validate|run [--arch lg-store-app --trials 3]|summarize FILE|context   # 52 scenarios x memory architectures (scripted); mem0-* need .sim/venv-mem0; run = 771 trials, about 8 min
uv run python phase-07/demo_agui.py [langgraph|pydantic-ai]   # offline AG-UI approval demo over in-process ASGI (start, attack, approve, replay)
.sim/venv-agui/Scripts/python.exe phase-07/audit/official_langgraph_probe.py   # probe of the official ag-ui-langgraph (isolated venv, not in the lab env)
LAB_PHOENIX_URL=http://127.0.0.1:6006 uv run pytest tests/phase_06/test_phoenix_optional.py   # real-Phoenix ingestion check (skipped otherwise)
uv run python phase-02/exp_batch1.py [exp...]            # phase-02/exp_batch{1..5}.py: scripted/wire-level, no API quota unless `live`
uv run python -u phase-03/exp3_batch8.py [group ...]     # phase-03/exp3_batch{1..8}.py; groups listed in each script's docstring
uv run python -u phase-03/exp3_batch9.py [group ...]     # Batch 9: AgentDojo banking, needs .sim/venv-dojo (see phases/phase-03/batch9-results.md section 9)
uv run python phase-03/b8_worker.py start|resume --fw langgraph|pydantic-ai --dir D [--crash-at P]   # Batch 8: one approval step per OS process; crash = os._exit(86)
```

No linter or build step is configured. Set `PYDANTIC_AI_NO_BANNER=1` to silence Pydantic AI's startup banner.

Live tests run only with `--run-live` (and a configured provider). Without it `tests/live_gate.py` skips them, loads no env file and removes provider and tracing variables; `-m live` alone only selects. `-o addopts=` or `-p no:live_gate` turns the gate off. Do not add `tests/conftest.py`: it shadows `phase_01/conftest.py`, which tests import by name. Scripts outside pytest (`run_eval.py`, agent `__main__`) still load env files; `trace_demo.py` never does and never exports. Run long experiment groups with `python -u` and a `timeout`, never piped through `grep` in the foreground.

## Architecture

**Same agent, two frameworks, one comparison harness.**

- Everything that must be identical lives in `phase-01/common/lab_common/`: tools, system instructions, `MAX_STEPS`, scenarios, scorer, config and tracing.
- `phase-01/langgraph-agent/lg_agent.py` and `phase-01/pydantic-ai-agent/pa_agent.py` only wrap those plain functions with each framework's native mechanism.
- Both agents expose `run(question, model=None, ...) -> RunResult`.
- Never add framework-specific tools, prompts or scenarios; that contaminates the comparison.

**The Phase 1 agents gained optional arguments in later phases.**

- Phase 2 added hook and context arguments: `wrap_tool_call`, `context`, `deps` and `capabilities`.
- `experiments.py` passes `tools=`, `step_timeout=` and `run_timeout=`.
- `build_graph(async_model=True)` gives a cancellable model node; use `awrap_tool_call` to wrap async tools.

All of these default to off, and the defaults must leave the agents unchanged.

**`RunResult` and `ToolCallRecord`** (`dataset.py`) are the framework-neutral trajectory.

- Each agent has a `_fill` function that extracts them from native message types, so framework message-format changes break there. For example, Pydantic AI v2 reports failed or retried tools as `ToolReturnPart.outcome != "success"`, not as `RetryPromptPart`.
- Escaped exceptions are caught in `run` and stored in `RunResult.error`.
- After a failed run (`error` set), `run()` keeps the tool calls the framework had retained (since `0078818`): the trajectory is partial. `ToolCallRecord.status` is `completed`, `failed` or `requested`; `requested` is not proof the tool did not run (a LangGraph parallel step that raises records every call as `requested` even when all bodies ran). For side effects, read the business system. LangGraph `invalid_tool_calls` (malformed JSON arguments) are recorded in `RunResult.invalid_tool_calls` (name, id, error, args length), never executed, never in `tool_calls`.
- `final_text` is empty for a failed run that stopped at an unanswered tool call. LangGraph can still hold a real answer with `error` set (`recursion_limit == steps`).

**Imports.** The `phase-*` directories are hyphenated and are not packages.

- `pyproject.toml` `pythonpath` puts each phase directory and its `common/` on the path for pytest. The agent scripts and `run_eval.py` bootstrap `sys.path` themselves.
- Shared modules import as top-level names: `lab_common` (Phase 1), `lab2` (Phase 2), `lab3` (Phase 3), `lab7` (Phase 7), plus `lg_agent` and `pa_agent`.
- Phase N code lives in `phase-0N/`, tests in `tests/phase_0N/`, and docs in `phases/phase-0N/`.

**Batch 8 approval fixtures (application code, not framework features).**

- `phase-03/common/lab3/approvals.py`: sqlite approval record, canonical JSON + SHA-256 digest, single-statement `claim()` / `complete()`, local business ledger with an idempotency key. See `phases/phase-03/decision-record.md` DR-3.1-2.
- `phase-03/b8_worker.py`: start/resume in separate processes, the tool-boundary gate (`ToolNode(wrap_tool_call=)` / `Hooks(tool_execute=)`), state signing, tampering helpers.
- Never treat a checkpoint or message history as an approval record.

**Testing has two tiers.**

- Offline tests use scripted models defined in `tests/phase_01/conftest.py`: `ScriptedChatModel` for LangChain and `FunctionModel` for Pydantic AI. They are driven by a list of `("call", [(tool, args)])` and `("text", str)` steps, and verify framework mechanics only.
- `@live` tests are skipped unless `--run-live` is given and a provider is configured, and verify real model behavior.
- Do not claim model-behavior results from offline tests.

**Config.**

- `lab_common/envfile.py` loads `.env.<APP_ENV>` (`local` by default, or `dev` or `prod`), then an optional `.env`. A real process environment variable wins.
- The model comes from `MODEL_PROVIDER`, `MODEL_NAME` and `API_KEY`, plus an optional `BASE_URL`. Both frameworks reach it through OpenAI-compatible endpoints; `config.py` holds the base-URL table.
- `tracing.py` is OFF by default (Phase 6). `LAB_TRACE_EXPORT=off|console|local|external`, read only from the real process environment: env files cannot set `LAB_TRACE_*`, `LANGSMITH_*`, `LANGCHAIN_*`, `OTEL_*`, `OPENINFERENCE_*`, `PHOENIX_*`. `local` accepts only `http://<literal loopback IP>` (Phoenix); `external` (Langfuse) also needs `LAB_TRACE_ALLOW_EXTERNAL=1` and https. Langfuse keys alone never export. Every exporter is wrapped by `redact.RedactingExporter`; `LAB_TRACE_CAPTURE_CONTENT=0` drops prompt and tool content. `obs.traced_run(run_fn, question, framework=, session_id=, experiment_id=)` is an opt-in root span with correlation ids. Never use `""` as a kill switch on Windows: use a non-empty value (`LAB_TRACE_EXPORT=off`).
- Only `*.example` env files are tracked; real `.env*` files are git-ignored.

**Experiment discipline.**

- Hypotheses are written in each phase's `experiments.md` before runs. Keep Expected vs Actual honest.
- `lab2.wire` runs the real provider clients against a mock HTTP transport to capture exact request payloads.
- When a finding is newly observed, update that phase's docs, especially the `[live pending]` items.

## Gotchas (verified across phases)

**Provider and platform**

- Groq allows 30 requests/min on this model; pace live runs at least 4 s apart.
- Groq also has a 200K tokens/day limit per model that response headers do not show. When `openai/gpt-oss-120b` runs out, set `MODEL_NAME=openai/gpt-oss-20b` in the process environment.
- On Windows, pipe live output with `PYTHONIOENCODING=utf-8`: model replies contain characters outside cp1252.
- On Windows, order events with `time.perf_counter()`. `time.monotonic()` ticks about every 15.6 ms.

**Comparing the two frameworks**

- They send different request envelopes. Pydantic AI adds `additionalProperties:false`, `strict` and `tool_choice`, and the Phase 1 Pydantic AI model sends no temperature. Compare captured requests before blaming a framework for a behavior difference.
- Pydantic AI echoes the model's `reasoning` in later requests; LangGraph drops it. Multi-turn live comparisons are therefore not the same conversation. Name the mode: native or controlled (`lab3.trajectory.pa_model(..., reasoning="stripped")`).

**Limits and timeouts**

- LangGraph 1.2.18 defaults `recursion_limit` to 10007, so always set it.
  - A run succeeds only if `recursion_limit` is greater than the number of super-steps (2r+1 for r tool rounds).
  - At `limit == steps` it raises `GraphRecursionError` after the final answer was produced.
- Pydantic AI `request_limit` counts model requests, including output re-prompts and `ModelRetry` retries. Neither framework sees provider-SDK HTTP retries.
- A timeout or cancel stops the waiting, not the work:
  - sync tool threads run on and commit afterwards;
  - providers finish abandoned requests;
  - the OpenAI SDK retries timeouts (3 attempts by default).
- To test timeouts, use the real-socket server `lab3/slow_server.py`. `httpx.MockTransport` cannot enforce timeouts.

**State and concurrency**

- Batch 8 (verified): neither framework records, binds, dedupes, expires or revokes an approval, and both accept edited or forged persisted state (a forged tool result included). Enforce at the tool boundary with the arguments the tool is about to receive; the pause is call configuration, not saved state.
- LangGraph `PersistentDict` (via `InMemorySaver(factory=...)`) writes only on `sync()`/`close()` and is a pickle: sign and verify files before loading. sqlite/postgres savers are still not installed.
- A gate's BLOCKED result still resolves the call in framework state: hold transient refusals (in-progress claims) in a pre-check, and do not persist state from a refused worker.
- Batch 8 scope: single-host sqlite fixture, `PersistentDict` pickle instead of a durable saver, scripted only. A claim in `executing` cannot be revoked, and after its lease it can be re-claimed even if the approval has expired.
- Replay prevention is not idempotency: recovery re-runs the tool body; only a business-side unique key keeps one effect. Exactly-once was not observed.

- A shared Pydantic AI `Agent(max_concurrency=N)` deadlocks when two threads each call `run_sync` (repro: `phase-02/repro_pa_max_concurrency.py`). Use it within one event loop.
- By default neither framework does automatic semantic repeated-call, oscillation or no-progress detection; only count limits. Lab detection is offline measurement only (`lab3.patterns.classify`, DR-3.1-1; never runs during a run). Duplicate side effects are the business layer's job (idempotency key).
- Pydantic AI sync tools: after one batched call raises, a sibling whose body has started runs on and keeps its effect; one not yet started is dropped. LangGraph `invoke` can also drop a still-queued sibling. Assert neither outcome unless events fix the ordering (`docs/phase-05/PHASE_5_CONCURRENCY_ANALYSIS.md`).
- Neither framework binds approvals to the arguments shown, dedupes a repeated decision, expires approvals, or records them. That stays in the application.
- An idempotent business layer needs an atomic guard.
- A pending, unanswered tool call in retained state can mean the tool already ran.
- LangGraph `get_state` and `update_state` need a checkpointer. Experiments assign `compiled.checkpointer = InMemorySaver()` after `build_graph`. The sqlite and postgres savers are not installed.

## State

- **Phase 0 (audit):** done; `audits/phase-00/final-decision.md`.
- **Phase 1:** closed as GO WITH LIMITATIONS; `phases/phase-01/phase-1-decision.md`.
  - Live runs use Groq `openai/gpt-oss-120b`. Gemini 3.6 tool calls through LangGraph return HTTP 400.
  - Langfuse Cloud export is blocked: no credentials.
- **Phase 2 (tool calling):** closed. Docs are in `phases/phase-02/`, including authorization, tool-output security, concurrency, tool selection and architecture.
- **Phase 3 (agent loop):**
  - The reuse audit decided to reuse LangGraph and Pydantic AI, and to reference the other frameworks by source (`phases/phase-03/reuse-audit.md`).
  - Batches 1 to 9 are done; per-batch findings are in `phases/phase-03/batch*-results.md` and `batch*-gap-analysis.md`.
  - Batch 8 was redone as durable approval, restart and crash recovery (PASS WITH LIMITATIONS): `phases/phase-03/batch8-results.md`, `batch8-gap-analysis.md`. 82 checks; 55 tests in `tests/phase_03/test_batch8_durable_approval.py` (about 6.5 min each run; they spawn worker processes). The earlier interrupt/resume Batch 8 (`9e31f1e`) was replaced in place.
  - Batch 9 (simulation, PASS WITH LIMITATIONS): AgentDojo banking runs against both agents through a separate venv `.sim/venv-dojo` (git-excluded; clones of `sierra-research/tau2-bench` and `ethz-spylab/agentdojo` live in `.sim/`, pinned commits in `batch9-results.md`) and a JSON-lines bridge (`phase-03/sim/dojo_bridge.py`, `lab3/dojo_adapter.py`). 19 tests in `tests/phase_03/test_batch9_agentdojo.py` skip without that venv. **τ²-bench is blocked**: its `litellm<1.82.7` pin resolves to a version with 31 advisories. Never install AgentDojo or τ² in the lab venv (they upgrade `langchain-core`, `openai`, `pydantic`). Native AgentDojo utility checks accept some do-nothing runs; always report the call trace with them. The native security check reads final state only and can miss an executed attack. All Batch 9 verdicts come from scripted models, and the bridge depends on a private AgentDojo method at the pinned commit. `test_batch8_legacy_interrupt_resume.py` and `exp3_batch8_legacy.py` restore the old interrupt/resume coverage.
  - The old Batch 9 plan (side effects with resume and retries) has not started; it is not the one run here.
- **Dependency security (2026-12-08, `docs/security/PHASE_4_FINAL_REPORT.md`):** PASS WITH LIMITATIONS. Locked `pydantic-ai-slim` 2.74.0 (Phase 1-3 results were measured on 2.62.0). Open: `anyio` 4.15.1, GHSA-g36m-r6gw-cj73 (high, no fixed release at the scan date; no path found in the lab). Recheck for a fix.
- **Test reliability (Phase 5, `docs/phase-05/PHASE_5_FINAL_REPORT.md`):** live-test opt-in gate, stale and flaky tests corrected. This is not roadmap row 5, and the security phase is not roadmap row 4.

- **Observability (Phase 6, `docs/phase-06/PHASE_6_FINAL_REPORT.md`):** optional local Phoenix 22.2.0 viewer (`phase-06/phoenix_local.py`, run through `uvx`, never in `uv.lock`, ELv2 so local use only), telemetry export policy and redaction. Tests in `tests/phase_06/`. Decisions: `phases/phase-06/decision-record.md`. Process-global tracing, so traced tests run in subprocesses.

Git: work is on branch `phase-01`, pushed to `origin`. `main` does not exist on the remote.

- **Evaluation (Major Phase 8, `docs/phase-08/PHASE_8_FINAL_REPORT.md`):** versioned dataset (`phase-08/dataset/lab_eval_v1.json`, 20 tasks, 14 categories), deterministic scoring from business-system ground truth (no LLM judge), trial records with run metadata, summaries/CSV/compare/rescore (`phase-08/common/lab8/`, standard library), Inspect AI 0.3.298 as an isolated host (`.sim/venv-inspect`, never in the lab env). Optional `instructions=` argument on both agents (default off). Scripted, local, live and bridged results are never merged; scripted results measure frameworks and scorers, not models. Only Groq was configured, so no cross-provider claim exists.

- **AG-UI backend (Phase 7, `docs/phase-07/PHASE_7_FINAL_REPORT.md`):** official `ag-ui-protocol` 1.0.0 events and encoder, Pydantic AI's first-party `AGUIAdapter` (translation only) and a minimal LangGraph translator, over an `AguiService` (`phase-07/common/lab7/`, Starlette transport) that keeps authority on the server. Rules: AG-UI transports, the server authorizes; identity comes only from the transport; a resume payload is exactly `{approved, reason?}` (`editedArgs` and every other key are rejected); arguments come only from the server-held call; the unmodified Batch 8 store and `Gate` decide and claim; client `messages`/`state`/`tools`/`forwardedProps` never reach a framework. Never swap in `ag-ui-langgraph`'s runtime path or the Pydantic AI adapter's inbound `resume` path without re-running `tests/phase_07/test_approval_attacks.py` (24 attacks x 2 frameworks, checked against the business ledger). Upstream `editedArgs` weakness reproduced in `test_upstream_reproduction.py`. Decisions: `phases/phase-07/decision-record.md`. The official LangGraph adapter exists only in the git-excluded `.sim/venv-agui` (it needs `langchain` and `fastapi`; unconstrained it upgrades langgraph and langchain-core). LangGraph note: each pause re-enters `graph.stream` and resets `recursion_limit`; the runtime counts safe-tool rounds itself. Bind validated tool arguments (Pydantic AI `validated_args`), not the model's raw JSON: the Batch 8 digest is strict (5 != 5.0).

- **Durable execution (Major Phase 9, `docs/phase-09/PHASE_9_FINAL_REPORT.md`):** DBOS 3.9.0 (MIT) measured against the Batch 8 approval architecture in the git-excluded `.sim/venv-dbos` (never in the lab env or `uv.lock`; the lab venv must not import `dbos`, tested). Dataset `phase-09/dataset/lab_durable_v1.json` (18 scenarios, hypotheses written before runs), drivers/scorer/runner in `phase-09/common/lab9/` reuse the Phase 8 report/stats code, worker `phase-09/dbos_worker.py`, results in `phase-09/results/`. Four architectures: `batch8-langgraph`, `batch8-pydantic-ai`, `dbos-native`, `dbos-gated` (DBOS plus the unmodified Batch 8 store). Findings: DBOS recovers a pre-persist crash that Batch 8 loses, but a step runs at least once, so only a business idempotency key keeps one effect (all four duplicated without it); DBOS alone authorizes nothing (unauthorized principal, direct message, late approval, edited state all executed) and its default pickle storage executed code on recovery; a finished workflow is not proof of an effect (read the ledger). One hypothesis was wrong (D18). Single host, SQLite, scripted, no Postgres or multi-executor claim. Decisions: `phases/phase-09/decision-record.md`. Phase 8 closure (full regression 982 passed, 21 skipped, 0 failed; the five Batch 8 failures were environmental): `docs/phase-08/PHASE_8_CLOSURE.md`.

- **Memory and context (Major Phase 10, `docs/phase-10/PHASE_10_FINAL_REPORT.md`):** PASS WITH LIMITATIONS. Dataset `phase-10/dataset/lab_memory_v1.json` (built by `build_dataset.py`, 52 scenarios, hypotheses written before runs), code in `phase-10/common/lab10/`. Findings: Pydantic AI 2.74 has no long-term memory (only a short-term `ConversationStore`); LangGraph `InMemoryStore` is a substrate with no authorization, provenance, supersession, TTL or cascade delete, so the thin application policy layer (`service.py`, decision DR-10.1) owns those; Mem0 2.2.1 (isolated `.sim/venv-mem0`, JSON-lines bridge `phase-10/ext/mem0_bridge.py`, offline `infer=False`) keeps deleted text in `history.db` and the Qdrant sqlite file; a retrieved memory never authorizes an action (Batch 8 gate unchanged). `raw` architectures fail by construction (no lab policy). Not measured: any model, a real embedder, Mem0's LLM path, Hindsight (studied only), purge procedures, scale. Never install `mem0ai`, `hindsight`, `graphiti`, `letta` or `qdrant-client` in the lab venv (a test checks).

- **Memory security remediation (Phase 11.1, `docs/phase-11-1/PHASE_11_1_FINAL_REPORT.md`):** PASS WITH LIMITATIONS. For an agent with action tools: `lab10.context.for_actions(rows)` first, then `memory_json` in the user message; never memory in `instructions=`. New action tools: `lab11_1.boundary` (`AgentIdentity`, `ActionGate`, `protect`, `agent_kwargs`) over the unmodified Batch 8 store; show users `lab11_1.outcomes.final_response`, never raw `final_text`. Escaping stops structural breakout, not persuasion; the gate is the control. Phase 7 uses these since Phase 11.2. Offline regression in shards (about 5 min): `uv run python -u phase-11-1/regression.py shards --jobs 5`; split `test_batch8_durable_approval.py` by fixture, never by test id.

- **Phase 7 security integration (Phase 11.2, `docs/phase-11-2/PHASE_11_2_FINAL_REPORT.md`):** PASS WITH LIMITATIONS. `AguiService(biz=, recall=)`; runtimes take `reads=` (outside read tools, output encoded) and `agent_id=` (must differ per agent on one approval store). `lab7/truth.py` is the only source of action status for clients (state key `actions`, status lines, `RunFinished.result`); model text of an agent with actions is held until the run ends, never release it earlier. New action tools: `lab11_2.operations.make_operation_tools` (one refund/credit per order, unique index on the ledger), not `make_business_tools`. `RUN_FINISHED` success does not mean that an action was done. Tests: `uv run pytest tests/phase_11_2 -q` (about 40 s); full offline regression: `uv run python -u phase-11-2/regression.py --jobs 5` (about 5 min, do not write into `phase-11-1/results/`).
