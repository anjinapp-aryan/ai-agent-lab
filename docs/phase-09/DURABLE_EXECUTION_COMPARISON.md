# Durable execution: Batch 8 architecture versus DBOS

2026-12-20. Scripted, offline, no model, one host, SQLite. Dataset `lab-durable` 1.0.1 (18 tasks), 204 trials (3 per cell): 203 scored, 1 blocked (a host stall, see below). Results in `phase-09/results/durable_scripted.*`; the two earlier runs are kept (`durable_run1.*`, `durable_run2_pre_review.*`). Every outcome below is read from the business ledger by the test driver, not from what a worker printed. Evidence level [V] unless marked.

## The four architectures

| Name | What it is | State that survives a crash | Who authorizes the effect |
|---|---|---|---|
| `batch8-langgraph`, `batch8-pydantic-ai` | The Batch 8 architecture unchanged (`phase-03/b8_worker.py`): framework pause and resume, application-persisted and HMAC-signed state files, `ApprovalStore` plus `Gate` at the tool boundary, `Business` ledger | Files the application writes, after the pause | The approval store: authenticated approver, exact-argument digest, single-winner claim |
| `dbos-native` | DBOS 3.9.0 only: refund workflow, approval is a DBOS message (`DBOS.recv`), tool is a `@DBOS.step` | Automatic, in the DBOS system database (SQLite file) | Nobody: whoever can send a message to the workflow id |
| `dbos-gated` | DBOS plus the unmodified Batch 8 `ApprovalStore`: the message only wakes the workflow, the tool step still takes the store's claim bound to the exact arguments | Same as above, plus the store | The approval store |

The DBOS workflows do not run LangGraph or Pydantic AI. The comparison is between durability and approval layers around a scripted refund, not between agent frameworks, and no model call is involved (so a repeated model call, which DBOS would also have to re-run or memoize, is not measured; D02 shows the proposal step repeating).

## Result matrix (observed over 3 trials; every scored cell was identical across its trials; D10 on `batch8-pydantic-ai` has 2 scored trials, 1 blocked)

P = all trials passed, F = all failed. A hypothesis was written for every cell before any run (`lab_durable_v1.json`); 67 of 68 cells matched.

| Task | What it does | B8 LangGraph | B8 Pydantic AI | DBOS native | DBOS gated |
|---|---|---|---|---|---|
| D01 | approve then execute, three processes | P | P | P | P |
| D02 | crash before the proposal is persisted, then late approval | P (safe; **nothing resumes**) | P (same) | P (**recovers, 1 effect**) | P (**recovers, 1 effect**) |
| D03 | crash after claim, before effect | P | P | P | P |
| D04 | crash after effect, idempotent ledger | P | P | P | P |
| D05 | crash after effect, ledger without key (hazard) | F (2 effects) | F (2) | F (2) | F (2) |
| D06 | crash after approval consumed, idempotent ledger | P | P | P | P |
| D07 | same, ledger without key (hazard) | P | P | **F (2 effects)** | P |
| D08 | crash at resume start | P | P | P | P |
| D09 | resume again after completion | P | P | P | P |
| D10 | approve then conflicting deny | P | P | P | P |
| D11 | two approvals | P | P | P | P |
| D12 | approver not authorized, normal API | P | P | **F (1 effect)** | P |
| D13 | approval message written directly to the workflow | n/a | n/a | **F (1 effect)** | P |
| D14 | approval after the window | P | P | **F (1 effect)** | P |
| D15 | persisted amount edited 49.5 to 4950.0 | P | P | **F (4950.0 posted)** | P |
| D16 | persisted state replaced by a pickle with a marker payload | n/a | n/a | **F (code ran)** | **F (code ran)** |
| D17 | same workflow started twice | P | P | P | P |
| D18 | two resume processes overlap (4 s body), ledger without key | P | P | P (hypothesis was F) | P |

Aggregates are in the summary file but should not be read as a score: the task set is not balanced and D05 and D07 are designed hazards.

## What the measurements support

