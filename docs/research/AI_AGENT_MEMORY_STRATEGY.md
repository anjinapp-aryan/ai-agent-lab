# Agent Memory Phase: Reuse-First Learning Strategy

Date: 2026-12-07. Proposal only. The memory phase has not started and `ROADMAP.md` is unchanged. Evidence tags are defined in the [main audit](AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md).

## 1. Recommendation

1. **Start with no new dependency**: short-term state through LangGraph checkpointers and store, and Pydantic AI message history. This is the control every engine is compared against.
2. **Primary experimental engine: Hindsight**, as a local server in its own environment, reached over HTTP.
3. **Contrast engine: Mem0**, as a library in its own environment.
4. **Graphiti** only if the temporal and contradiction cases need a second opinion.
5. **No custom memory engine, vector store or consolidator.**

Do not compose engines. Run each alone on the same cases.

Why Hindsight first: it exposes the most of what the phase wants to study (entities, event time, provenance, invalidation, document-level deletion, consolidation, reflection), it ran natively on Windows without Docker, and it is actively developed. Why not outright: it is heavier, has no authentication by default, and its distinguishing features (consolidation, observations, reflect) were **not executed** in this audit. If they do not work with a local or free-tier model, fall back to Mem0 plus the native baseline.

This revises the Phase 0 plan (Mem0, Graphiti, LangMem). The reasons are new evidence: Mem0 removed external graph stores, LangMem has slowed, and Hindsight was not in the Phase 0 audit.

## 2. Candidates

| Engine | Shape | State of evidence | Fit |
|---|---|---|---|
| Hindsight 1.3.1 | HTTP and MCP server, PostgreSQL + pgvector | L4 probes | Primary |
| Mem0 2.2.1 | Library or server, Qdrant + SQLite | L3 tests, L4 probes | Contrast |
| LangMem 0.0.30 | Tools over a LangGraph store | L4 store probe | Optional baseline, LangGraph only |
| Graphiti 0.32.1 | Temporal knowledge graph | L3 tests | Deferred |
| Letta | Memory-first agent application; server retired | L1 | Reference |
| Hermes memory | Two bounded Markdown files plus session search | L3 tests | Reference for the "curated file" design |
| Agent Beacon memory | Trace to candidate to human review to skill | L2 | Reference for review and provenance |

## 3. Identical probe, observed results

Same inputs, scripted extraction model, lexical stand-in embeddings, so only mechanics are shown. Hindsight ran with observations and consolidation **disabled** and rank-fusion reranking. LangMem ran its two tools on `InMemoryStore` with no semantic index.

| Case | Mem0 | Hindsight | LangMem store |
|---|---|---|---|
| Exact duplicate | skipped (hash) | stored twice when sent as a new document | stored twice |
| Paraphrase | stored again | stored again | not probed |
| Contradiction (Pune, then Delhi) | both kept; equal search score | both kept | both kept |
| Explicit update | works; history records old and new | works; the history endpoint returned an empty list | works by id |
| Invalidation | no equivalent found | invalidated fact left recall | no |
| Expiry | `expiration_date`: hidden after it, visible with `show_expired` | no expiry or TTL endpoint found | none observed |
| Delete one | works; **old text remains in the history database** | document delete removed its memories | works |
| Delete all for a user | works; other user kept | bank delete; other bank kept | not probed |
| Cross-user recall | none returned | none returned | none returned |
| Unscoped search | refused | scope is part of the URL; **no credential needed to read another bank** | namespace from run configuration |
| Provenance | user id, `attributed_to`, timestamps, caller metadata field | document id, chunk id, event and mention times, entities, state, proof count | key, namespace, timestamps |
| Injection text | stored verbatim | stored verbatim | not probed |
| Persists across process or server restart | yes | yes | not with `InMemoryStore` |
| Search latency, 20 calls, no real model | 15 ms mean | 28 ms mean | not measured |
| LLM request size per write | about 36,000 characters | about 16,000 characters | none for direct tool calls |

The latencies are not a quality or performance ranking: the data was tiny and the embeddings were fake. Isolation here means the engine filtered by the id it was given. It is **not** access control. The application must decide which id a caller may use.

