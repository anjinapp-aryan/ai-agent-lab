# Six-Pillar Agent Engineering Architecture

Phase 8A, 2026-12-19. Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Inputs: [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md) (the "row" numbers below refer to its inventory), [OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md](OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md), [HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md), [FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md). Outputs: [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md), [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md).

## 1. Product identity

**Name.** Keep "AI Agent Lab" as the repository name. Use **AI Agent Engineering Laboratory** as the subtitle and in the README's first sentence. Renaming code, packages or directories is not recommended: nothing is gained and the history is valuable.

**Mission.** Teach and validate, by running real agent frameworks and breaking them on purpose, how reliable agents work internally and where the guarantees stop.

**Tagline.** Explore. Understand. Experiment. Compare. Engineer. Keep as the brief proposes. One addition for honesty: *every claim carries its evidence level*.

**Audience.** An engineer who will build or review production agents and needs evidence, not tutorials: which behaviors a framework gives you, which it does not, and what the application must enforce. Secondary: reviewers of agent designs who need an executable checklist.

**Learning objectives.** After the lab a reader can (1) explain how two different frameworks execute a tool-calling loop, (2) say what each framework does *not* guarantee (the lab's recurring result: approvals, idempotency, exactly-once, argument binding and replay protection are application duties), (3) design an experiment with a written hypothesis and a deterministic check, (4) read a trace and a trajectory, (5) choose a memory, durable-execution or evaluation component by evidence.

**What the lab is not.** A framework, a platform, an agent builder, a Hermes or TrueForge clone, or a bundle of integrations. Its output is *findings and reusable experiment harness*, not a product.

**Boundaries.**

| Belongs in the lab | Stays an external dependency | Never built internally |
|---|---|---|
| The same-agent, two-framework harness and `RunResult` contract | LangGraph, Pydantic AI | An agent framework or loop |
| Experiments with hypotheses and deterministic checks | Inspect AI, AgentDojo (isolated venvs) | An evaluation framework |
| Thin control fixtures that exist to show *where the application must enforce something*: approval store and gate, telemetry policy, redaction | OpenTelemetry, OpenInference, Phoenix | A tracing system or trace store |
| Offline measurement (trajectory classification) | Memory engines (when studied) | A memory store, vector store or consolidator |
| Findings index and decision records | Durable engines (DBOS first) | A workflow or durability engine |
| | MCP and A2A SDKs | MCP or A2A implementations; a tool registry |
| | A sandbox provider (when studied) | A sandbox |

The rule that already governs the repo, and holds: BUILD needs a written decision record. Phases 6 and 7 used it twice (redaction/policy; a 60-line LangGraph→AG-UI translator). Those are the model for "small, justified, control-fixture BUILD".

## 2. The six pillars, refined

The proposed pillars are sound. Four refinements, each from evidence in the audits:

1. **Pillar 5 (evaluation) is the foundation, not one pillar among peers.** Every other pillar needs measurement to claim a result, and today the lab's evidence is mostly scripted-model and single-provider (audit rows 13, 26, section 4 "needs stronger testing"). It is built first.
2. **Pillar 2 becomes "Memory and Context Engineering".** Context management and compression (audit row 19, missing) is the short-term half of the same problem and the part Hermes and TrueForge both invest in. Splitting it into a seventh pillar would fragment it.
3. **Durable execution lives in Pillar 1; Pillar 6 is protocols, deployment and operations.** The brief lists durability in both. Putting the engine comparison in Pillar 1 avoids a duplicate phase. Pillar 6 keeps MCP, A2A, AG-UI, deployment and operational controls.
4. **Pillar 4 has a precondition for Pillars 2, 3 and 6:** any capability that can cause side effects (memory writes, delegated sub-agents, MCP tools, sandboxed code) must route through the existing tool-boundary gate. Security is therefore tested *inside* each later phase, with a dedicated security pass only where a new trust boundary appears (MCP and sandbox).

```mermaid
flowchart TB
  subgraph FOUNDATION["Foundation, built first"]
    P5["Pillar 5: Evaluation and Observability"]
  end
  subgraph CORE["Core engineering pillars"]
    P1["Pillar 1: Runtime Engineering incl. durable execution"]
    P2["Pillar 2: Memory and Context Engineering"]
    P3["Pillar 3: Multi-Agent Engineering"]
  end
  subgraph CROSS["Cross-cutting control"]
    P4["Pillar 4: Security Engineering"]
  end
  subgraph EDGE["Boundary and delivery"]
    P6["Pillar 6: Protocols, Deployment and Operations"]
  end
  P5 -->|"measures"| P1
  P5 -->|"measures"| P2
  P5 -->|"measures"| P3
  P5 -->|"measures"| P6
  P4 -->|"gates side effects"| P1
  P4 -->|"gates side effects"| P2
  P4 -->|"gates side effects"| P3
  P4 -->|"gates side effects"| P6
  P1 --> P3
  P1 --> P6
  P2 --> P3
```

## 3. Pillar definitions

Status key as in the capability audit (A implemented, B validated, C partial, D researched only, E missing).

### Pillar 1: Agent Runtime Engineering (including durable execution)

- **Status.** Strongest pillar. Loop, limits, termination, stepping, retries, timeouts, cancellation, concurrency, tool mechanics: A+B (audit rows 1-5, 7). Durable approval pause/resume: A+B on a sqlite fixture, scope C (row 8). Durable *engine*: E (row 24). Planning, reflection: only teaching samples in `custom/agent`.
- **Reusable code.** `lab_common` harness, `RunResult`, `lab3.trajectory`, `lab3/slow_server.py`, `b8_worker.py` crash-at-point hook, approvals fixture.
- **Missing.** A maintained durable-execution engine compared against the hand-built fixture; idempotency under replay measured with a real engine; cancellation of in-flight side effects (documented as "stops waiting, not work").
- **Projects.** DBOS (first), Temporal (only if DBOS cannot answer), Pydantic AI durable integrations, LangGraph checkpointers. Hermes and TrueForge: study only (both lack a replay engine).
- **Experiments.** Same refund/transfer workflow on Pydantic AI + DBOS and on LangGraph checkpointer with the lab's gate and idempotency key; crash at each of the Batch 8 crash points; count business effects in the ledger.
- **Required evidence.** Ledger counts after each crash point and replay; whether replay re-executes the tool body; which parts of the lab fixture the engine makes redundant.
- **Completion.** A table "guarantee x framework x engine" with observed or explicitly *not observed* entries, and a decision on whether the hand-built store stays as a teaching fixture.
- **Depends on.** Pillar 5 (to measure), Pillar 4 (gate).

### Pillar 2: Memory and Context Engineering

- **Status.** Short-term state C (used as tooling, never studied). Long-term memory D (probes of Mem0, Hindsight, LangMem in disposable environments [D]; the `learning_agent` sample is a 20-item JSON list). Context management/compression E. Procedural memory/skills E.
- **Reusable code.** `lab3/history.py`, `lab3/trajectory.pa_model(reasoning=...)`, the Phase 2 `lab2.wire` request capture, existing probe results.
- **Missing.** Any measurement of what each framework resends as context grows; compression strategies; a memory baseline; conflict and poisoning behavior of memory engines; memory writes passing the approval gate.
- **Projects.** Baseline: Pydantic AI `Memory` capability and LangGraph `BaseStore` (both ADOPT as controls, no new dependency expected). Then Graphiti (the only one with explicit bi-temporal invalidation and best provenance) and Hindsight as engines under test; Mem0, LangMem, Letta, Hermes as references. Hermes compressor and memory design: STUDY.
- **Experiments.** (a) Context growth and resend measurement via wire capture, both frameworks; (b) a compression policy compared to no compression on a long scripted task, measured by answer retention; (c) baseline memory with a contradiction case and a poisoned-write case; (d) only if (c) shows a concrete failure, one engine run through the same cases in an isolated environment.
- **Required evidence.** Measured token growth; recall precision on lab-authored labelled cases (never vendor benchmark scores, which are self-reported and not comparable); injection stored verbatim or not; whether a poisoned memory changes a later tool call, checked on the business ledger.
- **Completion.** A table of memory failure modes (stale, contradictory, poisoned, cross-scope) by approach, with observed results.
- **Depends on.** Pillar 5 (cases, metrics), Pillar 4 (poisoning, gate).

### Pillar 3: Multi-Agent Engineering

- **Status.** E. `plan_execute_agent` is a two-stage pipeline, not delegation (audit row 21).
- **Reusable code.** Harness, `RunResult` (needs a nested-run extension; recommendation only), approvals gate, AG-UI event translation.
- **Missing.** Delegation, handoff, parallel sub-agents, shared state, failure propagation, security across a delegation boundary.
- **Projects.** Native LangGraph (subagents-as-tools, handoffs, router; `langgraph-supervisor` and `langgraph-swarm` are archived: REJECT) and native Pydantic AI (delegation, programmatic hand-off, graph). OpenAI Agents SDK: STUDY (handoffs; its input guardrails apply only to the first agent by default, a documented trust-boundary pitfall). Hermes `delegate_task` and TrueForge `DynamicSubAgents`: STUDY. LoopForge: STUDY the workflow-with-approval idea only.
- **Experiments.** Supervisor-worker with a failing worker; handoff that carries an injected instruction; a sub-agent trying a tool its parent was not authorized for; parallel workers writing to shared state; depth and fan-out limits.
- **Required evidence.** Whether authorization and approval hold across the boundary (ledger-checked); where failure surfaces in `RunResult`; cost multiplication.
- **Completion.** Boundary-security matrix for delegation by framework.
- **Depends on.** Pillar 1 (limits, cancellation), Pillar 2 (shared state), Pillar 4, Pillar 5.
- **Caution.** Both framework docs advise starting with one agent. Do not add multi-agent for its own sake; the experiment value is the trust boundary.

### Pillar 4: Agent Security Engineering

- **Status.** Strongest differentiator. Tool authorization and output security A+B (row 9); durable argument-bound approval A+B (row 8); AG-UI attack suite (24 attacks x 2 frameworks, row 12); telemetry policy and redaction (row 10); dependency gate (row 14); AgentDojo scripted (row 13, C). Missing: sandboxed execution of untrusted code (row 25), MCP tool trust (row 22), secret handling beyond redaction, identity beyond a single approver, model-driven injection results (all verdicts scripted).
- **Reusable code.** `lab2/security.py`, `lab3/approvals.py` + `b8_worker.Gate`, `lab7/service.py`, `redact.py`, `tests/security`.
- **Missing.** A tool that actually executes untrusted input; MCP server as an untrusted tool source; a measured live-model injection rate.
- **Projects.** Sandbox: compose an existing provider (Docker locally; Pydantic AI harness backends Docker/E2B/Modal/bubblewrap, TrueForge's Daytona abstraction as a design reference, Inspect AI's sandbox support). Hermes `SECURITY.md` for threat-model language. AgentDojo (done), `inspect_evals` agentharm/agentdojo ports (later).
- **Experiments.** Folded into the other phases rather than a separate "security phase": approvals under durable engine (P1), memory poisoning (P2), delegation boundary (P3), MCP and sandbox (P6). One dedicated security gate where a new trust boundary appears: MCP and sandboxing.
- **Required evidence.** Business-ledger checks, never message text; mutation checks that weakened controls are caught (the Phase 7 pattern).
- **Completion.** Every side-effecting capability the lab adds has an attack table in the Phase 7 format.
- **Depends on.** Nothing; everything depends on it.

### Pillar 5: Agent Evaluation and Observability

- **Status.** Observability A+B (OpenInference/OTLP, redaction, optional Phoenix). Evaluation C: 33-line scorer over about eight scenarios, AgentDojo bridge, offline trajectory classifier. No datasets as objects, no model-graded scoring, no regression baselines, no cost/token/latency metrics per run, one provider and one model for all live evidence, one second-model attempt that failed (Gemini 3.6 via LangGraph, HTTP 400).
- **Reusable code.** `evaluate.py`, `run_eval.py`, `dojo_adapter.py`, tracing and `obs.traced_run`.
- **Missing.** Everything in the "needs stronger testing" list of the capability audit.
- **Projects.** **Inspect AI** (MIT, no server; STUDY then ADAPT in an isolated venv: tasks, scorers, logs, sandboxes, `inspect_evals` benchmark ports). Phoenix and OpenInference stay as observability. OTel GenAI conventions: STUDY (Development status). Future AGI: STUDY and DEFER (open-core, telemetry on by default). Do not unify Inspect logs and OTel traces; they answer different questions.
- **Experiments.** (a) Port the Phase 1 scenarios to an Inspect task with the existing deterministic scorer, native and bridge modes labelled separately; (b) run the same task on at least three models/providers and record token, latency and cost per run; (c) a regression baseline: store a result, change a framework version or prompt, show the diff; (d) model-graded scorer calibrated against the deterministic scorer on cases where the answer is known.
- **Required evidence.** Variance across repeated runs; agreement between scorers; wire-envelope differences recorded whenever a bridge is used.
- **Completion.** Any experiment in later phases can be expressed as an Inspect task or an offline test with a stored baseline, and shows cost and variance.
- **Depends on.** Pillar 4 only for isolation and egress policy.

### Pillar 6: Protocols, Deployment and Operations

- **Status.** AG-UI backend A+B (row 12; no frontend, in-memory thread state). MCP and A2A E. Deployment, scaling, monitoring, operational controls E by design (local lab).
- **Reusable code.** `lab7` service, Starlette transport, Batch 8 gate, tracing policy.
- **Missing.** MCP client/server behavior under the lab's tool-boundary rules; MCP tool descriptions and outputs as untrusted input; A2A cross-process delegation; persistence of thread state; basic operational controls (rate limits, budgets, kill switch).
- **Projects.** MCP Python SDK (ADOPT when needed, at least 2.2.0 on 2.x or 1.30.0 on 1.x; recent highs include OAuth credentials sent to the wrong authorization server), A2A SDK (STUDY, DEFER), AG-UI (in use). TrueForge and Hermes: STUDY for deployment, tenancy and tool-result offload; do not copy.
- **Experiments.** MCP server as a tool source through both frameworks: schema drift, malicious tool description, oversized result, server restart; A2A only if multi-agent results warrant it.
- **Required evidence.** Same as Pillar 4: ledger-checked attacks.
- **Completion.** A written production-readiness checklist derived from observed results, not from vendor guidance.
- **Depends on.** Pillars 1, 4, 5.

## 4. Overlap check against completed work

Nothing proposed repeats a closed phase. Specifically: no new loop-semantics batches (Phase 3 is saturated), no new approval store (reuse unmodified), no new tracing exporter, no new AG-UI work until a frontend is justified. The only "old" ground revisited is Batch 8 crash points, deliberately, as the control for the durable-engine comparison.
