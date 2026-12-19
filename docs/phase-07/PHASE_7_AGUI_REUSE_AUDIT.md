# Phase 7 — AG-UI Reuse Audit

Date: 2026-12-19. Evidence levels as elsewhere in the lab: **[V]** verified here by running or reading the installed artifact, **[S]** secondary (upstream docs, advisory text, registry metadata), **[K]** from memory (none relied on).

The permanent rule is REUSE → ADAPT → COMPOSE → BUILD. This audit re-checked the earlier ecosystem findings against current releases rather than trusting them.

## 1. What was inspected

| Item | Source | Result |
|---|---|---|
| `ag-ui-protocol` | PyPI + wheel read | **1.0.0**, released 2026-09-17, MIT, one dependency (`pydantic>=2.11.2`) [V]. Protocol version string `1.0` (`ag_ui.core.PROTOCOL_VERSION`). |
| Release history | PyPI | 0.1.9 (2025-09-19) → 0.1.19 (2026-06-02, interrupt/resume types) → 0.1.22 (2026-08-31) → 1.0.0 (2026-09-17) [S]. |
| `ag-ui-langgraph` | PyPI + wheel read | **0.1.0**, released 2026-11-27, MIT. Requires `ag-ui-protocol>=0.1.22`, `ag-ui-a2ui-toolkit>=0.0.4`, `langchain-core>=0.3`, **`langchain>=1.2.0`**, `langgraph>=0.6,<2`; `fastapi` is declared as an optional extra but `ag_ui_langgraph/__init__.py` imports it unconditionally, so the package does not import without FastAPI [V]. |
| Pydantic AI integration | installed `pydantic-ai-slim` 2.74.0, `pydantic_ai/ui/ag_ui/` | Official, first-party, extra `ag-ui` = `ag-ui-protocol>=0.1.10` + `starlette>=0.46.2` [V]. Speaks protocol 1.0 (`protocolVersion:"1.0"` on `RUN_STARTED`) [V]. |
| Starlette | PyPI | 1.11.1, BSD-3-Clause, requires `anyio` [V]. |
| Advisories, PyPI packages | OSV query (`api.osv.dev`) | `ag-ui-protocol 1.0.0`: none; `ag-ui-langgraph 0.1.0`: none; `starlette 1.11.1`: none [V]. |
| Advisories, upstream repo | `gh api repos/ag-ui-protocol/ag-ui/security-advisories` | 6 published (see §4). Two concern exactly the class of flaw this phase must not have [V]. |
| Repository health | `gh api` | MIT, not archived, pushed 2026-12-19, ~23k stars [V]. |
| Dependency conflicts | `uv pip install --dry-run` | See §3 [V]. |

## 2. Protocol surface actually available (1.0)

Event classes exported by `ag_ui.core` [V]: `RunStarted/Finished/Error`, `StepStarted/Finished`, `TextMessageStart/Content/End/Chunk`, `ToolCallStart/Args/End/Chunk/Result`, `StateSnapshot/Delta`, `MessagesSnapshot`, `ActivitySnapshot/Delta`, `Raw`, `Custom`, the `Reasoning*` family, `Subagent*`. `THINKING_*` events left the protocol in 1.0.

Interrupts are first-class in 1.0 [V]:

- `RunFinishedEvent.outcome` is `success`, `interrupt` (carrying `Interrupt[]`) or `cancelled`.
- `Interrupt{id, reason, message, toolCallId, responseSchema, expiresAt, metadata}`.
- `RunAgentInput.resume: ResumeEntry[]` with `ResumeEntry{interruptId, status: resolved|cancelled, payload}`.
- `BaseEvent.metadata` is a spec'd optional dict (used here for a per-run sequence number; no event type or schema was invented).

`EventEncoder` produces `data: <json>\n\n` (SSE) [V]. There is no event-id or resume-token concept in the SDK; reconnection is not a protocol feature of the Python SDK (see the streaming design).

## 3. Dependency compatibility (the lab's frameworks were NOT changed)

Locked before: `langgraph 1.2.18`, `langchain-core 1.7.0`, `pydantic-ai-slim 2.74.0`, `pydantic 2.14.2`.

| Install attempt | Result [V] |
|---|---|
| `ag-ui-protocol` | adds 1 package. No framework change. |
| `pydantic-ai-slim[ag-ui]==2.74.0` | adds `ag-ui-protocol` 1.0.0 and `starlette` 1.11.1. No framework change. |
| `ag-ui-langgraph` (unconstrained) | **upgrades** `langgraph` 1.2.18→1.3.5, `langchain-core` 1.7.0→1.9.5, `langgraph-checkpoint`, `-prebuilt`, `-sdk`, `langsmith`; adds `langchain`, `meteorjson`. Rejected as written. |
| `ag-ui-langgraph` with `langgraph==1.2.18`, `langchain-core==1.7.0`, `langgraph-prebuilt==1.1.1` pinned | resolves without framework change; adds `langchain 1.4.7`, `ag-ui-a2ui-toolkit`; needs `fastapi` at import time. |

The earlier audit's "dependency conflict" is therefore not a hard conflict with current releases; it is a pull toward newer LangGraph/LangChain unless pinned.

Lab change: `pyproject.toml` now has `pydantic-ai-slim[openai,ag-ui]` and `ag-ui-protocol>=1.0,<2`; `uv.lock` gains exactly two packages (`ag-ui-protocol 1.0.0`, `starlette 1.11.1`). No other lock entry moved [V: `git diff uv.lock`]. The official LangGraph adapter was installed only in an isolated, git-excluded interpreter (`.sim/venv-agui`) for the probe below.

## 4. Findings that decide the architecture

