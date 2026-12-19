# Consolidated Major-Phase Roadmap

Phase 8A, 2026-12-19. Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Basis: [SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md), [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md), [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md). This is a **recommendation**. `ROADMAP.md` is not changed in Phase 8A. Each phase below still starts with a fresh reuse audit and runs only on explicit request, as `CLAUDE.md` requires.

## 1. Where the numbering stands

Completed work, in the order it happened, mapped to the old roadmap rows:

| Done | Old row | Note |
|---|---|---|
| Phase 0 audit | 0 | Closed |
| Phase 1 two-framework harness | 1 | GO WITH LIMITATIONS |
| Phase 2 tool calling | 2 | Closed |
| Phase 3 agent loop, Batches 1-9 | 3 | Batch 10 not started; recommended: do not start |
| Dependency security ("Phase 4" in docs) | none | Unnumbered side phase |
| Test reliability ("Phase 5" in docs) | none | Unnumbered side phase |
| Observability ("Phase 6" in docs) | partly row 7 | Unnumbered side phase |
| AG-UI backend ("Phase 7" in docs) | none | Unnumbered side phase |

Because the docs' "Phase 4-7" do not match `ROADMAP.md` rows 4-7, new work from here is numbered **Major Phase 8 onward** and the old rows 4-8 are superseded by the table below. "Phase 8A" is this review.

Mapping of superseded rows: old 4 (MCP, A2A) goes to Major Phase 12; old 5 (multi-agent, planning, reflection, routing) to Major Phase 11; old 6 (durable execution, failure injection) to Major Phase 9; old 7 (evaluation + observability) to Major Phase 8; old 8 (browser and coding agents) is **dropped** (see section 5); the unnumbered memory row goes to Major Phase 10.

## 2. The next phase and why

**Recommended next phase: Major Phase 8, Evaluation and Measurement Foundation.** Not memory.

Reasoning, from evidence:

1. **Every later phase needs measurements the lab cannot make today.** All live evidence is one free-tier provider, one model, 17 live tests; Batch 9 verdicts are scripted. There is no cost or token accounting, no run-to-run variance, no stored regression baseline. A memory, delegation or durable-engine result without these is an anecdote.
2. **Memory has no demonstrated lab failure to fix yet.** A free baseline exists (Pydantic AI `Memory` capability, LangGraph `BaseStore`). Engine benchmark scores are vendor-reported or contested and cannot be compared across vendors, so memory work must use lab-authored cases, which is evaluation infrastructure. Memory engines also carry operational cost (graph DB or Postgres server, an LLM call per write, default-on telemetry in Mem0 and Graphiti) and a free-tier budget of about 200K tokens per day makes unmeasured LLM-writing engines expensive.
3. **The tool for the job exists and is cheap.** Inspect AI is MIT, needs no server, and has scorers, logs, sandboxes and ported benchmarks (including AgentDojo). The lab's own rule forbids building an evaluation framework, so this phase is mostly REUSE/ADAPT plus a small adapter.
4. **It is the only candidate that makes the previous seven phases more credible**, not just adds a new area: re-running Phase 1-3 scenarios across models and recording variance tests whether the earlier findings generalize.

The closest competitor is **Major Phase 9, Durable Execution**. The research agent for frameworks ranked it first on the strength of the lab's own Batch 8 gap (exactly-once not observed) and on the fact that Pydantic AI documents DBOS support. That case is real and the two phases are nearly independent in dependency terms: durable-execution results are ledger counts and need less evaluation machinery than memory results. **If the project owner prefers, swap Phases 8 and 9 with no technical blocker.** The reason Phase 8 is placed first is that Phase 9's most valuable output (replay behavior across models and failure points, with variance) benefits from the harness, and the harness should be time-boxed to what later phases need.

## 3. Roadmap overview

```mermaid
flowchart LR
  P8A["Phase 8A: this review"] --> H["Housekeeping step 0: docs only"]
  H --> M8["Major 8: Evaluation and Measurement"]
  M8 --> M9["Major 9: Durable Execution"]
  M8 --> M10["Major 10: Memory and Context"]
  M9 --> M11["Major 11: Multi-Agent Boundaries"]
  M10 --> M11
  M9 --> M12["Major 12: Untrusted Tools, MCP and Sandbox"]
  M11 --> M13["Major 13: Production Reference and Synthesis"]
  M12 --> M13
  M8 -.->|"measures"| M9
  M8 -.->|"measures"| M10
  M8 -.->|"measures"| M11
  M8 -.->|"measures"| M12
```

Solid arrows are real dependencies (an earlier result is an input). Dotted arrows mean the phase uses the harness built in Major 8; it can run with the older ad-hoc scorer if Major 8 is skipped, at lower evidence quality.

## 4. The phases

Complexity: S about a week of focused work, M about two to three weeks, L more. Estimates are judgment, not measured.

### Step 0, Housekeeping (documentation only, before Major 8)

