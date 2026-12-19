# Open-Source Ecosystem Reuse Audit (Phase 8A refresh)

Phase 8A, 2026-12-19. Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Decisions in table form: [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md). Detail for the main comparisons: [HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md), [FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md). Earlier audits this refreshes: `audits/phase-00/final-decision.md` (2026-10-27) and `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md` (2026-12-07).

## 1. Method and honesty about evidence

Three research agents worked in parallel on independent workstreams (Hermes/TrueForge and the three smaller mandatory repositories; Future AGI and the evaluation/protocol stack; memory and agent frameworks). They read repository metadata and LICENSE files through the GitHub API, read cloned source and docs, and queried the GitHub advisory database. **No code was executed, nothing was installed, and no dependency or lockfile was touched.** The lead reconciled the three reports against the lab's earlier audits.

Tags: **[V]** verified 2026-12-19 in source, LICENSE file, API or package index; **[S]** vendor docs or README only; **[K]** memory; **[D]** the lab's earlier audit.

Limits that apply to every row:
- Advisory queries filter by package name; "none returned" is not "none exist".
- Transitive dependency licenses were not checked. This is not legal advice.
- Star counts are context only. One anomaly was seen and not used: `microsoft/agent-framework` reported only 424 stars through the API, unexplained.
- Version numbers move daily. Rows are a 2026-12-19 snapshot.
- Re-audit again at the start of each major phase, as `docs/reuse-policy.md` requires.

## 2. Changes since the last audit that alter decisions

| Finding | Source | Consequence |
|---|---|---|
| Hermes jumped v0.23.6 (2026-12-02, [D]) to v1.0.7 (2026-12-18) | [V] | Churn rating confirmed. Still REFERENCE. |
| Graphiti is now **1.0.1** (2026-12-17), breaking; 0.32.x gets security patches only; 1.0 requires explicit `group_id` on every read, write and delete; telemetry on by default; a high Cypher-injection advisory (GHSA-gg5m-55jj-8m5g) exists | [V] | Earlier "0.32.1" memory notes are stale. Defers to a later memory step. |
| Letta's Python server is retired; `letta-ai/letta-code` (TypeScript, Apache-2.0) is the live source | [V] | REFERENCE only, as before. Its Python PyPI version does not match GitHub tags; unresolved. |
| `langgraph-supervisor` and `langgraph-swarm` are archived; docs recommend subagents-as-tools | [V] | Do not adopt either. Build supervisor experiments from native LangGraph. |
| Pydantic AI now ships a native `Memory` capability (Markdown notebook, four tools, compare-and-swap writes, namespace chosen by application code, injected as a framed data block); it lives in the `pydantic/pydantic-ai` monorepo (the standalone harness repo is archived) | [V] cloned docs, v2.82.0 | A free native baseline exists for the memory phase. |
| Pydantic AI documents durable execution through Temporal, DBOS, Prefect, Hatchet, Restate and Lambda; one engine per agent | [V] | A DBOS comparison needs no change of framework. |
| Phoenix 23.2.0 released; lab pins 22.2.0 | [V] | Re-pin only with `tests/phase_06` rerun. |
| OTel GenAI conventions moved to `open-telemetry/semantic-conventions-genai` (v0.1.0, Development status) | [V] | Do not hard-code attribute names. |
| Hindsight now `hindsightai/hindsight` v1.3.3 (was 1.3.1 in [D]) | [V] | Still STUDY. |
| Lab's pinned `pydantic-ai-slim` is 2.74.0; latest is 2.82.0; LangGraph lock is 1.2.18 while 1.3.5 is released | [V] | Not a Phase 8A action (no dependency changes). Recommend a dated upgrade check as housekeeping before the next experiment phase. |

## 3. Mandatory repositories

| Repo | URL status | License (file read) | Last push / release | Verdict |
|---|---|---|---|---|
| NousResearch/hermes-agent | resolves | MIT + fork notice on Google OAuth client IDs; GitHub field NOASSERTION | 2026-12-19 / v1.0.7 | STUDY |
| truefoundry/trueforge | resolves | MIT | 2026-12-18 / trueforge-ui 0.190.0 | STUDY |
| future-agi/future-agi | resolves | Apache-2.0 root; proprietary `LICENSE-EE` on every `ee/` dir | not queried (weekly releases) / v1.68.0 (2026-12-16) | STUDY, DEFER |
| Tencent/LoopForge | resolves | MIT + third-party attributions (field NOASSERTION) | 2026-12-18 / v0.4.5 | STUDY |
| Panniantong/Agent-Reach | resolves | MIT | 2026-12-12 / v1.6.2 | REFERENCE |
| ANVEAI/ai-agent-patterns | resolves | CC0 text, no code | 2026-02-22 / none | REJECT as evidence |
| OpenSourceRadar (both URLs) | resolves; explore page client-rendered, unreadable | none stated | n/a | REFERENCE (aggregator) |