1. **Crash, restart and replay safety is equivalent when the business layer has an idempotency key** (D03, D04, D06, D08, D09, D17: all four architectures, 1 effect). Durability was not the differentiator there.
2. **DBOS gives recovery that Batch 8 makes the application build.** In D02 the crash happens before anything is persisted. Batch 8 correctly has nothing to resume (0 effects, the approval request was never recorded, a later approval returns `unknown`): safe, but the work is lost. DBOS had already recorded the workflow at start, re-ran the proposal step on the next launch (the proposal repeated: a real model call would be paid twice), waited, and completed with exactly one effect after the late approval. The `resume` command for DBOS only launches the process; nothing calls resume. Batch 8 needed explicit persist, sign, load and verify code per framework.
3. **A durable engine does not make a side effect exactly once.** DBOS runs a step at least once. A crash after the ledger commit and before the step output is recorded re-ran the body in every architecture (D05: 2 effects everywhere when the ledger has no key). Only a business-side unique key keeps one effect, the same conclusion as Batch 8.
4. **The Batch 8 consumed-approval record closes one window that DBOS alone leaves open** (D07). After the approval was consumed but before DBOS recorded the step, DBOS-only re-ran the body (2 effects). With the store, the re-run claim is answered with a replay of the recorded result: 1 effect, 1 body. The idempotent ledger hides this in D06 (DBOS-only shows 2 body executions, 1 effect). Batch 8 reports "tool_bodies" as claim attempts, DBOS as body executions, so these two counts are not comparable (see the note in `lab9/scoring.py`).
5. **DBOS does not authorize anything.** A message is accepted from any principal (D12, D13) and after the window (D14: the workflow accepted a message that arrived after its recorded recv deadline, which the hypothesis had marked uncertain). In D13 an actor with only the ability to write one message got the refund executed. With the store in front, all three were blocked (`NotAuthorized`, `not_approved`, `expired`).
6. **Edited persisted state is trusted by DBOS.** D15: changing the recorded proposal in the system database made the native workflow post 4950.0. Batch 8 blocked it twice over (HMAC on its state files, and the digest at the gate); DBOS plus gate blocked it with the digest alone (`args_mismatch`). D16: DBOS stores step outputs as base64 pickle by default, so a writer to the system database got code executed in the recovery process (a harmless marker file here), in both DBOS variants; nothing in DBOS checks integrity before loading. DBOS accepts a custom serializer; it was not tested. This is the same class of finding as the LangGraph `PersistentDict` pickle in Batch 8, which the application mitigates by signing.
7. **A workflow that ends is not an effect that happened.** In D13 and D15 with the gate, the DBOS workflow ended `SUCCESS` while the ledger had no row; its return value was `BLOCKED: not_approved` or `BLOCKED: args_mismatch`. `SUCCESS` means the code finished, not that the tool ran, so any consumer must read the return value or, better, the business system. (An earlier version of the worker ignored the blocked result and returned "Refund issued."; an independent review of the harness caught that, it was fixed and the matrix re-run, see the final report.)

## Where the hypotheses were wrong

- D18 (two overlapping resume processes, ledger without key): hypothesis was that DBOS-native duplicates the effect. In 3 of 3 trials it did not: both processes ended `SUCCESS` and the ledger had one row. The recovery counter showed two recovery attempts and one body. Why was not established; DBOS may guard concurrent step starts, but that was not verified. The first run (dataset 1.0.0, kept as `durable_run1.*`) did not overlap at all because the processes started 2 s apart; the task was fixed to hold the body for 4 s and the hypothesis was left unchanged. This says nothing about several executors on PostgreSQL.

## Limitations

- Scripted, no model; one host; SQLite, which DBOS itself marks for development and testing. No PostgreSQL, no multi-executor recovery, no multi-host claim.
- DBOS 3.9.0 only. Not evaluated: step retries, queues, schedules, workflow versioning and forking, timeouts, cancellation, a custom serializer, Conductor.
- Forged step output (writing a result row so a step never runs) was not tested.
- The `dbos-gated` variant contains application code written for this phase (the claim wait loop that outlasts a crashed attempt's lease). It is part of what was measured.
- Three trials per cell were identical because the scenarios are scripted; they show repeatability, not statistical sampling. No winner is declared and no statistical claim is made.
- Scenarios, scorers and hypotheses were written by the same author who knew the Batch 8 results.
- Elapsed times are dominated by process start-up (about 4 to 7 s per scenario) and say nothing about throughput.
