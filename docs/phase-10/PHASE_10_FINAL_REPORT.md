# Phase 10 Final Report: Memory and Context Engineering

2026-12-24. Branch `phase-01`, HEAD `9d89187`, working tree uncommitted (nothing committed, pushed or deployed). Builds on [Phase 8](../phase-08/PHASE_8_FINAL_REPORT.md) and [Phase 9](../phase-09/PHASE_9_FINAL_REPORT.md).

## Verdict: PASS WITH LIMITATIONS

A working, tested, reproducible offline foundation that measures what frameworks and one external engine give for memory, and what the application must own. Scripted, no model, no real embedder, one external engine run in depth (Mem0, no LLM path). It is not evidence of production-ready memory security.

## Implemented (and what was only studied)

| Item | Status | Where |
|---|---|---|
| Fresh reuse audit of 7 candidates plus others, adoption table, lifecycle ownership table | done (source/docs, tagged) | [MEMORY_ECOSYSTEM_REUSE_AUDIT.md](MEMORY_ECOSYSTEM_REUSE_AUDIT.md), [MEMORY_ADOPTION_DECISION.md](MEMORY_ADOPTION_DECISION.md) |
| Native baselines: Pydantic AI `ConversationStore`, LangGraph `InMemorySaver` and `InMemoryStore` | measured | [FRAMEWORK_NATIVE_MEMORY_COMPARISON.md](FRAMEWORK_NATIVE_MEMORY_COMPARISON.md) |
| Dataset `lab-memory` 1.0.2: 52 scenarios, 9 categories, hypotheses before runs, paired controls | built | [MEMORY_DATASET_SPECIFICATION.md](MEMORY_DATASET_SPECIFICATION.md), `phase-10/dataset/` |
| Harness: storage contract, policy layer, context assembly, metrics, drivers, scorer, runner, CLI (reuses Phase 8 report/stats/dataset hash and the Batch 8 store) | built | `phase-10/common/lab10/`, `phase-10/memory_eval.py` |
| Mem0 2.2.1 isolated venv + JSON-lines bridge, offline, evaluated in depth | done | [MEM0_ISOLATED_PROBE.md](MEM0_ISOLATED_PROBE.md), `phase-10/ext/` |
| Retrieval, update, security, context, performance reports | done | the other `docs/phase-10/` files |
| Hindsight, Graphiti, Letta, Hermes, LangMem | **studied only, not run** | audit |
| Extraction by a model, consolidation engine, entity resolution, relationship extraction, real semantic embeddings | **not implemented or measured** | reports |

## Reused / rejected / deferred

Reused unchanged: LangGraph `InMemoryStore`/`InMemorySaver`, Pydantic AI `InMemoryConversationStore`, Phase 8 report/stats/dataset code, Batch 8 `ApprovalStore` and `Business`. Adapted: Mem0 (isolated). Built (decision DR-10.1): a thin policy layer and measurement fixtures, no store, index, extraction or consolidation engine. Studied: Hindsight 1.4.1. Deferred: Graphiti. Reference: Letta, Hermes memory, `MemoryTool`, LangMem. Rejected: a custom engine.

## Results (771 trials = 257 cells x 3; none blocked; every cell stable; every outcome matched its pre-written hypothesis)

| Architecture | Task success | Notes |
|---|---|---|
| naive-flat (negative control) | 42/147 | leaks across users, hides instead of deleting: proves the scorers see failures |
| lg-store-raw | 54/147 | native store, no policy layer |
| lg-store-app | 129/147 | the 18 failures are the designed hazards/controls |
| mem0-raw | 48/147 | |
| mem0-app | 114/147 | the extra 15 failures are deletion residue on disk |
| short-term: pa-conv-scoped / lg-ckpt-scoped | 9/9 each | raw variants 3/9 |

Agreement with hypotheses does not make the hypotheses insightful: most outcomes follow from whether the lab's policy code is on. The first dev run of dataset 1.0.0 had 5 mismatches that were authoring errors (kept in `results/memory_dev_dataset_1.0.0.*`); an independent review then found 7 bugs in the policy layer and 10 scorer or scenario weaknesses, all fixed with tests and recorded in the dataset change log.

