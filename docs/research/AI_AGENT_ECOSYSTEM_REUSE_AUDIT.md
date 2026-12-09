# AI Agent Ecosystem: Open-Source Reuse Audit

Status: research only. No lab source, test, dependency or lock file was changed. Nothing was installed into the lab environment, committed, pushed or deployed. All clones and virtual environments were disposable and outside the repository.

Inspection date: 2026-12-07. Repository heads, releases and counts were read that day and drift quickly.

Companion documents:

- [Adoption matrix](AI_AGENT_ECOSYSTEM_ADOPTION_MATRIX.md)
- [Memory strategy](AI_AGENT_MEMORY_STRATEGY.md)
- [Observability strategy](AI_AGENT_OBSERVABILITY_STRATEGY.md)
- [AG-UI adoption strategy](AI_AGENT_AGUI_ADOPTION_STRATEGY.md)

## Evidence tags

| Tag | Meaning |
|---|---|
| L1 | README, documentation or repository metadata inspected |
| L2 | Source implementation inspected |
| L3 | Upstream tests executed |
| L4 | Example or probe executed independently |
| L5 | Compatibility or integration verified against the lab agents |

`[K]` marks a statement from memory or estimate that was not checked. A level applies to the specific behaviour named, not to the whole project.

All executed probes used **scripted models**. The memory probes also used a lexical (hashed bag-of-words) stand-in for embeddings. They show storage and protocol mechanics only. They say nothing about extraction quality, retrieval quality or model behaviour.

## 1. Executive summary

**Verdict: GO WITH LIMITATIONS.** The ecosystem covers every capability area asked about. Nothing audited justifies replacing LangGraph or Pydantic AI, and nothing justifies a BUILD.

Main results:

1. **Fix the lab's own pins first.** `pydantic-ai-slim` 2.62.0 falls inside nine published advisory ranges (eight fixed in 2.66.0, one in 2.74.0). `opentelemetry-api` 1.45.1 has one moderate advisory fixed in 1.45.2. This was not changed here (section 8).
2. **AG-UI works with both lab agents** through upstream adapters, unmodified (L5). Default settings are unsafe for approval-gated tools: through the Pydantic AI adapter a client rewrote approved arguments (5 shown, 5000 executed), replayed an approval and invented one. Server-held history stops all three but still honours edited arguments sent with the approval. Upstream documents this trust model.
3. **Observability: extend nothing, replace nothing.** The lab's OpenTelemetry + OpenInference setup already emits agent, model and tool spans, and a local Phoenix server ingested them from both agents (L5).
4. **Memory: Hindsight as the primary experimental engine, Mem0 as the contrast**, both isolated from the lab environment, after a no-new-dependency baseline using LangGraph's store and Pydantic AI message history. Neither engine resolved a contradiction in the configurations probed.
5. **Hermes Agent and Agent Beacon are reference material.** Neither is a library that composes with the lab agents.
6. **Letta's server repository is retired.** The Phase 0 entry is outdated; active code moved to `letta-ai/letta-code` (TypeScript).

## 2. Existing lab capabilities

Read from the repository at commit `0078818`.

| Capability | Where | Keep |
|---|---|---|
| Same agent on two frameworks, shared tools and scorer | `phase-01/common/lab_common/` | Yes |
| Framework-neutral result: `RunResult`, `ToolCallRecord` (partial trajectory retained on failure) | `lab_common/dataset.py` | Yes |
| Three-vantage trajectory recorder (wire, tool, framework) | `phase-03/common/lab3/trajectory.py` | Yes |
| Scripted wire transport and scripted models | `lab2.wire`, `tests/phase_01/conftest.py` | Yes |
| OpenTelemetry + OpenInference tracing | `lab_common/tracing.py` | Yes |
| Durable approval record, argument digest, claim/complete, idempotency ledger | `lab3/approvals.py`, `b8_worker.py` | Yes. No audited project replaces it |
| AgentDojo adapter through a separate environment | `phase-03/sim/`, `lab3/dojo_adapter.py` | Yes. It is the template for isolating heavy candidates |

Note: `CLAUDE.md` says `run()` returns no tool calls after a failed run. The current agent code retains the partial trajectory (Batch 9.1). The note is stale. It was not edited. (Corrected in Phase 5.)

