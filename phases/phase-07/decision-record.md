# Decision Records (Phase 7)

## DR-7-1 — LangGraph to AG-UI translation (BUILD, minimal) instead of `ag-ui-langgraph`
Capability: emit AG-UI events for the lab's LangGraph agent without changing its graph, pause model or authority.
Candidates checked (reuse audit, `docs/phase-07/PHASE_7_AGUI_REUSE_AUDIT.md`):
- `ag-ui-langgraph` 0.1.0 (MIT, current). Rejected as the runtime path: it builds graph state from client `state`/`messages` and supports client regenerate (`agent.py` `prepare_stream`); it accepts a client-supplied resume value through `forwardedProps.command.resume` with no record or identity (probe: ledger 9000); `emit_raw_events` defaults to True (12 RAW events on a trivial run); its pause model is `interrupt()` in a node, which would replace Batch 8's `interrupt_before` + tool-boundary gate or run beside it as a second approval mechanism; it needs `langchain` and an unconditional `fastapi` import, and unconstrained it upgrades `langgraph` and `langchain-core`; its own advisory GHSA-qjj5-3932-qh6q (client chooses resume node and writes any state channel) was fixed in 0.0.48 but is the same class of flaw.
- Pydantic AI's built-in adapter is Pydantic-AI-specific.
Built: `LangGraphRuntime` in `lab7/runtimes.py`: ~60 lines mapping `stream_mode="updates"` messages onto official `ag_ui.core` events (`TextMessage*`, `ToolCall*`). It reads no client field.
Excluded: token streaming, step events, `MESSAGES_SNAPSHOT`, shared-state sync, subagent events, a reimplemented adapter. Revisit when upstream binds resume to a server record, or if the lab needs features the minimal mapping lacks.

## DR-7-2 — Server glue (BUILD, minimal)
Capability: keep authority on the server while speaking AG-UI. No upstream package provides it: the official adapters treat a resume entry as the decision.
Built (`lab7/service.py`, `http.py`, `events.py`, `tracing.py`, ~600 lines): authenticated principal from the transport; strict resume validation; one approval record per call through the unmodified Batch 8 store; binding table `agui_binding` in the same sqlite file (no new database); per-thread lock; run records with replay; public state; cancel; Starlette routes.
Excluded: user management, sessions, durable thread state, a new event schema, rate limiting, TLS. Not an agent runtime: it calls `lg_agent.build_graph` and `pydantic_ai.Agent` and adds no loop.

## DR-7-3 — Reject, do not ignore, `editedArgs` and every other payload key
A resume payload is exactly `{approved: bool, reason?: str≤200}`. Any other key rejects the request with no state change, the approval stays pending. Silent ignoring was rejected: a UI that offers an "edit" button would show success while executing the original arguments. If edited arguments are ever wanted, the supported path is a new tool call (new approval, new digest), not an edit of the approved one.

## DR-7-4 — Bind validated arguments
The approval records the arguments the tool will receive (Pydantic AI `validated_args`; LangGraph `tool_call.args`), because the Batch 8 digest is strict. Found when `amount: 5` (model JSON) was refused against `5.0` (validated).

## DR-7-5 — Pydantic AI: use the official adapter behind server-built inputs
REUSE/ADAPT the first-party adapter for translation only. Its `resume`/`editedArgs` path is unreachable: inputs are server-built, `deferred_tool_results` come from the approval record, `ToolApproved` is never given `override_args`.

## DR-7-6 — Interrupt outcome emitted directly
`RunFinishedInterruptOutcome` and `Interrupt` from `ag_ui.core` are used directly. The `emit_interrupt_outcome` flag exists only in the official LangGraph adapter, which is not used; it would be set True there.