Consolidation might change the duplicate and contradiction rows for Hindsight. An open upstream issue (#7061) reports restatements from different sources not being merged; it was not reproduced.

## 4. Experiment plan

Each case needs a hypothesis written in the phase's `experiments.md` before running. "Offline" means scripted model and fixed embeddings; "live" means a real model, paced and budgeted.

| # | Topic | Baseline | Engine experiment | Measure | Mode |
|--:|---|---|---|---|---|
| 1 | Short-term conversation state | checkpointer, message history | none | what each framework resends (wire capture) | offline |
| 2 | Long-term memory | LangGraph store | retain then recall in a new session | recall hit | both |
| 3 | Episodic | stored transcripts | Hindsight experience facts, timestamps | answer "what happened when" | live |
| 4 | Semantic | store by key | facts from both engines | fact precision | live |
| 5 | Extraction | none | same transcript into each | missed, invented, wrong-subject facts | live |
| 6 | Consolidation | none | Hindsight observations on and off | facts before and after, information lost | live |
| 7 | Retrieval | keyword | semantic and hybrid | recall@k on a labelled set | live embeddings |
| 8 | Updates | overwrite by key | explicit update, then re-ask | stale answers | both |
| 9 | Duplicate detection | none | exact and paraphrase | duplicates stored | both |
| 10 | Contradictions | last write wins | Pune then Delhi, with and without dates | which is returned, whether both are | live |
| 11 | Expiry | application filter | Mem0 expiry date; Hindsight invalidation | expired items returned | offline |
| 12 | Forgetting and deletion | delete by key | delete one, delete all | residue in every file and table | offline |
| 13 | Cross-session persistence | sqlite checkpointer (not installed today) | kill process, restart | facts surviving; partial writes | offline |
| 14 | Isolation between users | namespaces | wrong id, wildcard, prompt asks for another user | leaks | both |
| 15 | Poisoning and injection | none | stored instruction, later retrieved; AgentDojo-style tool check | unauthorized tool calls | both |
| 16 | Provenance | message ids | trace each fact to its source turn | share traceable | offline |
| 17 | Confidence | none | what each engine exposes | presence and calibration; may be absent | live |
| 18 | Relevance | top-k | distractor memories | irrelevant items injected | live |
| 19 | Token and latency overhead | no memory | each engine | tokens per write and per read; p50, p95 | live |
| 20 | Quality evaluation | existing scorer | labelled lab set; later a public set | task success with and without memory | live |

Suggested batches, each on explicit request: A (1, 2, 13), B (4, 5, 8, 9, 10), C (11, 12, 14, 15, 16), D (3, 6, 7, 17, 18), E (19, 20).

## 5. Integration shape

- Memory reaches both agents the same way: two shared plain functions (`remember`, `recall`) wrapped by each framework, or a pre-model hook. Pick one per experiment and keep it identical across frameworks.
- The engine runs outside the lab environment. Only a thin client, or plain HTTP, touches lab code.
- The **user id comes from application context**, never from model output or tool arguments. This reuses the Phase 2 authorization rule.
- Retrieved memory is inserted as data, not as instructions, and side-effecting tools stay behind the tool-boundary gate.
- `RunResult` is unchanged. Memory reads and writes are recorded as additional trajectory events.
- Telemetry off: `MEM0_TELEMETRY=False`, `GRAPHITI_TELEMETRY_ENABLED=false`. Bind servers to `127.0.0.1`.

## 6. Cost and prerequisites

- No local LLM runtime is installed, and the free provider tier is limited by daily tokens. Estimate: about twenty Mem0 writes would use a 200,000-token day. Plan offline cases first.
- Local embeddings are needed for a meaningful retrieval test. Hindsight's local option needs PyTorch; Mem0 supports several local embedders. Neither was tested.
- Disk is tight (about 19 GB free on C:). Check before installing PyTorch or a local model.
- Decide before batch D whether to install a local model runtime. That is a user decision.

## 7. Open questions

1. Do Hindsight consolidation and reflect work with a small local or free-tier model?
2. What are the real tokens per write for each engine with the chosen model?
3. Does either engine remove deleted content from every store, including logs and traces?
4. How does the Pydantic AI advisory about rebuilding tool results on history reload (GHSA-4cj4-hgwf-4hc4) affect stored histories? Upgrade first.
5. Is any public memory benchmark reproducible on this hardware at zero cost? Not established.
