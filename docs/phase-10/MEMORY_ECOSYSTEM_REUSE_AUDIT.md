# Memory ecosystem reuse audit (Phase 10)

Date: 2026-12-24. Fresh recheck of `docs/research/AI_AGENT_MEMORY_STRATEGY.md` (2026-12-07); that file's probes are not repeated. Evidence tags: **[V]** read from source, installed code or official docs (path given), **[S]** secondary (GitHub API metadata, release notes), **[K]** from memory. No vendor benchmarks are used. Nothing was installed; nothing was run except one read-only script against the already-installed LangGraph store.

Clones (shallow, git-excluded) under `.sim/mem/`:

| Repo | Commit | Commit date |
|---|---|---|
| hindsight | `fc7ea87f381ddba852e4038da6d8fb1539415ec7` | 2026-12-23 |
| mem0 | `01e71093f862b7a76d83384433f7be3a955da06e` | 2026-12-16 |
| letta (archive stub) | `8816d3a8516893bfdc0fa14bfb1235226012e295` | 2026-10-18 |
| graphiti | `25279ec4ce3bb15c31adfd3bcd4f37093de8c099` | 2026-12-24 |
| hermes-agent | `ccf7a54a5d3160e92fe5323267afe8e1a9c9337e` | 2026-12-24 |
| langmem | `fe6d15e70d8bb0747683be4ac251f7841d8fafad` | 2026-12-14 |

Mem0 will be deep-evaluated in an isolated venv by another agent; **Hindsight is the other candidate**. This audit is the paper layer only. Nothing in it is a behavior result.

## 1. Drift since the 2026-12-07 strategy doc

| Item | Then | Now | Tag |
|---|---|---|---|
| Hindsight version | 1.3.1 | **1.4.1** (`hindsight-api-slim/pyproject.toml`; release 2026-12-22) | [V] |
| Hindsight issue #7061 (restatements not merged) | open | **closed** (`gh api`); fix not reproduced here | [S] |
| Hindsight default bind / auth | no auth | still: `HINDSIGHT_API_HOST=0.0.0.0`, tenant extension unset = **auth disabled** (`docs/developer/configuration.mdx` L1814, L1842) | [V] |
| Hindsight new: Memory Defense | not seen | per-bank secret/PII redact or block on retain, **off by default**, not retroactive (`docs/developer/memory-defense/index.md`) | [V] |
| Hindsight advisories | not checked | none published (`gh api .../security-advisories` empty) | [S] |
| Mem0 version | 2.2.1 | 2.2.1 (release 2026-09-25); `main` has 2026-12-16 commits, unreleased | [V][S] |
| Mem0 extraction | LLM add/update/delete | `add()` now uses `ADDITIVE_EXTRACTION_PROMPT`, ADD-only (`mem0/memory/main.py` L944); the older UPDATE/DELETE prompt remains in `configs/prompts.py` but `main.py` imports only the additive one | [V] |
| Mem0 advisory | not checked | GHSA-5324-3w58-qpp2 (medium): cross-tenant conversation leak through an unescaped `session_scope` key; **fixed** in the clone (`_escape_scope_value`), patched version listed as 2.0.18 | [V][S] |
| Letta | "server retired", reference | Confirmed: `letta-ai/letta` is an archive stub (README); active code is `letta-ai/letta-code` (TypeScript, Apache-2.0, pushed 2026-12-24) | [V][S] |
| Graphiti version | 0.32.1 | **1.0.1** (release 2026-12-17); embedded Relate or FalkorDB Lite backends exist, no server needed | [V][S] |
| Graphiti advisory | not checked | GHSA-gg5m-55jj-8m5g (high) Cypher injection via `node_labels` in search filters, patched 0.28.2 (old) | [S] |
| LangMem | 0.0.30 | 0.0.30; last non-dependency `src/` commit before 2026-12-10 was 2025-07 | [V] |
| Hermes | tests of file memory | v1.1.0 (2026-12-23); **58,689 open issues, 4 published advisories** (dashboard, gateway, plugin gate, desktop env file); licence file is MIT though the GitHub API says NOASSERTION | [S][V] |

## 2. Native baseline (what the installed frameworks already provide)

