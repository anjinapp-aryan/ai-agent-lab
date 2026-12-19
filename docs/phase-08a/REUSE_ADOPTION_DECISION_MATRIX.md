# Reuse and Adoption Decision Matrix

Phase 8A, 2026-12-19. Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Evidence and caveats per row: [OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md](OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md), [HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md](HERMES_TRUEFORGE_ARCHITECTURE_COMPARISON.md), [FUTURE_AGI_EVALUATION_COMPARISON.md](FUTURE_AGI_EVALUATION_COMPARISON.md). Phases referred to: [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md).

**No row below changes a dependency in Phase 8A.** "ADOPT" means a decision for the phase named, subject to that phase's fresh reuse audit. Decision vocabulary: ADOPT directly use; ADAPT reuse selected code or implementation; COMPOSE combine with existing components; STUDY learn architecture and patterns; REFERENCE docs and concept only; REJECT unsuitable; DEFER revisit on a named trigger.

## 1. Summary matrix

| Project | License [V] | Decision | Phase | One-line reason |
|---|---|---|---|---|
| LangGraph | MIT | ADOPT (in lab) | all | Core of the comparison; keep |
| Pydantic AI | MIT | ADOPT (in lab) | all | Core of the comparison; keep |
| OpenAI Agents SDK | MIT | STUDY | 11 | Handoffs, tool guardrails; tracing on by default exports to OpenAI, so never run un-hardened |
| Google ADK | Apache-2.0 | REFERENCE | 11, 12 | Hierarchy, code executors; no new lab question |
| Microsoft Agent Framework | MIT | REFERENCE | 11 | Orchestration patterns; a third framework adds an axis, not a question |
| Hermes Agent | MIT + notice | STUDY | 10, 11, 12 | Compression, memory files, skills lifecycle, repetition guard, SECURITY.md; monolithic, 4,000 files, exact-pinned stack |
| TrueForge | MIT | STUDY | 11, 12 | Sticky approvals, sandbox-provider abstraction, tool-result offload; a server product, not a component |
| Future AGI platform | Apache-2.0 + proprietary `ee/` | STUDY, DEFER | 8 | Open-core; differentiators in `ee/`; telemetry default-on; overlaps Phoenix |
| Future AGI SDKs (traceAI, agent-learning-kit) | Apache-2.0 | REFERENCE | 8 | `.pth` auto-instrumentation conflicts with explicit tracing policy |
| LoopForge | MIT + attributions | STUDY | 11 | Workflow with approval gates; Go, orchestrates coding CLIs, wrong layer |
| Agent-Reach | MIT | REFERENCE | 12 | Negative example: installs scrapers, stores cookies, agent runs `install.md` |
| ai-agent-patterns | CC0 text only | REJECT | none | One commit, no code, product promotion |
| OpenSourceRadar | n/a | REFERENCE | none | Aggregator; explore page unreadable |
| Hindsight | MIT | STUDY | 10 | Only if baseline fails; server + Postgres; self-reported benchmarks |
| Mem0 | Apache-2.0 | REFERENCE | 10 | ADD-only conflicts, default-on PostHog telemetry, cross-tenant advisory |
| Letta | Apache-2.0 | REFERENCE | 10 | Python server retired; TypeScript harness |
| Graphiti | Apache-2.0 | ADAPT (conditional) | 10 | Only engine with explicit bi-temporal invalidation and strong provenance |
| LangMem | MIT | STUDY | 10 | Read prompts; no releases, slow |
| Pydantic AI `Memory` capability | MIT | ADOPT as baseline | 10 | Native, namespace set by application, no new dependency expected |
| LangGraph `BaseStore` | MIT | ADOPT as baseline | 10 | Native; per-item TTL is the only built-in forgetting seen |
| Arize Phoenix | ELv2 | ADOPT (optional local viewer, in lab) | 8+ | Integrated and tested; local use only |
| OpenTelemetry Python | Apache-2.0 | ADOPT (in lab) | all | Standard |
| OTel GenAI conventions | Apache-2.0 | STUDY | 8 | Status Development; do not hard-code names |
| OpenInference | Apache-2.0 | ADOPT (in lab) | all | Instrumentors for both frameworks |
| Inspect AI | MIT | STUDY then ADAPT | 8 | Fills the evaluation gap; no server |
| AgentDojo | MIT | ADAPT (done) | 8, 11 | Keep isolated; private-method dependency known |
| tau2-bench | MIT | DEFER | 8 | litellm pin conflict |
| AG-UI | MIT | ADOPT SDK (in lab); adapters REFERENCE | 13 | Server authority rule stands |
| MCP Python SDK | MIT | ADOPT when needed | 12 | Pin at least 2.2.0 (2.x) or 1.30.0 (1.x), isolated |
| A2A and a2a-sdk | Apache-2.0 | STUDY, DEFER | 13 | Only if multi-agent results demand cross-process |
| DBOS | MIT [D] | ADOPT candidate (first) | 9 | Native Pydantic AI and OpenAI SDK integration |
| Temporal | MIT [D] | DEFER | 9 | Only if DBOS cannot answer the question |
| Prefect, Hatchet | per upstream | REFERENCE | 9 | Documented integrations only |
| Restate | BSL 1.1 [D] | REJECT | none | License |
| `langgraph-supervisor`, `langgraph-swarm` | per upstream | REJECT | none | Archived; docs recommend tool pattern |
| Sandbox providers (Docker; Pydantic AI harness backends; Daytona; E2B; Modal) | varies | DEFER choice | 12 | Choose with a fresh audit; compose, never build |

