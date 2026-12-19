# Phase 7 — Architecture

**AG-UI transports interaction events. The server authorizes actions.** The frontend never decides whether a tool may run.

## 1. Layers

```text
client / future frontend
        |  AG-UI over HTTP+SSE  (POST RunAgentInput  ->  official events)
lab7.http (Starlette)                  transport only: status codes, SSE framing via ag_ui EventEncoder
        |
lab7.service.AguiService               the authority boundary
        |  authenticate -> validate -> decide -> resume          (all server-side, one place)
        +--------------------+------------------------+
        |                    |                        |
LangGraphRuntime      PydanticAIRuntime        lab3.approvals + b8_worker.Gate  (Batch 8, unmodified)
 (native stream)       (official AGUIAdapter)    ApprovalStore / claim / complete / Business ledger
        |                    |
 lab_common tools, prompts, MAX_STEPS, RunResult/_fill (Phase 1, unmodified)
        |
lab_common.obs / OpenInference / OTel  ->  optional local Phoenix (Phase 6, unmodified)
```

Files (all new, `phase-07/common/lab7/`): `events.py` (official event construction, privacy filter), `service.py` (`AguiService`), `runtimes.py` (the only framework-specific code), `http.py` (Starlette app, `TokenAuthenticator`), `tracing.py` (Phase 6 correlation span). Examples: `phase-07/demo_agui.py`. Tests: `tests/phase_07/`.

Changed existing files: `pyproject.toml` (two dependency lines, two pythonpath entries), `uv.lock` (+2 packages). No Phase 1-6 source file was modified [V: `git status`].

## 2. What the client may send, and what is read

The only trusted inputs are the transport's authenticated principal and the server's own state. From `RunAgentInput` the service reads exactly: `threadId`, `runId`, `parentRunId`, the **last user message text** (start requests), and `resume[]` (resume requests). `messages` history, `state`, `tools`, `context`, `forwardedProps` are parsed (size-limited) and **never reach a framework, a checkpoint or the gate**. Tested for both frameworks (`test_04`, `test_08`, `test_20_21`).

## 3. Run lifecycle

The service owns `RUN_STARTED`, `RUN_FINISHED` and `RUN_ERROR`; runtimes yield only content events. A run is a server task decoupled from the HTTP stream.

```text
RUN_STARTED  (protocolVersion "1.0", parentRunId on resume)
STATE_SNAPSHOT                         public state, status "running"
  [TEXT_MESSAGE_START/CONTENT/END]*    only for text the model actually produced
  [TOOL_CALL_START/ARGS/END]*          only for calls the model actually made
  [TOOL_CALL_RESULT]*                  only for results the framework actually recorded
STATE_DELTA                            RFC 6902 ops: old public state -> new
RUN_FINISHED outcome=success | interrupt{Interrupt[]} | cancelled        (or RUN_ERROR, never both)
```

Per event, `metadata.lab = {seq, framework}` is added (official optional `metadata`); `seq` is contiguous per run so a client can drop duplicates. No `RAW`, `CUSTOM`, reasoning or step events are emitted: nothing in the lab produces them.

A text-only or tool run on safe tools ends `success`. A run that reaches a non-SAFE tool ends `interrupt` and the thread becomes `awaiting_approval`. A failed run ends with `RUN_ERROR` (fixed message `run failed`, code `run_failed`; no exception text, class or stack). A cancelled run ends `RUN_FINISHED outcome=cancelled`.

## 4. Approval flow (server-authoritative)

1. The framework proposes a call. The runtime reads it from **framework state** and finds a non-SAFE tool (`lab3.approvals.SAFE_TOOLS` is the allow-list; everything else is gated, as in Batch 8).
2. `ApprovalStore.request(execution_id=f"{framework}/{thread}", tool_call_id, tool, args)` creates the durable record: canonical-JSON SHA-256 digest of the exact arguments the tool will receive, expiry, single-use state machine. A binding row (`agui_binding`, same sqlite file) records framework, thread, interrupted run, tool-call id, tool, digest.
3. The client receives `RUN_FINISHED outcome={type:interrupt, interrupts:[Interrupt{id=<approval id>, reason:"tool_call", toolCallId, message, responseSchema, expiresAt, metadata{toolName,argsDigest}}]}`. `responseSchema` is `{approved: boolean, reason?: string≤200}` with `additionalProperties:false`. There is **no `editedArgs`**.
4. The client sends a new `RunAgentInput` with `resume:[{interruptId, status, payload:{approved}}]` and its bearer token.
5. Service validation (nothing is changed unless all pass; one generic message for failures so there is no oracle): principal authenticated and in the approver set and not the service principal; thread is `awaiting_approval`; run id never used; `parentRunId` (if sent) equals the interrupted run; entries cover **exactly** the pending approvals, no duplicates; each payload is exactly `{approved: bool, reason?}` (any other key, e.g. `editedArgs`, `toolName`, `args`, `approver`, is rejected); the binding row and record equal the server-held call.
6. `ApprovalStore.decide(approval_id, principal, approve)`: one conditional UPDATE (atomic, single winner, checks expiry). Expired, revoked, consumed or unknown → the whole request is rejected and the thread stays `awaiting_approval`.
7. The runtime re-reads the pending call from framework state and cross-checks it with the record (`decision_for`, Batch 8). A mismatch (state tampered after approval) holds the run.
8. Execution: the framework resumes; the **tool-boundary gate** (`Gate.before`) claims the record atomically with the arguments the tool is about to receive. Wrong digest, wrong tool, wrong call id, already executing, consumed (→ recorded result returned, body not run again), revoked, denied: the tool body does not run.
9. The business layer's own idempotency key (`execution_id:tool_call_id`) is the last guard. Evidence of an effect is always the business ledger.