### 2.1 Pydantic AI 2.74.0 (installed, `.venv/Lib/site-packages/pydantic_ai`)

There is **no long-term memory capability** [V]: a search of the package finds no memory class other than the items below.

| Piece | What it is | File |
|---|---|---|
| `ConversationStore` / `InMemoryConversationStore` | Conversation log as a chain of `ConversationEntry` plus a `ConversationRecord` (usage, deferred tool requests, `scope`). `load/save/branch/fork/list_conversations/update/delete`. `scope=` makes another scope's record look absent. | `conversation_store.py` L186-L823 |
| `delete(conversation_id, scope=)` | Removes the record. The docstring says entry deletion is backend-dependent: "Don't rely on `delete` alone to erase a conversation's messages unless your backend says it does." In-memory deletes unreferenced entries. | L686-L704 |
| `ProcessHistory` capability | Runs a user callable over `messages` before each model request and **overwrites** `ctx.messages`. Trimming, summarizing or injecting recalled text is the application's job. | `capabilities/process_history.py` |
| `embeddings/` | `EmbeddingModel` ABC with OpenAI, Cohere, Google, Bedrock, VoyageAI, sentence-transformers, test implementations. Embedding only; no store or retrieval. | `embeddings/` |
| `MemoryTool` | A **native tool marker** ("Supported by: Anthropic"): provider-side tool type; the client must implement the storage. Not a memory engine. | `native_tools/__init__.py` L891 |

Existing lab decision: the ConversationStore is short-term/episodic transcript storage, not a semantic memory. Scope is a caller-supplied string, so it is **application-asserted isolation**, not authentication.

### 2.2 LangGraph 1.2.18 `BaseStore` (installed, `langgraph/store/{base,memory}/__init__.py`)

Verified by reading source and running one script in the lab venv (`langgraph 1.2.18`, `langgraph-checkpoint 4.3.1`):

| Property | Observed | Tag |
|---|---|---|
| Data model | `Item(value: dict, key, namespace: tuple[str,...], created_at, updated_at)`; `SearchItem` adds `score` | [V] base L51-L140 |
| Isolation | Namespace tuple prefix match. `search(())` with an empty prefix returned the item in `("u","a")`: **an app that builds the prefix from untrusted input leaks across users** | [V] script run; memory L238-L266 |
| Wildcards | `list_namespaces` match conditions support `*` (prefix/suffix) | [V] base L311-L351 |
| `put` update | Replaces the value. **`created_at` is reset on every put**: second put gave `created_at` different from the first (`_apply_put_ops` calls `datetime.now()` for both). Provenance of "first written" is lost unless stored inside `value`. | [V] script run; memory L404-L416 |
| `delete(ns, key)` | Pops the item and its vectors. Idempotent; returns None. No audit trail. | [V] |
| TTL | `TTLConfig` (`default_ttl` minutes, `refresh_on_read`, `omit_expired`, `sweep_interval_minutes`) exists in the base module but **`InMemoryStore.supports_ttl` is False and `put(..., ttl=1)` raises `NotImplementedError`**. TTL needs a database-backed store. Sqlite/Postgres stores are not installed here. | [V] script run; base L545-L575, L935-L939 |
| Semantic search | `InMemoryStore(index={"dims","embed","fields"})`; without `index`, `put(index=...)` has no effect and `search(query=)` is not semantic. Embeddings are computed on put (needs an embedding callable). | [V] memory L136-L200 |
| Filter | `filter={key: value}` with comparison operators over top-level `value` keys | [V] memory L238-L252 |
| Persistence | None for `InMemoryStore` (docstring: lost on exit). | [V] |
| Missing | Extraction, consolidation, contradiction handling, confidence, ranking policy, audit log. The store is a key-value index; every lifecycle rule is application code. | [V] |

Verdict: LangGraph store is a **control and a substrate**, not an engine. Pydantic AI has no equivalent, so a common substrate would be application code in both cases.

## 3. Candidate audit

Resource key: "LLM key" = needs a model for write-time extraction. All licences from the cloned `LICENSE` files [V].

### 3.1 Hindsight 1.4.1 (vectorize-io/hindsight)

