# Memory adoption decision

Scope: what to reuse for memory in this lab, from evidence in this phase. This is not a production recommendation. Evidence: MEMORY_ECOSYSTEM_REUSE_AUDIT.md (sources and versions), MEM0_ISOLATED_PROBE.md, the scripted matrix (`phase-10/results/memory_scripted.*`), and MEMORY_SECURITY_REPORT.md.

| Candidate | Decision | Basis |
|---|---|---|
| LangGraph `InMemoryStore` | **ADOPT** as the lab's control and substrate | installed, no new dependency; fails every policy scenario raw, passes them with the application layer; no TTL, no persistence |
| Pydantic AI `ConversationStore` | **ADOPT** for short-term baselines only | `scope=` works; no long-term role |
| Mem0 2.2.1 | **ADAPT**, isolated venv only, as a contrast engine | runs offline with `infer=False`; scoping and expiry (date granularity) work; **deleted text stays on disk** (`history.db`, Qdrant sqlite); never `[extras]` (pins `langchain-core<1.0`); telemetry on by default (set off); the LLM extraction path was **not** evaluated |
| Hindsight 1.4.1 | **STUDY** (no run) | richest feature surface on paper; auth off and binds all interfaces by default; offline only in chunks-only mode (no extraction, consolidation or reflect); needs a model download and the pg0 binary; not executed, so no behavioural claim |
| Graphiti 1.0.1 | **DEFER** | bi-temporal contradiction handling is distinct, but every ingestion needs an LLM and a graph database |
| LangMem | **STUDY** | tools over `BaseStore`; adds nothing the shared functions lack |
| Letta, Hermes memory, Pydantic AI `MemoryTool` | **REFERENCE** | designs worth reading (memory blocks, bounded curated files with a write-time injection scan, provider tool marker); not libraries to import |
| A custom memory engine, vector store or consolidator | **REJECT** | policy; the thin `service.py` is measurement scaffolding (decision record DR-10.1) |

## Preconditions before any engine reaches a real agent

1. Authorization of the user id is application code; no candidate provides it. Identity from the transport only.
2. A deletion contract that covers every store the engine writes (history tables, indexes, logs, traces). Mem0 fails it on disk; a purge needs deleting the data directory or compacting its sqlite files, which was not tested here.
3. Provenance and trust labels written by the application from the channel, and a rule that retrieved memory is data, never authority; side effects stay behind the Batch 8 gate.
4. A decision on a real embedding model and an LLM extraction path, both unmeasured here.

## Recommendation (not an adoption)

Keep LangGraph `BaseStore` plus the application policy layer as the lab's memory baseline. For the next memory step run Mem0's inferring path (needs a model decision) and a purge test, and run Hindsight in chunks-only mode if the disk and download are acceptable. Do not integrate more engines before one of them passes the deletion and isolation scenarios with a purge procedure.
