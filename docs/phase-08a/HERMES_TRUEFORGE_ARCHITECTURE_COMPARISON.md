# Hermes Agent vs TrueForge vs AI Agent Lab: Architecture Comparison

Phase 8A, 2026-12-19. Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Lab column comes from [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md). Decisions feed [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md) and [SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md).

Evidence tags: **[V]** verified in cloned source or the GitHub API on 2026-12-19 by the Phase 8A research agent (file paths cited, code not executed); **[S]** README or docs only; **[K]** memory; **[D]** from the lab's earlier audit `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md` (2026-12-07, where Hermes tests were run: 470 passed, 3 failed). No Hermes or TrueForge code was executed in Phase 8A, so no runtime behavior below is observed.

## 1. What each project actually is

| | Hermes Agent | TrueForge | AI Agent Lab |
|---|---|---|---|
| Repo | `NousResearch/hermes-agent` | `truefoundry/trueforge` | this repository |
| Kind | Single-tenant personal agent product: CLI/TUI, chat gateway, cron, skills, subagents [V] | Agent **harness server** (Node 24+) with HTTP API, SDKs, chat UI, React components [V] | Learning lab that wraps two existing frameworks in one comparison harness |
| Language | Python | TypeScript | Python 3.12 |
| License file | MIT plus a fork notice about Google OAuth client IDs (GitHub shows NOASSERTION) [V] | MIT [V] | n/a |
| Latest release / push | v1.0.7 (2026-12-18) / 2026-12-19 [V]; pyproject at HEAD says 1.0.6 | `@truefoundry/trueforge-ui@0.190.0` (2026-12-17) / 2026-12-18 [V] | n/a |
| Age / size | created 2025-07, about 4,000 Python files, 274k stars (context only) | created 2026-07, 7.3k stars | about 17,000 lines of Python |
| Dependencies | about 35 core, exact-pinned (pyproject comments tie this to a May 2026 PyPI worm), most gated to Python 3.14+ [V] | 22 runtime packages in `trueforge-core` incl. Vercel AI SDK, `@modelcontextprotocol/sdk`, `@daytona/sdk`, NATS; caret ranges [V] | 9 direct dependencies |

Note on churn: the lab's 2026-12-07 audit recorded Hermes at v0.23.6; twelve days later the latest release is v1.0.7. The 0.x to 1.x jump in under two weeks confirms the earlier "extreme churn" rating. Any file path below can move.

Neither project is a library the lab can compose with LangGraph or Pydantic AI. Hermes is an integrated product owning loop, memory, skills and channels. TrueForge is a server product; adopting it would replace the frameworks the lab exists to compare, which breaks principles 11 and 12 of the Phase 8A brief and the repository rule against building or swapping in agent frameworks.

## 2. Twenty-capability comparison

Lab column: A implemented, B validated, C partial, D researched only, E missing.