Denial: `approved:false` (or `status:"cancelled"`) → the record is `denied`; the gate returns `BLOCKED: denied` (LangGraph) or the runtime passes `ToolDenied` (Pydantic AI); the run continues so the model can answer.

## 5. Public state

`{threadId, framework, status, toolCalls{requested,completed,failed}, invalidToolCalls, pendingApprovals[{approvalId,toolCallId,toolName,argsDigest}]}`. Built only from server data (`RunResult` from the framework's retained messages). Snapshot at run start, `STATE_DELTA` at the end. Arguments are not in state (they are in the tool-call events, subject to the content policy). Client `state` is ignored; tested that a forged snapshot or JSON-patch list neither appears in events or state nor changes the need for approval.

## 6. Content policy

`AguiService(content="full" | "redacted")`. `full` (default; the stream goes to the authenticated user's own client): text, tool arguments and results pass through `lab_common.redact.clean_text` (secret patterns, user-path prefixes) and are otherwise sent. `redacted`: text and results become `[redacted]`, tool args `{"redacted":true}`, and the interrupt message carries the tool name and a digest prefix only. The system prompt is never emitted by either runtime; no `RAW` event exists. This is a server setting; clients cannot change it.

## 7. Observability (Phase 6, reused)

Each run executes inside one `lab.agui_run` span (CHAIN) with `session.id = threadId`, `lab.run_id = runId`, `lab.framework`; Phase 6's `CorrelationProcessor` copies the ids to every framework child span, so there is one tree per run and no second hierarchy. Span events: `lab.agui.interrupt` (approval id, tool-call id, tool name, args digest) and `lab.agui.decision` (approval id, recorded outcome, approver id). Arguments, keys and signing material are never attached. LangGraph runs pass `lab_common.obs.ToolCallIdCallback` so the TOOL span carries the same `tool_call.id` as the AG-UI `toolCallId` (Pydantic AI carries it natively). Tracing stays off by default; export policy and redaction are Phase 6's unchanged (`RedactingExporter`, loopback-only `local`). Verified in subprocesses against the fake loopback collector.

## 8. Frontend contract (for a future phase)

- `POST /{fw}/agent` with `Authorization: Bearer <token>` and a `RunAgentInput` body; response `text/event-stream`, each `data:` line one AG-UI event. `fw` is `langgraph` or `pydantic-ai`.
- Send `threadId` (client-chosen, ≤128 chars; first writer owns it), a fresh `runId` per request, one user message to start.
- On `RUN_FINISHED` with `outcome.type == "interrupt"`: render `interrupts[].message`, and ask an authorized approver. Resume with a new `runId`, `parentRunId` = the interrupted run, `resume:[{interruptId, status:"resolved", payload:{approved:true|false, reason?}}]` covering **every** interrupt. Send nothing else that you expect to take effect.
- Treat `RUN_ERROR` as terminal for that request. A rejected resume leaves the approval pending and usable.
- Reconnect: `GET /{fw}/threads/{t}/runs/{r}/events?after=N` replays (and follows) the run's events; dedupe on `metadata.lab.seq`. Replay never executes anything.
- `POST /{fw}/threads/{t}/runs/{r}/cancel` (owner), `GET /{fw}/threads/{t}/state`.
- Do not display `argsDigest` as security; it lets a UI show "this is what you approved" and can be compared out of band.

Run the contract locally: `uv run python phase-07/demo_agui.py [langgraph|pydantic-ai]` (offline, in-process ASGI).

## 9. Differences kept, not hidden

See the two adapter documents. In short: LangGraph streams message-granular updates through the lab graph; Pydantic AI streams through the official adapter (token-level text); an escaping tool exception ends a Pydantic AI run but is returned to the model by LangGraph's `ToolNode`; an empty model reply ends a LangGraph run normally and fails a Pydantic AI run; Pydantic AI emits an empty `TEXT_MESSAGE_START/END` pair before a tool-call-only response.
