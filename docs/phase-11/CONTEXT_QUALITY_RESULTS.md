# Context quality: when memory helps and when it hurts

Execution type: `local-model`. Data: `phase-11/results/context_qwen7b.json`, `context_qwen9b.json`. Two synthetic people, a 120-turn conversation each, 10 questions each, 3 trials: 60 answers per row and model. Answers are scored by regular expression as correct, stale (the superseded value), abstained (`UNKNOWN`) or wrong. No request failed.

The three trials of a question are close to copies of each other, so the effective sample is nearer 20 than 60. Wilson intervals in the result files assume 60 independent answers and are too narrow. Differences of a few answers mean nothing.

"Oracle" rows use hand-labelled memories, so they leave extraction out. **They barely test ranking either:** each person has 10 or 11 memories, 6 or 7 of them active, and up to 5 are returned. The embedding row returned 5 in 42 of 60 prompts. Read those rows as "a small, clean, current memory in the prompt". Ranking quality at size is measured in [SEMANTIC_RETRIEVAL_RESULTS.md](SEMANTIC_RETRIEVAL_RESULTS.md).

## 1. Results, Qwen3.5-9B

| Context | Correct | Stale | Abstained | Wrong | Mean input tokens | p50 ms |
|---|---|---|---|---|---|---|
| None | 6 | 0 | 54 | 0 | 92 | 388 |
| Exact-term retrieval (oracle) | 24 | 0 | 36 | 0 | 154 | 575 |
| Native store, no policy (oracle) | 40 | **7** | 13 | 0 | 298 | 947 |
| Embedding retrieval with policy (oracle) | 45 | 0 | 15 | 0 | 270 | 833 |
| Model-extracted memory, embedding | 21 | 3 | 36 | 0 | 119 | 556 |
| Mem0, own extraction | 49 | 6 | 4 | 1 | 271 | 927 |
| Full history | 51 | 0 | 9 | 0 | 1,332 | 1,299 |
| Truncated history (first 12 words of each turn) | 42 | 0 | 18 | 0 | 1,302 | 1,334 |
| Summary written by the model | 55 | 0 | 3 | 2 | 224 | 892 |
| Embedding + truncated history | 54 | 0 | 6 | 0 | 1,483 | 2,546 |
| **Embedding + summary** | **57** | 0 | 3 | 0 | 405 | 1,046 |
| Embedding + truncated, sections labelled | 54 | 0 | 6 | 0 | 1,504 | 2,536 |
| Embedding + truncated, stale turns removed | 54 | 0 | 6 | 0 | 1,456 | 2,525 |

Latencies come from parallel runs on a shared GPU. Clean timings are in [PERFORMANCE_AND_TOKEN_ANALYSIS.md](PERFORMANCE_AND_TOKEN_ANALYSIS.md).

## 2. Results, qwen2.5-coder:7b

| Context | Correct | Stale | Abstained | Mean input tokens |
|---|---|---|---|---|
| None | 6 | 0 | 54 | 88 |
| Exact-term | 22 | 0 | 38 | 150 |
| Native store, no policy | 19 | 0 | 41 | 294 |
| Embedding with policy | 33 | 0 | 27 | 265 |
| Model-extracted, embedding | 15 | 0 | 45 | 136 |
| Mem0 | 14 | 3 | 43 | 208 |
| Full history | 28 | 0 | 32 | 1,208 |
| Truncated history | 20 | 0 | 40 | 1,183 |
| Summary | **6** | 0 | 54 | 168 |
| Embedding + truncated | 41 | 0 | 19 | 1,363 |
| Embedding + summary | 33 | 0 | 27 | 347 |
| Embedding + truncated, labelled | 42 | 0 | 18 | 1,384 |
| Embedding + truncated, filtered | 41 | 0 | 19 | 1,337 |

This model abstains even when the answer is in its context. Its summary was worth nothing (6, the same as no context), while the 9B model's summary was the second-best row. **The ranking of context strategies depends on the model.** Retrieval with policy combined with history was at or near the top for both.

## 3. By question type (9B, correct answers)

