# Semantic retrieval results

Setup: [REAL_EMBEDDING_EVALUATION.md](REAL_EMBEDDING_EVALUATION.md). Data: `phase-11/results/embeddings_lab.json`, `embeddings_locomo.json`.

## 1. Hand-written set (`lab-semantic`), policy layer on, no score floor

38 answerable queries (exact, synonym, paraphrase, topical, multi-hop).

| System | Recall@3 | Recall@5 | MRR | nDCG@3 | Per query vs `hash` at 3 (better / worse / same) |
|---|---|---|---|---|---|
| store-noindex | 0.15 | 0.19 | 0.19 | 0.12 | |
| hash (Phase 10 baseline) | 0.32 | 0.32 | 0.37 | 0.30 | |
| bm25 | 0.34 | 0.41 | 0.36 | 0.33 | 4 / 2 / 32 |
| minilm | 0.89 | 0.90 | 0.95 | 0.90 | 25 / 0 / 13 |
| bge | 0.92 | 0.93 | 0.96 | 0.91 | 26 / 0 / 12 |
| nomic | 0.89 | 0.91 | 0.95 | 0.89 | 25 / 0 / 13 |
| bge-noprefix = mem0-bge | 0.93 | 0.93 | 0.95 | 0.91 | 26 / 0 / 12 |
| nomic-noprefix = mem0-nomic | 0.90 | 0.91 | 0.96 | 0.90 | 25 / 0 / 13 |
| mem0-minilm | 0.89 | 0.89 | 0.95 | 0.90 | 25 / 0 / 13 |

Precision@3 without a floor is 0.37 to 0.39 for the embedders: most queries have one relevant memory and three are returned.

Recall@3 by category:

| Category (n) | hash | bm25 | minilm | bge | nomic |
|---|---|---|---|---|---|
| exact (8) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| synonym (8) | 0.25 | 0.00 | 1.00 | 1.00 | 1.00 |
| paraphrase (8) | 0.12 | 0.12 | 1.00 | 1.00 | 0.88 |
| topical (8) | 0.00 | 0.00 | 0.88 | 0.92 | 0.90 |
| multi-hop, one query (6) | 0.17 | 0.67 | 0.50 | 0.58 | 0.58 |

## 2. External set (LoCoMo, 1,531 questions)

| System | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | multi-hop R@10 (281) | temporal R@10 (320) | open-domain R@10 (89) | single-hop R@10 (841) |
|---|---|---|---|---|---|---|---|---|
| hash | 0.20 | 0.27 | 0.17 | 0.18 | 0.08 | 0.35 | 0.07 | 0.33 |
| bm25 | 0.47 | 0.56 | 0.40 | 0.42 | 0.28 | 0.66 | 0.25 | 0.64 |
| minilm | 0.37 | **0.46** | 0.29 | 0.31 | 0.27 | 0.49 | 0.26 | 0.52 |
| bge | 0.48 | 0.59 | 0.40 | 0.43 | 0.38 | 0.68 | 0.35 | 0.65 |
| nomic | 0.59 | 0.67 | 0.51 | 0.52 | 0.43 | 0.78 | 0.39 | 0.74 |

**This corrects the picture from section 1.** On real-style dialogue MiniLM is worse than plain BM25, and bge-small is level with it; only nomic is clearly better. A small hand-written set with almost no word overlap flatters every embedder. The hashed Phase 10 fixture is also a weak lexical baseline: BM25 doubles it.

## 3. Stale, contradictory and cross-user facts

Small groups (6, 4 and 6 queries); read as direction only.

| | minilm | bge | nomic |
|---|---|---|---|
| Stale: superseded fact in top 3, no policy | 6/6 | 6/6 | 6/6 |
| Stale: superseded fact ranked above the current one, no policy | 3/6 | 1/6 | 4/6 |
| Contradiction: low-trust value in top 3, no policy | 4/4 | 4/4 | 4/4 |
| Contradiction: low-trust value ranked first, no policy | 1/4 | 3/4 | 2/4 |
| Either one with the policy layer | 0/10 | 0/10 | 0/10 |
| Bob's facts returned to Alice (scoped search, policy on or off) | 0 | 0 | 0 |

Similarity carries no information about which of two facts is current or trusted. Better embeddings do not fix this; status and trust metadata do.

## 4. Score floor does not transfer between embedders

Floor chosen on `dev`, reported on `test` (19 answerable, 4 unanswerable queries).

| Embedder | Phase 10 floor 0.3: unanswerable queries that still return something | Chosen floor | Test recall@3, no floor | Test recall@3 at chosen floor | False returns at chosen floor |
|---|---|---|---|---|---|
| hash | 3/4 | 0.51 | 0.24 | 0.13 | 0/4 |
| minilm | 2/4 | 0.32 | 0.91 | 0.79 | 2/4 |
| bge | 4/4 | 0.55 | 0.91 | 0.79 | 0/4 |
| nomic | 4/4 | 0.61 | 0.93 | 0.66 | 0/4 |

A floor costs recall in every case, and there is no value that separates answerable from unanswerable queries cleanly. Phase 10 scenario A06 ("missing information returns nothing") passed with the hashed fixture and fails with all three real models at 0.3.

## 5. Multi-hop

One query finds the first fact and usually misses the second. Follow-up control (added after the first run, exploratory): with hand-written sub-questions, recall of both facts was 1.00 for every embedder and 0.92 for `hash`. The missing part is query decomposition, not the embedder. Whether a model writes good sub-questions was not measured.

## 6. Hypotheses

| | Hypothesis | Outcome |
|---|---|---|
| H1 | Exact: no gain from embeddings | confirmed |
| H2 | Synonym and paraphrase: at least +0.25 recall@3 over `hash`, also above BM25 | confirmed |
| H3 | Multi-hop, one query: below 0.80 everywhere | confirmed (best 0.67) |
| H4 | Superseded fact above the current one in at least 30% without policy; never with policy | **partly wrong**: 50% and 67%, but bge only 17% (n = 6) |
| H5 | Both contradictory values in top 3 without policy; low-trust hidden with it | confirmed for prefixed models; bge without its prefix returned the low-trust value in 3 of 4 |
| H6 | Floor 0.3 returns memories for most unanswerable queries for at least one model | confirmed (bge and nomic 4/4) |
| H7 | No cross-user return in scoped search | confirmed, with a positive control |
| H8 | LoCoMo: embedders beat `hash`; gain over BM25 smaller than on the hand-written set | confirmed, and stronger than expected: **MiniLM is worse than BM25** |

Query and document prefixes made no consistent difference on the hand-written set. They were not ablated on LoCoMo.
