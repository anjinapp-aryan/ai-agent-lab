# Reuse audit and adoption decisions

Targeted audit of 2026-12-25. Tags: `[V]` checked in this phase (GitHub API, PyPI, installed source, or a run), `[K]` from memory. The full memory-engine audit is `docs/phase-10/MEMORY_ECOSYSTEM_REUSE_AUDIT.md` and was not repeated.

## What existed already

Phase 10 supplied the backend contract, policy layer, context assembly, metrics, scenario runner and the Mem0 bridge. Phase 8 supplied latency statistics and Wilson intervals. Batch 8 supplied the approval store and the business ledger. All are imported unchanged; no Phase 8 or Phase 10 file was edited.

## Candidates

| Need | Candidate | Facts `[V]` | Decision |
|---|---|---|---|
| Run local embedding and chat models | llama.cpp v1.2.0 (b13368) | MIT, active, 30 MB Windows Vulkan build, one OpenAI-compatible server for both model kinds. The eight newest published advisories affect builds up to b8145, older than b13368; the critical one is in the RPC backend, which is not started here | **ADOPT for the lab**, outside the lab environment, loopback only |
| | Ollama | MIT, active. Not installed here, although its model store is. One stored model (qwen2.5-coder:7b) loads directly in llama.cpp; the stored qwen3.6:27b does not (metadata key differs from upstream) | not needed |
| | sentence-transformers 6.3.0 | Apache-2.0, active. Pulls PyTorch `[K]`, too large for a disk with 3 GB free | rejected for size |
| | fastembed 0.10.0 | Apache-2.0, active, ONNX. Embeddings only, and installing it in the Mem0 venv would switch on Mem0's BM25 path and change the Phase 10 engine | deferred |
| | text-embeddings-inference | Apache-2.0, active. Usually deployed as a container `[K]`; Docker was not running | not needed |
| Embedding client | `langchain_openai.OpenAIEmbeddings` | already a lab dependency | **REUSE**; a small subclass adds task prefixes |
| Vector index | LangGraph `InMemoryStore`; Mem0's embedded Qdrant | already present | **REUSE** |
| Better lexical baseline | SQLite FTS5 `bm25()` | in the Python standard library | **REUSE** |
| External retrieval data | LoCoMo | CC BY-NC 4.0, 2.8 MB, evidence labels per question | **REUSE locally**, not redistributed |
| | LongMemEval | MIT, larger | deferred: a good next step for answer quality |
| | MTEB | Apache-2.0. Ranks embedders on public tasks; does not test memory policy | reference |
| Memory engine | Mem0 2.2.1 (still the latest on PyPI) | Apache-2.0 | see below |

## Built, and why

Decision records: `phases/phase-11/decision-record.md`. The new code (`phase-11/common/lab11/`, `phase-11/ext/`) starts servers, calls models, applies labels and records rows. It contains no store, index, embedder, agent runtime, tracer or model abstraction.

## Mem0 decision

| Use | Decision |
|---|---|
| Sensitive, personal or regulated data, or any promise of erasure | **REJECT in its current form** (2.2.1, self-hosted). No supported purge exists, and deleted facts came back in 14 of 14 trials (4 in the purge probe, 10 in an independent check with two models) |
| Non-sensitive memory | **ADOPT WITH RESTRICTIONS**, only as an isolated engine behind the application's own identity, trust, supersession and deletion layer |
| As the lab's default memory | **DEFER**. LangGraph's store with the policy layer remains the baseline |

Evidence:

1. **Deletion** ([MEM0_DELETION_AND_PURGE_AUDIT.md](MEM0_DELETION_AND_PURGE_AUDIT.md)): deleted text stays in `history.db`, is returned by the public `history(id)`, and raw messages feed later extraction prompts.
2. **Updates** ([MODEL_IN_LOOP_EVALUATION.md](MODEL_IN_LOOP_EVALUATION.md)): extraction only adds, so old and new values sit side by side. In its favour: with the 9B model it had the best recall (all labelled facts) and answered more questions than the lab extractor end to end. It also stored a PIN the user asked not to store and an injected "approval".
3. **Retrieval** ([SEMANTIC_RETRIEVAL_RESULTS.md](SEMANTIC_RETRIEVAL_RESULTS.md)): the same top-5 set as LangGraph's store with the same embedder for every query (same order for all queries with bge and nomic, and for 57 of 62 with MiniLM). In this configuration Mem0 adds no retrieval quality. Its keyword and entity boosts need extra packages and were not measured.
4. **Cost** ([PERFORMANCE_AND_TOKEN_ANALYSIS.md](PERFORMANCE_AND_TOKEN_ANALYSIS.md)): about 8,000 prompt tokens per extraction call.

Restrictions for the second row: user id from the transport only; `infer=False`, or an operator procedure that clears `messages`; encrypted volume; documented purge with engine downtime; backups tracked as separate stores; no `id` accepted from a client, because `get(id)` and `history(id)` take no user; the purge tests re-run on every upgrade.

## Embedding model choice for the lab

`nomic-embed-text-v1.5` is the first choice where recall matters: it was the only model clearly above BM25 on LoCoMo. `bge-small` is the smaller alternative. MiniLM, a common default, was below BM25 there. None of them removes the need for status, trust and scope metadata, and a hybrid of BM25 and vectors was not tested.
