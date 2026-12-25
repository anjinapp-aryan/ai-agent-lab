# Real embedding evaluation: models, setup, controls

What was run and how. Result tables are in [SEMANTIC_RETRIEVAL_RESULTS.md](SEMANTIC_RETRIEVAL_RESULTS.md); latency and resources are in [PERFORMANCE_AND_TOKEN_ANALYSIS.md](PERFORMANCE_AND_TOKEN_ANALYSIS.md). Execution type: `local-model`. No fake vector appears in any result named after a model.

## Models executed

| Name here | Model | File | Quantisation | Dimensions | Pooling | Query / document prefix | License |
|---|---|---|---|---|---|---|---|
| `minilm` | sentence-transformers/all-MiniLM-L6-v2 | second-state/All-MiniLM-L6-v2-Embedding-GGUF@544f204f | f16 | 384 | mean | none / none | Apache-2.0 |
| `bge` | BAAI/bge-small-en-v1.5 | CompendiumLabs/bge-small-en-v1.5-gguf@d32f8c04 | f16 | 384 | CLS | "Represent this sentence for searching relevant passages: " / none | MIT |
| `nomic` | nomic-ai/nomic-embed-text-v1.5 | nomic-ai/nomic-embed-text-v1.5-GGUF@0188c9bf | Q8_0 | 768 | mean | "search_query: " / "search_document: " | Apache-2.0 |

- SHA-256 of every file is pinned in `phase-11/local_models.py`; `local_models.py verify` checks them.
- Provider: a local llama.cpp server (v1.2.0, build b13368, Vulkan) on 127.0.0.1, OpenAI-compatible `/v1/embeddings`.
- Normalisation: the server returns unit vectors (squared norm 1.0000 for all three). Similarity: cosine, computed by LangGraph's `InMemoryStore` or by Mem0's embedded Qdrant.
- Chunking: none. One memory, or one dialogue turn, is one vector.
- Retrieval: top 20 recorded, metrics at 1, 3 and 5 (LoCoMo: 5 and 10). Metrics are `lab10.metrics`, unchanged since Phase 10.
- Provider failures: none during the final runs. Every query returned the same ranking on a second full run of each system.

## Systems compared

| System | What it is |
|---|---|
| `store-noindex` | LangGraph `InMemoryStore` without an index. It accepts `query` and ignores it: results are unranked |
| `hash` | The Phase 10 exact-term baseline (hashed bag of words) in the LangGraph index |
| `bm25` | Added in this phase: SQLite FTS5 `bm25()` with the Porter stemmer. A fairer lexical baseline than the fixture |
| `minilm`, `bge`, `nomic` | The real model inside LangGraph's own index |
| `bge-noprefix`, `nomic-noprefix` | Ablation: the same model without its task prefix |
| `mem0-*` | Mem0 2.2.1 with its own OpenAI embedder class pointed at the same server, embedded Qdrant, `infer=False` |

Mem0's OpenAI embedder has no prefix option, so `mem0-bge` and `mem0-nomic` run without prefixes. Their results equal the matching `-noprefix` row, which is the correct comparison.

## Data

1. **`lab-semantic` 1.0.0** (`phase-11/dataset/`): 46 synthetic memories (36 Alice, 10 Bob), 62 labelled queries in 9 categories: exact, synonym, paraphrase, topical, multi-hop, stale, contradiction, cross-user, unanswerable. Labels and eight hypotheses were written before the first run. The author of the harness also wrote the data, so it is easy for good embedders by construction.
2. **LoCoMo** (external check): `snap-research/locomo@3eb6f2c5`, 10 long dialogues, 5,882 turns, 1,531 questions with evidence-turn labels (adversarial category excluded because it has no answer). License CC BY-NC 4.0: the file stays in the git-excluded `.sim/locomo` and is not redistributed.

## Controls

- Score floors are chosen on the `dev` half and reported on the `test` half.
- Positive control for the policy layer: the same store with the policy off does return superseded and conflicting facts.
- Unscoped search returned Bob's record first for 6 of 6 questions about Bob, for every embedder. The zero-leak result therefore comes from the user scope, not from the data.

## Upstream behaviour found

LangGraph's `InMemoryStore.batch` raises `ValueError: Number of embeddings (n) does not match number of indices (m)` when two puts in one batch have the same text and an index is configured; nothing in that batch is stored. Reproduced in `tests/phase_11/test_phase11_lab.py::test_langgraph_batch_put_with_a_repeated_text_raises`. The LoCoMo loader writes repeated texts one by one.

## Reproduce

```
uv run python phase-11/local_models.py up minilm,bge,nomic
uv run python phase-11/embed_eval.py lab        # about 35 s  -> phase-11/results/embeddings_lab.json
uv run python phase-11/embed_eval.py locomo     # about 75 s  -> phase-11/results/embeddings_locomo.json (needs .sim/locomo/locomo10.json)
```

## Limits

English only; short texts; three small models; no reranker, no hybrid lexical-plus-vector search, no approximate index, no scale test. The GGUF conversions were not compared numerically with the original PyTorch weights.