## 3. Mandatory projects

### 3.1 Hermes Agent

`NousResearch/hermes-agent`, MIT, head `48d9f38224`, release v0.23.6 (2026-12-02). PyPI still serves 0.19.0.

Activity is extreme: about 20,000 commits in 30 days, 20,217 open issues and 34,370 open pull requests. Treat any file path or behaviour here as short-lived. Last 30 completed CI runs on main: 15 success, 8 skipped, 7 cancelled.

| Area | Finding | Level |
|---|---|---|
| Execution loop | `agent/conversation_loop.py`, `turn_retry_state.py`, `retry_utils.py` | L2 |
| Repeated-call detection | `agent/repetition_guard.py`; 9 tests passed. Neither lab framework does this by default | L3 |
| Persistent sessions and session search | SQLite state with FTS5 search (`tools/session_search_tool.py`); 97 tests passed | L3 |
| Memory | Two bounded Markdown files (`MEMORY.md` 2,200 characters, `USER.md` 1,375), injected as a frozen snapshot at session start; writes are scanned for injection patterns. Tests: 62 passed, 3 failed, 1 skipped on Windows (cause not diagnosed) | L3 |
| External memory providers | An abstract `MemoryProvider`, one active at a time. No concrete provider was found in `plugins/memory/` at this commit | L2 |
| Context compression | Large `agent/context_compressor*.py` family; `test_context_compressor.py` 299 passed | L3 |
| Skills | Skill manager, linter, guard, provenance, usage tracking; 3 provenance tests passed | L3 (provenance only) |
| Self-improving skills | `agent/curator.py`: idle-triggered lifecycle transitions, may fork an agent to patch skills; archives, never deletes | L2 |
| Tool registry and toolsets | `tools/registry.py`, `toolsets.py` | L2 |
| MCP | `tools/mcp*` | L2 |
| Scheduling | Large `cron/` package with claims and missed-run handling | L2 |
| Approval | `approval/` package with command threat patterns and rules. Whether approval is bound to exact arguments was not tested | L2 |
| Sandbox / remote execution | Only `base.py` and `local.py` were present in `tools/environments/`; remote backends were not located | L2 |
| Telemetry | Shared metrics default to `enabled: False`, `send: False` | L2 |

