# Phase 3.1 Batch 8: interrupt and resume, results

Written for: the lab owner reviewing Batch 8. Evidence level `[V]` = observed on the installed versions, offline and scripted; no live model and no durable store were used.

## 1. Status and verdict
**Batch 8 complete. Verdict: both frameworks have a native pause-and-resume that stops before the tool runs and can resume in a new object; neither binds an approval to what was shown, deduplicates a decision, expires a pending request or records who approved.** Pydantic AI's pending state is plain data (message history) and so is portable by construction; LangGraph's lives in a checkpointer, so durability is the saver's property.
- Versions: LangGraph 1.2.18, Pydantic AI 2.62.0, Python 3.12. Nothing committed, Batch 9 not started, no dependency added.

## 2. Repository inspection
Branch `phase-01`, HEAD `2b01549` (Batch 7 committed by the owner). Batch 7 harness reused. `langgraph.checkpoint.sqlite` and `postgres` are not installed; not added.

## 3. Gap analysis
See [batch8-gap-analysis.md](batch8-gap-analysis.md). Experiment numbers .69-.78 are my own continuation of Batch 7's numbering (no Batch 8 prompt was supplied).

## 4. Reuse audit
All native APIs: `interrupt_before`/`interrupt_after`/`interrupt()`/`Command(resume=)`, `Tool(requires_approval=)`, `CallDeferred`, `DeferredToolRequests`/`DeferredToolResults`, `ToolApproved(override_args=)`, `ToolDenied`, `ModelMessagesTypeAdapter`. Experiment-only consumer loops (about 25 lines each); nothing built.

## 5. Hypotheses
In [experiments.md](experiments.md) (H8.1-H8.10), recorded after the first full run, so not independently pre-registered (stated there).

## 6. Results B8-3.1.69 - .78
- **.69 `interrupt_before`:** after the `agent` node the stream ends with an `__interrupt__` event; 1 request sent, 0 tool bodies started. `get_state(cfg).next == ("tools",)` and the proposed call is readable from the last message. `interrupt_after=["agent"]` is the same boundary. Resume with `stream(None, cfg, ...)` runs the tool and interrupts again before the next round. Surprise: the `__interrupt__` event also appears with no checkpointer, but resume then raises `EmptyInputError`.
- **.70 `interrupt()` in a tool:** the payload is visible; `Command(resume=True)` continues. The tool body ran **twice** for one call (LangGraph restarts the node from the top), so any side effect before `interrupt()` repeats.
- **.71 deferred tools:** `requires_approval=True` ends the run with `DeferredToolRequests` (history length 4, usage 2 requests, 1 tool call); `DeferredToolRequests` must be in `output_type` or `UserError`. In a response with an ordinary and an approval tool, the ordinary one ran before the pause. `CallDeferred` skipped the body and accepted `calls={id: 165.0}` as the result.
- **.72 decisions:** approve, deny, modify and stop gave identical executed calls and request counts in both frameworks. Pydantic AI paused once; LangGraph stopped at every tool round, so a policy must auto-continue the non-sensitive ones.
- **.73 process boundary (simulated):** LangGraph resumed in a new graph object with the same saver, and the pending call was restored from a copy of the saver's stored data; an empty saver has no state. Pydantic AI resumed in a new agent from a 2617-byte JSON history alone. The JSON holds no usage and no pending marker; the pending request is recomputed from the history.
- **.74 binding:** LangGraph executed edited args (1e6, 1e6) after the approver had seen (165, 3); Pydantic AI did the same with an edited history. `override_args` ran (7, 7) while the history still shows (165, 3). An application-side hash comparison detects the edit in 3 lines.
- **.75 duplicates:** LangGraph second resume after completion: nothing ran. Replay from an earlier checkpoint re-executed the tool. Pydantic AI: the same approval applied twice to the same history executed `multiply` twice.
- **.76 stale/missing:** Pydantic AI missing, unknown-id or results-without-pending-history raise `UserError` with nothing run; resuming with no results re-surfaces the same `DeferredToolRequests`. LangGraph unknown thread or no checkpointer: `EmptyInputError`.
- **.77 limits:** Pydantic AI usage is per run (2 then 1; 3 requests on the wire); a `request_limit` spans the pause only if `usage=` is passed (`UsageLimitExceeded` when it was). LangGraph with `recursion_limit=6` completed across two interrupts.
- **.78 comparison:** approval loop about 25 lines (LangGraph) vs 26 (Pydantic AI) including the pending reader.

