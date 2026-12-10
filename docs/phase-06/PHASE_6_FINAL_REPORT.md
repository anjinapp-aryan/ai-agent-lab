# Phase 6 Final Report: Observability, Phoenix Integration and Telemetry Security

Date: 2026-12-09. Branch `phase-01`, HEAD `05fbb18` (uncommitted working tree).

## Verdict: PASS WITH LIMITATIONS

Phoenix works as an optional, loopback-only viewer for both frameworks through the existing OpenInference/OTLP instrumentation, verified by real ingestion and read-back. Telemetry is off by default, external export needs two explicit switches, env files cannot change the policy, and every exporter redacts and bounds content. Limitations are listed below; none blocks local use.

## Architecture summary

Unchanged agents and instrumentors. `setup_tracing` chooses `off | console | local | external` from `LAB_TRACE_EXPORT` in the real environment, validates the destination before installing anything, and wraps the exporter in `RedactingExporter`. `obs.traced_run` adds an opt-in root span and a `ContextVar`-based correlation processor stamps session, run, framework and experiment ids on every span. Phoenix 22.2.0 runs from `uvx` with pinned constraints, outside `uv.lock`. Details: `PHASE_6_ARCHITECTURE.md`; reuse classification: `PHASE_6_REUSE_AUDIT.md`; security: `PHASE_6_TELEMETRY_SECURITY.md`; tests: `PHASE_6_TEST_REPORT.md`; decisions: `phases/phase-06/decision-record.md` (DR-6.1 REUSE Phoenix, DR-6.2 BUILD redaction/policy, DR-6.3 malformed tool calls).

## Changed files

Modified: `phase-01/common/lab_common/tracing.py`, `envfile.py`, `dataset.py` (`invalid_tool_calls`, default empty); `phase-01/langgraph-agent/lg_agent.py` (record invalid calls; default-off `callbacks=`); `phase-01/trace_demo.py` (never loads env files, never exports); `tests/live_gate.py`; `tests/security/test_dependency_security.py` (child env); `.claude/skills/run-ai-agent-lab/driver.py`; `.env.local.example`, `.env.dev.example`, `.env.prod.example`; `CLAUDE.md`, `README.md`, `ROADMAP.md`; `phases/phase-01/decision-record.md` (D2 amendment); `docs/phase-06/phase6-observability-test-plan.md` (baseline line).

New: `phase-01/common/lab_common/redact.py`, `obs.py`; `phase-06/phoenix_local.py`, `phoenix-constraints.txt`, `.gitignore`; `tests/phase_06/` (`child_run.py`, `phase6_collector.py`, three test files); `phases/phase-06/decision-record.md`; the five `docs/phase-06/PHASE_6_*.md` files and four analysis files.

Not changed: `pyproject.toml`, `uv.lock`, framework versions, Batch 8 approval code, AgentDojo, `pa_agent.py`.

## Test results [V]

Baseline 717 passed, 17 skipped. After Phase 6, twice: **778 passed, 20 skipped** (730.57 s, 702.42 s). Real Phoenix: 3 passed (optional test, run once).

## Unresolved risks and limits

- `anyio` 4.15.1 GHSA-g36m-r6gw-cj73 (Phase 4): still open, tracked exception.
- Phoenix accepts a forged `Host` header: DNS-rebinding reads of a running loopback Phoenix are possible. Do not browse untrusted sites while it runs. Auth is off on loopback.
- Phoenix is ELv2: local use only, never hosted for others. `-otel`/`-client` licence files disagree with their notices (not used).
- Redaction is pattern based; unusual secret formats not present in the environment can pass. `LAB_TRACE_CAPTURE_CONTENT=0` removes content entirely.
- LangGraph: a turn with only invalid tool calls still ends with `error=None` (semantics deliberately unchanged); it is now recorded and visible on the root span.
- Pydantic AI top span stays OK on timeout or cancel; LangGraph loses in-flight spans on cancel. The root span from `traced_run` reflects `RunResult.error`.
- The correlation processor keeps one small entry per span until it ends; spans that never end (hard cancel) leave that entry behind for the process lifetime.
- External Langfuse export and live models were not exercised. Phoenix egress checked for HTTP only.
- Tracing setup is process-global (one per process).

## Confirmations

No live model calls. No external telemetry export (only 127.0.0.1 collectors and a local Phoenix). No paid services. No commit, no push, no deployment. No AG-UI, memory, Hindsight, Mem0 or Agent Beacon work started. Package downloads were limited to the Phoenix tool environment through `uvx` and registry metadata reads during the audit.
