"""Span redaction and bounding, applied to EVERY exporter (console, local, external). BUILD, see phases/phase-06/decision-record.md.

`ReadableSpan` is immutable, so the wrapper rebuilds each span with cleaned attributes/events before it reaches the exporter.
Fails closed: if cleaning a span raises, that span is dropped, never exported raw.
"""
import os
import re
from typing import Sequence

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

MAX_CHARS_DEFAULT = 2000
REDACTED = "[REDACTED]"
_SECRET_NAME = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|AUTH)", re.I)
_PATTERNS = [
    re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\b(sk|pk|gsk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)\b(api[_-]?key|secret|token|password|authorization)(\s*[=:]\s*)[^\s,;\"']{4,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}"),
]
_USER_PATH = re.compile(r"(?i)([A-Z]:\\Users\\|/home/|/Users/)[^\\/\s\"']+")
# Dropped entirely when content capture is off. Names only; diagnostics (status, kinds, ids, counts, timing) stay.
CONTENT_PREFIXES = ("input.", "output.", "llm.input_messages", "llm.output_messages", "llm.prompts", "llm.tools",
                    "llm.invocation_parameters", "tool.parameters", "tool_call.function.arguments", "retrieval.", "embedding.",
                    "gen_ai.", "pydantic_ai.all_messages", "all_messages_events", "final_result", "tool_arguments", "tool_response")


def capture_content() -> bool:
    return os.environ.get("LAB_TRACE_CAPTURE_CONTENT", "1") != "0"


def max_chars() -> int:
    try:
        return max(16, int(os.environ.get("LAB_TRACE_MAX_CHARS", MAX_CHARS_DEFAULT)))
    except ValueError:
        return MAX_CHARS_DEFAULT


def _env_secrets() -> list[str]:
    return [v for k, v in os.environ.items() if v and len(v) >= 8 and _SECRET_NAME.search(k)]


def _replace(m: re.Match) -> str:
    """Keep the label (e.g. `Bearer`, `api_key=`) when the pattern has one; replace only the secret part."""
    if not m.lastindex:
        return REDACTED
    return m.group(1) + (m.group(2) if m.lastindex >= 2 else " ") + REDACTED


def clean_text(text: str, limit: int | None = None, secrets: Sequence[str] | None = None) -> str:
    limit = limit or max_chars()
    for s in (_env_secrets() if secrets is None else secrets):
        text = text.replace(s, REDACTED)
    for p in _PATTERNS:
        text = p.sub(_replace, text)
    text = _USER_PATH.sub(lambda m: m.group(1) + "<user>", text)
    if len(text) > limit:
        text = text[:limit] + f"...[truncated {len(text) - limit} chars]"
    return text


def _clean_value(v, limit, secrets):
    if isinstance(v, str):
        return clean_text(v, limit, secrets)
    if isinstance(v, (list, tuple)):
        return type(v)(_clean_value(x, limit, secrets) for x in v) if all(isinstance(x, str) for x in v) else v
    return v


def clean_attributes(attrs, content: bool, limit: int, secrets) -> dict:
    out = {}
    for k, v in (attrs or {}).items():
        if k == "exception.stacktrace":  # frames carry local paths and source; the message is kept
            continue
        if not content and k.startswith(CONTENT_PREFIXES):
            continue
        if _SECRET_NAME.search(k) and isinstance(v, str):
            out[k] = REDACTED
            continue
        out[k] = _clean_value(v, limit, secrets)
    return out


def clean_span(span: ReadableSpan) -> ReadableSpan:
    content, limit, secrets = capture_content(), max_chars(), _env_secrets()
    events = []
    for e in span.events:
        ne = type(e)(e.name, clean_attributes(e.attributes, content, limit, secrets), e.timestamp)
        events.append(ne)
    status = span.status
    if status.description:
        from opentelemetry.trace import Status
        status = Status(status.status_code, clean_text(status.description, limit, secrets))
    return ReadableSpan(
        name=span.name, context=span.context, parent=span.parent, resource=span.resource,
        attributes=clean_attributes(span.attributes, content, limit, secrets), events=events, links=span.links,
        kind=span.kind, status=status, start_time=span.start_time, end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope)


class RedactingExporter(SpanExporter):
    """Wraps any exporter. Export failure never raises into the agent."""

    def __init__(self, inner: SpanExporter):
        self.inner = inner

    def export(self, spans):
        clean = []
        for s in spans:
            try:
                clean.append(clean_span(s))
            except Exception:  # fail closed: drop the span rather than export it unredacted
                continue
        if not clean:
            return SpanExportResult.SUCCESS
        try:
            return self.inner.export(clean)
        except Exception:
            return SpanExportResult.FAILURE

    def shutdown(self):
        try:
            self.inner.shutdown()
        except Exception:
            pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        try:
            return self.inner.force_flush(timeout_millis)
        except Exception:
            return False