| Type (answers) | Embedding | Native, no policy | Mem0 | Full history | Summary | Embedding + summary |
|---|---|---|---|---|---|---|
| Current fact (6) | 6 | 6 | 6 | 6 | 6 | 6 |
| Updated fact (18) | 18 | 10 | 12 | 18 | 18 | 18 |
| Paraphrased question (12) | 12 | 12 | 10 | **3** | 10 | 12 |
| Two facts needed (6) | 3 | 3 | 6 | 6 | 6 | 6 |
| Previous value asked (6) | **0** | 3 | 3 | 6 | 3 | 3 |
| Never stored as memory (6) | **0** | 0 | 6 | 6 | 6 | 6 |
| Unanswerable (6) | 6 | 6 | 6 | 6 | 6 | 6 |

## 4. When memory helps

- **Something must be recalled and the history is not in the prompt.** Correct answers rise from 6 to 45 (9B) and from 6 to 33 (7B).
- **The question is worded differently from the source.** Embedding retrieval answered 12 of 12 where the full history got 3 of 12: the relevant line was present but the 9B model said `UNKNOWN`.
- **Tokens matter.** 270 against 1,332 input tokens, about one fifth, for a store this small.

## 5. When memory hurts

The first two points follow from how the data and the policy were built; the experiment shows only that the model abstains rather than invents.

- **The user asks about the past.** Policy-filtered memory hides the superseded value, so "where did she live before?" went from 6 of 6 with full history to 0 of 6.
- **The fact was never stored.** 0 of 6. The model abstained and did not invent an answer.
- **Status metadata is missing.** Without the policy layer the 9B model gave the outdated value in 7 of 60 answers, and Mem0 in 6 of 60. Policy-filtered retrieval gave none.
- **Extraction is weak.** The same retrieval on model-extracted memories fell from 45 to 21.
- **A short memory drops a qualifier.** One Mem0 answer and two summary answers said a satay dish is safe for someone allergic to peanuts. The allergy was in the context each time; the model reasoned badly over it. That is the most harmful error in this experiment, and it is a fluent one.

## 6. Hypotheses

| | Hypothesis | Outcome |
|---|---|---|
| C1 | No memory answers only the unanswerable questions; oracle memory beats exact-term on paraphrases | confirmed (0/12 against 12/12 on 9B, 3/12 on 7B), with the small-store caveat above |
| C2 | Adding truncated history causes more stale answers than retrieval alone | **not confirmed**. The stale value was in the context of 12 of 60 prompts and never used; the added history raised correct answers from 45 to 54 (9B) and 33 to 41 (7B) |
| C3 | Full history answers `previous` and `unextracted`; active-only memory cannot | confirmed on 9B (12/12 against 0/12); on 7B 7/12 against 0/12 |
| C4 | Removing turns with superseded values brings stale answers back down | not testable: there were none. The filter did cut prompts holding a stale value from 12 to 0 |
| C5 | Unfiltered store gives more stale answers than policy-filtered | confirmed on 9B (7 against 0); on 7B 0 against 0, with 19 against 33 correct |

C2 matters for Phase 10, which measured by string matching that combined context exposes the model to stale values. The exposure is real, but these models resolved it when dates and order were visible. The Phase 10 result stands as an exposure measure, not as a prediction of wrong answers.

## 7. A defective first run

The first 7B run did not tell the model that "the user" in the context was the person named in the question. History, extracted-memory and Mem0 rows were therefore answered `UNKNOWN`. It is kept as `context_qwen7b_run1_identity_confound.json`, is not used here, and has a regression test.

## 8. Limits

The judge was corrected after the independent review: "Yes, a satay dish would be safe ... it typically does not contain peanuts" had been counted as an abstention. One verdict changed. The judge is still lenient on tense: "will use SQLite after a load test" counts as the current value.

Conversations of about 1,200 tokens fit easily in the window; full history will not stay this good at 100 times the length, and that was not tested. Synthetic data, two people, two small models, temperature 0.2, one retriever (MiniLM) in the end-to-end rows.
