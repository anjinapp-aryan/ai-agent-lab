# Phase 6 Architecture

```
agent run() ──(unchanged)──> RunResult
     ^
     | optional wrapper: lab_common.obs.traced_run  -> root span `lab.agent_run`
     v
OpenInference instrumentors (existing)  ->  TracerProvider
   [OpenInferenceSpanProcessor (PA only)] -> [CorrelationProcessor] -> [Batch|Simple]SpanProcessor
                                                                           |
                                                              RedactingExporter(inner)
                                                                           |
          off: nothing | console: stdout | local: OTLP/HTTP to 127.0.0.1 | external: Langfuse (double opt-in)
```

## Modules

- `lab_common/tracing.py`: `setup_tracing(framework, project=None)`. Mode from `LAB_TRACE_EXPORT` (default `off`; legacy `TRACE_CONSOLE=1` selects console). The exporter is built and validated before anything is installed, so a bad address fails with nothing exporting. Local exporter: literal loopback IP over http only, `trust_env=False` (ignores proxy variables and netrc), redirects not followed, 1 s timeout, `OTEL_EXPORTER_OTLP_*` removed from the process. Resource built with `Resource({...})` (no host or env attributes merged) and `openinference.project.name` (default `ai-agent-lab`, override `LAB_TRACE_PROJECT`).
- `lab_common/redact.py`: wraps every exporter. See the security doc.
- `lab_common/obs.py`: `traced_run(run_fn, question, framework=, session_id=, experiment_id=, run_id=)`, `CorrelationProcessor`, `ToolCallIdCallback`.
- `lab_common/envfile.py`: env files cannot set `LAB_TRACE_*`, `LANGSMITH_*`, `LANGCHAIN_*`, `OTEL_*`, `OPENINFERENCE_*`, `PHOENIX_*`. All four LangSmith tracing switches are forced to `false`.
- `phase-06/phoenix_local.py` + `phoenix-constraints.txt`: starts Phoenix 22.2.0 on 127.0.0.1 through `uvx`.

## Correlation

Every span carries `session.id`, `lab.run_id`, `lab.framework` and, when given, `lab.experiment_id`. The ids live in a `ContextVar`, so concurrent runs in threads or tasks do not mix (tested with three threads per framework). Pydantic AI stamps its own random id as `session.id`; the correlation processor runs after the OpenInference processor and writes the lab id last. TOOL spans of LangGraph get `tool_call.id` from a callback; Pydantic AI spans already carry it.

## Tool-call states

| State | Where it shows |
|---|---|
| requested | `ToolCallRecord.status == "requested"`; root attr `lab.tool_calls.requested` |
| started / completed | TOOL span exists; `completed` |
| failed | TOOL span status ERROR; `failed` (includes Pydantic AI validation failures on malformed JSON) |
| invalid | LangGraph only: `RunResult.invalid_tool_calls` and event `lab.tool_call.invalid` (name, id, args length; no raw args). Never in `tool_calls`, never executed |

## What did not change

Agent signatures only gained default-off `callbacks=` (LangGraph `run`). `RunResult.invalid_tool_calls` defaults to empty. Scorer, exception handling, partial-trajectory contract and Batch 8 approval code are untouched. A run with tracing off is byte-identical in behaviour: no instrumentor, no exporter module imported, provider stays the OTel proxy.

## Known limits

- Tracing setup is process-global: one `setup_tracing` per process.
- Pydantic AI top-level span stays OK on timeout or cancel; LangGraph loses in-flight spans on cancel (Phase 6 analysis, scripted). `traced_run` marks the root span from `RunResult.error`, which covers both.
- Unknown tool names produce no TOOL span in either framework.
- `llm.provider` reads `openai` for any OpenAI-compatible endpoint.
