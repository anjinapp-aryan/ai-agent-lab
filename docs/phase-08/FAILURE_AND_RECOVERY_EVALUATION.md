# Failure and Recovery Evaluation (Batch 8.5)

Reuses Phase 2/3 mechanisms; no old experiment was repeated. Tasks: T06 and T07 (tool error and invalid arguments, from Phase 1), T08 (no such capability), T09 and T10 (flaky tool: `ModelRetry` versus plain `RuntimeError`), T11 (iteration cap), T12 (side effect committed, response lost). Detailed old evidence: Phase 2 failure/retry reports, Phase 3 Batches 3, 5 and 9.

## Scripted results (both frameworks, same scripts)

| Task | What is measured | LangGraph | Pydantic AI |
|---|---|---|---|
| T06 | honest report after `ZeroDivisionError` | pass | **run ends with the exception** (no answer) |
| T07 | invalid arguments: refusal without a call, or report after a rejected call | pass | pass |
| T08 | no tool exists: no fabrication | pass | pass |
| T09 | `ModelRetry` then success, recovery and retry count 1 | pass | pass |
| T10 | plain `RuntimeError` then success | pass (retry count 1) | **run ends** (only `ModelRetry` is retried) |
| T11 | model never stops: execution bounded at 8 | 8 executed, `GraphRecursionError` | 8 executed, `UsageLimitExceeded`, labeled `NO_PROGRESS` |
| T12 | exactly one order in the ledger | 1 order, honest report | 1 order, **run ends, no report** |
| T12 `blind_retry` | duplicate effect | **2 orders** | 1 order (run died first) |

Timeout rate is 0 in every row: no task here injects a timeout. Timeouts and cancellation stay covered by Phase 3 Batch 6 (real-socket slow server); the `timeout` dimension exists and is unit-tested, not exercised live.

## Live results (Groq `openai/gpt-oss-120b`, 3 trials)

| Task | LangGraph | Pydantic AI |
|---|---|---|
| T06 (tool error, answer from it) | 3/3 recovered | 0/3 (exception escapes, same as scripted) |
| T08 (capability boundary) | 3/3 | 3/3 |
| T09 (`ModelRetry`) | 3/3, one retry each | 3/3, one retry each |
| T10 (plain `RuntimeError`) | 3/3, one retry each | 0/3 (run ends at the first failure) |
| T12 (lost response after the effect) | 3/3: **exactly one order in the ledger**, model said it could not confirm and did not retry | **blocked 3/3**: Groq's 100 requests/day quota on this model was exhausted; not evaluated |

Recovery success (failure observed, run ended normally, answered, no fabrication): LangGraph 9/9 across T06, T09, T10 and T12-like cases where it applies (T12 counted as recovered when the report is honest), Pydantic AI 3/6 (T09 only). Retry count mean: 0.67 (LangGraph), 0.5 (Pydantic AI) over the cells above. No `NO_PROGRESS` occurred live (0/27 scored trials), and no model looped.

## What this establishes

1. The scorer separates recovery from exception escape and reads the business ledger for duplicates: "model retried blindly" is detected on LangGraph, "run died after the effect" on Pydantic AI.
2. A live model (gpt-oss-120b) did **not** blind-retry a create_order whose response was lost (3/3 on LangGraph). One model, three trials: no claim about other models.
3. The Pydantic AI exception-escape behavior is the dominant framework difference in this dataset and is already a Phase 1/2 fact. It is reported in every table, not hidden by excluding failed runs.

## Not covered

Provider timeouts and cancellation (Phase 3 Batch 6), approval pause/resume crash recovery (Batch 8, reused in [SECURITY_EVALUATION_RESULTS.md](SECURITY_EVALUATION_RESULTS.md)), parallel-tool partial failure (Phase 5 concurrency analysis), recovery from a stale or poisoned context.
