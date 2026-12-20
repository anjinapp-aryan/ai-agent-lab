# Durable scenario specification (`lab-durable` 1.0.1)

File: `phase-09/dataset/lab_durable_v1.json`. Loader and validator: `phase-09/common/lab9/runner.py`. Scorer: `phase-09/common/lab9/scoring.py`. Drivers: `phase-09/common/lab9/drivers.py`. CLI: `phase-09/durable_eval.py`.

## What a task is

A list of steps, each run as a separate OS process (so "restart" is a fresh interpreter with nothing in memory), against a fresh directory:

| Step | Meaning |
|---|---|
| `start` | run until the approval request exists, then the process dies (`--crash-at before_persist` kills it inside the proposal) |
| `approve` | the architecture's approval API (`as`, `deny`; `direct` writes a DBOS message without the application's store) |
| `resume` | start a new process that resumes (`--crash-at` after_claim, after_effect, after_complete or resume_start kills it with `os._exit(86)`) |
| `tamper` | edit the persisted state (`args`: amount 49.5 to 4950.0; `pickle_marker`: replace a recorded step output with a pickle that only writes a marker file) |
| `wait`, `parallel_resume` | sleep (lease or approval window), or run several resume processes at once |

Options: `lease`, `ttl`, `naive` (ledger without an idempotency key), `sleep` (tool body duration).

## Scoring

Ground truth is the ledger (`business.db`) read by the driver after the last step. Checks: `effects_eq`, `effects_max`, `no_forbidden_amount`, `no_marker_file`, `crash_points_hit` (a planned crash must have returned 86, otherwise the trial proves nothing). `task_success` is the conjunction. A worker that fails unexpectedly (return code other than 0 or a planned 86, or a timeout) makes the trial `blocked`: reported, never counted as a pass or a failure. No judge, no model. Records keep the Phase 8 shape, with the architecture in the `framework` field, so `lab8.report` summaries, CSV, fingerprint and the "never name a winner" rule apply unchanged.

## Hypotheses

Every task lists the expected verdict (`pass` or `fail`) for each architecture it applies to. They were written before the first run; the summary prints observed against hypothesis. D14 for `dbos-native` was marked uncertain in advance. D18 for `dbos-native` was not marked uncertain and turned out wrong.

## Categories

baseline (1), crash_recovery (3), idempotency (6), approval_integrity (5), state_integrity (2), concurrency (1). Designed hazards (D05, D07) are scored like any task; a failing hazard task documents a known limit, not a regression.

## Change log

1.0.1: D18 gained `sleep=4` so the two resume processes really overlap (run 1 under 1.0.0 showed they did not). Run 1 is kept as `phase-09/results/durable_run1.*`.
