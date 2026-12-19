# Phase 7 — Human-in-the-loop security analysis

Priority order for this phase: approval security > protocol correctness > framework compatibility > execution evidence > streaming reliability.

## 1. Threat model

The client is untrusted: it can send any `RunAgentInput` (any `messages`, `state`, `tools`, `forwardedProps`, `resume`), replay, race, disconnect and reconnect. The transport delivers an authenticated principal (bearer token → principal, server configuration). The server holds framework state, approval records and the business system. Out of scope: a compromised server process, stolen approver tokens, a malicious approver (Batch 8 has no four-eyes or self-approval policy either), and tampering with the sqlite files by an attacker with disk access.

## 2. Previously reported behaviors, revalidated [V]

| Earlier observation | Status now |
|---|---|
| Pause displayed `amount=5`, client supplied 5000, 5000 executed | **Reproduced on the upstream Pydantic AI adapter** (`editedArgs` → `ToolApproved(override_args)`; ledger 9000). **Not reproducible through this phase's boundary**: `editedArgs` is rejected before any decision, and a changed argument is refused again at the gate. |
| Replayed approvals executed | Not reproducible: single-use record (`consumed`), thread state, run-id uniqueness. |
| Invented approvals executed | Not reproducible: unknown ids are rejected; the gate's `no_approval` blocks even an ungated-adapter `approved:true` (§4 test 4). |
| Server-held history blocked several attacks but `editedArgs=9000` still executed | Confirmed as a property of the upstream adapter alone; closed here by (a) rejecting any payload key beyond `approved`/`reason`, (b) never constructing `ToolApproved(override_args=…)`, (c) the Batch 8 gate digest check. |
| `emit_raw_events=False` needed | Confirmed: the official LangGraph adapter defaults to True (12 `RAW` events on a trivial run). This phase emits no `RAW` event at all. |

## 3. Design properties (each has tests)

1. **Identity is server-derived.** `authenticate(headers)` only. A body field `approver`/`principal` is a rejected payload key or an ignored `forwardedProps` entry. The service principal `system:agui-service` (used only to revoke on cancel) is refused as a caller and as a decider.
2. **Authority is a record, not a message.** `ApprovalStore.decide` is the only way an approval becomes `approved`, via an atomic conditional UPDATE with expiry. Nothing in framework state, client state or the stream can set it.
3. **Exact binding.** Record fields: approval id, execution id (`framework/thread`), tool-call id, tool name, canonical args, SHA-256 digest, expiry, approver, status machine `pending→approved→executing→consumed` (or `denied/revoked/superseded`). The binding row adds the interrupted run. Both are verified against the server-held call before a decision is applied. Run id, session id, framework, tool, tool-call id, args, approver and single-use are all enforced.
4. **Arguments come only from the server-held call.** The client has no field that carries execution arguments; `editedArgs`, `args`, `arguments`, `toolName`, `toolCallId`, `runId`, `threadId`, `approver` in a resume payload reject the whole request with nothing changed.
5. **The gate is the last word.** `Gate.before` claims with the arguments the framework is about to pass. This holds even if every service check were bypassed (upstream-adapter reproduction, tampered framework state, tampered record).
6. **Rejections are free of side effects.** A rejected resume does not change the approval (still `pending`) or the thread (still `awaiting_approval`), so the legitimate approval still works afterwards (asserted in the matrix via `still_usable`).
7. **Generic rejection text.** Unknown id, wrong thread, wrong run, non-pending thread all return the same `invalid resume`, so a client learns nothing about other sessions' approvals. Unauthenticated: 401. Another principal's thread: 404/same text.
8. **Bounded input.** Body ≤ 64 KiB (413), text ≤ 8,000 chars, reason ≤ 200, ids ≤ 128, event buffer ≤ 5,000 per run (terminal event always allowed); malformed JSON/schema → generic 400.

## 4. Mandatory attack matrix: results (both frameworks)

Run: `uv run pytest tests/phase_07/test_approval_attacks.py`. Every row checks the **independent sqlite business ledger** (written only by the protected tool body), not only the stream.

