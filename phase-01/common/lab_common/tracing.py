"""Tracing via OpenTelemetry + OpenInference. No custom tracer. Export is OFF unless explicitly selected.

LAB_TRACE_EXPORT (real process environment only; env files cannot set it, see envfile.py):
  off       (default) no exporter; setup_tracing installs nothing exporting.
  console   print redacted spans to stdout (legacy TRACE_CONSOLE=1 also selects this).
  local     OTLP/HTTP to a loopback collector, e.g. Phoenix: LAB_TRACE_LOCAL_URL (default http://127.0.0.1:6006).
            Only a literal loopback IP over http is accepted; anything else raises.
  external  Langfuse Cloud. Needs LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LAB_TRACE_ALLOW_EXTERNAL=1 and https.
Having Langfuse keys never selects external. Every exporter is wrapped by redact.RedactingExporter.
"""
import base64
import ipaddress
import os
from urllib.parse import urlsplit

from .envfile import load_env
from .redact import RedactingExporter

MODES = ("off", "console", "local", "external")
DEFAULT_LOCAL_URL = "http://127.0.0.1:6006"
EXPORT_TIMEOUT_S = 1  # bounds the exit delay when the collector is down


def trace_mode() -> str:
    mode = os.environ.get("LAB_TRACE_EXPORT", "").strip().lower()
    if not mode and os.environ.get("TRACE_CONSOLE") == "1":
        mode = "console"
    mode = mode or "off"
    if mode not in MODES:
        raise ValueError(f"LAB_TRACE_EXPORT={mode!r} invalid; use one of {MODES}")
    return mode


def loopback_traces_url(raw: str) -> str:
    """Validate a collector address and rebuild it canonically. Raises ValueError for anything but http://<loopback IP>[:port]."""
    u = urlsplit(raw.strip())
    if u.scheme != "http":
        raise ValueError("LAB_TRACE_LOCAL_URL must be http:// (loopback only)")
    if u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
        raise ValueError("LAB_TRACE_LOCAL_URL must be a bare http://host:port")
    try:
        host = u.hostname or ""
        ip = ipaddress.ip_address(host)
        port = u.port or 80
    except ValueError:
        raise ValueError("LAB_TRACE_LOCAL_URL host must be a literal loopback IP (127.0.0.0/8 or ::1)") from None
    if not ip.is_loopback or getattr(ip, "ipv4_mapped", None):
        raise ValueError("LAB_TRACE_LOCAL_URL host must be a literal loopback IP (127.0.0.0/8 or ::1)")
    return f"http://[{ip}]:{port}/v1/traces" if ip.version == 6 else f"http://{ip}:{port}/v1/traces"


def _plain_session():
    """requests session that ignores proxy env, netrc and redirects, so a loopback export cannot be diverted."""
    import requests

    class _NoRedirect(requests.Session):
        def get_redirect_target(self, resp):
            return None

    s = _NoRedirect()
    s.trust_env = False
    return s


def _clear_otel_env() -> None:
    for k in [k for k in os.environ if k.startswith("OTEL_EXPORTER_OTLP_")]:
        os.environ.pop(k, None)


def _exporter(mode: str):
    if mode == "console":
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter
        return ConsoleSpanExporter()
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    _clear_otel_env()  # OTEL_EXPORTER_OTLP_HEADERS / ENDPOINT must not leak into lab requests
    if mode == "local":
        url = loopback_traces_url(os.environ.get("LAB_TRACE_LOCAL_URL", DEFAULT_LOCAL_URL))
        return OTLPSpanExporter(endpoint=url, headers={"x-lab-local": "1"}, timeout=EXPORT_TIMEOUT_S, session=_plain_session())
    pub, sec = os.environ.get("LANGFUSE_PUBLIC_KEY"), os.environ.get("LANGFUSE_SECRET_KEY")
    if os.environ.get("LAB_TRACE_ALLOW_EXTERNAL") != "1":
        raise RuntimeError("LAB_TRACE_EXPORT=external also needs LAB_TRACE_ALLOW_EXTERNAL=1 (keys alone never imply permission)")
    if not (pub and sec):
        raise RuntimeError("LAB_TRACE_EXPORT=external needs LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY")
    host = os.environ.get("LANGFUSE_OTEL_HOST", "https://cloud.langfuse.com").rstrip("/")
    if not host.startswith("https://"):
        raise RuntimeError("external export requires an https:// LANGFUSE_OTEL_HOST")
    auth = base64.b64encode(f"{pub}:{sec}".encode()).decode()
    return OTLPSpanExporter(endpoint=f"{host}/api/public/otel/v1/traces", timeout=EXPORT_TIMEOUT_S, session=_plain_session(),
                            headers={"Authorization": f"Basic {auth}", "x-langfuse-ingestion-version": "4"})


def setup_tracing(framework: str, project: str | None = None) -> str:
    """framework: 'langgraph' | 'pydantic-ai'. Returns the mode: 'off' | 'console' | 'local' | 'external'."""
    env = load_env()
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

    mode = trace_mode()
    exporter = _exporter(mode) if mode != "off" else None  # validate before anything is installed
    provider = TracerProvider(resource=Resource({  # Resource(), not Resource.create(): no OTEL_RESOURCE_ATTRIBUTES / host info merged in
        "service.name": f"ai-agent-lab-{framework}", "deployment.environment.name": env,
        "openinference.project.name": project or os.environ.get("LAB_TRACE_PROJECT", "ai-agent-lab")}))

    if framework != "langgraph":  # OpenInference attributes must be added before any exporter sees the span
        from openinference.instrumentation.pydantic_ai import OpenInferenceSpanProcessor
        provider.add_span_processor(OpenInferenceSpanProcessor())
    from .obs import CorrelationProcessor
    provider.add_span_processor(CorrelationProcessor())
    if exporter is not None:
        wrapped = RedactingExporter(exporter)
        provider.add_span_processor(SimpleSpanProcessor(wrapped) if mode == "console" else BatchSpanProcessor(wrapped))
    trace.set_tracer_provider(provider)

    if framework == "langgraph":
        from openinference.instrumentation.langchain import LangChainInstrumentor
        LangChainInstrumentor().instrument(tracer_provider=provider)
    else:
        from pydantic_ai import Agent
        Agent.instrument_all()
    return mode
