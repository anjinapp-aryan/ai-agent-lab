# Batch 8 gap analysis: durable human-in-the-loop approval, checkpointing and recovery

Written for: the lab owner reviewing Batch 8. Evidence level `[V]` = observed on the installed versions (LangGraph 1.2.18, langgraph-checkpoint 4.3.1, Pydantic AI 2.62.0, Python 3.12), offline and scripted; `[S]` = read from installed source.

**Scope note.** An earlier Batch 8 (interrupt and resume, commit `9e31f1e`) used the same experiment IDs B8-3.1.69 to .78 for a narrower scope, with a simulated process boundary and no durable store. At the lab owner's direction this Batch 8 replaces it in place; the old version stays in git history. What it found (pause semantics, `interrupt()` re-running the tool body, `override_args`, usage per run) is either re-measured here or recorded as background; nothing from it is relied on without a re-run.

## Preflight
Branch `phase-01`, HEAD `38ea94b`, tree clean. Batch 7 commit `2b01549` present. The simulation reuse audit documents are in `38ea94b`. Batch 7 results and gap analysis read.

## What already exists (reuse audit)

| Capability | LangGraph 1.2.18 | Pydantic AI 2.62.0 | Verdict |
|---|---|---|---|
| Pause before a tool | `interrupt_before=["tools"]` / `interrupt_after`, `interrupt()` in a node or tool, `Command(resume=)` | `Tool(requires_approval=True)`, `CallDeferred`, run ends with `DeferredToolRequests` | **Native**, both |
| Where pending state lives | the checkpointer (thread id + checkpoint) | the message history the application keeps | **Native**; different shape |
| Approve / deny / change args | `stream(None)`; `update_state(..., as_node="tools")` for deny; `update_state` to edit the call | `DeferredToolResults(approvals={id: True \| ToolDenied \| ToolApproved(override_args=)})` | **Native** (LangGraph: through state edits) |
| Durable state | `InMemorySaver(factory=PersistentDict)` ships in `langgraph.checkpoint.memory` (pickle files, written on `sync()`/`close()`); sqlite/postgres savers exist as separate packages, **not installed** | `ModelMessagesTypeAdapter.dump_json` / `validate_json` of the history | **Native** for the format; the *write* is the application's |
| Interception at execution | `ToolNode(wrap_tool_call=)` | `Hooks(tool_execute=)`, `before_tool_execute` | **Native hook**, gate logic is ours |
| Inline resolution of deferred calls | n/a | `HandleDeferredToolCalls`, `Hooks(deferred_tool_calls=)` | Exists; in-process, not durable; not used |
| Durable execution engines | LangGraph Platform (not installed) | `durable_operation` / durability capabilities `[S]` | Not evaluated; out of scope |
| **Approval record** (who, what was shown, when, expiry, used) | none | none | **Not supported** by either |
| **Binding of a decision to the shown arguments** | none | none (`override_args` even changes them silently) | **Not supported** |
| **Atomic consume / dedupe of a decision** | none | none (`DeferredToolResults` is a plain dict) | **Not supported** |
| **Expiry / revocation** | none | none | **Not supported** |
| **Idempotent effect** | none | none | **Application** (business layer) |

Decision: REUSE the native pause, resume, hooks and `PersistentDict`/JSON persistence; BUILD only the measurement fixture for the unsupported rows (`phases/phase-03/decision-record.md`, DR-3.1-2). No dependency added. `langgraph-checkpoint-sqlite` would have been the more faithful durable saver (`uv pip install --dry-run`: `langgraph-checkpoint-sqlite 3.1.3` + `aiosqlite` + `sqlite-vec`); it was left out because the dependency was not justified for a measurement and `PersistentDict` is native. Consequence: LangGraph durability here is a pickle-file stand-in, and everything said about "a durable saver" beyond file persistence is pending (see limitations).

## Experiment map

| ID | Question | Existing evidence | Gap closed here | Decision |
|---|---|---|---|---|
| .69 | LangGraph interrupt before a tool: what is visible, what has run, resume, deny | Batch 7 stepped on a closed stream; old Batch 8 observed the interrupt | the real ledger effect at pause, after approval, after denial; `interrupt()` double effect | ADAPT |
| .70 | Pydantic AI deferred approval | old Batch 8 | same, with a real ledger and `override_args` | ADAPT |
| .71 | durable checkpoint and **real** process restart | simulated only | three separate OS processes, files on disk, unpersisted-state cases | NEW |
| .72 | approval bound to exact arguments | old Batch 8 showed no binding | record with ten fields, canonical JSON + SHA-256, 12 argument variants, framework path | NEW (fixture) |
| .73 | deny / modify / expire / revoke / repeat / invalid | partly | full matrix at store level and through both frameworks | NEW |
| .74 | duplicate and concurrent consumption | double resume in-process | threads, 8 processes, two framework workers, stale state copy | NEW |
| .75 | crash after approval, before the tool | none | crash at resume start and after the claim | NEW |
| .76 | crash after the business effect, before the framework result | Phase 2 idempotency (single process) | hard kill, recovery, idempotent vs naive business, crash after complete, expiry in outage | NEW |
| .77 | state modification vs approval | old Batch 8: edited args run | args, tool name, call id, execution id, smuggled keys, forged result, missing pause | NEW |
| .78 | comparison | Batch 7 section 13 | extended with persistence, concurrency, crash, idempotency | ADAPT |

## Design choices that matter for the evidence
- **Authority is a conditional UPDATE.** `claim()` is one `UPDATE ... WHERE status='approved' AND args_digest=? AND tool_name=? ...`; its rowcount decides. The follow-up SELECT only explains a refusal.
- **Enforcement at the tool boundary, with the arguments the tool is about to receive**, not at the moment the human looked. Checkpoint and history are never trusted for authority.
- **Three layers, each measured alone:** state signature (HMAC, verified before unpickling), application pre-check before resume, gate at execution.
- **Claim, then complete.** `executing` with a lease lets recovery re-enter without a second approval; `consumed` stores the result so a replay returns it without running.
- **Approver identity** is an argument of `decide()` from the application's authenticated context; it is checked against an allow-list and never read from tool arguments or model text.
- **Strict canonicalization:** `165` and `165.0` differ. A false reject is safe; a false accept is not.

## Boundaries kept
No commit, no push, no deploy, no Batch 9, no tau2-bench or AgentDojo, simulation reuse audit untouched, no dependency added, no real external side effect (the business system is a local sqlite file), no live model run.
