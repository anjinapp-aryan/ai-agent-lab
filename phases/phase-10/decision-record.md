# Phase 10 decision record

## DR-10.1 BUILD: thin application policy layer and measurement fixtures

- **Need:** the experiments must show what the application has to own when a store (LangGraph `InMemoryStore`, Mem0) does not enforce authorization, provenance, supersession, expiry, or cascade deletion. Neither framework nor engine provides these as one testable unit.
- **Searched:** `docs/phase-10/MEMORY_ECOSYSTEM_REUSE_AUDIT.md` section 6: every candidate leaves isolation authority (who may use an id) to the application; Hindsight and Mem0 provide supersession or expiry only in part and not uniformly.
- **Why not reuse:** no candidate lets one policy be applied identically to the native store and to an external engine, which is what a controlled comparison needs.
- **Scope and limits:** `phase-10/common/lab10/service.py` is about 250 lines over a seven-method storage contract. It has no storage, index, extraction model or consolidation engine. `consolidate()` and `ingest()` are deterministic fixtures (merge identical text, one derived summary per subject; validate scripted candidates against their source turn) used to test deletion cascades, detail loss and grounding. They are not proposed for production.
- **Exit:** if an engine is adopted, its native capability replaces the matching fixture and only the checks remain.

## DR-10.2 Do not build or adopt a vector store; use a token-hash embedder as a fixture only

The LangGraph store's own index is used with a deterministic hashed bag-of-words embedding. It says nothing about semantic quality (B05 is a designed hazard). A real embedding model was not run, so no semantic-retrieval claim exists.

## DR-10.3 External engines

Mem0 2.2.1: ADAPT, isolated venv, evaluated in depth. Hindsight 1.4.1: studied only (source and docs, `provider=none` chunks-only mode noted); not run in this phase because meaningful use needs an LLM for extraction and consolidation and a model download plus the pg0 binary on a disk with about 19 GB free. Graphiti: DEFER. Letta, Hermes memory, LangMem, `MemoryTool`: REFERENCE or STUDY. Rationale and evidence: MEMORY_ECOSYSTEM_REUSE_AUDIT.md.

## DR-10.4 Dataset corrections are recorded, not hidden

The first dev run of dataset 1.0.0 showed five mismatches caused by authoring errors (not backend behaviour). The run is kept as `phase-10/results/memory_dev_dataset_1.0.0.*`; 1.0.1 changed wording and the embedder dimension and kept every hypothesis unchanged.