1. **Upstream says approval is not client authorization.** The Pydantic AI AG-UI adapter documents: "Approval guards against the *model* acting without human sign-off; it is not an authorization boundary against the client" (`ui/ag_ui/_adapter.py`, `deferred_tool_results`) [V, source read].
2. **`editedArgs` reproduced.** The upstream adapter maps `payload.editedArgs` to `ToolApproved(override_args=...)` and advertises `editedArgs` in `Interrupt.responseSchema`. Reproduced offline: pause shows `amount=5`, client resumes with `editedArgs.amount=9000`, the ledger receives **9000** (`tests/phase_07/test_upstream_reproduction.py::test_upstream_adapter_alone_executes_client_edited_arguments`) [V]. With the same adapter in front of the Batch 8 gate the call is refused (`BLOCKED: args_mismatch`, ledger empty) [V]. With a gate but no approval record: `BLOCKED: no_approval` [V]. So the earlier audit's "weakness" is real and current on pydantic-ai 2.74.0.
3. **Official LangGraph adapter, probed** (`phase-07/audit/official_langgraph_probe.py`, isolated interpreter, scripted model) [V]:
   - `emit_raw_events` defaults to **True**: 12 `RAW` events on a trivial run. Must be set `False`.
   - The legacy `forwardedProps.command.resume` channel resumes an `interrupt()` with any client JSON. With a node that honors `editedArgs` (the pattern in AG-UI examples) the ledger received 9000. The adapter does no binding, record or identity check; it passes the value through (a `deprecated` log line only).
   - Client `state` keys and a forged assistant message in `messages` were **not** merged into the checkpoint in this probe (both negative). Not a proof of safety for other input shapes.
   - Advisory **GHSA-qjj5-3932-qh6q (high)**, "client can choose the resume node and write any state channel", affected `ag-ui-langgraph < 0.0.48`; 0.1.0 is past the fix [S].
   - Source read: `prepare_stream` builds the graph state from `input.state`/`input.messages` and supports regenerate from edited client messages (`agent.py` lines ~2351-2420). The server-held checkpoint is not the only source of truth.
4. **Its pause mechanism differs from Batch 8.** Official LangGraph HITL uses `interrupt()` inside a node. Batch 8 pauses with `interrupt_before=["tools"]` and authorizes at the tool boundary with `Gate`. Adopting the official adapter would change the pause semantics of the lab's graph or require a second, parallel approval mechanism.
5. **`emit_interrupt_outcome`.** Exists in the official LangGraph adapter (default False) [V]. This phase emits the 1.0 interrupt outcome directly through `ag_ui.core` types, so the flag is not needed; it would be set True if the official adapter were ever used.
6. **Other advisories** (`ag-ui-openai-agents` client-forged tool calls run when a resume entry approves them; four `ag-ui-adk` state/header issues) are not packages the lab uses. They are the same family: client-supplied state or tool calls treated as authority [S].

## 5. Reuse classification

| Component | Decision | Why |
|---|---|---|
| AG-UI protocol (spec 1.0) | **REUSE** | Standard; no custom event protocol. |
| `ag-ui-protocol` SDK: event types, `RunAgentInput`, `Interrupt`, `ResumeEntry`, `EventEncoder` | **REUSE** | MIT, one dependency, installs cleanly. Every emitted event is an official class; tests round-trip each through the official `Event` union. |
| `pydantic_ai.ui.ag_ui.AGUIAdapter` (event translation) | **ADAPT** | Used for outbound translation only, behind a server-built `RunAgentInput`, server-held message history and server-built `DeferredToolResults`. Its inbound client-approval path (`resume`, `editedArgs`) is never reached. |
| `ag-ui-langgraph` 0.1.0 (runtime path) | **REFERENCE** (REJECT as runtime) | Client state/messages feed the checkpoint, legacy client resume channel, `interrupt()` pause model differs from Batch 8, `fastapi` + `langchain` + a2ui dependencies, past advisory in the same area. Probed in isolation, not installed in the lab. |
| LangGraph → AG-UI event translation | **BUILD (minimal)**, see `phases/phase-07/decision-record.md` DR-7-1 | ~60 lines translating native `stream_mode="updates"` messages into official event classes. |
| Server glue: authentication boundary, resume validation, run records, replay, public state | **BUILD (minimal)**, DR-7-2 | No upstream component provides server-side authority over resume; this is application code by design (same position as Batch 8). |
| Approval record, claim, gate, ledger | **COMPOSE** (Batch 8, unmodified) | `lab3.approvals`, `Gate`, `lg_hook`, `pa_hook`, `decision_for`. |
| Tracing | **COMPOSE** (Phase 6) | `lab_common.obs` correlation processor and `ToolCallIdCallback`; one new span name `lab.agui_run` and two span events. |
| HTTP transport | **ADAPT** | Starlette (already a Pydantic AI extra). No FastAPI, no uvicorn added. |
| Frontend, React/Next.js, CopilotKit, dashboards | **DEFER / out of scope** | Backend only. |
| Official `ag-ui` TypeScript client | **DEFER** | Future frontend phase. |
| Memory engines | **DEFER** | Next phase, not started. |

## 6. Limits of this audit

- The official LangGraph adapter was exercised with a scripted model and one graph shape; the probe lists what was and was not observed.
- Pydantic AI's `conversation_store` / `manage_message_history='server'` option (2.74) was read, not adopted: the lab already holds history server-side per thread.
- No upstream test-suite coverage numbers were measured.
- The AnyIO advisory GHSA-g36m-r6gw-cj73 (open exception from Phase 4) applies to `anyio 4.15.1`, which Starlette also depends on. No fix was found to apply; no new path was introduced beyond Starlette's normal use of anyio. Re-check for a fixed release remains open.
