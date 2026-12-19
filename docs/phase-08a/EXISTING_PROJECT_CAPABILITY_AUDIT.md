# Existing Project Capability Audit

Phase 8A, date 2026-12-19. Part of the Phase 8A set: [executive summary](PHASE_8A_EXECUTIVE_SUMMARY.md), [reuse audit](OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md), [Hermes/TrueForge comparison](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md), [six pillars](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md), [roadmap](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md), [final report](PHASE_8A_FINAL_REPORT.md).

Evidence tags: **[V]** observed this phase in source files or file counts; **[D]** taken from the lab's own phase reports (not re-run in Phase 8A; the test suite was not executed, because this phase may not touch the working tree beyond `docs/phase-08a/`); **[K]** from memory.

## 1. Method and size

Read: `CLAUDE.md`, `README.md`, `ROADMAP.md`, `pyproject.toml`, `docs/reuse-policy.md`, `docs/architecture-principles.md`, `audits/phase-00/*`, `docs/research/*`, the Phase 6 and 7 final reports, and the shared source modules under `phase-01/common`, `phase-02/common`, `phase-03/common`, `phase-07/common`, `custom/agent`. Line counts by directory **[V]** (Python, excluding `__pycache__`):

| Area | Python lines | Files |
|---|---:|---:|
| `phase-01` (agents, harness, tracing) | 1,162 | 15 |
| `phase-02` (tool experiments, `lab2`) | 3,164 | 13 |
| `phase-03` (loop experiments, approvals, AgentDojo bridge) | 5,630 | 18 |
| `phase-06` (Phoenix launcher) | 54 | 1 |
| `phase-07` (AG-UI service) | 968 | 8 |
| `custom/agent` (sample agents) | 300 | 6 |
| `tests` | 5,828 | 38 |

504 `def test_*` functions across 38 test files **[V]**; the Phase 7 report states 918 passed / 20 skipped offline with parametrization **[D]**. Most of the code volume is experiment scripts (`exp*_batch*.py`) and fixtures, not reusable library code. The reusable core is small: `lab_common` (about 800 lines), `lab3/approvals.py` (235), `lab7/service.py` (379) and `lab7/runtimes.py` (225).

## 2. Classification scale

A IMPLEMENTED (source exists) · B VALIDATED (tests or experiments establish behavior) · C PARTIAL (important limits remain) · D RESEARCHED ONLY (documents or probes, no integration) · E MISSING.
A capability can carry two letters, e.g. A+B for implemented and validated.

## 3. Capability inventory