- Objective: remove navigation debt so new phases do not add to it.
- Deliverables: replace `ROADMAP.md` with the table in section 1; one findings index (question, answer, evidence level, document, test); mark `custom/agent` as examples; a dated upgrade check for locked packages (Pydantic AI 2.74.0 vs 2.82.0; LangGraph 1.2.18 vs 1.3.5; Phoenix 22.2.0 vs 23.2.0; `anyio` advisory) as its own decision, never bundled with experiments.
- Complexity: S. Excluded: any code change.

### Major Phase 8, Evaluation and Measurement Foundation (Pillar 5)

- **Objective.** Make every later claim measurable across models, runs and framework versions.
- **Why it matters.** See section 2.
- **Existing code to reuse.** `lab_common` scenarios, scorer and `RunResult`; `run_eval.py`; `lab3.trajectory`; `dojo_adapter.py`; Phase 6 tracing and redaction; `tests/live_gate.py`.
- **Projects to study/adapt.** Inspect AI (isolated venv, ADAPT); `inspect_evals` agentdojo/agentharm/tau2 ports (STUDY; tau2 DEFER pending the litellm pin question); OTel GenAI conventions (STUDY); Future AGI (STUDY the simulation and evaluator taxonomy only); Phoenix experiments (compare, do not adopt more).
- **Major deliverables.** (1) An Inspect task wrapping the Phase 1 scenarios with the existing deterministic scorer, native and bridge modes labelled apart; (2) runs on at least three models/providers with token, latency, cost and variance per run; (3) a stored regression baseline and a diff procedure; (4) one model-graded scorer calibrated against the deterministic one; (5) a decision record for how Inspect logs and OTel traces relate (they stay separate).
- **Validation.** Same scenarios give the same deterministic scores through the lab harness and Inspect; variance reported over at least five repeats; wire-envelope differences for bridge runs recorded; no telemetry leaves loopback; Inspect environment does not alter the lab lockfile.
- **Dependencies.** None beyond completed phases. Needs access to at least two additional model providers (a provider decision is open; see risks).
- **Complexity.** M.
- **Excluded.** A custom eval framework, a hosted eval platform, Future AGI deployment, an LLM-judge product, new scenario families beyond what later phases require, Inspect's agent bridge for any run claimed as "the same wire request".

### Major Phase 9, Durable Execution Comparison (Pillar 1)

- **Objective.** Learn what a maintained durable-execution engine guarantees compared with the hand-built Batch 8 fixture, and what it does not.
- **Why it matters.** The lab's recurring finding is that exactly-once is not observed and recovery re-runs the tool body. A maintained engine is the REUSE answer to a hand-built store.
- **Reuse.** Batch 8 approval store, gate, ledger and crash points (`b8_worker.py --crash-at`); `RunResult`; Phase 7 service for resume.
- **Projects.** DBOS first (Pydantic AI native integration), Pydantic AI durable docs (at-least-once, idempotency keyed by `run_id`, `run_step`, `tool_call_id`), LangGraph checkpointer durability modes. Temporal only if DBOS cannot answer the question. Hermes checkpoints and TrueForge's turn-runtime-executor proposal: STUDY.
- **Deliverables.** Same workflow run under engine and fixture across every Batch 8 crash point; guarantee table by framework and engine; interaction of AG-UI resume with replay; a decision on whether the hand-built store remains as a teaching fixture.
- **Validation.** Business-ledger effect counts after each crash and replay; "not observed" recorded as such; mutation check on the gate unchanged from Phase 7.
- **Dependencies.** Soft on Major 8. Known open points: Pydantic AI allows one durable engine per agent and some capabilities refuse durable mode; the lab's tracing is process-global.
- **Complexity.** M to L (engine setup, subprocess crash tests that already take minutes).
- **Excluded.** Building a workflow engine; Restate (BSL 1.1); production deployment; new loop-semantics batches.

### Major Phase 10, Memory and Context Engineering (Pillar 2)

- **Objective.** Show how context grows, what compression loses, and how memory approaches fail under conflict and poisoning.
- **Why it matters.** Both Hermes and TrueForge invest here; it is the largest functional gap in the capability audit (rows 17-20).
- **Reuse.** `lab2.wire` request capture; `lab3.trajectory.pa_model(reasoning="stripped")`; earlier probes in `docs/research/AI_AGENT_MEMORY_STRATEGY.md`; the approval gate for memory writes; Major 8 harness.
- **Projects.** Baseline controls first (Pydantic AI `Memory` capability; LangGraph `BaseStore`). If the baseline fails a lab case: Graphiti 1.x (bi-temporal invalidation, best provenance, but graph DB, telemetry default-on, and an advisory history) and Hindsight (consolidation) in isolated environments. Study: Hermes compressor and memory files, LangMem prompts, Mem0 (ADD-only), Letta.
- **Deliverables.** (1) Context-growth measurement for both frameworks; (2) a compression-policy comparison; (3) baseline memory with contradiction and poisoned-write cases, gated; (4) at most one engine run, only after (3) shows a concrete failure; (5) failure-mode table.
- **Validation.** Lab-authored labelled cases only; poisoned memory checked against the business ledger; telemetry of every engine disabled and verified at network level.
- **Dependencies.** Major 8 (cases, metrics); Pillar 4 gate. Open question: whether an engine runs offline against a local model within the free-tier budget.
- **Complexity.** M for baselines, L if an engine is added.
- **Excluded.** Building a memory store, vector store or consolidator; adopting an engine "because popular"; vendor benchmark reproduction; procedural-memory/skill self-authoring (STUDY Hermes only).