| # | Capability | AI Agent Lab | Hermes [V unless noted] | TrueForge [V unless noted] |
|--:|---|---|---|---|
| 1 | Runtime / loop | A+B. Two frameworks' native loops, wrapped; limits and termination studied (Phase 3) | In-process `AIAgent`; `agent/conversation_loop.py`, `iteration_budget.py` | `core/runtime/AgentThread.ts`, `AgentThreadOrchestrator.ts` event loop |
| 2 | Tool registry / execution | Framework-native tools; plain functions in `lab_common/tools.py`. Building a registry is forbidden by policy | `tools/registry.py`, toolsets, BM25 `tool_search`; 186 files in `tools/` | MCP-centric `ToolSet`, `executeToolCalls.ts` |
| 3 | Model integration | OpenAI-compatible endpoints via `config.py` | OpenAI/Anthropic/Bedrock/Codex adapters, fallback, credential pools | Vercel AI SDK + OpenAI-compatible, routing |
| 4 | Planning / reasoning | Studied as patterns in `custom/agent` (plan-execute, reflection); not a validated area | `todo_tool`, kanban, goal command | None dedicated found (absence not proven) |
| 5 | Short-term state | C. Message history and checkpointers used as experiment tools | Message list + iteration budget | Thread context + event log |
| 6 | Long-term memory | D. Probes only (Mem0, Hindsight, LangMem); `learning_agent` is a 20-item JSON list | `MEMORY.md`/`USER.md` frozen snapshot (`tools/memory_tool.py`), `agent/memory_manager.py`, `plugins/memory/`, SQLite FTS5 session search | Zep only, external, via `memory_search`/`memory_add` |
| 7 | Procedural memory / skills | E | Agent-authored skills, `skills_guard.py`, hub, idle-time `agent/curator.py` | Git-backed SKILL.md packs mounted in sandbox; agents do not write skills [V/S] |
| 8 | Context compression | E | Multi-stage auxiliary-LLM compression (`agent/context_compressor*.py`); 299 tests passed in [D] | Threshold compaction + large-result offload (`ContextCompaction.ts`) |
| 9 | Sessions | Thread state in AG-UI service is in-memory; approvals in sqlite | SQLite sessions, retention, rescue | sqlite (local) / Postgres (hosted), turns, metrics |
| 10 | Multi-agent delegation | E | `delegate_task_tool.py`, `agent/subagents/` (spawn, resumable, worktree), `moa_loop.py` | `DynamicSubAgents.ts` |
| 11 | MCP | E | Client with OAuth, elicitation (`tools/mcp/`), ACP adapter; server role not checked | Client with OAuth + server |
| 12 | Human approvals | A+B. Durable, argument-bound, single-use, expiring, revocable record; 24 attacks held per framework [D] | `approval/gate.py`: dangerous-command patterns, LLM "smart" guard, yolo mode, chat approvals. Binding to exact arguments untested [D] | Per-call approval plus sticky per-tool policies (`docs-internal/tool-approval-policy.md`); roadmap still lists "approve once" as planned, docs may lag [S] |
| 13 | Sandbox / isolation | E (no untrusted execution studied) | `terminal_backends/`: local (default, on host), docker, ssh, modal, daytona, vercel. `SECURITY.md` states OS isolation is the only real boundary | Daytona and TFY providers plus local sandbox (`core/sandbox/provider/`) |
| 14 | Retry / recovery | A+B for framework retry semantics and tool failure (Phases 2-3) | `agent/error_classifier.py`, `retry_utils.py`, fallbacks, key rotation | Basic; not deeply checked [K] |
| 15 | Durable execution | C. Approval pause/resume across process restart on sqlite fixture; no engine | Checkpoints, resumable subagents; no replay engine (partial check) | `docs-internal/turn-runtime-executor.md` is a proposal that defers restart recovery; crash resume unverified |
| 16 | Observability | A+B. OpenInference/OTLP, redaction, off by default, optional Phoenix | OTLP exporter in `agent/monitoring/`, redaction | `AgentTracing` interface (no-op default), OTel API, metrics, Sentry; no concrete tracing backend verified |
| 17 | Evaluation | C. Scorer over ~8 scenarios; AgentDojo scripted | `evals/` ad-hoc probes and trajectories; not a framework | `benchmark/` against Claude Managed Agents and deepagents; cost claims (about 30% and 2.5x cheaper) are vendor's own [S]; CI evals roadmap only |
| 18 | UI / streaming | A (backend). AG-UI events over SSE for both frameworks; no frontend | TUI, web, desktop, 6+ chat platforms | Web chat UI, React SDK, channels |
| 19 | Extensibility | Reuse-first; adapters only | `plugins/` (memory, models, platforms), skills (executable Python in-process) | Capabilities, SDK, catalogs, OpenAPI |
| 20 | Production deployment | Local only; no deployment story by design | Docker/Nix/systemd; single-tenant by policy; `curl \| bash` install | Compose, Helm, Railway; multi-tenant; Postgres + Redis |

## 3. Where each is better, and why (no winner declared)

The three are not competing on the same axis. Concrete comparisons:

