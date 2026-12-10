"""Run correlation for traces. Opt-in: nothing here runs unless a caller uses `traced_run` or setup_tracing installs the processor.

- `traced_run(...)` wraps one agent `run()` in a `lab.agent_run` CHAIN root span and sets session / run / framework / experiment ids.
- `CorrelationProcessor` copies those ids onto every child span (both frameworks, one mechanism). ContextVar based: concurrent runs
  in threads or asyncio tasks each see their own ids.
- Observability never changes the run: `run()` already folds framework exceptions into `RunResult.error`; anything else
  (KeyboardInterrupt, CancelledError) is recorded on the span and re-raised unchanged.
"""
import contextvars
import uuid

from opentelemetry import trace
from opentelemetry.sdk.trace import SpanProcessor
from opentelemetry.trace import Status, StatusCode

_LAB: contextvars.ContextVar[dict | None] = contextvars.ContextVar("lab_trace_ids", default=None)
_ID_KEYS = {"session_id": "session.id", "run_id": "lab.run_id", "framework": "lab.framework", "experiment_id": "lab.experiment_id"}


class CorrelationProcessor(SpanProcessor):
    """Registered AFTER OpenInferenceSpanProcessor. Pydantic AI stamps its own random conversation id as `session.id` when
    that processor runs on_end; the lab id must win, so it is written again here (same technique the OpenInference processor uses)."""

    def __init__(self):
        self._ids = {}

    def on_start(self, span, parent_context=None):
        ids = _LAB.get()
        if ids:
            self._ids[span.context.span_id] = ids["session.id"]
            for k, v in ids.items():
                span.set_attribute(k, v)

    def on_end(self, span):
        sid = self._ids.pop(span.context.span_id, None)
        if sid is not None and span.attributes.get("session.id") != sid:
            span._attributes = {**span.attributes, "session.id": sid}  # BoundedAttributes is read-only; replace, like OpenInference does


class ToolCallIdCallback:
    """LangChain callback: puts the model's tool_call id on the TOOL span (OpenInference's LangChain spans lack it).

    The OpenInference tracer is registered after callbacks passed in `config`, so its span does not exist yet at on_tool_start.
    The id is remembered there and attached at on_tool_end / on_tool_error, which run before the tracer ends the span.
    """

    def __new__(cls):
        from langchain_core.callbacks import BaseCallbackHandler

        class _H(BaseCallbackHandler):
            def __init__(self):
                self._ids = {}

            def on_tool_start(self, serialized, input_str, *, run_id, tool_call_id=None, **kwargs):
                if tool_call_id:
                    self._ids[run_id] = str(tool_call_id)

            def _attach(self, run_id):
                tcid = self._ids.pop(run_id, None)
                if tcid:
                    from openinference.instrumentation.langchain import LangChainInstrumentor
                    span = LangChainInstrumentor().get_span(run_id)
                    if span is not None:
                        span.set_attribute("tool_call.id", tcid)

            def on_tool_end(self, output, *, run_id, **kwargs):
                self._attach(run_id)

            def on_tool_error(self, error, *, run_id, **kwargs):
                self._attach(run_id)
        return _H()


def traced_run(run_fn, question: str, *, framework: str, session_id: str | None = None, experiment_id: str | None = None,
               run_id: str | None = None, **kwargs):
    """Call `run_fn(question, **kwargs)` (lg_agent.run / pa_agent.run) under a root span. Returns its RunResult unchanged."""
    run_id = run_id or uuid.uuid4().hex
    ids = {"session.id": session_id or run_id, "lab.run_id": run_id, "lab.framework": framework}
    if experiment_id:
        ids["lab.experiment_id"] = experiment_id
    if framework == "langgraph" and "callbacks" not in kwargs:
        kwargs["callbacks"] = [ToolCallIdCallback()]
    token = _LAB.set(ids)
    try:
        from openinference.instrumentation import using_attributes
        ctx = using_attributes(session_id=ids["session.id"])
    except Exception:  # openinference helper missing: correlation still works through the processor
        import contextlib
        ctx = contextlib.nullcontext()
    try:
        with ctx, trace.get_tracer("lab_common.obs").start_as_current_span("lab.agent_run", attributes={
                "openinference.span.kind": "CHAIN", **ids}) as span:
            try:
                result = run_fn(question, **kwargs)
            except BaseException as e:  # not folded by run(): record, then let it propagate unchanged
                span.set_status(Status(StatusCode.ERROR, type(e).__name__))
                span.set_attribute("lab.outcome", "raised")
                raise
            _annotate(span, result)
            return result
    finally:
        _LAB.reset(token)


def _annotate(span, result) -> None:
    counts = {"completed": 0, "failed": 0, "requested": 0}
    for t in result.tool_calls:
        counts[getattr(t, "status", "requested")] = counts.get(getattr(t, "status", "requested"), 0) + 1
    for k, v in counts.items():
        span.set_attribute(f"lab.tool_calls.{k}", v)
    invalid = getattr(result, "invalid_tool_calls", None) or []
    span.set_attribute("lab.tool_calls.invalid", len(invalid))
    for i in invalid:  # names and ids only; raw arguments are never attached
        span.add_event("lab.tool_call.invalid", {"tool": str(i.get("name")), "tool_call_id": str(i.get("id")),
                                                 "args_len": int(i.get("args_len") or 0)})
    if result.error:
        span.set_status(Status(StatusCode.ERROR, result.error[:200]))
        span.set_attribute("lab.outcome", "error")
    elif invalid:
        span.set_attribute("lab.outcome", "invalid_tool_call")
    else:
        span.set_attribute("lab.outcome", "ok")
    span.set_attribute("lab.llm_calls", result.llm_calls)
