# Phase 9 Final Report: Durable Execution Engineering

2026-12-20. Branch `phase-01`, HEAD `7352f32`, working tree uncommitted (nothing committed, pushed or deployed). Builds on [Phase 8](../phase-08/PHASE_8_FINAL_REPORT.md), closed first in [PHASE_8_CLOSURE.md](../phase-08/PHASE_8_CLOSURE.md).

## Verdict: PASS WITH LIMITATIONS

A working, tested, reproducible offline comparison of DBOS 3.9.0 against the Batch 8 approval and execution architecture, on one host with SQLite and no model. No multi-executor, PostgreSQL or live-model evidence exists.

## Phase 8 gates (done first)

1. Full offline regression after the isolation fix: 982 passed, 0 failed, 21 skipped (775.67 s).
2. The five Batch 8 failures were environmental: all five tests share one module fixture, inducing its worker-wait timeout reproduces the same five names, and three direct reruns passed. The original cause was not directly observed. No code change. Details in the closure document.

## What Phase 9 delivered

| Item | Where |
|---|---|
| DBOS reuse audit (MIT, active, `pip-audit` clean, isolated `.sim/venv-dbos`, lab `uv.lock` untouched) | [DBOS_REUSE_AUDIT.md](DBOS_REUSE_AUDIT.md), `phases/phase-09/decision-record.md` |
| Dataset `lab-durable` 1.0.1: 18 scenarios across crash recovery, idempotency, approval integrity, state integrity and concurrency, with hypotheses written before the runs | `phase-09/dataset/`, [DURABLE_SCENARIO_SPECIFICATION.md](DURABLE_SCENARIO_SPECIFICATION.md) |
| DBOS worker, drivers, scorer, runner, CLI (reuse Phase 8 `lab8.report`, `lab8.stats`, record shape) | `phase-09/dbos_worker.py`, `phase-09/common/lab9/`, `phase-09/durable_eval.py` |
| Four architectures: Batch 8 on LangGraph, Batch 8 on Pydantic AI, DBOS alone, DBOS plus the unmodified Batch 8 store | [DURABLE_EXECUTION_COMPARISON.md](DURABLE_EXECUTION_COMPARISON.md) |
| Results: 204 trials (203 scored, 1 blocked), earlier runs kept | `phase-09/results/` |

Reused unchanged: Batch 8 `ApprovalStore`, `Business` ledger, `b8_worker.py`, Phase 8 report and statistics code. Built: measurement code only. Lab dependencies changed: none (tested).

## Headline findings (details and limits in the comparison document)

1. With a business idempotency key, all four architectures survive every crash point tested with exactly one effect. Without one, all four duplicated the effect after a crash following the commit. A durable engine does not give exactly once; the key does.
2. DBOS recovers work that Batch 8 loses (crash before the first persist) without any application persistence code, at the cost of re-running the proposal step.
3. The Batch 8 consumed-approval record closes a window DBOS alone leaves open (D07).
4. DBOS alone authorizes nothing: an unauthorized principal, a directly written message, a late approval and edited persisted state all produced a refund. The gated variant blocked all four.
5. DBOS stores step outputs as pickle by default; a writer to the system database got code executed during recovery in both DBOS variants.
6. A DBOS workflow can end `SUCCESS` while the tool was refused; read the return value or the ledger.
7. Recommendation (not an adoption): if durable execution is adopted, compose DBOS for recovery with the Batch 8 gate and a business key; preconditions listed in the decision record.

## Independent review and what it changed

A reviewer subagent read the new harness code (not the results). It found 4 bugs and 8 risks; all concerned how a negative result could be vacuous or misreported. Fixed: a parallel worker timeout was recorded as success; a tamper step that changed nothing looked like a defended attack; an empty architecture list meant "all"; a refused tool still returned "Refund issued." from the DBOS workflow (finding 6 was first measured wrongly because of this); crash-point typos scored as product failures; missing or garbled worker output; non-terminal workflows after an approval; blocked or not-run cells printed as hypothesis mismatches; undercounted process launches. Zero-effect tasks now need positive evidence of a refusal. The test file asserts `status == ok` before reading any score. The matrix was re-run after the fixes (all verdicts unchanged except the corrected finding 6 wording). Not changed: D14's recv window, which the reviewer questioned: the DBOS recv deadline is stored durably (seen in the system database), so the window does not restart on each resume.

## Tests

- `tests/phase_09`: 22 tests (11 unit, 11 spawning workers; DBOS ones skip without `.sim/venv-dbos`), all passed inside the final full run.
- **Final full offline regression** (`uv run pytest tests`, 1,026.5 s): 1,003 passed, 1 failed, 21 skipped. The failure is `tests/phase_03/test_batch1_loop_trace.py::test_batched_calls_are_one_iteration_with_two_observations[pydantic-ai]`: tool completion order was `['add', 'multiply']` instead of `['multiply', 'add']`. Pydantic AI runs batched sync tools concurrently, so completion order is not fixed (the lab already records this in CLAUDE.md). The same test passed in the gate-1 run and in three immediate reruns (21 passed each). It is a pre-existing order-dependent assertion, not touched by Phase 9, and was left unchanged because the brief said not to expand scope. Log: `phase-09/results/phase9_full_regression.log`. So the honest state is: 1,003 + 1 flaky = 1,004 tests plus 21 skips, one intermittent failure.

## Limitations

1. Scripted, no model. A repeated model call after recovery is not measured.
2. One host, SQLite (which DBOS marks for development and testing). No PostgreSQL, no multi-executor or multi-host recovery.
3. DBOS 3.9.0 only. Retries, queues, versioning, forking, timeouts, custom serializer, forged step outputs: not tested. Temporal not evaluated.
4. D18 hypothesis was wrong (DBOS alone did not duplicate under overlapping recovery, 3 of 3); the reason was not established.
5. The gated variant includes application code written here (lease wait loop).
6. Three trials per cell show repeatability of scripted scenarios, not statistical power. No winner is declared.
7. One trial was blocked by a host stall (a 2,377 s trial; the 240 s worker timeout fired). It was reported as blocked, not a failure, and its cell was re-run separately (3 of 3 passed): `durable_rerun_d10_pa.*`. The same kind of stall explains the Phase 8 gate-2 failures.
8. Scenarios, scorers and hypotheses share one author who knew the Batch 8 results. `psycopg` license and the absence of DBOS network traffic were not verified.

## Suggested next step (not started)

Re-run the four architectures on PostgreSQL with two executors, and test a signed or JSON serializer, before any adoption decision; separately, make the Batch 1 ordering assertion order-independent.