Per-repo architecture, dependency and security detail: [HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md) sections 1, 2 and 5. Future AGI: [FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md).

## 4. Agent frameworks (only what affects decisions)

| Project | Version / license [V] | Relevant facts | Decision |
|---|---|---|---|
| LangGraph | 1.3.5 (2026-12-18), MIT (lab locks 1.2.18) | Checkpointer durability modes; `interrupt`; docs recommend subagents-as-tools, handoffs, router, custom graph; Temporal plugin in public preview [S] | ADOPT (in lab) |
| Pydantic AI | 2.82.0 (2026-12-16), MIT (lab locks 2.74.0) | Durable engines (Temporal, DBOS, Prefect, Hatchet, Restate, Lambda); deferred tools; harness subagents/peers/sandbox backends (Docker, E2B, Modal, bubblewrap); some capabilities refuse durable mode | ADOPT (in lab) |
| OpenAI Agents SDK | 0.28.0 (2026-12-18), MIT; 1.0.0-alpha.7 exists | Handoffs, agents-as-tools, tool guardrails; **input guardrails run only for the first agent by default**; **tracing on by default, exported to OpenAI** (`OPENAI_AGENTS_DISABLE_TRACING=1`); Sandbox Agents | STUDY (read handoff and guardrail design; never run without disabling tracing) |
| Google ADK | v2.17.1 (2026-12-17), Apache-2.0 | Hierarchy, Sequential/Parallel/Loop agents, A2A, tool confirmation, container code executors | REFERENCE |
| Microsoft Agent Framework | python-1.29.0 (2026-12-18), MIT | Sequential/concurrent/handoff/group-chat/Magentic orchestration; checkpointing [S] | REFERENCE |

Rationale for not replacing or adding frameworks: the lab's value is the two-framework contrast, and both frameworks already document multi-agent, durable-engine and sandbox paths the lab has not exercised. A third framework adds a comparison axis without a new engineering question (principle 12).

## 5. Memory ecosystem

Details come from agent C's report; the lab's own probes are in `docs/research/AI_AGENT_MEMORY_STRATEGY.md` [D].

| Project | License / latest [V] | Storage | Contradiction and forgetting | Security notes | Decision |
|---|---|---|---|---|---|
| Pydantic AI `Memory` capability | MIT, in Pydantic AI 2.82.0 | file, in-memory, SQLite, Postgres | Delete tool; bounded text search; no consolidation or conflict logic | Namespace set by application code, not the model; compare-and-swap + idempotency key; framed data block | **ADOPT as baseline control** |
| LangGraph `BaseStore` | MIT, in LangGraph | namespaced keys, optional embedding index | Per-item TTL (only built-in forgetting seen) | Namespace from run config | **ADOPT as baseline control** |
| Graphiti | Apache-2.0, v1.0.1 | needs a graph DB (Neo4j, FalkorDB, Neptune+OpenSearch, embedded) | Bi-temporal validity; contradicted facts auto-invalidated, history kept; facts trace to source episodes (best provenance of the set) | Cypher-injection advisory (high); **telemetry on by default**; poisoning surface is episode ingestion; invalidation lets a later attacker episode supersede a true fact | ADAPT (later, conflict/poisoning study) |
| Hindsight | MIT, v1.3.3 | server + PostgreSQL/pgvector | Consolidation builds "observations" with evidence and proof count; no bi-temporal model | "Memory Defense" scans secrets/PII only, not poisoning; consolidation may amplify a poisoned fact; no auth by default [D]; first-party `hindsight-langgraph` and `hindsight-pydantic-ai` packages | STUDY |
| Mem0 | Apache-2.0, Python v2.2.1 | pluggable vector store (default Qdrant) + SQLite history | v3 algorithm is ADD-only; conflicts left to ranking | Cross-tenant advisory GHSA-5324-3w58-qpp2 (medium); **PostHog telemetry default on** (`MEM0_TELEMETRY`) | REFERENCE |
| LangMem | MIT, 0.0.30 (PyPI 2025-10-27), no GitHub releases | LangGraph store | Deletes default off; LLM-prompted consolidation | n/a | STUDY (prompts only) |
| Letta | Apache-2.0, `letta-code` v0.34.108 (TypeScript); Python server retired | agent harness | self-editing memory blocks, git-tracked context | n/a | REFERENCE |
| Hermes memory | MIT | two bounded Markdown files + SQLite FTS5 | frozen snapshot per session; write-time injection scan | n/a | STUDY (design) |

