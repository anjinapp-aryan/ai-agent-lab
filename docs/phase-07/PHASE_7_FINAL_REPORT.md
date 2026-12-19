# Phase 7 — Final report: AG-UI backend integration and secure human-in-the-loop

**Verdict: PASS WITH LIMITATIONS.** All 24 mandatory approval attacks held on both frameworks and the full offline suite passes (918 passed, 20 skipped, 0 failed, three runs). The limitations are scope and honesty items below, not hidden failures: no frontend, in-memory thread state, a LangGraph translator built instead of adopting the official adapter, and no live model.

## 1. Executive summary

Implemented (backend only):
- An AG-UI service (`phase-07/common/lab7/`) that speaks official AG-UI 1.0 events (`ag-ui-protocol` 1.0.0 classes and `EventEncoder`) over HTTP+SSE for **both** LangGraph and Pydantic AI, with start, tool calls, tool results, state snapshot/delta, errors, completion, interrupt outcome, resume, replay, cancel and public state.
- Secure HITL: AG-UI carries the approval request and the decision; the unmodified Batch 8 approval store and tool-boundary gate authorize. A resume payload is exactly `{approved, reason?}`; `editedArgs` and every other key are rejected; arguments come only from the server-held call.
- Phase 6 correlation: one `lab.agui_run` span per run, ids on every span, tool-call-id correlation, approval span events without arguments.

Reused: AG-UI protocol and SDK, Pydantic AI's first-party `AGUIAdapter` (translation only), Starlette, Batch 8 approvals/gate/ledger, Phase 1 agents/`RunResult`/`_fill`, Phase 6 tracing and redaction.

Built (decision records DR-7-1..6): a ~60-line LangGraph→AG-UI translator and ~600 lines of server glue.

Not implemented: frontend, token-level LangGraph text, shared bidirectional state, durable thread state, per-approver policy, wall-clock timeouts, `RAW`/`CUSTOM`/reasoning/step/activity events (nothing in the lab produces them).

**Agent use.** The brief authorized agents and subagents. None were spawned: the six research workstreams were tightly coupled to the integration decisions, were small enough to execute directly, and a cold agent would have re-derived the repository context. The reports each agent was meant to deliver exist as the documents listed in §8. This is a deviation from the suggested process and it is stated here rather than implied.

## 2. Reuse audit (full: `PHASE_7_AGUI_REUSE_AUDIT.md`)

| Package | Version | License | Decision |
|---|---|---|---|
| `ag-ui-protocol` | 1.0.0 (2026-09-17) | MIT | REUSE; added to lab |
| `pydantic-ai-slim[ag-ui]` | 2.74.0 (unchanged) | MIT | ADAPT (event translation only) |
| `starlette` | 1.11.1 | BSD-3 | ADAPT; added (extra of the Pydantic AI extra) |
| `ag-ui-langgraph` | 0.1.0 (2026-11-27) | MIT | REFERENCE / REJECT as runtime; probed in an isolated venv |
| `ag-ui-a2ui-toolkit`, `langchain`, `fastapi` | — | — | not added to the lab (only needed by the rejected adapter) |

Compatibility: lock diff is exactly +2 packages; LangGraph 1.2.18, langchain-core 1.7.0, Pydantic AI 2.74.0 and pydantic 2.14.2 unchanged. The earlier "conflict" with `ag-ui-langgraph` is a pull toward langgraph 1.3.5 and langchain-core 1.9.5 unless pinned. OSV: no advisories for `ag-ui-protocol 1.0.0`, `ag-ui-langgraph 0.1.0`, `starlette 1.11.1`. The upstream repository has six published advisories (Python packages `ag-ui-langgraph` <0.0.48, `ag-ui-openai-agents`, `ag-ui-adk`); the two relevant ones are the same class as this phase's concern (client-controlled resume/state).

## 3. Architecture (full: `PHASE_7_ARCHITECTURE.md`)

Transport (Starlette) → `AguiService` (authority) → framework runtime → Batch 8 gate/store → business ledger; tracing via Phase 6. LangGraph: the lab graph unchanged, native `updates` stream translated to events, `interrupt_before=["tools"]` pause only for non-SAFE tools. Pydantic AI: the official adapter fed a server-built `RunAgentInput`, server-held history and record-derived `DeferredToolResults`; the service owns the lifecycle and the interrupt (id = approval id, no `editedArgs`). Differences between frameworks are listed in both adapter documents and are visible at the protocol (empty-reply and tool-exception handling, token vs message text granularity, an empty text-message pair before Pydantic AI tool calls).

## 4. Security (full: `PHASE_7_HITL_SECURITY_ANALYSIS.md`)

- **Reproduced upstream weakness:** the Pydantic AI adapter alone executes client `editedArgs` (ledger 9000 after a pause showing 5); behind the Batch 8 gate the same call is refused (`args_mismatch`), and without an approval record it is refused (`no_approval`).
- **24/24 attacks held** on both frameworks (modified amount/tool/call id/run id/session id/arguments, replay, invented id, forged identity, expiry, revocation, concurrent duplicates, racing approvers, cross-session, cross-run, after cancel, after failure, forged state snapshot and delta, `editedArgs`, unapproved tool, already-consumed). Each verified on the business ledger, and each rejection leaves the legitimate approval usable.
- Mutation check: 7/7 weakened-boundary mutations of the service were caught.
- Replay, identity, binding, state tampering: single-use record; identity only from the authenticator; record+binding verified; tampered framework state held by the cross-check and the gate.
- Disconnect/reconnect/cancel: server-owned run, read-only replay, no duplicate effect; cancel is not an undo (the in-flight refund committed in the observed run).
- Sensitive output: no system prompt, no `RAW`/`CUSTOM`, no checkpoint/key/worker strings, secrets scrubbed, optional `redacted` policy, sanitized errors (no exception text/class/stack).

