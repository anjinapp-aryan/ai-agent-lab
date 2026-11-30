# Phase 3.1 Batch 8: gap analysis (interrupt / resume)

Scope: B8-3.1.69 to B8-3.1.78 are my own numbering, continuing Batch 7 (.59-.68). No Batch 8 prompt was supplied; the scope is the recommendation in `batch7-results.md` section 16, confirmed by the lab owner.

| Experiment | Already covered? | Gap | Status |
|---|---|---|---|
| .69 LangGraph `interrupt_before` / `interrupt_after` | Batch 7 stepped with `update_state` on a closed stream, not the native interrupt | what the interrupt exposes and what has run | NEW |
| .70 LangGraph `interrupt()` in a tool + `Command(resume=)` | no | re-execution of the tool body on resume | NEW |
| .71 Pydantic AI `requires_approval` / `CallDeferred` | Batch 7 probed `tool_call_results` once | the native deferred flow, mixed batches, output-type requirement | NEW |
| .72 allow / deny / modify / stop through the native mechanisms | Batch 7 did this with stepping loops | same four decisions through interrupt/deferred | ADAPT (Batch 7 decision table) |
| .73 process boundary | no | new graph/agent object plus copied saver bytes or JSON history | NEW (simulated) |
| .74 binding of approval to shown args | no | edit between show and resume | NEW |
| .75 decision made twice | no | double resume, replay, double approval | NEW |
| .76 stale / missing / unknown decisions | no | error behavior | NEW |
| .77 limits across a pause | Batch 7: pausing cost | usage and recursion across separate runs | ADAPT |
| .78 comparison and ownership | Batch 7 section 13 | size and ownership for the native mechanisms | ADAPT |

Reuse: the Batch 7 harness (`rig`, `snap`, `lg_ckpt_graph`, `proposed_calls`), the scripted transports and the recorder. Native APIs only: `interrupt_before`/`interrupt_after`/`interrupt()`/`Command`, `Tool(requires_approval=)`, `CallDeferred`, `DeferredToolRequests`, `DeferredToolResults`, `ToolApproved`, `ToolDenied`, `ModelMessagesTypeAdapter`.

Boundaries kept: no dependency added (no sqlite or postgres saver installed; `InMemorySaver` and a copy of its stored data stand in for a durable store), no approval system, no persistence layer, no custom framework, no commit. A "process boundary" is simulated, not a real restart: a real durable saver was not exercised.
