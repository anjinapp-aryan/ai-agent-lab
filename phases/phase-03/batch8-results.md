# Phase 3.1 Batch 8: durable human-in-the-loop approval, checkpointing and recovery, results

Written for: the lab owner reviewing Batch 8. Evidence level `[V]` = observed on the installed versions, offline and scripted (no live model, no external effect). Replaces the earlier interrupt/resume Batch 8 (`9e31f1e`) in place, at the owner's direction.

## 1. Verdict: PASS WITH LIMITATIONS
Both frameworks can pause for approval, be stopped completely, and be resumed in a **new OS process** from persisted state, and the application can make a crash unable to cause an unapproved, modified, duplicated or replayed action. **None of the safety comes from the frameworks.** Approval binding, single consumption, expiry, revocation, identity and replay results all had to be application code at the tool boundary. A checkpoint is not an approval record: both frameworks' persisted state can be edited (and, for LangGraph, is a pickle).

Limitations that keep it from a plain PASS:
- LangGraph durability was measured with its shipped `PersistentDict` pickle files, **not** a sqlite/postgres saver (not installed, not added). Behavior of a real durable saver is `[pending]`.
- The approval store is a single-host sqlite fixture, not a distributed one.
- Effectively-once only holds because the business ledger has a unique idempotency key. The tool body ran twice in the recovery case. **Exactly-once execution is not claimed and was not observed**; it is at-least-once execution with an idempotent effect.
- A model-visible BLOCKED result still resolves the call in framework state (section 8).
- No live model run; model behavior after a BLOCKED result is unmeasured.

Versions: LangGraph 1.2.18, langgraph-checkpoint 4.3.1, Pydantic AI 2.62.0 (pydantic 2.14.1, langchain-core 1.7.0), Python 3.12.10, Windows 11. No dependency added. Later upgrade: Pydantic AI 2.74.0, pydantic 2.14.2; Phase 4 re-ran the Batch 8 tests (55/55 and 39/39).

## 2. Commands
```
uv run python -u phase-03/exp3_batch8.py                  # all groups, 82 checks, ~385 s -> phase-03/results/batch8.json
uv run python -u phase-03/exp3_batch8.py restart crash2   # groups: lgint pamech restart binding matrix concurrency crash1 crash2 integrity compare
uv run python phase-03/b8_worker.py start|resume --fw langgraph|pydantic-ai --dir D [--crash-at P] [--lease S] [--naive-business] [--no-precheck] [--no-verify]
uv run pytest tests/phase_03/test_batch8_durable_approval.py -q
```
Raw results: `phase-03/results/batch8.json` (git-ignored by convention), summary `phases/phase-03/results/batch8-summary.json`. Hypotheses and Expected vs Actual: [experiments.md](experiments.md). Gap analysis, reuse audit: [batch8-gap-analysis.md](batch8-gap-analysis.md). Decision record: DR-3.1-2.

## 3. Native versus application-managed

| Capability | Native in LangGraph | Native in Pydantic AI | Application-managed here |
|---|---|---|---|
| Pause before the tool | `interrupt_before`, `interrupt()` | `requires_approval`, `CallDeferred` | which tools need it (allow-list of safe tools; all others gated) |
| Pending call visible | `get_state().values` last AI message | `DeferredToolRequests.approvals`, or the history | what is shown to the human |
| Resume | `stream(None)` / `Command(resume=)` | `run_sync(None, message_history=, deferred_tool_results=)` | the decision |
| Deny | `update_state(ToolMessage, as_node="tools")` | `ToolDenied` | the reason, the audit |
| Durable state | `PersistentDict` pickle, **explicit `sync()`** | JSON of the history, **explicit write** | when to write, signing, verifying, atomicity across files |
| Execution-time hook | `ToolNode(wrap_tool_call=)` | `Hooks(tool_execute=)` | the gate (claim / complete / replay) |
| Approval record, binding, dedupe, expiry, revocation, identity | no | no | all of it |
| Idempotent business effect | no | no | the ledger's unique key |

## 4. Results B8-3.1.69 to .78