**Independent reuse:** poor. Modules import Hermes-specific home, configuration and registry modules, and the project installs its own pinned stack (`openai` 2.54.0 observed, against the lab's 3.39.0). **Decision: REFERENCE.** Read the compressor, repetition guard, session search and skill lifecycle.

Security: three published advisories (two high), including host command execution by an allowed chat user, all with fixed versions at or below 0.23.4.

### 3.2 AG-UI

`ag-ui-protocol/ag-ui`, MIT, head `5134ca206a`, dated releases (latest 2026-12-03). Python SDK `ag-ui-protocol` 1.0.0; `ag-ui-langgraph` 0.1.0. It is a protocol and adapters, not an execution framework.

Tests executed: Python SDK 268 passed; LangGraph integration 930 passed, 3 skipped (L3). Integration with both lab agents verified (L5). Six published advisories, all with fixes; one high one in `ag-ui-langgraph` below 0.0.48.

**Decision: REUSE the protocol and adapters, with mandatory settings.** Detail in the [AG-UI document](AI_AGENT_AGUI_ADOPTION_STRATEGY.md).

### 3.3 Agent Beacon

`Asymptote-Labs/agent-beacon`, MIT, head `6295164774`, v1.3.71. Written in Go. About 770 commits in 30 days; last 30 CI runs on main all succeeded. No published advisories, which for a six-month-old project is not evidence of safety.

It records sessions of **coding-agent products** (Claude Code, Cursor, Codex and others) through their hooks, plugins and OTLP export. It is not a library for LangGraph or Pydantic AI.

| Area | Finding | Level |
|---|---|---|
| Event model | Documented normalized schema. Two useful ideas: `harness.collection_method` (how the event was obtained) and `event.fidelity` (`observed` or `inferred`) | L1 |
| Storage | Local JSONL (`~/.beacon/endpoint/logs/runtime.jsonl`), memory in SQLite `memory.db` | L1 |
| Memory | Trace to candidate to human approve/reject/supersede to Agent Skill. Scoped per project | L1, source present L2 |
| Evaluator for memory candidates | The default calls an external service (`api.typesafe.ai`) with an API key. Candidates can also be written by hand | L2 |
| MCP | A local read-only server over stdio or loopback; a separate cloud MCP | L1 |
| Replay | A timeline view of recorded events. No deterministic re-execution was found | L1 |
| Python SDK | None found; `packages/` holds a TypeScript SDK | L2 |

**Local-only operation: not verified by execution.** Docker was not running and the binary was not run on the host. From source and documentation:

- Interactive setup **preselects Beacon Cloud**. Confirming it starts forwarding sessions. "Local" must be chosen explicitly.
- CLI product telemetry to `https://beacon.sh/ingest` (PostHog) is **on by default** in user mode. `BEACON_TELEMETRY=0` or `DO_NOT_TRACK=1` turns it off. The source comment says it carries no session content.
- Setup also installs skills into `~/.agents/skills` and `~/.claude/skills` unless turned off, and edits harness configuration.

Do not install it on a machine with sensitive sessions without a network-isolated trial first.

The supplied radar page (opensourceradar-kappa.vercel.app) reports 4,141 stars, momentum 65.2, "Persistence: Not sustained", 65% of 30-day growth in the last 7 days. It gives no license, feature list or quality measure and states no formula on the page. **It was given zero weight in every score.**

**Decision: REFERENCE** (event vocabulary, review-before-promote memory workflow).

### 3.4 Hindsight

`vectorize-io/hindsight` now redirects to **`hindsightai/hindsight`**. MIT (copyright line still "Vectorize AI, Inc."), head `5e10fda1f3`, v1.3.1 (2026-12-02). About 395 commits in 30 days; 199 open issues; 26 of the last 30 CI runs on main succeeded, 4 failed.

Executed natively on Windows with its embedded PostgreSQL (`pg0-embedded`), a scripted LLM, lexical stand-in embeddings, rank-fusion reranking and observations disabled (L4). Results are in the [memory document](AI_AGENT_MEMORY_STRATEGY.md). Upstream tests were not run.

| Area | Finding | Level |
|---|---|---|
| Retain, recall | Work offline with a scripted model | L4 |
| Reflect, consolidation, observations, mental models | Present; not executed | L2 |
| Entities, temporal fields, provenance, invalidation | Fields present on stored memories; invalidation removed a fact from recall | L4 |
| MCP | Server code present | L2 |
| LLM dependency | Needed for retain and reflect. A `chunks` mode stores without an LLM | L2 |
| Storage | PostgreSQL with pgvector, embedded or external | L4 |
| Authentication | None by default: any bank id was readable without a credential | L4 |
| Local models | Defaults: `BAAI/bge-small-en-v1.5` (MIT), `hindsight-ai/hs-rerank-1` (MIT), knowledge-bank `google/embeddinggemma-2` (Apache-2.0), tags read from Hugging Face. Local ML needs PyTorch; not installed | L1 |
| Benchmarks | The README claims state-of-the-art LongMemEval and says third parties reproduced it. **Not verified** | L1 |

### 3.5 Mem0

`mem0ai/mem0`, Apache-2.0, head `cae3d8cda8`, v2.2.1 (2026-09-25). Only 6 commits on the default branch in 30 days and no release since September; 614 open issues, 507 open pull requests.

Executed offline with embedded Qdrant and SQLite history (L4). Upstream `tests/memory`: 389 passed, 1 failed (a notice-wrapper test) (L3).

| Area | Finding | Level |
|---|---|---|
| Extraction | One additive LLM call per `add`. In the probe each request was about 36,000 characters of JSON (roughly 9,000 tokens, an estimate) | L4 |
| Deduplication | Exact text hash only. A paraphrase was stored again | L4 |
| Updates and contradictions | `add` does not update or delete older facts; explicit `update` records history | L4 |
| Graph memory | External graph stores were **removed** from the open-source SDK in v2.0.0; "graph memory" is now built-in entity linking | L1/L2 |
| Vector store | Embedded Qdrant by default; many optional back ends | L4 |
| Self-hosted server | `server/` with Docker Compose; not run | L1 |
| Telemetry | PostHog **on by default**; `MEM0_TELEMETRY=False` | L2 |
| Benchmarks | The README states the published scores reflect the **managed platform**, and the harness lives in another repository. Not verified | L1 |

One published advisory (medium, cross-tenant conversation leak) with fixed versions; 2.2.1 is not in the stated ranges. Open issues report, unverified here, an admin-gate bypass in the self-hosted server (#8113), a CLI filter that drops `--user-id` (#8117) and deletions leaving per-entity data (#7226).

## 4. Additional projects

| Project | Why looked at | Outcome | Level |
|---|---|---|---|
| OpenTelemetry + OpenInference | Already in the lab | Keep | L5 |
| Arize Phoenix 22.1.0 | Local trace viewer | Ingested lab spans. ELv2 license | L5 |
| Langfuse | Planned export target | Self-host compose needs web, worker, gateway, ClickHouse, MinIO, Redis and PostgreSQL. Defer | L1 |
| Graphiti 0.32.1 | Temporal graph memory | Unit tests: 1,124 passed, 11 failed, 1 error, 7 skipped. Embedded `relate` back end now exists. Telemetry on by default (`GRAPHITI_TELEMETRY_ENABLED=false`) | L3 |
| LangMem 0.0.30 | LangGraph-native memory tools | Store tools probed (L4). Upstream tests: 30 passed, 27 failed offline, cause not diagnosed. No PyPI release since 2025-10 | L4 |
| Letta | Agent memory server | Main branch reduced to 12 files; active code is `letta-code` | L1 |
| Cognee | Knowledge management | Three 2026 advisories, one critical and one high remote code execution. Defer | L1 |
| MemOS, supermemory | Memory | Not meaningfully ahead of the shortlisted engines; not inspected further | L1 |
| basic-memory | Local Markdown knowledge | AGPL-3.0. Excluded for reuse | L1 |
| Agent Skills (`agentskills/agentskills`) | Portable skill format | Apache-2.0 spec; no commits in 30 days. Reuse the format when skills are studied | L1 |
| Inspect AI | Evaluation | Already audited and run in the simulation audit | L1 here |
| DSPy | Prompt and program optimisation | Relevant to "continuous improvement"; defer | L1 |
| MCP Python SDK 2.3.0 | Tools | Twelve advisories, nine high; use only a current version | L1 |
| a2a-python 1.4.0 | Agent-to-agent | Defer to the planned phase | L1 |
| OpenAI Agents SDK, Google ADK | Loop and session design | Reference only, unchanged | L1 |
| LLMLingua | Prompt compression | Last release 2024-04. Defer | L1 |
| OpenLLMetry, Opik | Observability | Duplicate OpenInference and Phoenix | L1 |
| Presidio, garak, promptfoo, DeepEval | Redaction, red-teaming, eval | Keep as later candidates | L1 |
| E2B | Execution isolation | Hosted-first; defer | L1 |
| Daytona, LLM Guard | Isolation, filtering | **Archived.** Do not adopt | L1 |

Multi-agent communication needs no new choice: MCP, A2A and AG-UI cover tool, agent and user edges respectively.

## 5. Architecture analysis

The useful split is by boundary, and each boundary already has a candidate that leaves the agent loop alone:

```
user interface  <-- AG-UI events -->  [ adapter at the edge ]
                                          |
        LangGraph agent  |  Pydantic AI agent      (unchanged loops)
                                          |
   tool-boundary gate (lab application code: approval, authorization, idempotency)
                                          |
   memory service (separate process, thin client)      OTel spans --> local viewer
```

Rules this implies:

1. An adapter translates; it never becomes the source of truth. `RunResult` stays the comparison contract.
2. Anything heavy runs in its own environment or process, as AgentDojo already does.
3. Approval and authorization stay at the tool boundary. Neither a protocol nor a memory engine changes that.
4. Retrieved memory is untrusted input. Both engines probed stored an injection string verbatim.

Hermes shows the opposite style: one integrated product owning loop, state, memory, skills, scheduling and channels. It is worth reading and not worth embedding.

## 6. Feature comparison

| Need | Lab today | Best candidate | Gain |
|---|---|---|---|
| Frontend streaming and approval UI | none | AG-UI adapters | Large |
| Local trace browsing | console spans | Phoenix | Moderate, cheap |
| Long-term memory | none | Hindsight, Mem0 | Large |
| Context compression | none | LangGraph and Pydantic AI native hooks first `[K]`; Hermes as reference | Moderate |
| Repeated-call detection | none by default in either framework | Hermes `repetition_guard` as reference | Learning |
| Session search | none | Hermes (SQLite FTS5) as reference | Learning |
| Skill format and lifecycle | none | Agent Skills spec; Hermes curator and Beacon review flow as reference | Learning |
| Durable approval | application code | none better | none |
| Session replay (re-execution) | scripted wire transport | none found in the audited projects | none |
| Evaluation | scorer, AgentDojo | Inspect AI | already decided |

## 7. License audit

GREEN: cleared for the proposed local learning scope. YELLOW: open license, dependency, security or maintenance question. RED: unacceptable.

| Project | Code license (file read) | Other terms | Gate |
|---|---|---|---|
| Hermes Agent | MIT | Many `optional-skills/*` carry their own license files; not reviewed | YELLOW |
| AG-UI | MIT (root, `docs`, `apps/dojo`, integrations) | One integration is Apache-2.0 / UPL; not in scope | GREEN |
| Agent Beacon | MIT | Bundles LiteLLM pricing data with its own license file; `docs/LICENSE` is Mintlify's | YELLOW |
| Hindsight | MIT | Control-plane fonts license; model weights tagged MIT / Apache-2.0 | GREEN |
| Mem0 | Apache-2.0 | Integration folders have own licenses | GREEN |
| Graphiti | Apache-2.0 | Contributions require a CLA | GREEN |
| LangMem | MIT | | GREEN |
| Phoenix | **Elastic License 2.0** | No hosted or managed service for third parties; not OSI open source | YELLOW |
| Langfuse | MIT outside `ee/` directories | `ee/` separately licensed | YELLOW |
| basic-memory | AGPL-3.0 | | RED for reuse |
| OpenTelemetry, OpenInference, Inspect AI, MCP SDK, a2a-python | per Phase 0 | not re-read | GREEN `[K]` |

Transitive dependency licenses and bundled benchmark datasets were **not** audited. No commercial restriction was found beyond the rows above. This is not legal advice.

## 8. Security audit

### 8.1 The lab's current pins

The 72 locked packages were queried against OSV and, for the agent frameworks, against GitHub repository advisories. OSV reported only the OpenTelemetry item; GitHub's ranges report more, so **do not rely on OSV alone here**.

| Package | Advisory | Severity | Fixed in | Relevance to the lab |
|---|---|---|---|---|
| pydantic-ai-slim 2.62.0 | GHSA-m5vj-8mcw-82qx | high | 2.66.0 | Local web fetch; not used |
| | GHSA-4cj4-hgwf-4hc4 | medium | 2.66.0 | Tool results rebuilt as file downloads on history reload. Relevant to memory work |
| | GHSA-r879-rxgj-3g75 | medium | 2.66.0 | UI adapters. Relevant if AG-UI is adopted |
| | GHSA-jp94-mmr3-2pvv | medium | 2.66.0 | Embedding headers recorded in traces. Relevant to memory work |
| | GHSA-484x-x9m4-62cj, GHSA-7494-925c-rrxv, GHSA-5fj9-5pjw-vpwc | medium | 2.66.0 | Not used today |
| | GHSA-5ppx-9jq6-6pmw | low | 2.66.0 | Not used |
| | GHSA-gm2p-369w-rcgv | low | 2.74.0 | Not used |
| opentelemetry-api 1.45.1 | GHSA-mf5v-w3w3-f6cg | medium | 1.45.2 | Trace header parsing |

A tenth range (GHSA-2jrp-274c-jhv3) matches only because the published range has no upper bound while the fix is 1.56.0; it is treated as not applicable.

**Recommendation:** plan a separate, approved upgrade to `pydantic-ai-slim` 2.74.0 or later and `opentelemetry-api` 1.45.2 or later, with the full test suite and the Phase 1 to 3 behavioural claims re-checked.

### 8.2 Candidates

- Disposable environments for Mem0, Graphiti, Hindsight, LangMem and Phoenix returned no OSV findings beyond the OpenTelemetry item (LangMem environment, inherited from the lab pins).
- Default-on telemetry: Mem0, Graphiti, Agent Beacon CLI, Langfuse self-host (`TELEMETRY_ENABLED` defaults true). Phoenix was run with `PHOENIX_TELEMETRY_ENABLED=false`. Disable explicitly. Outbound traffic was **not** captured, so "no egress" is not claimed for any project.
- Default-open services: Hindsight API without authentication. Bind to loopback.
- Cognee: recent critical and high advisories. Phoenix: one critical advisory, fixed in 15.7.0.
- AG-UI trust model: see the AG-UI document.
- Memory poisoning: stored verbatim by Mem0 and Hindsight. Hermes scans memory writes for patterns, which reduces but does not remove the risk.

## 9. Stability and testing

| Project | Tests run here | Result |
|---|---|---|
| AG-UI Python SDK | unittest | 268 passed |
| AG-UI LangGraph integration | pytest | 930 passed, 3 skipped |
| Mem0 `tests/memory` | pytest | 389 passed, 1 failed |
| Graphiti unit tests | pytest (integration excluded) | 1,124 passed, 11 failed, 1 error, 7 skipped |
| LangMem | pytest | 30 passed, 27 failed |
| Hermes, five files | pytest | 470 passed, 3 failed, 1 skipped |
| Hindsight, Beacon, Phoenix, Langfuse | not run | |

Failures were not diagnosed to a root cause; several are likely environmental (Windows, missing keys or servers) but that is not established. Coverage percentages were not measured anywhere. Documentation quality was judged informally and is not scored separately.

## 10. Cost analysis

| Project / feature | Category | Setup | Recurring software | Inference | Embeddings | Storage | Hosting |
|---|---|---|---|---|---|---|---|
| AG-UI adapters | FREE | hours | 0 | the agent's own | 0 | 0 | local |
| OTel + OpenInference | FREE | in place | 0 | 0 | 0 | 0 | 0 |
| Phoenix local | FREE | under 1 hour | 0 | 0 (its LLM evals cost) | 0 | small SQLite file | local |
| Langfuse self-host | FREE (operationally heavy) | days `[K]` | 0 | 0 | 0 | several stores | local containers |
| Hindsight | FREE WITH LOCAL MODEL, or FREE TIER / external API | half a day | 0 | per retain and reflect | local model or API | PostgreSQL | local |
| Mem0 library | same | hours | 0 | per `add` | local model or API | files | local |
| Graphiti | same | a day `[K]` | 0 | several calls per episode `[K]` | yes | graph store | local |
| LangMem | FREE WITH EXTERNAL API or local | hours | 0 | per managed write | optional | LangGraph store | local |
| Beacon local | FREE (evaluator is a paid-style external API) | hours | 0 | optional | 0 | JSONL | local |
| Hermes | FREE WITH EXTERNAL API or local | a day `[K]` | 0 | all turns | optional | SQLite | local |

Two cost cautions. The lab's free provider tier has a daily token limit (`CLAUDE.md`: 200,000 per model). At about 9,000 tokens per Mem0 write that is on the order of twenty writes a day (estimate). Hindsight's probe requests were about 16,000 characters per retain, smaller but not free. Deterministic experiments should therefore use scripted models, with small live runs for quality only.

## 11. Resource requirements

Host observed: Windows 11, 20 logical processors, about 32 GB RAM, NVIDIA RTX 5060 Ti, no Ollama installed, **about 19 GB free on C: and 6 GB on D:**. Disk is the binding constraint.

| Item | Measured disk | RAM / CPU / GPU |
|---|---|---|
| Mem0 environment | 107 MB | modest `[K]`; no GPU |
| Hindsight slim environment | 1.1 GB plus 181 MB embedded PostgreSQL | not measured; local ML adds PyTorch (several GB `[K]`); GPU optional |
| Graphiti environment | 109 MB | graph store extra |
| Phoenix environment | 524 MB | not measured; no GPU |
| AG-UI additions | a few small packages | none |
| Local LLM (not installed) | several GB per model `[K]` | GPU recommended |

RAM and CPU were not measured; operational complexity: AG-UI and Phoenix low, Mem0 low, Hindsight medium, Graphiti medium to high, Langfuse high.

## 12. Framework compatibility

The twelve questions, answered per promising capability.

| Question | AG-UI | Phoenix | Hindsight | Mem0 | LangMem | Hermes parts | Beacon |
|---|---|---|---|---|---|---|---|
| Lab already has it | no | partly (spans) | no | no | no (store unused) | no | partly (recorder) |
| More mature than ours | yes | yes (viewer) | yes | yes | yes | yes | different scope |
| No upstream changes | yes | yes | yes | yes | yes | no | yes |
| Both frameworks | yes (L5) | yes (L5) | yes over HTTP (not integrated) | yes as a function (not integrated) | LangGraph-centred | no | no |
| Needs adapter | upstream ones | none | thin tool or hook | thin tool or hook | LangGraph only | rewrite | OTLP mapping, untested |
| Dependency conflict with lab pins | upgrades `langchain-core` to 1.9.2; adds `langchain` | none (separate process) | client none; server conflicts (`tenacity`) | **yes** (`protobuf<7`) | none | **yes** | none (Go binary) |
| Isolated environment | possible, usually in-process | yes | yes | yes | yes | yes | yes |
| Offline | yes | yes (L4) | yes with local or scripted models | same | same | partly | claimed, unverified |
| Preserves `RunResult` and recorder | yes (L5) | yes (L5) | expected, untested | expected, untested | expected, untested | not applicable | expected, untested |
| Improves learning | high | moderate | high | high | moderate | high as reading | moderate as reading |
| Duplicates | no | partly Langfuse | no | overlaps Hindsight | overlaps both | overlaps frameworks | overlaps tracing |
| Smallest integration | one script per framework | one env var / endpoint | local server + two tools | two functions in a separate env | two tools | none | none |

## 13. Memory strategy

See [AI_AGENT_MEMORY_STRATEGY.md](AI_AGENT_MEMORY_STRATEGY.md). In short: baseline on framework-native state first, then Hindsight (primary) and Mem0 (contrast) with identical cases; Graphiti only for the temporal-contradiction question; no custom engine.

## 14. Observability strategy

See [AI_AGENT_OBSERVABILITY_STRATEGY.md](AI_AGENT_OBSERVABILITY_STRATEGY.md). In short: keep `RunResult`, the trajectory recorder and OpenInference spans; add Phoenix as an optional local viewer; adopt a small set of correlation attributes; no new recorder.

## 15. AG-UI strategy

See [AI_AGENT_AGUI_ADOPTION_STRATEGY.md](AI_AGENT_AGUI_ADOPTION_STRATEGY.md). In short: adopt at the edge with server-held history, raw events off, interrupt outcomes on, and the existing tool-boundary gate.

## 16. Decisions

| Class | Items |
|---|---|
| REUSE | OTel + OpenInference; AG-UI protocol and upstream adapters; Phoenix (local, optional); Agent Skills format; framework-native state and persistence |
| ADAPT | Thin memory tools or hooks over Hindsight and Mem0; correlation attributes on existing spans |
| COMPOSE | AG-UI + Batch 8 approval gate; memory service + OTel spans; Inspect AI or the existing scorer for memory evaluation |
| REFERENCE | Hermes Agent; Agent Beacon; Letta; OpenAI Agents SDK; Google ADK |
| REJECT | basic-memory (license); Daytona and LLM Guard (archived); embedding Hermes; a custom memory engine, tracer or protocol |
| DEFER | Graphiti; LangMem; Langfuse self-host; Cognee; A2A; DSPy; LLMLingua; E2B; MCP integration (until its phase) |

## 17. Capabilities we should stop building ourselves

The lab has not built most of these. The list says what not to start.

1. A frontend event or streaming format: use AG-UI.
2. A trace viewer, dashboard or span format: use Phoenix and OpenInference.
3. A memory store, extractor, consolidator or retriever: use an upstream engine.
4. A skill file format: use Agent Skills.
5. A session-replay or event-log product: do not start one; the existing recorder is a measurement fixture and should stay small.
6. Context summarisation code: try framework-native mechanisms first.

Keep building (application code that no audited project supplies): approval records bound to arguments, tool-boundary authorization, idempotency keys, and the cross-framework scorer.

## 18. Adoption roadmap

Proposed only. `ROADMAP.md` is unchanged and every step needs explicit approval.

| Step | Work | Effort (estimate) | Depends on |
|---|---|---|---|
| 0 | Upgrade the two advisory-affected pins; rerun tests | 0.5 to 1 day | approval |
| 1 | Phoenix as optional local OTLP target | 2 hours | none |
| 2 | Memory phase, baseline: native state, no new dependency | 1 to 2 days | memory phase start |
| 3 | Hindsight and Mem0 isolated, identical cases | 3 to 5 days | step 2 |
| 4 | AG-UI prototype, both agents, no frontend build | 1 to 2 days | step 0 |
| 5 | Read Hermes compressor and Beacon review flow during the context work | 0.5 day | none |

## 19. Risks and unknowns

- Every memory result used a scripted model and lexical embeddings. Quality, latency under real models and token cost are unmeasured.
- Hindsight consolidation, observations and reflect were not executed; the contradiction and duplicate results may differ with them on.
- Beacon was not executed.
- Network egress was not captured for any project.
- Hermes, AG-UI and Hindsight change daily; pin commits and re-check.
- Mem0's low public commit activity may reflect a development pause or a private workflow; the reason is unknown.
- LangMem and Graphiti test failures are undiagnosed.
- Transitive licenses, dataset licenses and coverage were not audited.
- The AG-UI server-history mitigation was tested on `pydantic-ai-slim` 2.79.0, not on the lab's 2.62.0. LangGraph resume with forged values was not tested.

## 20. Final recommendations

### A. Adopt first

| Feature | Why better than today | Effort | Both frameworks | Zero cost | Cancels or reduces |
|---|---|---|---|---|---|
| Security upgrade of lab pins | Removes known advisories | 0.5 to 1 day | n/a | yes | nothing |
| Phoenix local viewer over existing OTLP | Browsable traces instead of console dumps | 2 hours | yes (L5) | yes | any home-made trace viewer |
| AG-UI upstream adapters with safe settings | No lab frontend protocol today | 1 to 2 days | yes (L5) | yes | any custom streaming or approval message format |
| Agent Skills `SKILL.md` format, when skills are studied | Portable, no tooling to write | negligible | format only | yes | a custom skill format |

### B. Evaluate next

| Feature | What must be proven | Effort | Both frameworks | Zero cost |
|---|---|---|---|---|
| Hindsight retain/recall/reflect/invalidate | Quality with a real model; consolidation; resource use | 2 to 3 days | yes over HTTP, to verify | only with a local model; otherwise free tier |
| Mem0 as contrast | Same cases; token cost per write | 1 to 2 days | yes, separate environment | same |
| LangGraph store and LangMem tools | Value over the plain store | 1 day | LangGraph mainly | yes without semantic index |
| Graphiti temporal facts | Embedded back end stability; calls per episode | 2 days | yes as a service | local model needed |
| Inspect AI for memory scoring | Fit with the existing scorer | 1 day | yes | yes with scripted or local models |

### C. Do not adopt

| Item | Reason | What it would have duplicated |
|---|---|---|
| Hermes Agent as a runtime or library | Own loop and state, conflicting pins, extreme churn | LangGraph, Pydantic AI |
| Agent Beacon installation | Targets coding-agent products; cloud preselected; unverified local mode | tracing |
| Letta server | Retired upstream | memory engine |
| Langfuse self-host now | Seven-service stack for no current need | Phoenix |
| Cognee now | Recent critical advisories | memory engine |
| basic-memory | AGPL-3.0 | memory engine |
| Daytona, LLM Guard | Archived | |
| LangSmith, Logfire or other hosted-only tracing | Paid or hosted where a local option works `[K]` | Phoenix |

Stop here. Integration of anything above needs explicit approval.