Benchmark claims were not accepted as evidence. Hindsight's LongMemEval 83.6-91.4% is vendor-reported; the "Virginia Tech reproduction" involves a paper co-author, so it is not independent. Mem0's 92.5 LoCoMo / 94.4 LongMemEval were measured on the managed platform with optimizations the open-source SDK lacks, and the Zep-vs-Mem0 LoCoMo dispute is contested both ways [S]. Scores from different vendors are not comparable. A memory phase must measure with the lab's own cases.

## 6. Evaluation, observability, protocols

See [FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md) for Future AGI, Phoenix and Inspect AI. Rows not covered there:

| Project | License / latest [V] | Notes | Decision |
|---|---|---|---|
| OpenTelemetry Python | Apache-2.0, 1.46.2 | In use | ADOPT |
| OpenInference | Apache-2.0, pushed 2026-12-18; pydantic-ai instrumentor v0.1.44, langchain (covers LangGraph) v0.1.94, mcp, openai-agents instrumentors exist | 0.x, breaking changes possible | ADOPT (in lab) |
| Inspect AI | MIT, 0.3.298 (2026-12-16) | tasks, scorers, sandboxes, logs, `agent_bridge()`, `inspect_evals` ports of agentdojo/agentharm/tau2/gaia/cybench | STUDY now; ADAPT in an isolated venv |
| AgentDojo | MIT, v0.1.35, last commit 2026-06-02 | Slow but alive; depends on langchain/openai/anthropic (why it is isolated) | ADAPT (done) |
| tau2-bench | MIT, v2.0.0 | Still pins `litellm>=1.80.15,<1.82.7` (the lab's prior finding); advisories within that range not re-checked | DEFER |
| AG-UI | MIT; `ag-ui-protocol` 1.0.0; releases dated 2026-12-18 | Adapters exist for langgraph, pydantic-ai, a2a, crew-ai, openai-agents, strands, ADK, mastra | ADOPT SDK (in lab); adapters REFERENCE |
| MCP Python SDK | MIT, 2.4.0 (2026-12-18); 1.x at 1.30.0 | Many advisories; recent highs fixed in 2.2.0 / 1.30.0 (e.g. GHSA-qx49-fqc8-xw99, OAuth credentials sent to wrong authorization server). Use at least 2.2.0 (2.x) or 1.30.0 (1.x) | ADOPT when an experiment needs it, pinned at those floors, isolated, no remote servers |
| A2A / `a2a-sdk` | Apache-2.0, spec v1.0.1, SDK v1.4.1 | No advisories returned | STUDY, DEFER |

## 7. Durable execution engines

| Project | Facts | Decision |
|---|---|---|
| DBOS | Native support in Pydantic AI and the OpenAI Agents SDK docs; MIT per Phase 0 [D]; Pydantic AI compatibility matrix not read in depth | DEFER to the durable-execution phase, where it is the first candidate |
| Temporal | Pydantic AI and OpenAI SDK integrations; LangGraph plugin in public preview [S]; heavier operationally | DEFER (second candidate, only if DBOS cannot answer the question) |
| Prefect, Hatchet | Pydantic AI integrations | REFERENCE |
| Restate | BSL 1.1 [D] | REJECT (license) |

Pydantic AI's docs state operations run at least once, so idempotency must be keyed by `run_id`, `run_step` and `tool_call_id`. This is the same conclusion as the lab's Batch 8 finding that exactly-once was not observed.

## 8. Dependency and security implications of the recommendations

- No recommendation in Phase 8A changes any dependency now.
- Anything that arrives later enters an isolated environment (precedent: `.sim/venv-dojo`, `.sim/venv-agui`, `uvx` Phoenix) unless a compatibility check shows a clean resolve.
- Telemetry defaults to watch when a candidate is introduced: Future AGI (self-hosted telemetry including admin emails), Mem0 (PostHog), Graphiti (default on), OpenAI Agents SDK (tracing to OpenAI by default). The lab's policy already says tracing is off unless a process environment variable enables it; every candidate must be run with its telemetry disabled and verified at the network level before first use.
- Auto-instrumentation `.pth` files (traceAI) are incompatible with the lab's explicit tracing policy.
- Open tracked exception: `anyio` 4.15.1, GHSA-g36m-r6gw-cj73 (no fix at 2026-12-08 scan) [D]. Not re-scanned in 8A (no tooling run). Recheck at the next dependency review.

## 9. Not verified in Phase 8A

Hindsight and Graphiti conflict code; Mem0's benchmark repository; ADK resumability; Microsoft Agent Framework checkpointing; Pydantic AI DBOS compatibility matrix; Future AGI span attributes and `ee/` contents; whether Inspect's tau2 port avoids the litellm pin; TrueForge retry logic; whether Hermes can act as an MCP server.
