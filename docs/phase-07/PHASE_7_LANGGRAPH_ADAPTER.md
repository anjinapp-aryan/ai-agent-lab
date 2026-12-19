# Phase 7 — LangGraph adapter

## Decision

The official `ag-ui-langgraph` adapter was **not** adopted as the runtime path (REFERENCE). Evidence and the classification are in `PHASE_7_AGUI_REUSE_AUDIT.md` §4-5 and `phases/phase-07/decision-record.md` DR-7-1. The lab's graph is wrapped unchanged and its native stream is translated into official `ag_ui.core` event classes by about 60 lines in `lab7/runtimes.py`.

## What is preserved [V]

- Graph topology and nodes: `lg_agent.build_graph(model, tools=..., wrap_tool_call=lg_hook(gate))`. No node was added or changed; the checkpointer is assigned after build exactly as the experiments do (`compiled.checkpointer = InMemorySaver()`).
- Same tools, same system instructions, same `MAX_STEPS`; the system prompt is never emitted.
- Tool execution and error handling: `ToolNode(handle_tool_errors=True)` behavior is untouched (a failing tool becomes a tool message with status error, which becomes a `TOOL_CALL_RESULT`; `ToolCallRecord.status == "failed"`).
- Evidence: `RunResult` is built with the existing `lg_agent._fill` from the checkpoint's messages after every run (success, interrupt, failure, cancel). `invalid_tool_calls` stay in `RunResult.invalid_tool_calls`, are not executed, are not emitted as tool calls, and appear in public state as a count.
- Pause mechanism: Batch 8's `interrupt_before=["tools"]`, resumed with `stream(None)`. The runtime pauses for approval only when a pending call is not in `SAFE_TOOLS`; a safe-only batch continues automatically.
- Phase 6: callbacks (`ToolCallIdCallback`) pass through the run config; spans nest under `lab.agui_run`.

## How events are produced

`graph.stream(..., stream_mode="updates", interrupt_before=["tools"])` runs in a worker thread (sync model and tool nodes) and chunks are handed to the event loop through a queue.

| LangGraph update | AG-UI events |
|---|---|
| `agent` node, `AIMessage` with text | `TEXT_MESSAGE_START` (assistant), `…_CONTENT` (whole text), `…_END` |
| each `tool_calls[i]` | `TOOL_CALL_START(name, parentMessageId)`, `TOOL_CALL_ARGS(json)`, `TOOL_CALL_END` |
| `tools` node, `ToolMessage` | `TOOL_CALL_RESULT(content, role=tool)` (also for a gate `BLOCKED: …` message) |
| pause before `tools` with a non-SAFE call | service emits `STATE_DELTA`, `RUN_FINISHED(outcome=interrupt)` |

Nothing is synthesized: no text event without text, no result without a `ToolMessage`.

## Iteration limit (found by test, fixed)

Each pause/continue re-enters `graph.stream`, which resets LangGraph's `recursion_limit` budget. A model that always calls a safe tool therefore never hit the limit in the first version (the run emitted events until the event-buffer cap). The runtime now counts safe continuations per turn and raises at `MAX_STEPS` (→ `RUN_ERROR`, partial evidence kept). Test: `test_iteration_limit_ends_in_run_error_with_partial_evidence[langgraph]`. Note this is a new instance of the Phase 3 finding that limits are per invocation, not per conversation.

## Cancellation

Cancelling waits no longer; the worker thread stops at the next super-step boundary (`threading.Event` checked between chunks). The step already running (a model call or a tool body) finishes. Observed in `test_cancel_stops_waiting_not_the_work…[langgraph]`: the in-flight refund committed after the client cancelled, and the approval cannot be reused.

## Differences from Pydantic AI (client-visible)

- Text arrives as one `TEXT_MESSAGE_CONTENT` per message (updates mode), not token deltas. Token streaming (`stream_mode="messages"`) is possible and was not built.
- A failing tool is returned to the model (run continues; `success` outcome); Pydantic AI ends the run.
- An empty `AIMessage` ends the run successfully with no text events.
- No empty text message before a tool call.

## Limits

- Thread state (checkpoint, history) is in memory; a server restart loses resumability (approval records persist in sqlite). Batch 8's durable `PersistentDict` pattern was not wired in.
- `RunAgentInput.state` is ignored, so frontends cannot push shared state into the graph. Bidirectional shared state is out of scope by design.
- `MessagesState` only; custom graph state is not exposed.