- **Approvals.** Lab is stronger on *evidence*: argument digest binding, single consumption, expiry, revocation and an attack suite checked against a business ledger. Hermes and TrueForge are stronger on *usability* (chat approvals, sticky per-tool policies, "approve once" lists). Their approval models were not attack-tested in Phase 8A. Learn from TrueForge's sticky-policy idea and test whether it survives the lab's 24 attacks; do not copy it untested, because sticky policies are exactly where argument binding usually breaks.
- **Sandbox.** Both external projects have what the lab lacks. Hermes is candid that its default backend runs on the host and that pattern checks are heuristics [V, `SECURITY.md`]. TrueForge delegates to Daytona. Genuine lab gap; solve by composing an existing sandbox rather than building one.
- **Memory and compression.** Hermes is the only one with a complete stack (curated files, session search, multi-stage compression, curator). Its design is worth reading; its code is welded to Hermes' home, config and registry modules [D]. TrueForge outsources memory to Zep, which is a legitimate architecture (memory as a service) and matches the lab's likely approach with an external engine.
- **Delegation.** Both have it; neither's behavior under failure was verified. This is a lab gap and a good experiment target on LangGraph/Pydantic AI natively.
- **Durability.** Neither has a replay engine; TrueForge explicitly defers restart recovery. Lab's Batch 8 is not behind either project here. Durable execution engines (DBOS, Temporal) remain unevaluated by the lab.
- **Evaluation.** Neither ships an evaluation framework in the Inspect AI sense. The lab should not expect to learn evaluation design from them.
- **Streaming and UI.** TrueForge and Hermes have full UIs. The lab chose backend-only; no learning value in copying a UI.

## 4. What to learn, reuse, skip

**Learn (STUDY).**
1. Hermes compression pipeline and its trigger policy; its repetition guard (`agent/repetition_guard.py`, 9 tests passed in [D]) against the lab's offline `patterns.classify`.
2. Hermes memory design: bounded curated files, frozen snapshot at session start (cache-stability trade-off), write-time injection scan.
3. Hermes skill lifecycle with provenance and curator that archives rather than deletes.
4. TrueForge sticky approval policies and its large-tool-result offload.
5. TrueForge's sandbox-provider abstraction and skills-mounted-into-sandbox model.
6. Hermes `SECURITY.md` threat model language: stating the boundary honestly.

**Reusable directly.** Nothing as a dependency. Hermes: exact-pinned stack conflicts with the lab (observed `openai` 2.54.0 vs lab 3.39.0 [D]); skills and plugins are executable code in-process. TrueForge: a different language and a product swap. Text and design ideas only.

**Unnecessary to reproduce.** Chat-platform gateways, cron, TUI/desktop apps, credential pools, multi-tenant hosted deployment, voice, a skills hub, mixture-of-agents loop. These are product features, not engineering questions the lab needs answered.

**Genuine gaps this comparison confirms.** Sandbox/untrusted execution; context management; multi-agent delegation; MCP; durable-engine comparison; procedural memory. Memory is one of six, not the single gap.

## 5. Other mandatory repositories (summary)

Full verdicts in [OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md](OPEN_SOURCE_ECOSYSTEM_REUSE_AUDIT.md).

- **LoopForge** (`Tencent/LoopForge`, Go, MIT with third-party attributions, v0.4.5 on 2026-12-06 [V]): self-hosted platform orchestrating third-party coding-agent CLIs through chat and scripted workflows with approval gates; MySQL and Docker sandboxes. Go module still named `agentflow`; README marks the "Local" variant deprecated; default listen `0.0.0.0:8090` [S]. Not a model-calling runtime and the wrong layer for this Python lab. **STUDY** only the workflow-with-approval-gates idea.
- **Agent-Reach** (`Panniantong/Agent-Reach`, Python, MIT, v1.6.2 [V]): installer and CLI that wires agents to web platforms by installing third-party scrapers; stores logins and cookies in `~/.agent-reach`; install flow has the agent execute `install.md`. No loop, memory, approval or sandbox. The README warns that the PyPI `agent-reach` is a different project. **REFERENCE**; if ever used, only behind the approval gate and a sandbox. Relevant to security pillar as an example of the supply-chain and untrusted-instruction surface.
- **ai-agent-patterns** (`ANVEAI/ai-agent-patterns`): one commit, 0 stars, README plus CC0 text, promotes the owner's product, no code [V]. **REJECT** as evidence; cite nothing from it.
- **OpenSourceRadar**: the Hermes page matches GitHub on stars (274,079 vs 274,377 from the API) and language but states no license, push date, release or dependencies; the explore page is client-rendered and returned only "Loading…". Secondary aggregator, **REFERENCE**; nothing verified from the explore page.

## 6. Limits of this comparison

- No code from either project was executed in Phase 8A; behavior claims are source-reading [V] or docs [S].
- TrueForge retry logic, Hermes-as-MCP-server and LoopForge internals beyond directory names were not checked.
- Hermes is a 4,000-file repository changing daily; the table reflects 2026-12-19 only.
- Absence claims ("none found") mean not found in the files read, not proven absent.