## 7. LangGraph findings
Native interrupts are a checkpoint feature: pending state, thread identity and durability all come from the saver. `stream(None)` resumes; replaying an earlier checkpoint forks and re-executes. `interrupt()` inside a tool restarts the node on resume.

## 8. Pydantic AI findings
Pausing is the run's output: no live object, no checkpointer, resume with history plus `DeferredToolResults`. The pending request is derived from the history, which makes it portable and also editable.

## 9. Framework comparison
| | LangGraph | Pydantic AI |
|---|---|---|
| pause | `interrupt_before/after`, `interrupt()` | `requires_approval`, `CallDeferred` |
| pending data | checkpoint (`get_state`) | `DeferredToolRequests` + history |
| resume | `stream(None)` / `Command(resume=)` | `deferred_tool_results=` |
| durability needs | a durable saver (not tested) | any store for the history |
| pauses per run | every matching node | once per model response |
| side-effect repeat | `interrupt()` re-runs the tool body | none observed |
| arg binding / dedup / expiry / audit | none | none |

## 10. Expected vs actual
Table in `experiments.md`. Surprises: interrupt event without a checkpointer, tool body re-run on `interrupt()`, history keeps original args after `override_args`, resume with no results re-surfaces rather than errors.

## 11. Test results
`tests/phase_03/test_batch8_interrupt_resume.py`: 39 offline tests, 39/39 on each of 3 runs (about 2.4 s). Full suite: **632 passed, 0 failed, 0 skipped** (previous 593 + 39); live tests ran because `.env.local` has a provider (API quota used).

## 12. Limitations
Scripted model only. A process boundary is simulated; no durable saver, no real restart. Sync tools, one pending call per round; `interrupt_before` with parallel tool calls and subgraphs untested. Hypotheses recorded after the first run. No real model behavior after deny/modify.

## 13. Architectural ownership
Framework: the pause point, the pending-call data, the resume entry, `override_args`. Application: which calls need approval, who approved, binding to shown args, storage, deduplication, expiry, audit.

## 14. Lessons
1. A pause that is only data (Pydantic AI) is portable and tamperable; a pause in a checkpoint (LangGraph) is tied to saver and thread.
2. Approve-what-was-shown needs an application hash or a stored copy; neither framework offers it.
3. Resume is not idempotent in either: dedupe on the call id before resuming.
4. Do side effects after `interrupt()`, not before.
5. Usage and recursion limits do not carry across runs unless passed on.

## 15. Remaining unknowns
Real durable savers (sqlite/postgres) and a real restart; parallel tool batches and subgraphs under `interrupt_before`; real-model behavior after deny/modify; Batch 9 side-effects-with-resume.

## 16. Recommendation
Batch 9 (side effects with resume and retries): test duplicate execution under crash and replay with a real side-effect fixture, and a durable saver only if a license/maintenance check approves one. Not started.

## Architecture answers
1. Can a pending approval survive a process boundary? Pydantic AI: yes via the history alone. LangGraph: yes via the saver; in-memory does not survive a real restart.
2. Is the approved argument bound to what was shown? No, in both.
3. A decision made twice? Both execute again if the application resumes twice from the same state.
4. What is lost when the run object or stream is gone? Nothing for LangGraph (checkpoint) or Pydantic AI (history); usage counters and the live stream are lost.
5. Native or hand-built? Native mechanisms suffice for pause and resume; record, identity, binding, dedup and expiry are the application's.
