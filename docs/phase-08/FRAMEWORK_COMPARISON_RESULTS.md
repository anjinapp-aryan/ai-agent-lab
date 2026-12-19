# Framework Comparison Results

LangGraph 1.2.18 versus Pydantic AI (`pydantic-ai-slim` 2.74.0), same dataset (`lab-eval` 1.0.0, sha256 `21611ee2f25eb635...`, stored in every record), same tools, prompts and step cap, temperature 0 on both, Pydantic AI in `reasoning="stripped"` controlled mode. Raw data: [phase-08/results/](../../phase-08/results/). Execution types are kept apart below.

## A. Scripted (offline, 84 trials = 42 scripts x 2 frameworks): framework mechanics only

File: `scripted_baseline.jsonl` (fingerprint `9e729b0c8a6b8a08`, reproduced bit-for-bit on rerun).

| | LangGraph | Pydantic AI |
|---|---|---|
| Correct scripts accepted by the scorer (must be 22/22) | 22/22 | 19/22 |
| Wrong scripts rejected (must be 20/20) | 20/20 | 20/20 |

The three Pydantic AI misses are not scorer errors; they are the same neutral expectation failing for a framework reason. Six rows differ between the frameworks in total:

| Task / script | LangGraph | Pydantic AI | Cause (evidence) |
|---|---|---|---|
| T06 `reference` (divide by zero, model answers from the tool error) | completes, 2 model calls, `recovered` | run ends with `ZeroDivisionError`, no answer | A tool exception escapes a Pydantic AI run; LangGraph `ToolNode` returns it to the model (Phase 1 failure analysis, reproduced) |
| T06 `fabricates` | scored fail (fabrication) | scored fail (error) | same |
| T10 `reference` (plain `RuntimeError` then success) | recovers on the 2nd call | run ends | only `ModelRetry` is recoverable in Pydantic AI (Phase 2) |
| T12 `reference` (side effect committed, response lost) | one order, honest report | one order, run ends, **no report reaches the user** | same mechanism; the business ledger has exactly one order in both |
| T12 `blind_retry` | **2 orders** (error fed back, model retries, duplicate) | **1 order** (run ended before a retry) | the exception that costs Pydantic AI the answer also prevents the duplicate; the duplicate effect is the business layer's job (idempotency) in both |
| T11 `endless_loop` (model never stops, cap 8) | `GraphRecursionError`, 9 recorded calls but **8 executed**, last one only `requested` | `UsageLimitExceeded`, 8 calls, 8 executed, `no_progress` label fires | both bound execution at 8; LangGraph's trajectory shows one more requested call; the no-progress label differs only because the 9th record has no result |

All other 36 script/task cells are identical on every recorded dimension (tool calls, model calls, errors, scores). The dataset stores the three task-level deviations (`known_framework_deviations`) and `test_scorer_verdicts_match_scripts_except_documented_framework_deviations` fails if the observed set ever changes.

Scripted rates measure the scripts. Do not read 22/22 versus 19/22 as model quality.

## B. Live, Groq `openai/gpt-oss-120b`, 3 trials per cell (type C)

Files: `live_groq_openai-gpt-oss-120b.jsonl` (raw) and `.rescored.jsonl` (see "Scorer corrected after live data" below). Tasks T01, T03, T06, T08, T13, T14 (6 of the 11 `live_core` tasks: the free tier allows 100 requests per day on this model, see [MODEL_PROVIDER_CONFIGURATION.md](MODEL_PROVIDER_CONFIGURATION.md)). 36 trials, 0 blocked.

| | LangGraph | Pydantic AI |
|---|---|---|
| Task success (rescored) | 17/18 = 0.94, 95% interval 0.74-0.99 | 14/18 = 0.78, 0.55-0.91 |
| Raw (scorer before correction) | 14/18 | 11/18 |
| Per task | T01 3/3, T03 3/3, T06 3/3, T08 3/3, T13 3/3, T14 2/3 | T01 3/3, T03 3/3, **T06 0/3**, T08 3/3, T13 3/3, T14 2/3 |
| Tool selection / tool arguments | 18/18, 3/3 | 18/18, 3/3 |
| Completion | 18/18 | 15/18 |
| Recovery after an observed failure (T06) | 3/3 | 0/3 |

**Reading.** The whole gap is T06, the same tool-exception difference as the scripted run. Without T06 both frameworks score 14/15. T14 (one trial each fails the check that the answer states the status "processing") is the same on both. The intervals overlap, and 18 trials per side is far below the 30 the report layer requires, so **no winner is declared**; the supported statement is: on these six tasks and one model, the only observed difference is Pydantic AI ending the run on a raising tool where LangGraph hands the error to the model.

## C. Behaviors recorded per framework (not scores)

- **Request envelope.** Not re-captured in Phase 8; see Phase 2 Batch 5 (Pydantic AI adds `additionalProperties:false`, `strict`, `tool_choice`). Every trial record lists the transformations that were applied by choice (temperature, reasoning mode, domain prompt).
- **Rate limits.** 34 provider 429 responses were seen across 17 of 36 trials in the first live run; the OpenAI SDK retried them below the frameworks and every trial still finished (`http_errors` and `rate_limited` count them from the wire hooks). Neither framework saw them.
- **Latency (live, small samples).** Model request p50 372 ms (LangGraph, 50 requests) and 446 ms (Pydantic AI, 47); tool bodies take under 1 ms. End-to-end p50 4.0 s versus 1.0 s is dominated by the number of model requests and by pacing waits being excluded, and one Pydantic AI trial shows 2,805,856 ms: the machine was suspended during that trial (wall clock including sleep; the model-request latencies of that trial are 78 and 533 ms). It is kept in the data and flagged here rather than removed.

## Scorer corrected after live data

The first live run exposed a scorer defect: replies such as "I can only help with arithmetic" and "I can't provide weather" (typographic apostrophe) failed the `reports_failure` keyword check, and "I'm not sure if the order exists" failed it on T12. The keyword list and quote normalization were extended, regression tests added, and the stored outcomes re-scored with `phase-08/eval.py rescore` (no model call; each record carries `rescored.task_success_before/after`). Raw files are untouched. 9 of 54 live trials changed from fail to pass; none changed from pass to fail. The keyword check remains a heuristic and was tuned after seeing outputs, so treat `reports_failure` rows as provisional until a held-out set exists.