## 5. Test results (full: `PHASE_7_TEST_REPORT.md`)

Baseline 778 passed / 20 skipped; Phase 7 adds 140; full offline runs: 916/20, 916/20, then 918/20 after review edits; 0 failures. Batch 8 durable approval (55) and legacy interrupt/resume, Batch 9, Phase 4/5/6 suites unchanged and passing. Live tests not run. No `--run-live`; no API quota; no external telemetry.

## 6. Git

- Branch `phase-01`, HEAD `89d324d` (unchanged: nothing was committed).
- Modified (tracked): `CLAUDE.md` (it already carried an uncommitted user modification before this phase; two Phase 7 additions were appended and one command line extended, existing edits preserved), `README.md` (+1 line), `ROADMAP.md` (+2 lines), `pyproject.toml` (2 dependency lines, 2 pythonpath entries), `uv.lock` (+2 packages).
- New: `docs/phase-07/` (9 documents including this one), `phases/phase-07/` (decision record, experiments), `phase-07/common/lab7/` (6 files), `phase-07/demo_agui.py`, `phase-07/audit/official_langgraph_probe.py`, `tests/phase_07/` (7 files).
- No Phase 1-6 or Batch 8 source file was modified (`git status` shows no change under `phase-01..03`, `phase-06`, `tests/phase_01..06`). Batch 8 is imported, not edited.
- `.sim/venv-agui` (git-excluded) holds the isolated official-adapter probe environment.
- **No commit, push, deploy, rebase, reset or amend occurred.**

## 7. Limitations

1. **Unsupported / not built:** `RAW`, `CUSTOM`, `MESSAGES_SNAPSHOT`, activity, reasoning, step and subagent events; client-to-server shared state; token-level LangGraph text.
2. **Framework differences** visible to a client (see adapter docs). Not normalized on purpose.
3. **Streaming:** in-memory events and threads (server restart loses resumability; approval records survive); no `Last-Event-ID`; at-least-once delivery with client dedupe on `seq`; no exactly-once claim; failed/cancelled threads are terminal, so a new thread id is needed; no eviction.
4. **Approval:** any authorized approver may approve any thread; no self-approval rule, no four-eyes; partial multi-entry decisions can leave a recorded decision on a thread that stays awaiting; a client UI can still misdisplay arguments; no signed approval receipt.
5. **Security of the reference transport:** static bearer tokens, no TLS, rate limiting or CSRF analysis; not a hardened service.
6. **Evidence limits:** scripted models only; the official LangGraph adapter was probed on one graph shape (the two state-injection probes were negative, which is not proof of safety); upstream test coverage not measured.
7. **Dependencies:** the open AnyIO advisory (GHSA-g36m-r6gw-cj73, Phase 4 exception) still applies to `anyio 4.15.1`, which Starlette also uses; re-check for a fixed release remains. `ag-ui-langgraph` is excluded from the lab environment; revisit if upstream binds resume to a server-side record.
8. **Deviation:** no agents/subagents were used (see §1).

## 8. Deliverables

`docs/phase-07/`: `PHASE_7_AGUI_REUSE_AUDIT.md`, `PHASE_7_ARCHITECTURE.md`, `PHASE_7_LANGGRAPH_ADAPTER.md`, `PHASE_7_PYDANTIC_AI_ADAPTER.md`, `PHASE_7_HITL_SECURITY_ANALYSIS.md`, `PHASE_7_STREAMING_AND_STATE_DESIGN.md`, `PHASE_7_TEST_STRATEGY.md`, `PHASE_7_TEST_REPORT.md`, `PHASE_7_FINAL_REPORT.md`. Also `phases/phase-07/decision-record.md`, `phases/phase-07/experiments.md`; `CLAUDE.md`, `README.md`, `ROADMAP.md` updated.

## 9. Acceptance checklist

| Criterion | Status |
|---|---|
| Reuse audit, upstream verified, licenses, dependency compatibility | done |
| LangGraph and Pydantic AI adapters work, valid AG-UI events, lifecycle, state, isolation, tool-call lifecycle, errors | done (tests) |
| Secure HITL through Batch 8; modified args, replay, invented approval, forged identity, concurrent duplicates, client state | done, 24/24 |
| Disconnect/reconnect no duplicate effects; cancellation documented and tested | done |
| Raw system prompt not exposed; Phase 6 correlation; no external telemetry | done |
| Phase 7 security tests and regression tests pass; full offline suite | done (918/20/0, three runs, last after final edits) |
| Documentation complete | done |
| No unauthorized changes; no commit/push/deploy | done |
| Agents/subagents used | **not done** (disclosed) |

After Phase 7 the work stops here. Agent Memory (Hindsight vs Mem0) was not started.
