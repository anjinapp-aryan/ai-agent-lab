# Phase 7 — Pydantic AI adapter

## Decision

**ADAPT** the official `pydantic_ai.ui.ag_ui.AGUIAdapter` (first party, shipped in `pydantic-ai-slim` 2.74.0, speaks protocol 1.0). It is mature enough for event translation and not safe as an approval boundary. The runtime therefore uses it behind inputs the server builds; the adapter's inbound approval handling is never reached.

## How the official adapter is used [V]

```python
ri = RunAgentInput(thread_id, run_id, messages=[UserMessage(<last user text>)], tools=[], context=[], state={}, forwarded_props={})   # server-built
AGUIAdapter(agent=agent, run_input=ri).run_stream(message_history=<server-held>, deferred_tool_results=<server-built or None>,
                                                  usage_limits=UsageLimits(request_limit=MAX_STEPS), on_complete=<capture result>)
```

- The client's `messages`, `state`, `resume` and `editedArgs` never enter the adapter. Resume decisions come from the **approval record**: `ToolApproved()` (never with `override_args`) or `ToolDenied(...)`.
- Server-held history is `result.all_messages()` captured in `on_complete`; on failure the partial messages come from `capture_run_messages()` (partial `RunResult`, as in `pa_agent.run`).
- The adapter's own `RUN_STARTED/FINISHED/ERROR` are discarded; the service emits the lifecycle and the interrupt with the **approval id** as `Interrupt.id` (the adapter would use a `tool_call`-derived id and advertise `editedArgs`). An adapter `RUN_ERROR` is converted into the sanitized `run failed` (its message is not forwarded).

## Preserved [V]

- Native agent: tools are the lab's plain functions wrapped in `Tool(requires_approval=name not in SAFE_TOOLS)`; same `SYSTEM_INSTRUCTIONS`; `output_type=[str, DeferredToolRequests]` and `Hooks(tool_execute=...)` exactly as Batch 8 builds it (`b8_worker.pa_hook`).
- Retries (`retries=1`), usage limit (`request_limit=MAX_STEPS`), deferred approval calls, error behavior (a raising tool ends the run, an empty model reply fails the run).
- Evidence: `pa_agent._fill` over the retained messages gives `RunResult`/`ToolCallRecord`; `final_text` is taken from the last response.
- Phase 6: the framework's native OpenInference spans nest under `lab.agui_run`; `tool_call.id` is native.
- Manual stepping (`agent.iter`) is a Phase 3 experiment feature, not a Phase 7 surface; it is unchanged because `pa_agent` was not touched.

## Finding: validated arguments must be bound, not the model's raw JSON

First run: the approval was recorded from `ToolCallPart.args_as_dict()` (`amount: 5`, an int) while the tool receives the validated value (`5.0`). Batch 8's canonical digest is deliberately strict (`165` ≠ `165.0`), so the gate refused the legitimate call (`BLOCKED: args_mismatch`). That is the safe failure, and it shows the bound arguments must be the ones the tool will receive. The runtime now records `DeferredToolRequests.validated_args` and uses the same values for the resume cross-check. The interrupt message therefore shows `5.0`. Test: `test_01_normal_approval[pydantic-ai]`.

## Differences from LangGraph (client-visible)

- Token-level `TEXT_MESSAGE_CONTENT` deltas through the official event stream.
- An empty `TEXT_MESSAGE_START/END` pair precedes a tool-call-only response (emitted by the official adapter; not filtered, since it carries no fabricated content).
- A raising tool, or an empty model response, ends the run with `RUN_ERROR`.
- A resume yields a `TOOL_CALL_RESULT` for the approved call without a repeated `TOOL_CALL_START` (same for LangGraph).

## Upstream behavior reproduced (not used)

Raw adapter, no gate: `editedArgs` 9000 executes (ledger 9000). Behind the gate: `BLOCKED: args_mismatch` / `BLOCKED: no_approval`. See `tests/phase_07/test_upstream_reproduction.py` and the audit.

## Limits

- In-memory history per thread; no `conversation_store`.
- The adapter's `state` handling (`StateDeps`) is not used.
- Concurrent shared `Agent(max_concurrency=N)` across threads (Phase 5 deadlock) is not used: each thread builds its own agent, run on one event loop.