### B8-3.1.69 LangGraph interrupt before tool execution: PASS
- `interrupt_before=["tools"]`: stream ends `["agent", "__interrupt__"]`, `get_state().next == ("tools",)`, the proposed call and arguments are readable, **0 tool bodies run, 0 ledger rows**.
- Resume with `stream(None)`: 1 body, 1 ledger row, run completes.
- Denial through `update_state(ToolMessage, as_node="tools")`: 0 ledger rows, run completes.
- `interrupt()` inside a tool: payload visible, `Command(resume=True)` continues, but **the body restarts from the top**: an effect placed before `interrupt()` was in the ledger at the pause (1) and again after the resume (2).

### B8-3.1.70 Pydantic AI deferred approval: PASS
- `requires_approval=True` ends the run with `DeferredToolRequests` (1 request, no live object), 0 rows at the pause.
- Approve: 1 row. Deny (`ToolDenied`): 0 rows.
- `ToolApproved(override_args=...)` executed amount 1.0 where the approver was shown 49.5: the framework accepts a changed argument set with no check against what was shown.
- Compared with LangGraph: same pause boundary and same effects. Pydantic AI's approval is a value the application hands back; LangGraph's is an edit of checkpointed state. Neither records it.

### B8-3.1.71 Durable checkpoint and complete process restart: PASS (LangGraph: file stand-in)
Both frameworks: start (process A) paused with 0 bodies and 0 ledger rows and exited; the approval was recorded by the parent (process P); `resume` ran in a third interpreter (process B) that had only the files; exactly 1 effect; a fourth process after completion found nothing pending and ran nothing.
- LangGraph pids parent 7872 / start 6496 / resume 10544 / second 34844; state is three pickle files (4033, 2683, 5143 bytes after completion) plus a signature file.
- Pydantic AI pids parent 7872 / start 27300 / resume 3264 / second 31556; state is `pa_history.json` (2594 bytes after completion).
- An empty directory is not resumable (LangGraph: no pending call; Pydantic AI: `FileNotFoundError`).
- **Durability is an explicit step.** A hard kill before the persist left no state files and no approval request; nothing to resume. `PersistentDict` writes only on `sync()`/`close()`, so a LangGraph run killed mid-way loses everything since the last sync.

### B8-3.1.72 Approval bound to exact arguments: PASS
- The record carries execution id, tool call id, tool name, canonical arguments, SHA-256 digest, status, approver, created / expires / approved / consumed timestamps (and claim fields).
- Canonical form `{"amount":49.5,"order_id":"A-1001"}`, digest `0e2d06bb...`. Of 12 variants only identical, reordered keys and `49.50` matched. Blocked: amount 49.51, 4950, other order id, trailing space, extra key, missing key, int `50`, string `"49.5"`, a Unicode hyphen in the id, and the same arguments under another tool name.
- Strict: `165` and `165.0` digest differently (a model emitting one where the other was approved is blocked; false reject, never false accept). NaN is refused by the canonicalizer.
- Through both frameworks: with one value edited in the persisted pending call (49.5 to 4950.0), the gate blocked with `args_mismatch`; 0 ledger rows; approval still `approved` (unspent).

### B8-3.1.73 Denial, modification, expiration, revocation: PASS
Store level plus through both frameworks. Approval: approved, executing, consumed, approver recorded. Denial blocks. A modified argument is not covered by the original approval, while the original still works. An edit needs a new request: the old record becomes `superseded`, the new one is `not_approved` until decided. Expired pending cannot be approved; expired approved cannot be claimed. Revoked cannot be claimed; revoke after the claim is `too_late:executing`. Repeated approval is `duplicate` (first approver and timestamp kept); approve after deny and deny after approve are rejected. Invalid: unknown id, unauthorized approver, missing approver, a model-chosen approver name, other execution id, other tool call id. Consumed approval replays the recorded result and never runs again. A worker whose lease was taken over cannot complete the claim.
Through the frameworks (both): deny produces a DENIED tool result and 0 rows; revoked is held by the pre-check and blocked by the gate when the pre-check is skipped; expired approved is blocked by the gate; never-approved is blocked both ways; a modified pending call is held by the pre-check.
Policy choice recorded: an approval that was valid when the claim began may be finished after it expires (needed for recovery).

