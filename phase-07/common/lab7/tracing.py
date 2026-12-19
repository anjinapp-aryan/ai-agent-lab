"""Phase 6 correlation for AG-UI runs. Reuses lab_common.obs (CorrelationProcessor reads its ContextVar); no new telemetry system.

AG-UI thread_id -> `session.id`, AG-UI run_id -> `lab.run_id`, framework -> `lab.framework`; the OpenInference / LangChain spans the
framework emits become children of one `lab.agui_run` span. Span events carry approval REFERENCES and the argument DIGEST only:
never arguments, never secrets. With tracing off (the default) this is a no-op span from the OpenTelemetry API.
"""
from lab_common import obs
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode


class AguiSpan:
    def __init__(self, thread_id, run_id, framework):
        self.ids = {"session.id": thread_id, "lab.run_id": run_id, "lab.framework": framework}
        self._tok = self._cm = self.span = None

    def __enter__(self):
        self._tok = obs._LAB.set(self.ids)
        self._cm = trace.get_tracer("lab7.agui").start_as_current_span("lab.agui_run", attributes={"openinference.span.kind": "CHAIN", **self.ids})
        self.span = self._cm.__enter__()
        return self

    def event(self, name, **attrs):
        self.span.add_event(name, {k: str(v) for k, v in attrs.items()})

    def outcome(self, outcome, error_type=None):
        self.span.set_attribute("lab.outcome", outcome)
        if outcome in ("error", "cancelled"):
            self.span.set_status(Status(StatusCode.ERROR, error_type or outcome))

    def __exit__(self, *exc):
        try:
            return self._cm.__exit__(*exc)
        finally:
            obs._LAB.reset(self._tok)
