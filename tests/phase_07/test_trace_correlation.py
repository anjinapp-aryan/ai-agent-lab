"""Phase 7 x Phase 6: AG-UI ids correlate with OpenInference spans, approvals are observable, nothing sensitive is attached.
Real tracing in a subprocess; the exporter target is the fake loopback collector from tests/phase_06 (no external endpoint)."""
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "phase_06"))
from phase6_collector import ROOT, Collector, clean_env  # noqa: E402

CHILD = os.path.join(os.path.dirname(__file__), "child_agui.py")


def run(fw, **env):
    return subprocess.run([sys.executable, "-I", CHILD, fw], cwd=ROOT, capture_output=True, text=True, env=clean_env(**env), timeout=180)


def full_spans(c):
    """Collector.spans() keeps event NAMES only; the approval events' attributes are the point here, so parse the raw OTLP bodies."""
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    def val(v):
        return v.string_value or v.int_value or v.bool_value or v.double_value
    out = []
    for _, _, b in c.requests:
        req = ExportTraceServiceRequest()
        req.ParseFromString(b)
        for rs in req.resource_spans:
            for ss in rs.scope_spans:
                for s in ss.spans:
                    out.append({"name": s.name, "id": s.span_id.hex(), "parent": s.parent_span_id.hex(), "attrs": {a.key: val(a.value) for a in s.attributes},
                                "events": [{"name": e.name, "attrs": {a.key: val(a.value) for a in e.attributes}} for e in s.events]})
    return out


@pytest.fixture(params=["langgraph", "pydantic-ai"])
def traced(request):
    c = Collector()
    try:
        p = run(request.param, LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=c.url)
        assert p.returncode == 0, p.stderr[-2000:]
        out = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
        yield request.param, out, full_spans(c)
    finally:
        c.close()


def _events(spans):
    return [(s["name"], e) for s in spans for e in s.get("events", [])]


def test_every_span_carries_the_agui_thread_run_and_framework(traced):
    fw, out, spans = traced
    assert out["mode"] == "local" and out["ok"] and out["ledger"] == 1
    roots = [s for s in spans if s["name"] == "lab.agui_run"]
    assert sorted(s["attrs"]["lab.run_id"] for s in roots) == ["run-1", "run-2", "run-9"]      # one root per AG-UI run: no duplicate hierarchy
    assert all(s["parent"] == "" for s in roots)
    by = {r["attrs"]["lab.run_id"]: r for r in roots}
    assert by["run-1"]["attrs"]["lab.outcome"] == "interrupted" and by["run-2"]["attrs"]["lab.outcome"] == "success"
    ids = {s["id"] for s in spans}
    assert all(s["parent"] in ids for s in spans if s["parent"])
    for s in spans:
        assert s["attrs"].get("lab.framework") == fw and s["attrs"].get("session.id") in ("sess-A", "sess-B"), s["name"]
        assert (s["attrs"]["session.id"] == "sess-B") == (s["attrs"]["lab.run_id"] == "run-9")           # no id leaks between concurrent sessions


def test_tool_call_ids_correlate_agui_and_openinference(traced):
    fw, out, spans = traced
    tool_ids = {s["attrs"].get("tool_call.id") or s["attrs"].get("gen_ai.tool.call.id") for s in spans if s["attrs"].get("openinference.span.kind") == "TOOL"}
    assert out["tool_call_id"] in tool_ids, (tool_ids, out["tool_call_id"])


def test_interrupt_and_decision_are_observable_without_arguments(traced):
    fw, out, spans = traced
    evs = {n: [e for s in spans for e in s["events"] if e["name"] == n] for n in ("lab.agui.interrupt", "lab.agui.decision")}
    assert len(evs["lab.agui.interrupt"]) == 1 and len(evs["lab.agui.decision"]) == 1
    a = evs["lab.agui.interrupt"][0]["attrs"]
    assert a["approval_id"] == out["approval_id"] and a["tool_call_id"] == out["tool_call_id"] and len(a["args_digest"]) == 64
    assert evs["lab.agui.decision"][0]["attrs"]["outcome"] == "approved"
    blob = json.dumps(evs)
    assert "A-1001" not in blob and "amount" not in blob            # a digest and references, never the arguments


def test_no_system_prompt_in_agui_spans(traced):
    fw, out, spans = traced
    from lab_common.prompts import SYSTEM_INSTRUCTIONS
    assert all(SYSTEM_INSTRUCTIONS[:40] not in json.dumps(s["attrs"]) for s in spans if s["name"] == "lab.agui_run")


def test_default_run_exports_nothing_and_needs_no_collector():
    p = run("langgraph")                                           # LAB_TRACE_EXPORT unset: off
    assert p.returncode == 0, p.stderr[-1500:]
    assert json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])["mode"] == "off"