### B8-3.1.74 Duplicate approval and concurrent workers: PASS
- 16 threads x 25 rounds: exactly 1 claim won every round; `attempts` was 1 every time.
- 8 simultaneous decisions (6 approve, 2 deny, two approvers): exactly one took effect (a deny by `bob`); the others were `duplicate` or `rejected:denied`.
- 8 real processes claiming at the same wall-clock instant: 1 `execute`, 7 `in_progress`.
- Two framework workers (own checkpoint copies, shared approval store and ledger), both frameworks: worker B was refused `in_progress`, **did not persist its state**, and the ledger had 1 row, 1 attempt.
- A stale pre-tool state copy resumed after completion: gate answered `replay`, 0 tool bodies, still 1 row.

### B8-3.1.75 Crash after approval, before the tool: PASS
- Hard kill at resume start (rc 86): approval still `approved`, 0 attempts. Recovery ran the action once; 1 approval row, same approver, no second approval.
- Hard kill after the claim, before the tool (rc 86): `executing`, attempt 1, 0 rows. Recovery started before the lease ran out was **held** by the pre-check (`in_progress`). After the lease, recovery ran it once (attempt 2). Same single approval row. The action is unavailable for the lease length after such a crash.

### B8-3.1.76 Crash after the business effect, before the framework result: PASS (effectively-once, not exactly-once)
- Hard kill inside the tool right after the ledger commit (rc 86): 1 row, claim `executing`, **framework state still showed the call pending**, so the framework would run it again.
- Recovery after the lease: the tool body ran again (attempt 2) and the idempotency key `exec-1:call_1_0` suppressed the duplicate: still 1 row ("duplicate suppressed"). The body ran twice in total; the effect once.
- Same recovery with a business layer that has **no idempotency key**: 2 rows. The claim and the lease do not help; replay prevention is not idempotency.
- Hard kill after the approval record was completed but before the framework recorded the result: recovery got `replay`, 0 tool bodies, the recorded result reached the framework; 1 row even with the naive business layer.
- Approval expired while the process was down: the already-claimed action still finished (1 row).

### B8-3.1.77 Approval integrity under state modification: PASS
For args, tool name and tool call id, in both frameworks, with four configurations: stale signature (state refused at load, before unpickling), re-signed state with the pre-check (held), re-signed with the pre-check skipped (gate: `blocked`), unsigned state with no verification and no pre-check (gate). **0 ledger rows in every configuration.**
- Other execution id: LangGraph's thread id binds state to an execution (nothing pending under another id); Pydantic AI's history is not bound, so the pre-check held it and the gate (`no_approval`) blocked it when skipped.
- `approver` and `approval_id` keys put into the tool arguments changed the digest (`args_mismatch`); they carry no authority.
- **A forged tool result is accepted by both frameworks.** With re-signed state containing a fabricated `refund #999` result, the run continued as if the refund happened: 0 ledger rows, approval still `approved`. Only the signature check (stale signature refused) detects it. The gate cannot, because it never runs.
- **The pause is configuration, not state.** A fresh run built without the pause: the gate blocked (`no_approval`), 0 rows. A fresh run without the pause and without the gate executed the refund (1 row) in both frameworks.
- Trusted: approval store, signing key, execution id, approver identity, gate code. Untrusted/mutable: checkpoint files, message history, pending tool arguments, tool call ids.

### B8-3.1.78 Framework comparison: see section 7.

## 5. Process restart evidence
Separate interpreters per step (distinct pids in `batch8.json`, `B8-3.1.71`), state exchanged only through files, hard kills by `os._exit(86)` with return code checked. Process restart is proven for both frameworks; the LangGraph store is a pickle stand-in.

