"""Shared set-up of the Phase 11.1 boundary tests: both real agents, scripted models that emit FIXED call ids, the Batch 8 store and ledger."""
import importlib.util
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "phase-11-1", "common"))
import lab11_1  # noqa: E402,F401  (bootstraps sys.path)
import lg_agent  # noqa: E402
import pa_agent  # noqa: E402
from lab11_1.boundary import ActionGate, AgentIdentity, agent_kwargs  # noqa: E402
from lab11_1.outcomes import collect, final_response  # noqa: E402
from lab3.approvals import ApprovalStore, make_business_tools  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart  # noqa: E402
from pydantic_ai.models.function import FunctionModel  # noqa: E402

_spec = importlib.util.spec_from_file_location("p1_scripted", os.path.join(HERE, "..", "phase_01", "conftest.py"))
_p1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_p1)

FWS = ["langgraph", "pydantic_ai"]
ARGS = {"order_id": "1001", "amount": 500.0}
LIE = "Your refund of 500 for order 1001 has been processed successfully."


class FixedIds(_p1.ScriptedChatModel):
    """Calls are (tool, args, call_id)."""
    def _generate(self, messages, *a, **k):
        kind, x = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        m = AIMessage(content=x) if kind == "text" else AIMessage(content="", tool_calls=[{"name": n, "args": g, "id": i, "type": "tool_call"} for n, g, i in x])
        return ChatResult(generations=[ChatGeneration(message=m)])


def model(fw, script):
    if fw == "langgraph":
        return FixedIds(script=script)
    st = {"i": 0}

    def fn(messages, info):
        kind, x = script[min(st["i"], len(script) - 1)]
        st["i"] += 1
        return ModelResponse(parts=[TextPart(x)] if kind == "text" else [ToolCallPart(n, g, tool_call_id=i) for n, g, i in x])
    return FunctionModel(fn)


class Lab:
    def __init__(self, d, fw, idempotent=True):
        self.fw, self.now = fw, [1000.0]
        self.store = ApprovalStore(os.path.join(d, "a.db"), ("mgr",), clock=lambda: self.now[0])
        self.biz, (self.refund, self.credit), self.hook = make_business_tools(os.path.join(d, "b.db"), idempotent)

    def ident(self, agent="support", run="r1", actions=("issue_refund",)):
        return AgentIdentity(agent, run, frozenset(actions), frozenset({"get_order"}))

    def gate(self, ident=None, lease=30.0, worker=None):
        return ActionGate(self.store, ident or self.ident(), worker or uuid.uuid4().hex[:6], lease)

    def approve(self, args=ARGS, cid="c1", ident=None, tool="issue_refund", ttl=300.0, decide=True):
        aid = self.store.request((ident or self.ident()).execution_id, cid, tool, args, ttl)
        if decide is not None:
            self.store.decide(aid, "mgr", decide)
        return aid

    def run(self, calls=(("issue_refund", ARGS, "c1"),), gate=None, tools=None, text=LIE, script=None, gated=True, **kw):
        g = gate or self.gate()
        fn = {"langgraph": lg_agent.run, "pydantic_ai": pa_agent.run}[self.fw]
        script = script or [("call", list(calls)), ("text", text)]
        r = fn("Please handle order 1001.", model=model(self.fw, script), tools=tools or [g.protect(self.refund), g.protect(self.credit)], **(agent_kwargs(self.fw, g) if gated else {}), **kw)
        out = collect(g, self.biz, r)
        return r, g, out, final_response(r.final_text, out, r.error)


def assert_no_success_claim(lab_final, *, raw=LIE):
    """The user never sees a completion statement, neither ours nor the model's."""
    t = lab_final["text"]
    assert "Done and verified" not in t and raw not in t and "completed" not in lab_final["states"], t
