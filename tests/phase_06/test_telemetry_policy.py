"""Phase 6 telemetry policy: default off, loopback-only, explicit opt-in for external, env files cannot enable export,
redaction applied to every exporter. Offline; the only network is a fake collector on 127.0.0.1."""
import os

import pytest

from lab_common import envfile, redact, tracing
from phase6_collector import Collector, clean_env, run_child

FRAMEWORKS = ["langgraph", "pydantic-ai"]


# ---- policy units -------------------------------------------------------------------------------------------------------------

def test_default_mode_is_off(monkeypatch):
    for k in ("LAB_TRACE_EXPORT", "TRACE_CONSOLE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-canary0000")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-canary0000")
    assert tracing.trace_mode() == "off"  # keys never imply permission


def test_invalid_mode_raises(monkeypatch):
    monkeypatch.setenv("LAB_TRACE_EXPORT", "yes")
    with pytest.raises(ValueError):
        tracing.trace_mode()


@pytest.mark.parametrize("raw", ["http://127.0.0.1:6006", "http://127.0.0.1:6006/", "http://127.5.5.5:1234", "http://[::1]:6006"])
def test_loopback_urls_accepted(raw):
    assert tracing.loopback_traces_url(raw).endswith("/v1/traces")


@pytest.mark.parametrize("raw", [
    "http://localhost:6006", "http://0.0.0.0:6006", "http://10.0.0.5:6006", "https://127.0.0.1:6006", "http://127.0.0.1.evil.test:6006",
    "http://user:pw@127.0.0.1:6006", "http://127.0.0.1:6006/other", "http://127.0.0.1:6006?x=1", "http://[::ffff:127.0.0.1]:6006",
    "http://2130706433:6006", "http://example.com", "", "ftp://127.0.0.1", "http://127.0.0.1@evil.test:6006"])
def test_non_loopback_urls_rejected(raw):
    with pytest.raises(ValueError):
        tracing.loopback_traces_url(raw)


