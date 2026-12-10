# Decision Records (Phase 6)

## DR-6.1 — Phoenix viewer (REUSE, optional, isolated)
Arize Phoenix 22.2.0 is reused unmodified as a local trace viewer fed by the existing OpenInference/OTLP instrumentation. It runs from `uvx` with a constraints file (`phase-06/phoenix-constraints.txt`) and is never added to `pyproject.toml` or `uv.lock`: adding it moves three existing pins (`openinference-instrumentation`, `openinference-semantic-conventions`, `tenacity`) and adds 96 packages. License is Elastic License 2.0: local single-user use only, never hosted for others. Evidence: `docs/phase-06/phase6-phoenix-integration-analysis.md`. No `arize-phoenix-otel` / `-client`: the lab's OTLP/HTTP exporter and `urllib` suffice.

## DR-6.2 — Span redaction and export policy (BUILD, small)
Capability: guarantee that no exporter (console, local, external) emits secrets or unbounded prompt/tool content, and that export is opt-in.
Candidates checked: OpenInference `TraceConfig` / `OPENINFERENCE_HIDE_*` (ignored by the Pydantic AI processor, partial for LangChain; cannot redact secret patterns or bound length); OpenTelemetry SDK (has no span-redaction processor; `ReadableSpan` is immutable at export time); Langfuse masking (only for the Langfuse SDK, not for plain OTLP); Phoenix server-side (too late: data has already left the process).
Built: `lab_common/redact.py` (~130 lines): `RedactingExporter` wraps any `SpanExporter`, rebuilds each span with cleaned attributes and events (pattern and env-secret redaction, length bound, stack traces dropped, optional content drop), fails closed. `tracing.py` policy (~100 lines) selects the exporter from `LAB_TRACE_EXPORT` and validates the loopback address. `obs.py` (~100 lines): the root span helper and correlation processor.
Excluded: no storage, no viewer, no sampler, no custom exporter protocol. Everything uses OTel SDK classes.
Not built: LangSmith support (forced off).

## DR-6.3 — Malformed tool calls: record, do not execute, do not convert
LangGraph `invalid_tool_calls` are stored as `RunResult.invalid_tool_calls` (name, id, error, argument length; raw arguments dropped). `tool_calls` and the scorer are unchanged, so these calls are neither completed nor failed tool calls. Run `error` semantics are unchanged: a turn holding only invalid calls still ends as before, now visibly marked on the root span (`lab.outcome=invalid_tool_call`).
