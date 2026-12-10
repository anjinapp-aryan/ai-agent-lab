"""Phase 4 regression tests for behaviour that a dependency upgrade could change without any older test noticing.

Offline and scripted: no model, no network, no external effect (the business system is a local sqlite file).
"""
import os
import subprocess
import sys

import pytest
from pydantic import TypeAdapter
from pydantic_ai import ImageUrl
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest, ToolReturnPart

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(ROOT, "tests", "phase_01"))  # the scripted models live in that conftest

import b8_worker as w  # noqa: E402
import conftest as scripted  # noqa: E402

LOOP = [("call", [("add", {"a": 1, "b": 2})])]  # the last step repeats, so the agent runs into its step limit


@pytest.mark.parametrize("fw", ["langgraph", "pydantic-ai"])
def test_a_failed_run_keeps_the_tool_calls_made_before_the_failure(fw):
    if fw == "langgraph":
        import lg_agent
        r = lg_agent.run("loop", scripted.lg_model(LOOP))
    else:
        import pa_agent
        r = pa_agent.run("loop", scripted.pa_model(LOOP))
    assert r.error and r.tool_calls
    assert all(c.name == "add" and c.error is None for c in r.tool_calls)


def test_file_shaped_tool_result_is_still_a_plain_dict_after_history_reload():
    """GHSA-4cj4-hgwf-4hc4: before pydantic-ai 2.66.0 the reloaded value became a file object."""
    content = TypeAdapter(ImageUrl).dump_python(ImageUrl(url="https://example.invalid/a.png"), mode="json")  # all serialized fields
    history = [ModelRequest(parts=[ToolReturnPart(tool_name="t", content=content, tool_call_id="c1")])]
    loaded = ModelMessagesTypeAdapter.validate_json(ModelMessagesTypeAdapter.dump_json(history))
    reloaded = loaded[0].parts[0].content
    assert type(reloaded) is dict and reloaded == content


def test_override_args_on_an_approval_cannot_change_what_the_gate_executes(tmp_path):
    """The framework's own `ToolApproved(override_args=)` must not get past the application's argument binding."""
    d = str(tmp_path)
    started = w.start("pydantic-ai", d)
    w.ApprovalStore(w.paths(d)["approvals"], w.APPROVERS).decide(started["approval_ids"][0], "alice")
    out = w.resume("pydantic-ai", d, override={"order_id": "A-1001", "amount": 4950.0})
    assert out["resumed"] and out["ledger"] == []
    assert [e["reason"] for e in out["gate_events"]] == ["args_mismatch"]


@pytest.mark.parametrize("fw, tool_span", [("langgraph", "add  [TOOL] add OK"), ("pydantic-ai", "execute_tool add  [TOOL] add OK")])
def test_instrumentation_still_produces_openinference_spans(fw, tool_span):
    """Runs in a subprocess because tracing setup is global and would leak into other tests."""
    env = {**os.environ, "APP_ENV": "local", "LAB_NO_ENV_FILES": "1", "LAB_TRACE_EXPORT": "off",
           "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": "", "TRACE_CONSOLE": "0",
           "PYDANTIC_AI_NO_BANNER": "1", "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, os.path.join(ROOT, "phase-01", "trace_demo.py"), fw, "seq"],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    assert p.returncode == 0, p.stderr[-2000:]
    assert "error=None" in p.stdout and "traces: 1 " in p.stdout
    assert tool_span in p.stdout and "[LLM]" in p.stdout and "[AGENT]" in p.stdout