### Major Phase 11, Multi-Agent Boundary Engineering (Pillar 3)

- **Objective.** Measure what survives a delegation boundary: authorization, approval, limits, failure, cost.
- **Why it matters.** The security finding that neither framework binds approvals to arguments extends to sub-agents; OpenAI's first-agent-only input guardrail default is a documented example of the class.
- **Reuse.** Harness, gate, `RunResult` (nested-run extension recommended, not made in 8A), Phase 7 events for sub-agent visibility.
- **Projects.** Native LangGraph subagents-as-tools/handoffs/router and native Pydantic AI delegation. STUDY: OpenAI Agents SDK handoffs, Hermes `delegate_task`, TrueForge `DynamicSubAgents`, LoopForge workflow gates. REJECT `langgraph-supervisor`/`langgraph-swarm` (archived).
- **Deliverables.** Supervisor-worker failure propagation; injected handoff; unauthorized sub-agent tool; parallel workers and shared state; limits and fan-out; boundary-security matrix.
- **Validation.** Ledger-checked attacks in the Phase 7 format and a mutation check.
- **Dependencies.** Majors 9 and 10 (durable state, shared memory); Major 8.
- **Complexity.** M.
- **Excluded.** New multi-agent frameworks, debate/swarm products, A2A (deferred to Major 13 only if justified), planning agents as a goal.

### Major Phase 12, Untrusted Tools: MCP and Sandboxing (Pillars 4 and 6)

- **Objective.** Test the lab's tool-boundary rules against tools the application did not write.
- **Why it matters.** Two missing trust boundaries: an MCP server as tool source (descriptions and outputs are untrusted input) and code or commands executed for the agent (audit rows 22, 25).
- **Reuse.** `lab2/security.py` tool-output tests; Batch 8 gate; Phase 7 attack-suite format; redaction.
- **Projects.** MCP Python SDK (pin at least 2.2.0 on 2.x or 1.30.0 on 1.x; isolated; local servers only); a sandbox compose option (Docker; Pydantic AI harness backends; Inspect sandbox); TrueForge and Hermes sandbox designs as STUDY; Agent-Reach as a negative example of untrusted-instruction install flows.
- **Deliverables.** MCP schema drift, malicious description, oversized or injected result, server restart, through both frameworks; a sandboxed execution tool with an escape-attempt table; attack tables checked on the ledger.
- **Validation.** No egress except loopback; a tool that cannot touch the host proven by a test that fails when the sandbox is removed.
- **Dependencies.** Major 9 for restart behavior; Major 8 harness.
- **Complexity.** M to L.
- **Excluded.** Implementing MCP or a sandbox, remote MCP servers, credentials/OAuth flows against real services, browser and coding agents.

### Major Phase 13, Production Reference and Synthesis (Pillar 6)

- **Objective.** Turn observed results into a production-readiness checklist and close the lab's loop.
- **Reuse.** All earlier findings, the findings index, `lab7` service.
- **Deliverables.** Checklist (guarantee, who provides it, evidence); operational controls observed (budgets, kill switch, thread-state persistence) only where earlier phases produced a finding; A2A study only if Major 11 shows a need; a decision on whether a minimal frontend is worth building (default: no).
- **Dependencies.** Majors 11 and 12.
- **Complexity.** S to M.
- **Excluded.** Hosting, multi-tenancy, scaling work, a UI product.

## 5. What to stop

1. **Phase 3-style loop batches.** Batches 1-9 are enough. Batch 10 (side effects with resume and retries) overlaps Major 9; fold it in there.
2. **Browser and coding agents (old row 8).** Hermes, TrueForge and LoopForge show these are product features; no new engineering question for the lab.
3. **Per-feature extension of the approval/AG-UI stack.** Freeze it as the reference control.
4. **Growing `custom/agent`.** Especially `learning_agent.py` into memory.
5. **Mixing "Phase N" meanings.** Use Major Phase numbers from here.
6. **Hand-adding integrations because a repo is popular.** Hermes (274k stars) and Agent-Reach (122k) are the examples where stars say nothing about fit.

## 6. Dependency check

- Major 8 depends on nothing unfinished.
- Major 9 depends on Batch 8 and Phase 7 (done).
- Major 10 depends on Major 8 for measurement; the baselines have no dependency.
- Major 11 needs durable state (9) and shared memory (10); if either is skipped, Major 11 runs with in-memory state and says so.
- Major 12 needs restart semantics from 9.
- Major 13 needs 11 and 12.
- No cycle exists. Majors 9 and 10 may run in either order after Major 8.
