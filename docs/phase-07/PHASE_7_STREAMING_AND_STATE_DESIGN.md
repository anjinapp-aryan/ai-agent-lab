# Phase 7 — Streaming and state design

## 1. Ownership: the server decides the run's status

A run is an asyncio task owned by the service. HTTP responses are *views* onto an append-only list of that run's events (`RunRecord.events`), woken through a condition variable. Closing a response does not touch the task. The recorded `outcome` (`running | interrupted | success | error | cancelled`) and `Thread.status` (`new | running | awaiting_approval | idle | failed | cancelled`) are the only truth. A stream that ends without `RUN_FINISHED` or `RUN_ERROR` is a transport cut, never a result.

## 2. Deterministic behavior table [V: tests/phase_07/test_protocol_streaming.py]

| Situation | Behavior |
|---|---|
| Client disconnects while the run is executing | The run continues to its own end. Outcome recorded. Events stay replayable. |
| Client disconnects while the thread waits for approval | The run already ended with `RUN_FINISHED(interrupt)`; thread stays `awaiting_approval` (until expiry/cancel). Replay returns the same interrupt with the same id. No new approval record (`store.count()==1` after three reconnects). |
| Reconnect | `GET …/events?after=N` re-reads events `N..` and follows a still-running run to its end. Same `seq` numbers, same JSON. Read-only: no thread lock, no store write, no framework call. |
| Duplicate event delivery | Each event has a contiguous `metadata.lab.seq` per run; clients drop `seq <= last`. |
| Replayed resume (same approval again) | Rejected (`no approval is pending`); no effect (ledger unchanged). |
| Concurrent identical resumes | The thread lock admits one; the rest see `running` and are rejected; ledger shows one row. |
| Second run started on a busy thread | `RUN_ERROR thread_busy`; first run untouched. |
| Partial stream (error mid-run) | `RUN_ERROR`, never `RUN_FINISHED`; `Thread.status=failed`; evidence (`RunResult`) kept with the calls already made. |
| Client cancel while running (owner only) | Task cancelled; `RUN_FINISHED(outcome=cancelled)`; thread `cancelled`; pending approvals revoked. In-flight step finishes (a tool body commits). Not an undo. |
| Client cancel while awaiting approval | Records revoked via the service principal; thread `cancelled`; later resume rejected. |
| Approval after expiry / consumption / revocation | Rejected with a stable error; nothing runs. |
| Model failure / tool exception (Pydantic AI) / iteration limit | `RUN_ERROR` `run failed`, no exception text, class or stack. |
| Server restart | Thread state is lost (in-memory); approval records survive in sqlite. Not recoverable through AG-UI. |

## 3. Ordering and identifiers

- One `RUN_STARTED` first; exactly one terminal event last; text and tool-call event groups never interleave incorrectly (checked by `check_lifecycle` for every run in the suite).
- `threadId` = lab session id (`session.id`); `runId` per request, never reused on a thread; `parentRunId` on resume = the interrupted run. `toolCallId` equals `ToolCallRecord.call_id` and the OpenInference `tool_call.id`. `Interrupt.id` = approval id.
- Backpressure: events are buffered per run (cap 5,000; the terminal event is always admitted). A slow client cannot slow the run and cannot lose events (replay). Memory is the cost; no eviction policy was built.

## 4. State

`STATE_SNAPSHOT` at the start of every run (public state, `status: running`); `STATE_DELTA` (RFC 6902 `add|replace|remove` of top-level keys) at the end. Applying the deltas to the snapshot reproduces the server state exactly (`test_state_snapshot_then_deltas_reproduce_the_server_state`). Isolation: state is built per thread from that thread's `RunResult`; two concurrent threads never share ids (`test_second_run_on_a_busy_thread…`). Client state is ignored in both directions (§ architecture 5).

## 5. Not guaranteed

- **No exactly-once delivery** and no exactly-once execution: delivery is at-least-once for the same event (replay), execution is at-most-once per approval at the gate with a business idempotency key behind it. A crash between a business commit and `complete()` is Batch 8's known recovery case.
- No SSE `id:`/`Last-Event-ID` (the SDK encoder has none); the `after` parameter is the lab's own convention on top of official events.
- No timeout beyond the frameworks' own limits (`MAX_STEPS`, `request_limit`, `recursion_limit`) and the event cap; no wall-clock run timeout was added.
- No eviction of finished threads or runs.
