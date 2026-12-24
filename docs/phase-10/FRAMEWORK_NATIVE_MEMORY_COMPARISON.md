# Framework-native memory comparison

Installed: `pydantic-ai-slim` 2.74.0, `langgraph` 1.2.18, `langgraph-checkpoint` 4.3.1. Evidence: source reading (see MEMORY_ECOSYSTEM_REUSE_AUDIT.md section 2) and the scripted scenarios S01-S03 and the `lg-store-*` rows of the matrix. Tags: [V] observed here, [S] read from installed source.

## Headline

The two frameworks do not offer the same thing, so they are not compared on identical long-term tasks.

- **Pydantic AI has no long-term memory.** [S] It has a short-term `ConversationStore` (`scope=`, `delete`), a `ProcessHistory` hook that rewrites history before each request, an embeddings API (embedding only, no store), and `MemoryTool`, a provider tool marker whose storage the client must write. A long-term architecture for Pydantic AI would be application code, so none was built.
- **LangGraph has two different things that must not be confused.** The checkpointer is short-term thread state; `BaseStore` is a long-term key-value index with an optional vector index. Neither extracts, consolidates, resolves contradictions or scores confidence. [S]

## Short-term: the same three scenarios on both (S01-S03, 3 trials each, all passed their hypothesis)

| Property | Pydantic AI `InMemoryConversationStore` | LangGraph `InMemorySaver` thread |
|---|---|---|
| Ownership check on load without an owner argument | none: another user loaded the conversation by id [V] | none: the thread id is the only handle [V] |
| With the native owner mechanism | `scope=user`: another scope sees nothing, foreign delete is a no-op [V] | no native owner: the application must prefix the thread id and check it (`lg-ckpt-scoped` does so in lab code) [V] |
| Foreign delete without owner | removed the owner's conversation [V] | removed it [V] |
| Delete by the owner | no residue in the in-memory store after delete [V]; docstring warns delete is backend-dependent [S] | no residue after `delete_thread` [V] |
| Isolation is | an application-asserted string, not authentication | the application's thread-id convention |

Reading: both short-term stores are only as isolated as the id the application passes. Pydantic AI at least has a parameter for it; LangGraph has none.

## Long-term: LangGraph `InMemoryStore` as substrate

| Observation | Result |
|---|---|
| Semantic index | works with a supplied embedder; here a hashed bag of words, so only token overlap is measured [V] |
| Namespace isolation | element-wise prefix: `("t1","alice")` did not match `("t1","alice2")` (E06 passed on `lg-store-raw`) [V]. An empty prefix crosses all namespaces [S, audit] |
| Namespace labels | cannot contain a period (an `InvalidNamespaceError` stopped the first policy design; the lab uses `:`) [V] |
| Delete | removes value and vectors: no residue scan hit after F01 and F02 on `lg-store-raw` [V] |
| TTL | not supported by `InMemoryStore` (`put(ttl=)` raises `NotImplementedError`) [S, audit]; expiry here is application-side on a logical clock |
| `created_at` | reset on every put [S, audit], so "first written" must be kept inside the value |
| Authorization, provenance, supersession, expiry filter, cascade to derived records | none; `lg-store-raw` failed every scenario that needs them (matrix) |
| Persistence | none for `InMemoryStore` |

`lg-store-raw` passed 54 of 147 trials; the same store with the application policy layer passed 129 of 147 (hypotheses written in advance matched in every trial, 3 trials per cell). The difference is application code, not framework features: see MEMORY_SECURITY_REPORT.md and PHASE_10_ARCHITECTURE.md.

## What was not compared

Pydantic AI `ProcessHistory` as a context-assembly mechanism was not run as a separate experiment (the context modes are framework-neutral functions; both agents receive the assembled text through `instructions=` in `tests/phase_10/test_memory_agents.py`, 8 tests, scripted). A real embedding model, a database-backed store (TTL), and agent-initiated memory tools (LangMem style) were not measured.
