# Observability and Event Architecture Strategy

Date: 2026-12-07. Research only; nothing here is implemented. Evidence tags are defined in the [main audit](AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md).

## 1. Recommendation

**Extend by configuration; do not replace.**

- Keep `RunResult` and `ToolCallRecord` as the comparison contract.
- Keep `lab3.trajectory` as the measurement fixture. It records the wire, the tool body and the framework step separately, which no audited tool does.
- Keep OpenTelemetry + OpenInference as the trace format.
- Add **Phoenix** as an optional local viewer through OTLP.
- Do not adopt Agent Beacon or a second recorder. Do not self-host Langfuse yet.

## 2. What the lab emits today

Run with the lab environment unchanged, a scripted model, and one succeeding and one failing tool call (L5).

| | LangGraph + OpenInference | Pydantic AI + OpenInference |
|---|---|---|
| Spans for this run | 14 | 5 |
| Span kinds | AGENT, CHAIN, LLM, TOOL | AGENT, LLM, TOOL |
| Failing tool | tool span `ERROR`; run continues | tool and agent spans `ERROR`; run ends |
| Token attributes | none (the scripted model reports no usage) | present |
| Conversation / session id | none observed | `gen_ai.conversation.id` and `session.id` |
| Single trace per run | yes | yes |

A local Phoenix 22.1.0 server accepted all 19 spans as two traces (L5). Only the REST API was checked; the web UI was not looked at.

So the visible gaps are: no shared session id on the LangGraph side, and no spans for approval, retry or memory events.

## 3. Comparison

| | OTel + OpenInference | Phoenix | Langfuse | Agent Beacon | LangGraph-native / LangSmith |
|---|---|---|---|---|---|
| Role | instrumentation and format | store, UI, evals | store, UI, evals, prompts | endpoint recorder for coding agents | checkpoints, stream events; hosted tracing |
| Local, free | yes | yes | yes, many services | claimed local mode | stream and checkpoints yes; LangSmith hosted `[K]` |
| License | Apache-2.0 | ELv2 | MIT + `ee/` | MIT | MIT library; hosted service |
| Both lab agents | yes | yes | yes | no direct support | LangGraph only |
| Evidence | L5 | L5 | L1 | L2 | L2 (lab experiments) |

## 4. Coverage by concern

"Spans" means the existing instrumentation. "Lab" means existing lab code.

| Concern | Covered by | Gap and smallest action |
|---|---|---|
| Model requests | spans; lab wire hooks (exact payloads) | none |
| Tool calls and results | spans; `ToolCallRecord`; lab tool wrapper | none |
| Agent state transitions | LangGraph node spans; recorder `framework_step` | Pydantic AI node steps only in the recorder; leave it |
| Retries | wire hooks see provider HTTP retries; frameworks do not | record attempt number as an event attribute if needed |
| Failures | span status; `RunResult.error` | none |
| Timeouts and cancellation | lab experiments with a real socket server | a span does not show that work continued after the timeout; keep tool-side events |
| Approvals | lab approval record | add span events `approval.requested` and `approval.decided` with the record id and argument digest |
| Subagent delegation | span parentage | not exercised; AG-UI has subagent events for the UI side |
| Token usage | spans when the provider reports it; recorder totals | LangGraph with scripted models shows none |
| Cost estimation | none | derive in the viewer or from usage and a price table; do not build a pricing service |
| Replay | none that re-executes | see section 6 |
| Correlation ids | provider tool-call id in `ToolCallRecord.call_id` | add one `session.id` and a lab `run_id` to both frameworks' spans |
| Distributed traces | W3C context through OpenTelemetry | needed only when memory or other services are separate processes; patch `opentelemetry-api` first |
| Export formats | OTLP; recorder events as JSON | none |

## 5. Minimal framework-neutral event model

Not a new library. A naming agreement over what already exists, to be applied only when an experiment needs it.

Common fields:

| Field | Source |
|---|---|
| `session.id` | application (OpenInference name) |
| `lab.run_id` | application |
| `trace_id`, `span_id` | OpenTelemetry |
| `tool_call_id` | provider (`ToolCallRecord.call_id`) |
| `kind` | recorder `kind` |
| `actor` | recorder `actor` |
| `lab.collection` | where it was seen: `wire`, `tool`, `framework`, `application` |
| `lab.certainty` | `observed` or `inferred` |

The last two borrow Agent Beacon's `collection_method` and `fidelity`. They matter in this lab: a tool call that was requested is not proof that it ran, and a pending call may already have run.

Event names to add only where missing: `approval.requested`, `approval.decided`, `memory.read`, `memory.write`. Everything else maps to existing spans.

Follow the OpenTelemetry GenAI conventions where they exist, knowing they are in "Development" status and may change.

## 6. Session replay

No audited project replays a LangGraph or Pydantic AI run by re-executing it.

- Beacon "replay" is a timeline view of recorded events (L1).
- Phoenix and Langfuse show recorded traces `[K]`.
- LangGraph can resume or fork from checkpoints (lab experiments); resuming re-runs node code, including side effects, so it is recovery, not replay.
- The lab's scripted wire transport can feed recorded model responses back. That is the smallest honest replay path: record responses, serve them from `lab2.wire`, assert the same tool calls. It is not built and should be justified by a concrete experiment first. HTTP cassette libraries exist and should be checked before writing anything `[K]`.

## 7. Privacy

- Spans can contain prompts, tool arguments and results. Keep the local viewer on loopback.
- `tracing.py` sends to Langfuse Cloud whenever Langfuse keys are set. A local Phoenix target would be a separate, explicit setting; do not send to both by default.
- Run Phoenix with `PHOENIX_TELEMETRY_ENABLED=false` and `PHOENIX_ALLOW_EXTERNAL_RESOURCES=false`. Outbound traffic was not captured, so absence of egress is not proven.
- Recent Pydantic AI advisories include credentials recorded in trace spans. Upgrade before tracing embedding or realtime calls.
- Never treat a trace, checkpoint or message history as an approval record.

## 8. Smallest next step (needs approval)

1. Point the existing OTLP exporter at a local Phoenix, selected by environment variable.
2. Add `session.id` to LangGraph runs.
3. Confirm that tests pass with tracing off, which stays the default.

Estimated effort: about half a day including the check. Phoenix stays in its own environment.