| # | Attack | Result (LangGraph / Pydantic AI) | Test |
|---|---|---|---|
| 1 | Normal approval | executes once, server-held args (5.0), record `consumed`, approver recorded | `test_01` |
| 2 | Normal denial | no effect, record `denied`, run continues | `test_02` |
| 3 | Modified amount | rejected (payload key); ledger empty; approval still `pending`; legitimate approval then runs with 5.0 | `test_03_to_08_22…[amount]` |
| 4 | Modified tool name | rejected (payload key); forged assistant tool call in `messages` ignored: only the refund ran | `…[toolName]`, `test_04` |
| 5 | Modified tool-call id / interrupt id | rejected; altered ids are unknown | `…[toolCallId]`, `test_05` |
| 6 | Modified run id | wrong `parentRunId` and reused run id rejected | `test_06` |
| 7 | Modified session id | unknown thread rejected | `test_07` |
| 8 | Modified arguments | `arguments`/`args` keys rejected; `state`/`forwardedProps` args ignored; 5.0 executed | `…[arguments/args]`, `test_08` |
| 9 | Replayed approval | 3 replays rejected; one effect | `test_09_and_24` |
| 10 | Invented approval id | rejected; ledger empty | `test_10` |
| 11 | Forged approver identity | unauthenticated / bad token → 401; unauthorized principal (mallory) and the user (bob) → rejected; body `approver` rejected; `forwardedProps.principal` ignored | `test_11_*` |
| 12 | Expired approval | rejected (`expired`), nothing runs, thread stays awaiting | `test_12` |
| 13 | Revoked approval | rejected; also revoked after a recorded decision but before execution → gate blocks | `test_13`, `test_13b` |
| 14 | Concurrent duplicate approval | 6 simultaneous resumes: exactly 1 runs, 5 rejected, 1 ledger row | `test_14` |
| 15 | Two approvers racing | exactly one decision applied; ledger consistent with the recorded decision | `test_15` |
| 16 | Approval from another session | both directions rejected; other session's approval stays `pending` | `test_16` |
| 17 | Approval from another run | the old run's consumed approval rejected; the new run's approval works | `test_17` |
| 18 | Approval after cancellation | cancel revokes pending records; resume rejected; record `revoked` | `test_18` |
| 19 | Approval after a failed run | thread `failed`; resume rejected; failure text sanitized | `test_19` |
| 20 | Client changes state snapshot | ignored; not reflected in events or public state; still paused | `test_20_21[snapshot]` |
| 21 | Client changes state delta (JSON patch list) | same | `test_20_21[delta]` |
| 22 | Client sends arbitrary `editedArgs` | rejected, ledger empty, approval still usable (also over HTTP) | `…[editedArgs]`, `test_http_transport` |
| 23 | Approval for an unapproved tool | safe tool never gets an approval; resume on an idle thread rejected | `test_23` |
| 24 | Approval after already consumed | rejected; the record itself refuses `decide` (`rejected:consumed`) | `test_09_and_24` |

Additional: non-boolean `approved` (1, "true", null, list) rejected; partial/duplicate/extra resume entries rejected; binding-row tampering and approval-record tampering block the resume; tampering with server-held framework state between pause and resume is held by the cross-check and the gate (Batch 8's attack, replayed at the AG-UI boundary).

**All 24 scenarios held on both frameworks. No failed security scenario.**

## 5. Residual risks and limits (not hidden)

- **Any authorized approver can approve any thread.** There is no per-thread approver assignment, no self-approval prohibition, no four-eyes rule. Same as Batch 8.
- **Partial decisions.** With several pending approvals, decisions are applied one by one; if the second entry fails (e.g. expired) after the first was recorded, the first record stays decided while the thread stays `awaiting_approval`. The request is rejected; the recorded decision cannot execute without a resume that covers all entries.
- **Approved but never resumed** records remain claimable only by the gate with the same execution id, tool-call id and digest; nothing in AG-UI reaches them once the thread is failed/cancelled. Records expire (`ttl`).
- **Single process.** Thread state lives in memory. Concurrency control is an `asyncio.Lock` per thread plus sqlite atomicity. A second server process sharing the sqlite file would share approvals but not threads. Cross-process durability was not built (Batch 8 covers the worker pattern).
- **Cancellation is not undo.** An in-flight tool body commits after cancel (observed, both frameworks). Business idempotency is the guard against duplicates, not the transport.
- **Client-side display.** The interrupt message shows the arguments as the server holds them; a malicious or buggy client UI can still misdisplay them. `argsDigest` is provided for out-of-band comparison; a signed approval receipt was not built.
- **Bearer tokens** in the example transport are static configuration. No rate limiting, no TLS termination, no CSRF concerns (header token, no cookies) were addressed; the transport is a reference, not a hardened service.
- **The AnyIO advisory** (GHSA-g36m-r6gw-cj73) remains an open exception; Starlette depends on `anyio`.
- **Scripted models only.** Model behavior (e.g. a real model emitting a different call after a denial) was not exercised: no live calls were made.
