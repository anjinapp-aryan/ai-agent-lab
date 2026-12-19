# Phase 8A Final Report: Strategic Architecture Review, Ecosystem Audit and Roadmap

2026-12-19. Branch `phase-01`, HEAD `82e36e4` ("phase 7"). Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md).

**Verdict: COMPLETE (documentation only).** One clear architectural decision and a prioritized roadmap are delivered. Nothing was implemented.

## 1. What AI Agent Lab is today

A reuse-first comparison harness running the same agent on LangGraph and Pydantic AI, with a framework-neutral `RunResult`, plus deep experiments on tool calling (Phase 2), agent-loop semantics (Phase 3, nine batches), durable argument-bound human approval (Batch 8), telemetry policy with optional local Phoenix (Phase 6), and an AG-UI backend with 24 approval attacks per framework (Phase 7). Details and classification of 28 capabilities: [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md). Strong: runtime, tools, approvals, telemetry. Thin: evaluation. Absent: context management, long-term memory (probes only), multi-agent, MCP, A2A, durable engines, sandboxing.

## 2. What it should become

An **AI Agent Engineering Laboratory** with six pillars (Runtime incl. durable execution; Memory and Context; Multi-Agent; Security; Evaluation and Observability; Protocols, Deployment and Operations), where Evaluation is the foundation and Security gates every side-effecting capability. Identity, audience and boundaries: [SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md). Target and diagrams: [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md).

## 3. Already completed (do not repeat)

Phases 0-3 and Batches 1-9; dependency security gate; test reliability gate; Phase 6 observability; Phase 7 AG-UI. The only intentional revisit is Batch 8's crash points, as the control for a durable-engine comparison.

## 4. Stop

Further loop-semantics batches (fold old Batch 10 into the durable-execution phase); browser and coding agents; per-feature growth of the approval/AG-UI stack; growing `custom/agent`; the overloaded "Phase N" numbering (use Major Phase 8 onward). See [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md) section 5.

## 5. Reuse

Inspect AI (evaluation), DBOS (durable execution, first candidate), Pydantic AI `Memory` and LangGraph `BaseStore` (memory baselines), MCP Python SDK at patched floors (when needed), and the already integrated Phoenix, OpenTelemetry, OpenInference, AG-UI SDK, AgentDojo. Full table: [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md).

## 6. Do not build

Agent framework or loop; evaluation framework; tracing system; memory, vector store or consolidator; workflow or durability engine; MCP or A2A implementation; tool registry; sandbox; UI product. Do not adopt Hermes or TrueForge: Hermes is a monolithic product with an exact-pinned stack that conflicts with the lab's, and TrueForge is a TypeScript server product, so adopting either replaces the frameworks being compared. Both are STUDY sources: [HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md). Future AGI is open-core with the differentiating features in a proprietary `ee/` tree and default-on telemetry: STUDY and DEFER ([FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md)).

## 7. Next major phase

**Major Phase 8, Evaluation and Measurement Foundation**, after a documentation-only housekeeping step (renumber `ROADMAP.md`, add a findings index, a dated dependency-upgrade check as a separate decision).

## 8. Why

Every later phase needs cross-model, variance and cost measurement the lab cannot produce today (one provider, one model, 17 live tests, scripted Batch 9). Memory has a free native baseline and no demonstrated lab failure, and vendor benchmark claims cannot be compared, so memory work needs lab-authored cases anyway. Inspect AI is MIT, needs no server, and fits the "do not build an evaluation framework" rule. Honest alternative: durable execution (DBOS) ranked first in one research agent's analysis and can swap with Phase 8 without a technical blocker; see roadmap section 2.

## 9. Roadmap

Step 0 housekeeping; Major 8 Evaluation; Major 9 Durable Execution; Major 10 Memory and Context; Major 11 Multi-Agent Boundaries; Major 12 Untrusted Tools (MCP and sandbox); Major 13 Production Reference and Synthesis. Dependencies, deliverables, validation, complexity and exclusions per phase: [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md).

## 10. Risks and unresolved questions

1. **Evidence not executed.** No external code was run. Behavior claims about Hermes, TrueForge, memory engines and frameworks are source or docs reading.
2. **Lab tests not re-run in 8A.** Counts are quoted from phase reports. Not re-verified: the 918 passed / 20 skipped figure.
3. **Not verified:** Future AGI span attributes and `ee/` contents; Hindsight/Graphiti conflict code; Mem0 benchmark repo; ADK resumability; Microsoft Agent Framework checkpointing; Pydantic AI DBOS compatibility matrix; whether Inspect's tau2 port avoids the litellm pin; TrueForge retry logic; Hermes as an MCP server.
4. **Snapshot decay.** Hermes went from v0.23.6 to v1.0.7 in twelve days; Graphiti went to a breaking 1.0; Pydantic AI, LangGraph and Phoenix have newer releases than the lab locks. Each phase re-audits first.
5. **Open advisory** `anyio` 4.15.1, GHSA-g36m-r6gw-cj73 (from the Phase 4 report; not re-scanned in 8A).
6. **Provider access.** Multi-model evaluation needs at least two more providers; budget and keys are an owner decision. The lab's free tier (about 200K tokens/day per model) constrains LLM-writing memory engines and model-graded scoring.
7. **Interaction unknowns for Phase 9:** one durable engine per Pydantic AI agent, some capabilities refuse durable mode, process-global tracing.
8. **Agent-bridge validity:** Inspect's bridge changes the wire request; bridge runs must be labelled and not mixed with native ones.
9. **Research-agent notes** were kept in the session scratchpad, not the repository. The facts that matter are in the documents above.
10. **Roadmap numbering** changes (old rows 4-8 superseded) need the owner's approval before `ROADMAP.md` is edited.

## 11. Quality gates

| Gate | Result |
|---|---|
| Repository URLs | All five mandatory GitHub repos and the OpenSourceRadar Hermes page resolved. The OpenSourceRadar explore page rendered only "Loading..." and was not readable. Other URLs verified through `gh api` by the research agents. |
| Licenses | Read from LICENSE files, with three GitHub-field NOASSERTION cases resolved by reading the text (Hermes, LoopForge, ai-agent-patterns). Future AGI is open-core. Phoenix is ELv2. Transitive licenses not checked. |
| Claims against source | Hermes and TrueForge file paths read in cloned source; Future AGI via API file listings; memory and frameworks via cloned docs and API. Marked [V], [S], [K], [D] throughout. |
| Duplicate capability check | Done in the capability audit section 4; no proposed phase repeats completed work. |
| Dependency and security | No dependency changed. Telemetry-default traps and advisories recorded in the reuse audit section 8 and the matrix section 4. |
| Roadmap dependencies | Checked, no cycle (roadmap section 6). |
| Subagents | Three research agents used for the independent ecosystem workstreams; repository audit, reconciliation and all writing done by the lead. Five-agent split not needed: the Hermes/TrueForge and the smaller repos shared one reading, and the existing repository audit was tightly bound to the lead's synthesis. |
| Implementation files unchanged | `git status --short` at the end shows only `?? docs/phase-08a/`; no tracked file modified. |
| Dependencies unchanged | `pyproject.toml` and `uv.lock` absent from `git status`. |
| Pre-existing work | `git status` was clean at the start and the first `git status --short` printed nothing before any file was written; nothing to preserve or overwrite. |
| No commit, push, merge, deploy | HEAD remains `82e36e4`. |
| Scratch files | Research clones and reports are in the session scratchpad outside the repository. |