## 2. Required detail for every ADOPT / ADAPT / COMPOSE recommendation

| Project | Exact capability | Exact component | License | Dependency impact | Security implications | Integration effort | Replaces or complements | Why reuse beats building |
|---|---|---|---|---|---|---|---|---|
| Inspect AI | Reproducible evaluation: datasets, scorers, logs, sandboxes, benchmark ports | `inspect-ai` package and `inspect_evals` (agentdojo, agentharm) | MIT | Own venv (needs Python 3.11.5+; provider SDKs); lab lockfile unchanged | `agent_bridge()` runs agent and tools in the Inspect process with host access, docs warn against adversarial models; bridge reroutes model calls so wire envelope differs; no native OTel export | M | Complements `evaluate.py` and `run_eval.py` (keep as the deterministic scorer); does not replace tracing | Repo rule forbids building an eval framework; Inspect provides variance, logs and comparison for free |
| AgentDojo (existing) | Prompt-injection benchmark | `agentdojo` at pinned commit via `dojo_bridge.py` | MIT | `.sim/venv-dojo`, already isolated | Private method dependency; native security check reads final state only | done | Complements ledger-based checks | Task suite is large and maintained |
| DBOS | Durable execution engine | `dbos` + Pydantic AI's DBOS integration | MIT [D; re-verify at Phase 9 audit] | Likely own venv; Pydantic AI allows one engine per agent; tracing is process-global | At-least-once; tool bodies re-run; Postgres/SQLite state holds workflow data | M to L | Complements Batch 8 fixture; may make parts of it redundant | Hand-built store has known limits (single host, pickle, no exactly-once); an engine is the REUSE answer |
| Pydantic AI `Memory` capability | Baseline long-term memory | `Memory` capability in `pydantic-ai` monorepo (2.82.0) | MIT | Possibly none beyond a version bump; to check at Phase 10 audit | Namespace by application code; compare-and-swap; framed data block; text search only | S | Complements `learning_agent` sample (replaces it as the teaching reference) | Native control; needed to judge whether any engine adds value |
| LangGraph `BaseStore` | Baseline long-term memory | `langgraph.store` | MIT | None (in lab) | Namespace from run config | S | Complements | Same |
| Graphiti (conditional) | Temporal knowledge graph memory | `graphiti-core` 1.x with a graph DB | Apache-2.0 | Isolated environment plus Neo4j/FalkorDB or embedded; own LLM calls | Advisory GHSA-gg5m-55jj-8m5g (Cypher injection, high); telemetry default-on; every call needs `group_id`; poisoning via episode ingestion | L | Complements baseline; no overlap with lab code | Contradiction and provenance logic is exactly what the lab would otherwise be tempted to build |
| Phoenix (existing) | Local trace viewer | `arize-phoenix` via `uvx` | ELv2 | Outside lockfile | Forged `Host` header accepted; loopback only; local use only | done | Complements OTLP export | Already integrated; re-pin only with tests |
| OpenTelemetry, OpenInference (existing) | Tracing | `opentelemetry-sdk`, OTLP exporter, `openinference-instrumentation-*` | Apache-2.0 | In lockfile | Redaction wrapper in place | done | n/a | Standard |
| AG-UI SDK (existing) | Agent-to-client event types and encoder | `ag-ui-protocol` 1.0.0 | MIT | In lockfile | Upstream `editedArgs` weakness handled by server authority | done | Complements `lab7` | Official types |
| MCP Python SDK | MCP client and local test servers | `mcp` at least 2.2.0 (2.x) or 1.30.0 (1.x) | MIT | Isolated venv; check compatibility with lab pins first | Many past advisories, including highs; tool descriptions and results are untrusted | M | Complements tool-security tests | Policy forbids building MCP |
| LangGraph, Pydantic AI (existing) | Frameworks | n/a | MIT | in lockfile | Upgrades (1.2.18 to 1.3.5; 2.74.0 to 2.82.0) are a separate decision | n/a | n/a | Core of the lab |

Items marked STUDY, REFERENCE, DEFER need no integration plan; the trigger for each DEFER is in the summary table's reason column.

## 3. Rejected and why (evidence)

| Item | Evidence |
|---|---|
| ai-agent-patterns | One commit, 0 stars, README and CC0 text only, promotes the owner's product [V] |
| Restate | BSL 1.1 [D] |
| `langgraph-supervisor`, `langgraph-swarm` | Archived; supervisor README itself recommends the tool pattern [V] |

## 4. Anything "ADOPT" that is a trap if done carelessly

- OpenAI Agents SDK: tracing on by default to OpenAI. Study without running, or set `OPENAI_AGENTS_DISABLE_TRACING=1` and verify no egress.
- Mem0 and Graphiti: default-on telemetry. Disable and verify at network level before any run.
- Future AGI self-hosted: sends admin emails by default; `.pth` auto-instrumentation in traceAI.
- Hermes: `curl | bash` install, skills as in-process executable Python, exact pins that conflict with the lab's `openai`.
- Agent-Reach: PyPI name `agent-reach` is not this project; stores logins and cookies.