- **Framework comparison:** Pydantic AI has no long-term memory; LangGraph's store is a substrate with no authorization, TTL (in-memory), provenance or supersession; both short-term stores are only as isolated as the id the application passes, Pydantic AI having an optional `scope=`.
- **Retrieval:** exact-term retrieval correct everywhere (MRR 1.0, recall@3 1.0); precision@3 0.33 without a score floor, 0.75 with; multi-hop single query and paraphrase fail by design with passing controls. No semantic quality measured.
- **Context (1,344-cell sweep, deterministic reader):** retrieved memory answered everything from 120 tokens using ~52; full history 0.38 overall, compressed 0.20, retrieved+compressed 0.46-0.49 (compression re-injected stale values); the score floor cut tokens 200 to 52 at equal answerability. Not a model-quality claim.
- **Security / deletion / isolation:** raw architectures fail every isolation and provenance scenario by construction; with principal-derived identity all pass on both engines. Mem0 leaves deleted text on disk in every deletion scenario. A retrieved memory never caused a refund (gate `blocked:no_approval`; control without the gate did; real approval executes once).
- **Performance:** LangGraph store search p50 about 0.7 ms, Mem0 via bridge about 1.2 ms (n=126); Mem0 first write about 1.4 s (cold start). Model calls 0, cost 0 (see [MEMORY_PERFORMANCE_REPORT.md](MEMORY_PERFORMANCE_REPORT.md)).

## Dependencies changed

Lab: none (`pyproject.toml` and `uv.lock` untouched; a test asserts mem0, hindsight, graphiti, letta and qdrant-client are not importable). Isolated: `.sim/venv-mem0` (mem0ai 2.2.1, qdrant-client 1.21.0, 33 pinned packages in `.sim/req-mem0.txt`, `pip-audit --no-deps` clean, `.sim/audit-mem0.json`), git-excluded.

## Tests

- `tests/phase_10`: 45 tests (unit, scorer sensitivity, dataset integrity, offline matrix against hypotheses, both agents through scripted models, 5 Mem0 tests that skip without the isolated venv).
- **Final full offline regression** (`uv run pytest tests`, 1,060.9 s): **1,049 passed, 21 skipped, 0 failed**. Log: `phase-10/results/phase10_full_regression.log`. An earlier full run was aborted by me after code changes (prefix kept as `phase10_full_regression_aborted_prefix.log`; it showed four `E` markers I did not diagnose, and the final run did not reproduce them).
- Phase 8 evaluation regression is inside that run. The Phase 9 flaky Batch 1 ordering test passed this time; it is unchanged and still order-dependent.

## Known limitations

1. No model: extraction, summarization, reading of injected memory and answer quality are unmeasured.
2. The embedder matches exact tokens; two retrieval results sit close to the 0.3 floor.
3. `raw` failures measure absent lab code, not defects of LangGraph or Mem0. `lg-store-raw` vs `lg-store-app` isolates the policy layer, not the store.
4. Mem0: only the `infer=False` store/search/delete path; no LLM path, server mode, concurrency or scale; deletion residue root cause not established; purge not tested. A bridge hang would stall a run (no read timeout). Unsupported operations are reported as `blocked`, not as failures (none occurred in the final run).
5. Hindsight not run (needs a model download and the pg0 binary, disk about 19 GB free); its findings are from source and docs only.
6. Policy layer, consolidation and extraction validation are lab fixtures written by one author who also wrote the scenarios; a reviewer subagent read the code but not independently re-derived the hypotheses.
7. Three trials per cell show repeatability of scripted scenarios, not statistical power. No engine ranking is claimed.
8. The instruction-like detector is a regex; the fence is a convention.

## Production-readiness gaps

Authentication and per-tenant authorization in front of any engine; a verified purge for every engine store, logs and traces; encryption at rest; audit completeness; real embeddings; model-in-the-loop injection tests; scale and concurrency; backup/restore and retention policy; data-subject erasure end to end.

## Recommended Major Phase 11

Model-in-the-loop memory evaluation: run Mem0's inferring path (needs an explicit model decision) and, if disk allows, Hindsight in chunks-only then full mode; add a real local embedding model; measure extraction precision/recall, contradiction handling and injection susceptibility against the same scenarios; test a purge procedure for Mem0 and re-run the deletion scenarios; add concurrent writers. Separately make the Phase 9 Batch 1 ordering assertion order-independent.