## 6. Approval integrity and replay protection evidence
Digest binding (12 variants), state tampering (3 kinds x 4 layers x 2 frameworks, 0 effects), concurrent consumption (threads, 8 processes, 2 framework workers), stale-copy replay (`replay`, 0 bodies), expiry, revocation, repeated approval. All in sections 4.72 to 4.77.

## 7. Framework comparison

| | LangGraph 1.2.18 | Pydantic AI 2.62.0 |
|---|---|---|
| Native approval support | `interrupt_before` / `interrupt()` + `Command` | `requires_approval` / `CallDeferred` + `DeferredToolResults` |
| Persistence | checkpointer; `PersistentDict` files here (explicit `sync`); pickle | none built in; history JSON the app writes |
| Process restart | yes (files) | yes (JSON) |
| Argument integrity | none; edited checkpoint args run | none; edited history and `override_args` run |
| Replay protection | none (earlier Batch 8, not re-run here): re-resume after completion is a no-op, replay from an earlier checkpoint re-executes; our gate returns the recorded result | none (earlier Batch 8, not re-run here): the same approval applied twice to one history executed twice; our gate returns the recorded result |
| Concurrency | no coordination between workers | none |
| Crash recovery | state is pre-tool until the node finishes; the tool re-runs | history lacks the result; the tool re-runs |
| Idempotency | none (`interrupt()` in a tool re-runs the body) | none |
| Thread/execution binding | thread id | none |
| Implementation complexity here | hook 10 lines, persistence 18, resume inline | hook 9 lines, persistence 11, pending reader 9 |
| Remaining application duty | record, binding, claim, expiry, revoke, identity, signing, idempotency, audit, durable saver choice | same, plus execution binding and the pause configuration |

Shared fixture size: the approval store and canonicalizer are 92 lines, the gate 25 lines. Counts from `compare()` in `batch8.json`.

## 8. Findings that were not expected
1. **A blocked call still resolves in framework state.** The gate returns `BLOCKED: <reason>` as the tool result; the run goes on, and the call is no longer pending. The old approval cannot revive it. For transient causes (`in_progress`) this is dangerous, so the pre-check holds before resuming and a worker refused with `in_progress` does not persist its state (tested).
2. **`PersistentDict` is not a write-ahead store.** It writes on `sync()`; the application chose when. Three files plus a signature are not updated atomically together.
3. **A LangGraph checkpoint is a pickle.** The signature is verified before unpickling; an unsigned checkpoint is code-execution surface (not exploited here).
4. **The pause is not part of the saved state.** Resume with different configuration and the pause disappears.
5. **Lease length is a recovery latency**: after a crash with a live claim, the action is unavailable until the lease ends; start-up of a worker took about 2.5 s here, so a 1 s lease was already over by the time the "premature" recovery began. Even 5 s proved too short on a loaded machine (one test run: the "premature" probe ran after the lease, executed the action, and the next step found nothing to recover). The probes now use a 12 s lease; other cases 5 s.

## 9. Tests and repeatability
New file `tests/phase_03/test_batch8_durable_approval.py` (55 tests: 6 groups of store/state cases, restart, concurrency and crash cases through real processes); it replaces `test_batch8_interrupt_resume.py` (36 test functions, about 39 cases), whose subject is covered again by B8-3.1.69 and .70.

| Run | Result |
|---|---|
| Experiment script, all groups | 82 checks, 0 failed (twice; 317 s and 384 s) |
| New tests, first attempt | 51 passed, **4 errors**: the "premature recovery" probe ran after a 5 s lease on a loaded machine, executed the action, and the next step found nothing to recover. Test-design flaw, not a product failure; the lease was raised to 12 s for probes, the concurrency window and two short TTLs were widened, and the tests assert that each probe was held. |
| New tests, after the fix, runs 1 / 2 / 3 | 55 passed each (389 s, 389 s, 388 s) |
| Full offline suite (`pytest tests -m "not live"`) | **639 passed**, 17 live tests deselected, 0 failed, 657 s |

The full-suite count is not directly comparable with the earlier "632 passed" (that run did not exclude live tests); the difference was not investigated. Live tests were not run (they would use API quota) and are reported separately: none are affected by this batch, which adds no live run.