| Aspect | Finding | Tag |
|---|---|---|
| Licence / maintenance | MIT; pushed 2026-12-23; 76k stars; 250 open issues; releases every few days; no published advisories | [V][S] |
| Shape | HTTP + MCP server (FastAPI), PostgreSQL + pgvector; embedded `pg0` for development; Windows x86_64 supported natively | [V] `installation.md` L11-L20 |
| Data model | Bank (isolation unit, in URL) → documents → memory units typed `world` / `experience` / `observation`, with state `valid`/`invalidated`, entities, occurred dates, tags, metadata, mental models, sessions, pages, knowledge banks | [V] `retain.md` L56-L65, `api/memories.mdx` L33 |
| Short / long / episodic / semantic / procedural | Long and semantic: yes. Episodic: `experience` facts with event time. Short-term: "sessions" (turns kept `SESSION_RETENTION_DAYS=7`). Procedural: no first-class concept found | [V] |
| Retrieval | Four strategies fused: semantic, BM25, graph traversal over entities, temporal windows; optional cross-encoder rerank (local default) | [V] `retrieval.md` |
| Extraction | LLM extracts facts and entities on retain (default model name in docs, 64k output tokens needed; Groq free tier's 8k TPM is documented as too small) | [V] `models.mdx` L172 |
| Consolidation | LLM "observations" rebuilt from facts; observations are rebuilt, not versioned; reflect and mental-model refresh are LLM operations | [V] `api/documents.mdx` L259 |
| Contradiction | Not a decided rule: consolidation prompt-level; caller can invalidate/restore a fact by id (`PATCH /memories/{id}`, `POST /memories/invalidate`) | [V] `api/memories.mdx` L26-L28 |
| Provenance | Document id, chunk, fact edit history, per-document history of retain/edit/invalidate/delete/consolidation (ids and counts only, never text); reconstructed from operations, so bounded by `OPERATION_RETENTION_DAYS` (unlimited by default) and missing for synchronous retain | [V] `api/documents.mdx` L255-L266 |
| Confidence | Proof count on observations (earlier probe [V]); no calibrated confidence field found | [V]/[K] |
| Expiry | **No TTL/expiry for memories found** in the docs grep; retention applies to sessions and operation rows only. Invalidate is manual | [V] `configuration.mdx` L2870, L2887 |
| Deletion | Delete a document (cascade to its facts and derived observations), bulk delete by filter (background operation), delete bank. Operation history retains ids, not text; `llm_requests` tracing table stores **full prompts and replies by default** (`HINDSIGHT_API_LLM_TRACE_DETAIL=full`), so deleted text can persist there until retention sweeps | [V] `api/documents.mdx` L149-L188, `configuration.mdx` L3028 |
| Isolation | Bank id in the URL. Auth **disabled by default**; built-in `ApiKeyTenantExtension` is one shared key and `public` schema; per-tenant schemas need a custom/Supabase `TenantExtension`. Bank id is a capability the application must keep out of model control | [V] `extensions.md` L11-L38 |
| Security extras | Memory Defense regex redaction (45 patterns, per bank, opt-in). Not injection defense | [V] |
| Telemetry | OpenTelemetry export is opt-in config; no phone-home analytics found in the docs grep (source files mention "telemetry" only in tracing code; not read line by line) | [V]/[K] |
| Dependencies | `openai>=1.66`, `pydantic>=2.0`, `fastapi`, `asyncpg`, `litellm>=1.109` in the base wheel; **no langchain**. `local-ml` extra pulls `sentence-transformers`, `llama-cpp-python`; torch is CPU-index pinned (`torch>=2.11`). Own venv only | [V] pyproject L12-L145 |
| Resources | Full image ~4.5 GB; this machine has **19 GB free on C: (96% used)**. Prefer `local-onnx` over torch if the venv is attempted | [V]/[S] |

**Can Hindsight run offline, with no LLM key and no paid service, on this machine?** Partly, and it must be stated narrowly [V from source]:

- `HINDSIGHT_API_LLM_PROVIDER=none` is a supported value. `config.py` L5187-L5194 forces `retain_extraction_mode="chunks"`, turns observations/consolidation off, and logs "Reflect will return HTTP 400". `memory_engine.py` L5139 skips consolidation. So you get **chunk storage plus retrieval only**: no fact or entity extraction, no observations, no reflect. The graph and entity strategies then have little to work on.
- Default embeddings and reranker are **local** (`BAAI/bge-small-en-v1.5`, local cross-encoder), so no API key is needed for them. The first run must **download model weights from Hugging Face** and the embedded Postgres (`pg0`) binary; `HINDSIGHT_API_MODEL_INIT_TIMEOUT` is the guard against a blocked offline download. "Offline" therefore means offline after a one-time download, not offline from zero. It was **not executed** here.
- A real fact-extraction run needs an LLM. The docs list `ollama`, `lmstudio`, `llamacpp` providers, but no local LLM runtime is installed here and retain wants up to 64k output tokens; viability with a small local model is untested [V docs, unobserved].
- Upshot for Phase 10: offline experiments on Hindsight can test storage, retrieval, delete, isolation, auth and Memory Defense with `provider=none`; extraction, consolidation, contradiction and reflect need a model and stay **pending**.

### 3.2 Mem0 2.2.1 (mem0ai/mem0) — deep evaluation assigned to another agent

| Aspect | Finding | Tag |
|---|---|---|
| Licence / maintenance | Apache-2.0; python v2.2.1 released 2026-09-25, `main` active to 2026-12-16; 70.9k stars; 1,273 open issues | [V][S] |
| Shape | Python library `Memory` (+ `AsyncMemory`), plus a `server/` (FastAPI, dashboard, API keys, JWT) and hosted platform client | [V] |
| Data model | Memory record in a vector store payload (`data`, `user_id`, `agent_id`, `run_id`, `actor_id`, `role`, `metadata`, `created_at`, `updated_at`, `expiration_date`); separate entity collection; SQLite history table | [V] `main.py`, `storage.py` |
| Types | Long and semantic: yes. Short: last-N raw message window per session scope in SQLite. `memory_type` argument exists on `add` (procedural handling not verified). Episodic: timestamps only | [V]/[K] |
| Retrieval | Vector + BM25/keyword fusion when the vector store supports `keyword_search`; entity boost; metadata filters | [V] `main.py` L68-L72, L543 |
| Extraction | `infer=True` LLM additive extraction (ADD-only; no LLM-decided update/delete); `infer=False` stores raw messages | [V] `main.py` L760-L770, L944 |
| Consolidation / contradiction | **None automatic**: additive extraction means contradictions are stored side by side; `update()`/`delete()` are explicit by id | [V] (inferred from the single additive prompt; behavior not run) |
| Provenance | `actor_id`, `role`, timestamps, caller `metadata`, history rows (old/new, event, `is_deleted`) | [V] |
| Confidence | None found | [V] |
| Expiry | `expiration_date` (YYYY-MM-DD, date granularity), filtered at read via `_payload_is_expired` | [V] `main.py` L427-L449 |
| Deletion | `delete(id)`, `delete_all(user_id/agent_id/run_id)` (batched; refuses no filter), `reset()`. **`_delete_memory` writes the old text into the SQLite history table** (`prev_value`, `is_deleted=1`) so content survives deletion in the history DB | [V] `main.py` L1883-L1957, L2116-L2138 |
| Isolation | Filters on `user_id/agent_id/run_id` entity ids supplied by the caller. Advisory above shows collisions are possible when ids are attacker-influenced; fixed on `main`. Server has auth enabled by default (admin key / JWT) and a `AUTH_DISABLED` switch | [V] |
| Telemetry | **Anonymous PostHog on by default** (`MEM0_TELEMETRY` default `"True"`); server telemetry also default on, opt out with `MEM0_TELEMETRY=false`. Lab rule: set it off first | [V] `memory/telemetry.py` L14, `server/telemetry.py` L27 |
| Dependencies | Base: `qdrant-client`, `pydantic>=2.7.3`, `openai>=1.90`, `posthog>=7.14`, `sqlalchemy`, `protobuf>=5.29.6,<7`. **`extras` group pins `langchain-core>=0.3.85,<1.0.0`, `langchain<1.0`**: installing `mem0ai[extras]` conflicts with lab `langchain-core 1.7.0`. `llms` pins `litellm<1.98`. Isolated venv is mandatory | [V] pyproject L16-L72 |
| Resources | Base install light; default LLM and embedder are OpenAI (key needed). Local embedders exist (`fastembed`, `huggingface`, `ollama`, `lmstudio`, and a `mock` embedder); an LLM-free path is `infer=False` with a local embedder | [V] `mem0/embeddings/` |

### 3.3 Letta (letta-ai/letta → letta-code)

| Aspect | Finding | Tag |
|---|---|---|
| State | The Python server is **retired** to an `archive` branch; `main` holds a README and legal files only. Active project is `letta-ai/letta-code` (TypeScript, npm `@letta-ai/letta-code`, Apache-2.0, pushed 2026-12-24) | [V][S] |
| Model | MemGPT lineage: memory blocks in the context window plus archival/recall stores, edited by the agent via tools [K]; not verified against the new code | [K] |
| Fit | A whole agent runtime, not a library to call from LangGraph or Pydantic AI; TypeScript, so a language change | [V] |
| Lab use | Reference for the "agent edits its own core memory blocks" design only. No clone of letta-code was made | |

### 3.4 Graphiti 1.0.1 (getzep/graphiti)

| Aspect | Finding | Tag |
|---|---|---|
| Licence / maintenance | Apache-2.0; 33.9k stars; pushed today; 617 open issues; v1.0.1 on 2026-12-17 | [V][S] |
| Data model | Temporal knowledge graph: episodes → entity nodes → fact edges with `valid_at`, `invalid_at`, `expired_at`; namespaces; `group_id` partition; sagas | [V] `edges.py` L84-L100 |
| Contradiction | The strongest in the set: new edges that contradict old ones set `invalid_at` rather than deleting (bi-temporal) | [V] edges fields; contradiction logic in `dedupe_edges` prompt, not run |
| Extraction | LLM required for ingestion (extract nodes/edges, dedupe, summarize); `gliner2` extra for local entity extraction | [V] `pyproject.toml`, `prompts/` |
| Deletion | `remove_episode(uuid, group_id)` | [V] `graphiti.py` L2337 |
| Isolation | `group_id` per call; Cypher-injection advisory (high) shows filter strings reached the query layer, patched 0.28.2 | [V][S] |
| Telemetry | Anonymous PostHog **on by default**; off with `GRAPHITI_TELEMETRY_ENABLED=false`; disabled under pytest | [V] `telemetry/telemetry.py` L21-L38 |
| Backends | Neo4j 5.26, FalkorDB, Neptune, or **embedded** Relate / FalkorDB Lite (no server; the latter needs Python 3.12+) | [V] README L165-L225 |
| Dependencies | `pydantic>=2.11.5`, `openai>=1.91`, `neo4j`, `posthog`; no langchain in base | [V] |
| Verdict | Distinct capability (bi-temporal contradiction). Heavy LLM cost per episode. Keep deferred unless the contradiction cases need it | |

### 3.5 Hermes Agent (NousResearch/hermes-agent) memory

| Aspect | Finding | Tag |
|---|---|---|
| Shape | A full agent application. Memory = two bounded files, `MEMORY.md` (agent notes, default 2,200 chars) and `USER.md` (1,375 chars), one `memory` tool (add/patch/remove or batch), **frozen snapshot** into the system prompt at session start so mid-session writes do not change the prompt | [V] `tools/memory_tool.py` L1-L5, `memory_tool_store.py` L280 |
| Safety | `_scan_memory_content` rejects injection/exfil patterns before write, because entries persist into every future prompt; file locking; backup on write; content-version hash | [V] `memory_tool_store.py` L51-L70 |
| Extensibility | `hermes_agent.memory_providers` entry-point group for external memory providers | [V] `plugins/memory/__init__.py` L34 |
| Background review | After a turn, a forked agent decides whether to save memories or skills (`agent/background_review.py`) | [V] |
| Maintenance | MIT (file); pushed today; 275k stars; ~58.7k open issues; four published advisories in Nov-Dec 2026 (dashboard git routes, gateway shell commands, plugin gate bypass, desktop env file) | [S] |
| Fit | Not a dependency. A design reference: bounded curated memory, frozen snapshot, write-time injection scan | |

### 3.6 Other projects (one line each)

- **LangMem 0.0.30** (MIT, `langchain-ai/langmem`): `create_manage_memory_tool` / `create_search_memory_tool` over any `BaseStore`, plus a background reflection executor. Maintenance is thin: last substantive `src/` commit 2025-07, one dependency fix on 2026-12-10. Requires `langchain>=0.3.15`, `langchain-core>=0.3.46`, `langgraph>=0.6,<2`, `trustcall`. LangGraph-only [V]. Compatible with lab pins on paper; **not tested**.
- **Anthropic-style file memory tool** (Pydantic AI `MemoryTool`): provider tool type, client implements a `/memories` directory. Pattern only [V marker, K semantics].
- Agent Beacon memory (trace to candidate to human review to skill): recorded as a reference in the strategy doc; not rechecked.

## 4. Side-by-side (paper, not behavior)

| | LG store | PA native | Hindsight | Mem0 | Graphiti | Hermes files | LangMem |
|---|---|---|---|---|---|---|---|
| Needs LLM to write | no | no | yes (not with `provider=none`) | yes (not with `infer=False`) | yes | tool call by the agent | tool call by the agent |
| Auto extraction | no | no | yes | yes | yes | background fork | background executor |
| Consolidation | no | no | yes (observations) | no | edge invalidation | none | reflection |
| Contradiction rule | no | no | partly (invalidate API, LLM consolidation) | no (additive) | yes (temporal) | manual patch | LLM merge via trustcall |
| Expiry | store TTL only on DB stores | no | not found | date-granular `expiration_date` | `expired_at` field | no | no (store TTL) |
| Delete removes text everywhere | yes in memory | backend-dependent | document cascade; traces may keep | **history DB keeps old text** | episode removal | yes (file) | per store |
| Auth by default | n/a | n/a | **off**, binds 0.0.0.0 | on (server) / library has none | none (library) | n/a | n/a |
| Telemetry default | none | none | none found | **on** | **on** | not checked | none |
| Conflicts with lab pins | none | none | none (own venv) | `[extras]` pins `langchain-core<1.0` | none known | n/a | none known |

## 5. Adoption decisions

Policy: REUSE, ADAPT, COMPOSE, BUILD (`docs/reuse-policy.md`). STUDY, REFERENCE, REJECT and DEFER are used here for engines.

| Candidate | Decision | Reason |
|---|---|---|
| LangGraph `InMemoryStore` | **ADOPT** as the control and substrate for namespace/delete/semantic-index cases | Installed, verified, no new dependency. Record its limits: `created_at` reset on put, no TTL, empty-prefix search crosses namespaces |
| Pydantic AI `ConversationStore` + `ProcessHistory` | **ADOPT** for short-term/episodic baseline | Installed; scope parameter, delete semantics documented. Not long-term memory |
| Hindsight 1.4.1 | **ADAPT** (own venv, HTTP client only, loopback bind, API key tenant extension on) | Widest feature surface (episodic, entities, invalidate, document delete, consolidation, history). Run `provider=none` offline cases first; model-dependent cases pending a model decision. No lab code beyond a thin client |
| Mem0 2.2.1 | **ADAPT** (isolated venv, other agent) | Contrast engine: additive extraction, expiry, history table. `MEM0_TELEMETRY=false`. Never `[extras]` in the lab venv |
| Graphiti 1.0.1 | **DEFER** | Distinct bi-temporal contradiction handling, but every ingestion needs LLM calls and a graph DB (embedded Relate or FalkorDB Lite available). Revisit only if contradiction cases need it |
| LangMem | **STUDY** | Pattern for tools over `BaseStore`; thin maintenance; adds nothing the two shared plain functions do not |
| Letta / letta-code | **REFERENCE** | Server retired; active code is a TypeScript agent runtime. Memory-block idea only |
| Hermes Agent memory | **REFERENCE** | Bounded curated files, frozen snapshot, write-time injection scan are worth copying as design; the project is an application with a heavy advisory history, not a library |
| Pydantic AI `MemoryTool` | **REFERENCE** | Provider tool type only; no engine |
| Custom memory engine, vector store, consolidator | **REJECT** | Policy forbids BUILD without a decision record; no gap proven yet |

## 6. What the framework or engine owns vs what the application must own

"Engine" = Hindsight or Mem0 as observed on paper in this audit. "Store" = LangGraph `BaseStore`. A cell says who does it by default, not who could be configured to.

| # | Stage | Store (LangGraph) / Pydantic AI | Engine (Hindsight, Mem0) | Application must own |
|---|---|---|---|---|
| 1 | Creation | Nothing decides what to write | Engine writes on `add`/`retain` | Which turns and tools may create memory; who is allowed to; consent |
| 2 | Extraction | None | LLM extraction (Hindsight facts and entities; Mem0 additive facts); `none`/`infer=False` bypass it | Extraction model and prompt choice, cost, and checking for invented or wrong-subject facts |
| 3 | Validation | Schema of `value` only (a dict) | Hindsight Memory Defense regex (opt-in); Mem0 date format check | Injection and poisoning screening of content; schema and size limits; refuse instructions as memory |
| 4 | Storage | In-memory dict (no persistence) | Postgres+pgvector (Hindsight) or vector store + SQLite (Mem0) | Backend choice, backups, encryption, where logs and traces go |
| 5 | Indexing | Optional embedding index on `put` | Embeddings, BM25, entity graph | Embedding model choice, re-index on model change |
| 6 | Retrieval | `search` with filter and optional vector query | Hybrid, graph and temporal retrieval, rerank | Deciding when to retrieve; query construction; k |
| 7 | Ranking | Vector score only | Rank fusion and rerank | Relevance threshold; distractor handling |
| 8 | Context assembly | None | Hindsight reflect (needs LLM); otherwise returns records | Budget, ordering, wrapping recalled text as data not instructions, citing source ids. `ProcessHistory` is the Pydantic AI hook |
| 9 | Update | `put` overwrites (`created_at` reset) | Mem0 `update` by id with history; Hindsight fact edit with history | Who may update; keeping original timestamp; version policy |
| 10 | Consolidation | None | Hindsight observations (LLM); Mem0 none | Whether to merge at all; checking information loss |
| 11 | Contradiction | None | Mem0 none (both kept); Hindsight invalidate API, LLM-dependent | The rule (newest wins, dated, ask the user); the `valid_at` data model if needed |
| 12 | Expiry | TTL only on DB-backed stores | Mem0 date-granular `expiration_date`; Hindsight none found | Retention policy; sweep job; honoring expiry at read |
| 13 | Forgetting | None | Hindsight invalidate (soft) | Policy for what to forget and when; user "forget this" flow |
| 14 | Deletion | `delete(ns,key)` removes item and vectors | Hindsight document cascade; Mem0 `delete`/`delete_all` | Proof of removal across history tables, traces (`llm_requests`), logs, backups, embeddings; Mem0's history DB retains old text |
| 15 | Audit / provenance | `created_at`/`updated_at` only | Hindsight document history (ids and counts); Mem0 history rows, `actor_id` | Source turn id, who wrote and why, tamper-evident log, retention of the audit itself |

Cross-cutting, always application: **identity and isolation**. Namespace, bank id, `user_id` and `group_id` are filters on a string the caller supplies; none authenticates. The id must come from the transport, never from the model or tool arguments (the Phase 2 and Phase 7 rule). Hindsight ships with auth off and binds `0.0.0.0`; Mem0's library has no auth.

## 7. Open items and blockers

1. Nothing here is behavior: Hindsight extraction, consolidation and reflect and Mem0 contradiction behavior are unobserved. Mark `[live pending]` in `experiments.md`.
2. Hindsight first-run network needs (HF weights, `pg0` binary) not tested; ~19 GB free disk; prefer `local-onnx`.
3. Hindsight telemetry: only a docs/grep check was done; source was not audited line by line.
4. Mem0 `memory_type` semantics and Hindsight "no TTL" are negative findings from grep; recheck before claiming absence.
5. Letta-code, LangMem lab-pin compatibility and Graphiti contradiction logic were not exercised.
6. No licence or advisory scan of transitive dependencies (no install was made). Hindsight's `litellm>=1.109` and Mem0's `litellm<1.98` are the ones to scan in their own venvs; the lab already blocked tau2-bench for a litellm pin.
