# Phase 8A Executive Summary: Strategic Architecture Review

2026-12-19. Research, audit and documentation only. No source, test, dependency or configuration file was changed; nothing was committed.

## Document set

| Document | Purpose |
|---|---|
| This file | One-page decision |
| [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md) | What the lab has, classified A-E, with fragility and duplication |
| [OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md](OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md) | Refreshed ecosystem facts, licenses, changes since last audit |
| [HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md) | 20-capability comparison with the lab; LoopForge, Agent-Reach and others |
| [FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md) | Future AGI vs Phoenix vs Inspect AI |
| [SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md) | Product identity and refined pillars |
| [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md) | Current and target diagrams |
| [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md) | Phases 8-13, dependencies, exclusions |
| [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md) | Decision per project |
| [PHASE_8A_FINAL_REPORT.md](PHASE_8A_FINAL_REPORT.md) | Verdict, checks, risks |

## The decision

1. **What the lab is today.** A reuse-first, two-framework (LangGraph and Pydantic AI) comparison harness with deep, evidence-backed work on tool calling, agent-loop semantics, durable human approval, telemetry policy and an AG-UI backend. About 17,000 lines of Python, 504 test functions. Its distinctive result: the frameworks do not provide approval binding, single consumption, replay protection or idempotency; the application must.
2. **What it should become.** An **AI Agent Engineering Laboratory** organized into six pillars, with evaluation as the foundation and security as a gate on every side-effecting capability. Not a framework, platform or agent builder.
3. **Next phase: Major Phase 8, Evaluation and Measurement Foundation** (Inspect AI in an isolated environment, multi-model runs, variance, cost, regression baselines). Not memory.
4. **Why not memory first.** The lab has no demonstrated memory failure yet; free native baselines exist (Pydantic AI `Memory`, LangGraph `BaseStore`); engine benchmark claims are vendor-reported and not comparable, so memory work needs lab-authored cases and measurement anyway; engines add servers, per-write LLM cost and (Mem0, Graphiti) default-on telemetry.
5. **Close alternative.** Durable execution (DBOS comparison) is a strong second and can swap places with Phase 8 without a technical blocker. Decision is the owner's.
6. **Roadmap.** Step 0 housekeeping (docs only) then Major 8 Evaluation, 9 Durable Execution, 10 Memory and Context, 11 Multi-Agent Boundaries, 12 Untrusted Tools (MCP and sandbox), 13 Production Reference and Synthesis.
7. **Reuse.** Inspect AI, DBOS, Pydantic AI `Memory` and LangGraph `BaseStore` as baselines, MCP SDK at patched floors; keep existing Phoenix, OpenTelemetry, OpenInference, AG-UI SDK, AgentDojo.
8. **Study only.** Hermes (compression, memory, skills, repetition guard, threat model), TrueForge (sticky approvals, sandbox providers, result offload), LoopForge, Future AGI, OpenAI Agents SDK handoffs.
9. **Do not build.** Agent framework, eval framework, tracing, memory or vector store, workflow engine, MCP or A2A, tool registry, sandbox, UI.
10. **Stop.** More loop-semantics batches, browser and coding agents, extending the approval/AG-UI stack per feature, growing `custom/agent`, overloaded "Phase N" numbering.

## Evidence quality

Ecosystem facts were verified by three research agents through the GitHub API, LICENSE files, cloned source and advisory queries on 2026-12-19; no external code was executed. The lab's own test suite was not re-run in this phase (no working-tree changes allowed); its figures are quoted from phase reports and tagged. Absences ("not found") mean not found in what was read.

## Biggest uncertainties

Whether Inspect's tau2 port avoids the litellm pin; which provider(s) to add for multi-model runs; Pydantic AI's one-engine-per-agent rule and process-global tracing against a DBOS run; whether a memory engine can run inside the free-tier token budget; Hermes and TrueForge change daily.
