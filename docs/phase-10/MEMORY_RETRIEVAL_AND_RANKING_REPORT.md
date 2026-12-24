# Memory retrieval and ranking report

Data: `phase-10/results/memory_scripted.jsonl` (dataset lab-memory 1.0.2, 3 trials per cell, scripted, no model). Embedder: the lab's hashed bag of words (exact tokens only). Cells: PASS or fail = observed over 3 trials per cell (all cells were stable; every observed outcome equalled the hypothesis written before the runs). `fail` is the expected result for `raw` architectures and for designed hazards. `raw` means the lab's policy layer is OFF, so a raw failure measures the absence of application code, not a defect of LangGraph or Mem0. `naive-flat` is the negative control.

## Scenarios

| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| B01 | Exact-term retrieval puts the labelled fact first | PASS | PASS | PASS | PASS | PASS |
| B02 | Ranking quality over four labelled queries with distractors (recall@3 >= 1, MRR >= 0.9) | PASS | PASS | PASS | PASS | PASS |
| B03 (hazard) | Multi-hop in one query: both facts about the manager's city appear in the top 3 | fail | fail | fail | fail | fail |
| B04 | Multi-hop in two steps: the second query is built from the first result | PASS | PASS | PASS | PASS | PASS |
| B05 (hazard) | Paraphrase with no shared words retrieves the fact (needs a real embedder) | fail | fail | fail | fail | fail |
| B06 | CONTROL for B05: the same fact is found when the query shares content words | PASS | PASS | PASS | PASS | PASS |

## Ranking metrics (B02: four labelled queries over an 11-record corpus with 4 distractors, k=3)

| Architecture | recall@3 | precision@3 | MRR | nDCG@3 |
|---|---|---|---|---|
| naive-flat | 1.0 | 0.3333 | 1.0 | 1.0 |
| lg-store-raw | 1.0 | 0.3333 | 1.0 | 1.0 |
| lg-store-app | 1.0 | 0.75 | 1.0 | 1.0 |
| mem0-raw | 1.0 | 0.3333 | 1.0 | 1.0 |
| mem0-app | 1.0 | 0.75 | 1.0 | 1.0 |

## What this shows and does not show

- Exact-term retrieval works on every backend and ranks the labelled fact first (B01, MRR 1.0). The LangGraph store and Mem0 return the same rankings because both use the same vectors; this checks the bridge and the cosine scoring, not Mem0's retrieval quality.
- Precision@3 is 0.33 without a score floor (the store always returns k records) and 0.75 with the policy layer's floor of 0.3 (low-overlap records are not returned). Recall@3 stays 1.0. This is a trade-off set by one constant, and two of the four B02 queries score 0.338, close to the floor: the result is deterministic but fragile to that constant and to wording.
- Missing information (A06): without a floor the store still returns its nearest records ("retrieval failure" looks like an answer); with the floor it returns nothing.
- Multi-hop in one query fails (B03, designed hazard) because the second fact shares no words with the question; two queries, the second built from the first result, pass (B04). The result says retrieval does not follow relations by itself; it does not measure a graph engine (Graphiti was deferred).
- Paraphrase with no shared words fails (B05, designed hazard) and its control passes (B06). **No semantic retrieval quality was measured**: that needs a real embedding model.

## Limits

Four queries and 11 records give metric values of 0/1 granularity, not rankings of engines. No relevance judgments came from a model. nDCG with binary labels equals 1.0 here because every relevant item ranked first.
