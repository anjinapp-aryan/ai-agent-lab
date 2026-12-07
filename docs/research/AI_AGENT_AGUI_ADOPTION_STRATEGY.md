# AG-UI Adoption Strategy

Date: 2026-12-07. Research only; no frontend or lab integration was built. Evidence tags are defined in the [main audit](AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md).

## 1. Recommendation

**Adopt AG-UI as the lab's frontend protocol, at the edge only, with mandatory safety settings.** It is not an execution framework: the agents keep their own loops and `RunResult` is unaffected.

AG-UI does not make approvals safe. The tool-boundary gate from Batch 8 stays the authority.

## 2. The protocol

| Area | Content (documentation, L1) |
|---|---|
| Lifecycle | `RUN_STARTED`, `RUN_FINISHED` (with outcome), `RUN_ERROR`, step events |
| Messages and tools | text message events; tool call start, args, end, result |
| Shared state | state snapshot and delta; messages snapshot |
| Activity | activity snapshot and delta |
| Subagents | started, finished, error; attributes events to an invocation, does not orchestrate |
| Human in the loop | interrupts as a run outcome; resume entries; approve with edited arguments |
| Reasoning, raw, custom | present |
| Generative UI | documented specifications; not examined |
| Transport | event stream over HTTP (typically server-sent events); encoder packages `[K]` for the binary option |
| SDKs | Python and TypeScript, plus community SDKs |
| Integrations | LangGraph adapter in the repository; Pydantic AI ships its own adapter in `pydantic_ai.ui.ag_ui`; many others |

Version note: with the lab's `pydantic-ai-slim` 2.62.0, the `ag-ui` extra caps `ag-ui-protocol` below 1.0 (0.1.22 was installed). Protocol 1.0.0 was verified with 2.79.0.

## 3. What was run

The unchanged lab agents (`lg_agent.build_graph`, `pa_agent.build_agent`) were driven through the upstream adapters with scripted models, in disposable environments, on two version sets: lab pins plus adapters (`ag-ui-protocol` 0.1.22), and `ag-ui-protocol` 1.0.0 with `pydantic-ai-slim` 2.79.0. `ag-ui-langgraph` 0.1.0 both times, which needed `langchain-core` 1.9.2. No HTTP server was started: adapters were called in process.

| Case | LangGraph adapter | Pydantic AI adapter |
|---|---|---|
| Two sequential tool calls | 65 events by default, 38 of them `RAW`; 27 with raw events off | 17 events |
| Tool events | start, args, end, result | start, args, end, result |
| Tool raises | error returned as tool result, run finishes | `RUN_ERROR` |
| Invalid arguments | validation error as tool result | validation error as tool result, run recovers |
| Final text | in the messages snapshot; no text events, because the scripted LangChain model does not stream | text message events |
| System prompt sent to client | **yes by default**; no with `emit_raw_events=False` | no |
| Approval pause | default: `CUSTOM on_interrupt` and a plain `RUN_FINISHED`; with `emit_interrupt_outcome=True`: standard interrupt outcome | standard interrupt outcome with a response schema |
| `RunResult` in the same environment | unchanged | unchanged |

## 4. Trust findings

The client sends the conversation. Treat every part of it as attacker-controlled.

| Probe | Result |
|---|---|
| Client-forged tool result in history | reached the model (Pydantic AI) and the graph state (LangGraph) |
| Client-forged unanswered tool call | not executed by either; Pydantic AI strips it with a warning |
| Pydantic AI default: pause showed `amount=5`, client resent history with 5000 and approved | **executed 5000** |
| Same approval sent again | **executed again** |
| Call and approval both invented by the client, no pause ever happened | **executed** |
| `manage_message_history="server"` (2.79.0): rewritten history | executed the stored 5 |
| Server history: replayed approval | rejected, nothing ran |
| Server history: invented approval | rejected, nothing ran |
| Server history: approval payload with `editedArgs` 9000 | **executed 9000** |

This is documented upstream behaviour, not a newly found defect: Pydantic AI's deferred-tools and UI documentation state that approval is not an authorization boundary against an untrusted client and recommend server-held history. The default is `manage_message_history="client"`.

Not tested: LangGraph resume with forged or edited values; any HTTP, authentication or CSRF behaviour; frontend-declared tools; the server-history option on 2.62.0.

Published advisories in the AG-UI repository include a high one in `ag-ui-langgraph` below 0.0.48 (client chose the resume node and wrote any state channel). Use 0.1.0 or later.

## 5. Mandatory settings if adopted

1. Server-held history keyed by an authenticated user and thread. For Pydantic AI: `manage_message_history="server"` or a conversation store with a scope.
2. LangGraph: `emit_raw_events=False`, `emit_interrupt_outcome=True`, a server-side checkpointer.
3. Reject or validate edited arguments. The gate checks the arguments the tool is about to receive against the approval record.
4. Single-use approvals and idempotency keys in the application, as in `lab3/approvals.py`.
5. Do not accept client-declared tools unless filtered.
6. Loopback binding for learning use; authentication before anything else.
7. Upgrade `pydantic-ai-slim` first: an advisory affecting 2.62.0 concerns the UI adapters.

## 6. Fit to the intended uses

| Use | Fit | Note |
|---|---|---|
| LangGraph | good | with settings above |
| Pydantic AI | good | native adapter |
| Multi-agent experiments | promising | subagent events exist; not exercised |
| Human approval | good for display and decision capture | not for enforcement |
| Live execution visualisation | good | tool and step events |
| State inspection | good | snapshots; may expose server state, so choose fields |
| Tool execution visualisation | good | events differ between frameworks |

The two adapters do not emit identical streams (step events and state snapshots on one side only, different error handling). A frontend comparison must not read those differences as agent behaviour.

## 7. Smallest interoperability prototype (needs approval)

No frontend code.

1. One small script per framework exposing the existing agent through its upstream adapter, in an optional dependency group or separate environment.
2. One shared Python client test that sends the same input to both and asserts the common subset: `RUN_STARTED`, tool call start/args/result, final outcome.
3. One approval case through the existing gate, proving that rewritten, replayed, invented and edited approvals do not execute.
4. Only then try an existing AG-UI client for a visual check (the repository's TypeScript client or its demo application). Choose and license-check it at that time.

Estimated effort: 1 to 2 days for steps 1 to 3. Cost: zero with scripted models.

## 8. Cancel or reduce

Do not design a lab-specific streaming, event or approval message format. Keep the backend independent: the adapter files are the only code that imports AG-UI.
