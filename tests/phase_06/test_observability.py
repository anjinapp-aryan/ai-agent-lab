"""Phase 6 correlation, concurrency isolation, failure tolerance and malformed tool calls. Scripted models, fake loopback collector."""
import time
import uuid

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import importlib.util
import os

_spec = importlib.util.spec_from_file_location("phase1_scripted", os.path.join(os.path.dirname(__file__), "..", "phase_01", "conftest.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)  # by path: `import conftest` resolves to whichever conftest was collected first
ScriptedChatModel = _mod.ScriptedChatModel
from phase6_collector import Collector, clean_env, run_child

FRAMEWORKS = ["langgraph", "pydantic-ai"]


def _local(c, **extra):
    return clean_env(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=c.url, **extra)


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_every_span_carries_session_run_framework_experiment(fw):
    c = Collector()
    try:
        p = run_child(fw, "seq", _local(c))
        assert p.returncode == 0, p.stderr[-1500:]
        spans = c.spans()
        roots = [s for s in spans if s["name"] == "lab.agent_run"]
        assert len(roots) == 1 and roots[0]["parent"] == ""
        for s in spans:
            assert s["attrs"].get("session.id") == "sess-1", s["name"]
            assert s["attrs"].get("lab.framework") == fw and s["attrs"].get("lab.experiment_id") == "exp-1", s["name"]
        assert len({s["attrs"]["lab.run_id"] for s in spans}) == 1
        tools = [s for s in spans if s["attrs"].get("openinference.span.kind") == "TOOL"]
        assert tools, "no TOOL span"
        ids = {s["id"] for s in spans}
        assert all(s["parent"] in ids for s in spans if s["parent"])  # one connected tree
        assert roots[0]["attrs"]["lab.outcome"] == "ok" and roots[0]["attrs"]["lab.tool_calls.completed"] == 1
    finally:
        c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_tool_span_has_tool_call_id(fw):
    c = Collector()
    try:
        assert run_child(fw, "seq", _local(c)).returncode == 0
        tools = [s for s in c.spans() if s["attrs"].get("openinference.span.kind") == "TOOL"]
        assert all(s["attrs"].get("tool_call.id") or s["attrs"].get("gen_ai.tool.call.id") for s in tools), [s["attrs"].keys() for s in tools]
    finally:
        c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_concurrent_runs_do_not_leak_ids(fw):
    c = Collector()
    try:
        p = run_child(fw, "concurrent", _local(c))
        assert p.returncode == 0 and p.outcome["errors"] == {"sess-A": None, "sess-B": None, "sess-C": None}
        spans = c.spans()
        by_id = {s["id"]: s for s in spans}

        def root_of(s):
            while s["parent"]:
                s = by_id[s["parent"]]
            return s
        for s in spans:
            r = root_of(s)
            assert s["attrs"]["session.id"] == r["attrs"]["session.id"], s["name"]
            assert s["attrs"]["lab.run_id"] == r["attrs"]["lab.run_id"]
            assert s["attrs"]["lab.experiment_id"] == "exp-" + r["attrs"]["session.id"]
        assert len({root_of(s)["id"] for s in spans}) == 3
    finally:
        c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
@pytest.mark.parametrize("mode", ["refused", "503", "hung"])
def test_collector_failure_changes_neither_result_nor_exit_code(fw, mode):
    base = run_child(fw, "seq", clean_env())
    c = Collector(status=503) if mode == "503" else Collector(delay=30) if mode == "hung" else None
    url = c.url if c else "http://127.0.0.1:9"  # nothing listens on the discard port
    try:
        p = run_child(fw, "seq", clean_env(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=url))
        assert p.returncode == 0, p.stderr[-1500:]
        assert p.outcome["answer"] == base.outcome["answer"] and p.outcome["tools"] == base.outcome["tools"]
        assert p.outcome["error"] is None
        assert p.elapsed < base.elapsed + 8  # export timeout is 1 s; wide margin, no sleeps
        assert "canary" not in p.stderr
    finally:
        if c:
            c.close()


@pytest.mark.parametrize("fw", FRAMEWORKS)
def test_failed_run_keeps_partial_trajectory_and_error_span(fw):
    c = Collector()
    try:
        p = run_child(fw, "zero", _local(c))
        assert p.returncode == 0
        assert p.outcome["tools"] and p.outcome["tools"][0][0] == "divide"
        tools = [s for s in c.spans() if s["attrs"].get("openinference.span.kind") == "TOOL"]
        assert tools and tools[0]["status"] == 2  # STATUS_CODE_ERROR
    finally:
        c.close()


# ---- malformed tool calls (LangGraph invalid_tool_calls) -----------------------------------------------------------------------

class _InvalidCallModel(ScriptedChatModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        msg = AIMessage(content="", invalid_tool_calls=[{"name": "add", "args": '{"a": 1, "b": ', "id": "bad1",
                                                        "error": "JSONDecodeError", "type": "invalid_tool_call"}])
        return ChatResult(generations=[ChatGeneration(message=msg)])


def test_invalid_tool_call_is_recorded_not_executed_not_converted():
    import lg_agent
    ran = []

    def add(a: int, b: int) -> int:
        """add"""
        ran.append((a, b))
        return a + b
    r = lg_agent.run("q", _InvalidCallModel(script=[]), tools=[add])
    assert ran == [] and r.tool_calls == []  # never executed, never silently converted into a normal call
    assert r.error is None  # existing run semantics unchanged
    assert [(i["name"], i["id"], i["error"]) for i in r.invalid_tool_calls] == [("add", "bad1", "JSONDecodeError")]
    assert r.invalid_tool_calls[0]["args_len"] == len('{"a": 1, "b": ') and "args" not in r.invalid_tool_calls[0]


def test_invalid_tool_call_marks_root_span_without_raw_args():
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from lab_common import obs
    import lg_agent
    mem = InMemorySpanExporter()
    prov = TracerProvider()
    prov.add_span_processor(SimpleSpanProcessor(mem))
    real = trace.get_tracer
    trace.get_tracer = lambda *a, **k: prov.get_tracer("t")
    try:
        obs.traced_run(lg_agent.run, "q", framework="langgraph", model=_InvalidCallModel(script=[]), tools=[])
    finally:
        trace.get_tracer = real
    root = next(s for s in mem.get_finished_spans() if s.name == "lab.agent_run")
    assert root.attributes["lab.outcome"] == "invalid_tool_call" and root.attributes["lab.tool_calls.invalid"] == 1
    ev = [e for e in root.events if e.name == "lab.tool_call.invalid"]
    assert len(ev) == 1 and "args" not in ev[0].attributes and ev[0].attributes["tool_call_id"] == "bad1"


def test_pydantic_ai_malformed_args_do_not_run_tool():
    import pa_agent
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import FunctionModel
    state = {"i": 0}

    def fn(messages, info):
        state["i"] += 1
        if state["i"] == 1:
            return ModelResponse(parts=[ToolCallPart("add", '{"a": 1, "b": ')])
        return ModelResponse(parts=[TextPart("gave up")])
    r = pa_agent.run("q", FunctionModel(fn))
    assert [(t.name, t.status) for t in r.tool_calls] == [("add", "failed")]  # distinct state, tool body never ran
    assert r.tool_calls[0].result is None


# ---- observability never changes semantics ------------------------------------------------------------------------------------

def test_traced_run_reraises_base_exceptions_unchanged():
    from lab_common.obs import traced_run

    def run(q, **kw):
        raise KeyboardInterrupt("stop")
    with pytest.raises(KeyboardInterrupt):
        traced_run(run, "q", framework="langgraph", callbacks=[])


def test_traced_run_returns_result_object_unchanged():
    from lab_common.dataset import RunResult
    from lab_common.obs import traced_run
    sentinel = RunResult(final_text="x", error="boom")
    assert traced_run(lambda q, **kw: sentinel, "q", framework="pydantic-ai") is sentinel


def test_default_run_installs_no_tracing_and_imports_no_exporter():
    import subprocess, sys, os
    code = ("import sys; sys.path[:0]=['phase-01/common','phase-01/langgraph-agent','tests/phase_01'];"
            "import lg_agent; from opentelemetry import trace;"
            "print(type(trace.get_tracer_provider()).__name__, 'opentelemetry.exporter.otlp.proto.http.trace_exporter' in sys.modules)")
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    p = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, env=clean_env(), timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    assert p.stdout.split()[0] == "ProxyTracerProvider" and p.stdout.split()[1] == "False"