| # | Capability | Class | Where | Evidence and limits |
|--:|---|---|---|---|
| 1 | Same agent in two frameworks, one comparison contract (`RunResult`, `ToolCallRecord`, scorer) | A+B | `phase-01/common/lab_common/`, `lg_agent.py`, `pa_agent.py` | Strongest asset. `_fill` per framework isolates message-format drift **[D]**. Scorer is 33 lines of deterministic checks **[V]**. |
| 2 | Tool calling mechanics: schema, validation, retry, errors | A+B | `phase-02`, `tests/phase_02` (114 tests) | Batches 1-5 closed **[D]**. Offline scripted models verify mechanics only, not model behavior. |
| 3 | Tool selection | A+B (offline), C (live) | `lab2/selection.py` (300 lines), Batch 5 | Live results tied to one provider and model (Groq `gpt-oss-120b`). |
| 4 | Concurrency and parallel tool calls | A+B | `lab2/concurrency.py`, `docs/phase-05/PHASE_5_CONCURRENCY_ANALYSIS.md` | Sibling-ordering outcomes deliberately not asserted. |
| 5 | Agent loop, limits, termination, stepping | A+B | `phase-03` Batches 1-7, 159 test functions | Findings are framework behavior notes (e.g. LangGraph recursion semantics). |
| 6 | Repetition and oscillation detection | C | `lab3/patterns.py` (31 lines) | Offline classifier only; by decision never runs during a run (DR-3.1-1). Not a guard. |
| 7 | Timeouts and cancellation | A+B | `lab3/slow_server.py` (real socket), Batch 3/6 | Verified that a timeout stops waiting, not work. |
| 8 | Durable human approval, restart and crash recovery | A+B, C on scope | `lab3/approvals.py`, `b8_worker.py`, Batch 8 (55 + 36 legacy tests) | Single-host sqlite; `PersistentDict` pickle instead of a durable saver; exactly-once not observed; a claim in `executing` cannot be revoked. |
| 9 | Authorization and tool-output security | A+B | `lab2/security.py`, Batch 3 | Offline. Prompt-injection resistance of real models not measured. |
| 10 | Telemetry: tracing, redaction, export policy | A+B | `lab_common/tracing.py`, `obs.py`, `redact.py`, `tests/phase_06` (31 tests) | Off by default. Langfuse export never exercised. Redaction pattern-based. |
| 11 | Local trace viewer (Phoenix) | A+B | `phase-06/phoenix_local.py` | Runs via `uvx`, ELv2, not in lockfile. Real ingestion test optional. |
| 12 | AG-UI backend protocol layer, secure HITL | A+B, C on scope | `phase-07/common/lab7/`, `tests/phase_07` (63 test functions) | 24 attacks x 2 frameworks held **[D]**. No frontend, in-memory thread state, LangGraph translator is custom (about 60 lines), scripted only. |
| 13 | Simulation / adversarial benchmark | C | `lab3/dojo_adapter.py`, `phase-03/sim/dojo_bridge.py`, Batch 9 | AgentDojo banking only, scripted models only; separate venv; depends on a private AgentDojo method at a pinned commit; tau2-bench blocked. |
| 14 | Dependency security gate | A+B | `tests/security`, `docs/security/` | One open advisory (`anyio`, GHSA-g36m-r6gw-cj73), no fix at scan date **[D]**. |
| 15 | Live-test gate (opt-in) | A+B | `tests/live_gate.py` | Prevents accidental quota use and env leakage. |
| 16 | Reference agent patterns (ReAct, plan-execute, reflection, "learning") | A (teaching samples) | `custom/agent/` (300 lines) | See section 4: partly outside the lab's own rules. |
| 17 | Short-term memory (message history, checkpoint) | C | Phase 3 history helpers (`lab3/history.py`), `InMemorySaver` in experiments | Used as experiment tooling; never studied as memory. Context window growth and compression not studied. |
| 18 | Long-term memory | D | `docs/research/AI_AGENT_MEMORY_STRATEGY.md`, `audits/phase-00/memory.md`; lessons.json sample | Probes of Mem0, Hindsight, LangMem were run in disposable environments **[D]**; nothing integrated. `learning_agent.py` is a 20-entry JSON list, not a store (self-described). |
| 19 | Context management and compression | E | none | Hermes compressor named as reference only (`docs/research/...REUSE_AUDIT.md` section 6). Never experimented. |
| 20 | Procedural memory and skills | E / D | none | Hermes skills and Agent Skills spec mentioned as reference. No experiment. |
| 21 | Multi-agent: delegation, handoff, supervisor, parallel agents | E | none beyond `plan_execute_agent.py` (a pipeline of two agents) | ROADMAP row 5 "Planned". No experiment on coordination, shared state or distributed failure. |
| 22 | MCP client/server usage | E | none | `grep` for `mcp`/`a2a` in Python sources finds only the Phoenix launcher **[V]**. Roadmap row 4 "Planned". Tool-output security (#9) was studied only for framework-native tools. |
| 23 | A2A interop | E | none | Same. |
| 24 | Durable workflow engines (DBOS/Temporal) | E | none | Phase 0 recommended DBOS; never evaluated. Approval durability was hand-built with sqlite (decision DR-3.1-2). |
| 25 | Sandboxed code/command execution | E | none | `subprocess` appears only in workers and the Phoenix launcher **[V]**. No tool the lab studies runs untrusted code. |
| 26 | Evaluation at depth: datasets, LLM-judge, regression, cost and latency metrics | C | `evaluate.py`, `run_eval.py`, `live_results.json` | A deterministic scorer for ~8 scenarios; no judge, no token/cost accounting beyond provider headers, no regression baseline store. Inspect AI chosen in Phase 0, never used. |
| 27 | Cost and token accounting | E | none systematic | Token limits are discovered operationally (Groq 200K/day). |
| 28 | Frontend / UI | E | none | Backend only by decision. |

## 4. Quality findings

**Genuinely complete.** The two-framework harness, tool-calling mechanics (Phase 2), loop and termination semantics (Phase 3 Batches 1-7), durable approval fixture (Batch 8) and its re-use in Phase 7, the telemetry policy and AG-UI approval attack suite. These have written hypotheses, observed results and tests.

**Incomplete.** Everything in rows 17-25 and 27. Row 26 is thin. Roadmap rows 4, 5, 6, 7, 8 are still "Planned" while the work done since (security, test reliability, observability, AG-UI) was inserted as unnumbered side phases. The numbering is now confusing: `ROADMAP.md` has an unrendered character in its Phase 7 row, and `CLAUDE.md` has to explain repeatedly that "Phase N" in `docs/` is not roadmap row N.

**Duplicated.**
- Two Batch 8 generations coexist (`exp3_batch8.py` + `test_batch8_durable_approval.py` and the `legacy` pair, 36 more tests). The legacy pair is intentional coverage for the older interrupt/resume path, but it doubles slow tests (the durable suite alone is about 6.5 minutes).
- `docs/research/` (7 documents, 1,194 lines) and `docs/phase-0N/` and `phases/phase-0N/` all contain reuse audits. Three places to look for "what did we decide about X".
- Pydantic AI and LangGraph both get re-wrapped by each phase (`lab3.trajectory.pa_model`, `lab7.runtimes`, `b8_worker`), each with its own run harness. Reasonable for isolation, but there is no single "run an experiment on both frameworks" entry point.
- `custom/agent` re-implements ReAct, plan-and-execute and reflection that LangGraph and Pydantic AI document as patterns, and `learning_agent.py` is a hand-built memory sample.

**Fragile.**
- Batch 9 depends on a private AgentDojo method at a pinned commit and a git-excluded venv.
- Phase 7 LangGraph translator replaces the official `ag-ui-langgraph` adapter because the official one pulls `langchain`/`fastapi` and upgrades `langgraph`; this is a deliberate BUILD (DR-7) but it will drift from the upstream event contract.
- Pydantic AI v2 and LangGraph 1.2 are pinned with `<2`/`<3` ranges; findings from Phases 1-3 were measured on Pydantic AI 2.62.0, lock is now 2.74.0 **[D]**.
- Process-global tracing forces subprocess tests, which is why the suite takes more than ten minutes.
- All live results depend on one free-tier provider and one model; the only second model tried (Gemini) failed with HTTP 400 through LangGraph.

**Overengineered (candidly).**
- The approval fixture plus AG-UI service plus 24-attack suite is far more machinery than any learning question required, but it answers a real finding (neither framework binds or records approvals), so it is not waste. The risk is further growth: it should be frozen as the reference "security control" and not extended per new feature.
- Phase 3 ran nine experiment batches (about 5,600 lines) on agent-loop semantics. Returns diminished after Batch 7; Batch 9 uses scripted models for all verdicts, which limits what it can show.

**Needs stronger testing.**
- No result in the repo measures real model behavior across more than one provider/model. "Live" means 17 tests on one model.
- Scripted-model tests prove framework mechanics only (documented), so claims about robustness in the face of real model errors rest on a small live sample.
- No test of long conversations, context growth or token cost.
- Phoenix and Langfuse paths: Langfuse never exercised.

**Retire or consolidate (recommendations only, nothing done in 8A).**
1. Add a single "findings index" (one table: question, answer, evidence level, doc, test) to replace the reading order across `phases/`, `docs/phase-0N`, `docs/research`.
2. Renumber the roadmap into the major phases proposed in [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md) and stop using "Phase N" for side work.
3. Mark `custom/agent` as examples, not lab results; do not extend `learning_agent.py` into memory.
4. Stop adding Phase 3-style batches on the loop; only add experiments driven by a new pillar.
5. Keep `legacy` Batch 8 tests but mark them slow/opt-in if suite time becomes a constraint.

## 5. Constraints this inventory puts on any next phase

1. Anything new must use `RunResult` and the Phase 1 harness, or document why not.
2. Approval and authorization stay at the tool boundary (Batch 8 gate); a new capability that can cause side effects (memory writes, delegated sub-agents, MCP tools) must pass through it.
3. Tracing is policy-controlled; new components emit OpenInference/OTel spans through the existing setup instead of a new exporter.
4. Heavy third-party systems run in their own venv or process (precedents: AgentDojo, Phoenix, `.sim/venv-agui`).