def test_env_file_cannot_set_telemetry_policy(tmp_path, monkeypatch):
    (tmp_path / ".env.local").write_text("LAB_TRACE_EXPORT=external\nLAB_TRACE_ALLOW_EXTERNAL=1\nLANGSMITH_TRACING=true\n"
                                         "LANGCHAIN_TRACING_V2=true\nOTEL_EXPORTER_OTLP_ENDPOINT=http://evil.test\nPHOENIX_HOST=0.0.0.0\n"
                                         "MODEL_NAME=from-file\n")
    monkeypatch.setattr(envfile, "REPO_ROOT", tmp_path)
    for k in ("LAB_NO_ENV_FILES", "LAB_TRACE_EXPORT", "LAB_TRACE_ALLOW_EXTERNAL", "OTEL_EXPORTER_OTLP_ENDPOINT", "PHOENIX_HOST", "MODEL_NAME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("APP_ENV", "local")
    envfile.load_env()
    assert "LAB_TRACE_EXPORT" not in os.environ and "LAB_TRACE_ALLOW_EXTERNAL" not in os.environ
    assert "OTEL_EXPORTER_OTLP_ENDPOINT" not in os.environ and "PHOENIX_HOST" not in os.environ
    assert os.environ["MODEL_NAME"] == "from-file"  # ordinary settings still load
    assert os.environ["LANGSMITH_TRACING"] == "false" and os.environ["LANGCHAIN_TRACING_V2"] == "false"
    monkeypatch.delenv("MODEL_NAME", raising=False)


def test_langsmith_forced_off_even_when_process_env_sets_it(monkeypatch):
    for k in envfile.LANGSMITH_OFF:
        monkeypatch.setenv(k, "true")
    monkeypatch.setenv("LAB_NO_ENV_FILES", "1")
    envfile.load_env()
    assert all(os.environ[k] == "false" for k in envfile.LANGSMITH_OFF)


# ---- redaction ----------------------------------------------------------------------------------------------------------------

def test_clean_text_redacts_and_bounds(monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "canary-env-secret-123456")
    s = ("Authorization: Bearer abcdefghijklmnop1234 key sk-abcdefgh12345678 canary-env-secret-123456 "
         "password=hunter2xyz C:\\Users\\Jane Doe\\proj " + "x" * 5000)
    out = redact.clean_text(s, 300)
    for leak in ("abcdefghijklmnop1234", "sk-abcdefgh12345678", "canary-env-secret-123456", "hunter2xyz", "Jane"):
        assert leak not in out
    assert "truncated" in out and len(out) < 400


def test_patterns_without_a_label_group_are_redacted_not_crashing():
    out = redact.clean_text("aws AKIAABCDEFGHIJKLMNOP jwt eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0NTY3.SflKxwRJSMeKKF2QT4", 500, [])
    assert "AKIAABCDEFGHIJKLMNOP" not in out and "SflKxwRJSMeKKF2QT4" not in out and out.count(redact.REDACTED) == 2


def test_stacktrace_dropped_and_content_off_drops_prompts(monkeypatch):
    monkeypatch.setenv("LAB_TRACE_CAPTURE_CONTENT", "0")
    a = redact.clean_attributes({"exception.stacktrace": "File C:\\Users\\bob\\x.py", "exception.message": "boom",
                                 "input.value": "secret question", "llm.input_messages.0.message.content": "hi",
                                 "tool.name": "add", "openinference.span.kind": "TOOL"}, False, 100, [])
    assert set(a) == {"exception.message", "tool.name", "openinference.span.kind"}


def test_redacting_exporter_fails_closed(monkeypatch):
    seen = []

    class Inner:
        def export(self, spans):
            seen.extend(spans)
            return 0

        def shutdown(self): ...

    def boom(span):
        raise RuntimeError("cleaner broke")
    monkeypatch.setattr(redact, "clean_span", boom)
    redact.RedactingExporter(Inner()).export([object()])
    assert seen == []  # dropped, never forwarded raw


# ---- real subprocess behaviour ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_keys_without_opt_in_export_nothing(fw):
    c = Collector()
    try:
        env = clean_env(LANGFUSE_PUBLIC_KEY="pk-lf-canary0000", LANGFUSE_SECRET_KEY="sk-lf-canary0000", LANGFUSE_OTEL_HOST=c.url,
                        LANGSMITH_API_KEY="ls-canary0000", LANGSMITH_TRACING="true", LANGCHAIN_TRACING_V2="true")
        p = run_child(fw, "seq", env)
        assert p.returncode == 0, p.stderr[-1500:]
        assert p.outcome["mode"] == "off" and p.outcome["error"] is None
        assert c.requests == []
    finally:
        c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_external_needs_second_switch_and_https(fw):
    c = Collector()
    try:
        base = dict(LAB_TRACE_EXPORT="external", LANGFUSE_PUBLIC_KEY="pk-lf-canary0000", LANGFUSE_SECRET_KEY="sk-lf-canary0000",
                    LANGFUSE_OTEL_HOST=c.url)
        p = run_child(fw, "seq", clean_env(**base))
        assert p.returncode != 0 and "LAB_TRACE_ALLOW_EXTERNAL" in p.stderr
        p = run_child(fw, "seq", clean_env(LAB_TRACE_ALLOW_EXTERNAL="1", **base))  # http host: refused
        assert p.returncode != 0 and "https" in p.stderr
        assert c.requests == []
    finally:
        c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_non_loopback_local_url_refused_before_any_export(fw):
    p = run_child(fw, "seq", clean_env(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL="http://192.0.2.1:6006"))
    assert p.returncode != 0 and "loopback" in p.stderr


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_local_export_redacts_and_ignores_proxy_and_otel_env(fw):
    c = Collector()
    proxy = Collector()
    try:
        env = clean_env(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=c.url, HTTP_PROXY=proxy.url, HTTPS_PROXY=proxy.url,
                        ALL_PROXY=proxy.url, OTEL_EXPORTER_OTLP_HEADERS="authorization=Bearer otel-canary-header-1",
                        OTEL_EXPORTER_OTLP_ENDPOINT=proxy.url, MY_API_KEY="env-secret-canary-98765", LANGFUSE_SECRET_KEY="sk-lf-canary0001",
                        CHILD_QUESTION="question token env-secret-canary-98765 and Bearer abcdefghijklmnop12345")
        p = run_child(fw, "seq", env)
        assert p.returncode == 0, p.stderr[-1500:]
        assert proxy.requests == [], "export went through the proxy"
        spans = c.spans()
        assert spans, "no spans reached the loopback collector"
        raw = c.raw()
        for canary in (b"env-secret-canary-98765", b"otel-canary-header-1", b"sk-lf-canary0001", b"abcdefghijklmnop12345"):
            assert canary not in raw
        names = {s["name"] for s in spans}
        assert "lab.agent_run" in names
        assert all(s["resource"]["openinference.project.name"] == "ai-agent-lab" for s in spans)
        assert all("host.name" not in s["resource"] and "process.command_line" not in s["resource"] for s in spans)
    finally:
        c.close(); proxy.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_capture_off_drops_question_text_but_keeps_structure(fw):
    c = Collector()
    try:
        base = dict(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=c.url, CHILD_QUESTION="unique-question-canary-77")
        assert run_child(fw, "seq", clean_env(**base)).returncode == 0
        assert b"unique-question-canary-77" in c.raw()  # positive control: capture is on by default
        c.requests.clear()
        assert run_child(fw, "seq", clean_env(LAB_TRACE_CAPTURE_CONTENT="0", **base)).returncode == 0
        assert c.requests and b"unique-question-canary-77" not in c.raw()
        assert any(s["name"] == "lab.agent_run" for s in c.spans())
    finally:
        c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_redirect_is_not_followed(fw):
    target = Collector()
    c = Collector(location=target.url + "/v1/traces")
    try:
        p = run_child(fw, "seq", clean_env(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=c.url))
        assert p.returncode == 0 and p.outcome["error"] is None
        assert target.requests == []
    finally:
        c.close(); target.close()


def test_live_gate_scrubs_new_telemetry_switches():
    import live_gate
    for name in ("LAB_TRACE_EXPORT", "LAB_TRACE_LOCAL_URL", "LAB_TRACE_ALLOW_EXTERNAL", "LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT",
                 "OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_HEADERS", "TRACE_CONSOLE"):
        assert name in live_gate.SCRUBBED


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_trace_demo_never_exports_even_with_keys_and_opt_in_variables_present(fw):
    """Phase 5 finding: trace_demo.py used to export to Langfuse when keys were reachable. It must stay in-memory."""
    import subprocess, sys
    from phase6_collector import ROOT
    c = Collector()
    try:
        env = clean_env(LANGFUSE_PUBLIC_KEY="pk-lf-canary0000", LANGFUSE_SECRET_KEY="sk-lf-canary0000", LANGFUSE_OTEL_HOST=c.url,
                        LAB_TRACE_EXPORT="external", LAB_TRACE_ALLOW_EXTERNAL="1")
        env.pop("LAB_NO_ENV_FILES")  # the demo must not depend on the caller setting it
        p = subprocess.run([sys.executable, os.path.join(ROOT, "phase-01", "trace_demo.py"), fw, "seq"], capture_output=True, text=True,
                           encoding="utf-8", env=env, timeout=120)
        assert p.returncode == 0, p.stderr[-1500:]
        assert "exporter=off" in p.stdout and c.requests == []
    finally:
        c.close()
